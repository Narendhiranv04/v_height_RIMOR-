"""Offline witness sources, independent of every method's ranking. Private outputs only.

    python -m vheight.hp.witness run --roots DIR --jobs J --out DIR [--part 0/2]

A job is ``{"root_id", "h", "source", "budget_s", "seed"}``, optionally ``ceiling_relaxed``.

``constructive``  the generator's own parking plan at ``h``: the direct transfer, then its repair
                  sets in every order, then their recorded parking alternatives, then all other
                  subsets of its intended blockers, then of all objects it gave a parking cell.
                  Reads construction fields of the root; without them only the direct transfer.
``unguided``      random legal sequences, shortest first, a fixed share of the budget per length.

Neither source looks at failures, conflicts, geometry or a method's output to choose what to try
next. Every witness is replayed from scratch before it is written. No failure here is an
infeasibility claim: ``exhausted`` refers to the finite list of this source only.

Methods get ``query(...)`` and nothing else; ``deny(directory)`` makes any later attempt of the
process to open a file under the witness directory an error.
"""

import argparse
from hashlib import sha256
from itertools import combinations, permutations, product
import json
import os
from pathlib import Path
import random
import sys
import time

from ..hv.bank import MAX_MOVES, SIDE, TARGET, legal, query_view
from .clock import Clock, Deadline
from .execute import RULE, canonical, replay

SOURCES = ("constructive", "unguided")
SHARES = (0.05, 0.25, 0.35, 0.35)      # unguided budget per sequence length 0..3; unused time moves on
GRASP_TRIES = 4                        # executed grasps per move before the sequence is given up
PREFIXES = 24                          # executed prefixes kept
N_GRASPS = 32


# ------------------------------------------------------------------------------ what methods get


def query(root, h, budget_s, seed):
    """The complete input of a method. The scene id is replaced by a hash of the visible content."""
    view = query_view(root)
    view["ids"] = {"root_id": sha256(canonical({k: v for k, v in view.items() if k != "ids"}).encode()).hexdigest()[:16]}
    return {"view": view, "h": float(h), "budget_s": float(budget_s), "seed": int(seed)}


def deny(directory):
    """Refuse every later ``open`` below ``directory`` in this process. Cannot be undone."""
    root = os.path.realpath(directory)

    def hook(event, args):
        if event in ("open", "os.listdir", "os.scandir") and args and isinstance(args[0], (str, bytes, os.PathLike)):
            path = os.path.realpath(os.fsdecode(args[0]))
            if path == root or path.startswith(root + os.sep):
                raise PermissionError("Witness files are not readable by methods")

    sys.addaudithook(hook)


# ------------------------------------------------------------------------------- what is tried


def repair_sets(root):
    """The generator's repair sets: blockers that together cut one of the target's grasps, fewest first.

    Upstream picks its verified repair among the smallest of these. Older or dense constructions
    without that record give no set.
    """
    by_cell = {tuple(cell): name for name, cell in root["initial_cells"].items()}
    cuts = [(by_cell.get(tuple(b["cell"])), b["blocks_azimuths"]) for b in root.get("greedy_blockers") or ()
            if isinstance(b, dict) and "blocks_azimuths" in b]
    sets = {tuple(sorted(n for n, cut in cuts if n and a in cut)) for _, c in cuts for a in c}
    return sorted((s for s in sets if s), key=lambda s: (len(s), s))


def constructive(root, max_moves=MAX_MOVES):
    """Sequences in a fixed order; every one legal, none twice."""
    view, seen = query_view(root), set()
    parked, others = root.get("parking") or {}, root.get("alt_parking") or {}
    first = {name: cells[:1] for name, cells in parked.items()}
    every = {name: list(dict.fromkeys(map(tuple, parked[name] + others.get(name, [])))) for name in parked}
    movable = [name for name in root.get("intended_blockers") or () if every.get(name)]
    main = [s for s in repair_sets(root) if len(s) <= max_moves and all(every.get(n) for n in s)]
    subsets, rest = ([s for size in range(1, max_moves + 1) for s in combinations(names, size)]
                     for names in (movable, sorted(n for n in every if every[n])))

    def new(names, cells):
        for order in permutations(range(len(names))):
            sequence = [[names[i], [int(v) for v in cells[i]]] for i in order]
            key = canonical(sequence)
            if key not in seen and legal(view, sequence):
                seen.add(key)
                yield sequence

    yield []
    for group, parking in ((main, first), (main, every), (subsets, first), (subsets, every),
                           (rest, first), (rest, every)):
        for names in group:
            for cells in product(*(parking[n] for n in names)):
                yield from new(names, cells)


def unguided(view, length, rng):
    """Random legal sequences of one length, without repetition, until none is likely left."""
    names = [o["id"] for o in view["objects"] if o["id"] != TARGET]
    taken = {tuple(c) for c in view["initial_cells"].values()} | {tuple(view["goal"])}
    free = [(r, c) for r in range(SIDE) for c in range(SIDE) if (r, c) not in taken]
    if length > min(len(names), len(free)):
        return
    seen, repeats = set(), 0
    while repeats < 200:
        sequence = [[n, list(c)] for n, c in zip(rng.sample(names, length), rng.sample(free, length))]
        key = canonical(sequence)
        if key in seen:
            repeats += 1
            continue
        seen.add(key)
        repeats = 0
        if legal(view, sequence):
            yield sequence


# -------------------------------------------------------------------------------- how it is tried


class Runner:
    """Executes whole sequences in one environment; equal prefixes are executed once per pass."""

    def __init__(self, layer, seed, shuffle):
        from .execute import Execution
        self.layer, self.run = layer, Execution(layer)
        self.seed, self.shuffle = seed, shuffle
        self.prefixes = {(): self.run.save()}
        self.dead = set()

    def next_pass(self):
        self.seed += 1
        self.shuffle = True
        self.prefixes = {(): self.prefixes[()]}
        self.dead = set()

    def grasps(self, name, cell):
        order = [(g, None) for g in range(N_GRASPS)]
        if self.shuffle:
            random.Random(f"{self.seed}|{name}|{cell}").shuffle(order)
        return order

    def move(self, name, cell):
        """One contact-free verified move, over a free move to ``q_ref`` if it is needed."""
        layer, run = self.layer, self.run
        for through_ready in (False, True):
            if through_ready:
                if not run.steps or run.steps[-1]["op"] == "ready":
                    return False
                path = layer.free_to_ready(self.seed)
                if path is None:
                    return False
                record = run.ready(path)
                if not (record["ok"] and record["contact_free"]):
                    return False
            token, left = run.save(), self.grasps(name, cell)
            for _ in range(GRASP_TRIES):
                plan, _ = layer.plan(name, cell, left, seed=self.seed)
                if plan is None:
                    break
                record = run.do(plan)
                if record["ok"] and record["contact_free"]:
                    return True
                run.load(token)
                left = left[[g for g, _ in left].index(plan["grasp_id"]) + 1:]
            run.load(token)
        return False

    def attempt(self, sequence):
        """True if the whole sequence and the target transfer ran contact-free."""
        steps = tuple((n, tuple(c)) for n, c in sequence) + ((TARGET, tuple(self.layer.view["goal"])),)
        if any(steps[:k] in self.dead for k in range(1, len(steps) + 1)):
            return False
        k = max(k for k in range(len(steps)) if steps[:k] in self.prefixes)
        self.run.load(self.prefixes[steps[:k]])
        for k in range(k, len(steps)):
            if not self.move(*steps[k]):
                self.dead.add(steps[:k + 1])
                return False
            if k + 1 < len(steps):
                while len(self.prefixes) >= PREFIXES:
                    self.prefixes.pop(next(key for key in self.prefixes if key))
                self.prefixes[steps[:k + 1]] = self.run.save()
        return True


def search(root, h, source, budget_s, seed, ceiling_relaxed=False, allow_untested=False):
    """-> (row, trace or None). CPU of the replay is reported apart from the search."""
    from .motion import Motion, warm
    if source not in SOURCES:
        raise ValueError(f"Unknown source {source}")
    warm()
    clock, view = Clock(budget_s), query_view(root)
    tries, solved, stop, runner, start = [0] * (MAX_MOVES + 1), False, "exhausted", None, None
    try:
        layer = Motion(view, h, clock, ceiling_relaxed=ceiling_relaxed, allow_untested=allow_untested)
        start = layer.start["outcome"]
        if start != "VERIFIED":
            stop = start
        else:
            runner = Runner(layer, seed, shuffle=source == "unguided")

            def attempt(sequence):
                tries[len(sequence)] += 1
                return runner.attempt(sequence)

            if source == "constructive":
                while not solved:          # further passes: other motion seeds and grasp orders
                    solved = any(attempt(s) for s in constructive(root))
                    runner.next_pass()
            else:
                rng = random.Random(f"unguided|{seed}")
                until = 0.0
                for length, share in enumerate(SHARES):
                    until += share * budget_s
                    for sequence in unguided(view, length, rng):
                        solved = attempt(sequence)
                        if solved or clock.spent() > until:
                            break
                    if solved:
                        break
    except Deadline:
        stop = "budget"
    row = {"h": float(h), "source": source, "seed": seed, "budget_s": budget_s, "start": start,
           "ceiling_relaxed": ceiling_relaxed, "solved": False, "stop_reason": "solved" if solved else stop,
           "tries_by_length": tries, "tries": sum(tries), "search_cpu_s": clock.spent(), "rule": RULE,
           "validator_sha256": validator_hash()}
    if not solved:
        return row, None
    trace, began = json.loads(json.dumps(runner.run.trace())), time.process_time()
    check = replay(view, h, trace, allow_untested=allow_untested)
    row.update(solved=check["valid"] and check["class"] == "VERIFIED_CONTACT_FREE", **{
        "class": check["class"], "replay_problems": check["problems"], "max_deviation": check["max_deviation"],
        "replay_cpu_s": time.process_time() - began, "trace_sha256": trace["sha256"],
        **{k: runner.run.summary()[k] for k in ("sequence", "relocations", "duration_s", "ready_moves")}})
    if not row["solved"]:
        row["stop_reason"] = "replay_failed"
    return row, trace


def validator_hash():
    """Hash of the files that decide a class: execution, replay and the motion layer they build on."""
    here = Path(__file__).parent
    return sha256(b"".join((here / f).read_bytes() for f in ("execute.py", "motion.py", "heights.py", "mounts.py"))).hexdigest()


# --------------------------------------------------------------------------------------- jobs


def job_key(job):
    return canonical([job["root_id"], float(job["h"]), job["source"], int(job["seed"]),
                      float(job["budget_s"]), bool(job.get("ceiling_relaxed", False))])


def run_jobs(jobs, roots, out, part=(0, 1)):
    """Append one row per job; traces go to ``traces/<hash>.json``. Finished jobs are skipped."""
    out = Path(out)
    (out / "traces").mkdir(parents=True, exist_ok=True)
    os.chmod(out, 0o700)
    done = {job_key(json.loads(line)) for path in out.glob("rows_*.jsonl") for line in path.read_text().splitlines()}
    with (out / f"rows_{part[0]}of{part[1]}.jsonl").open("a") as handle:
        for index, job in enumerate(jobs):
            if index % part[1] != part[0] or job_key(job) in done:
                continue
            if (out / "STOP").exists():
                return
            root = json.loads((Path(roots) / (job["root_id"] + ".json")).read_text())
            row, trace = search(root, job["h"], job["source"], float(job["budget_s"]), int(job["seed"]),
                                bool(job.get("ceiling_relaxed", False)))
            if trace:
                (out / "traces" / (trace["sha256"] + ".json")).write_text(canonical(trace))
            handle.write(json.dumps({"root_id": job["root_id"], **row}, sort_keys=True) + "\n")
            handle.flush()
            print(index, row["h"], row["source"], row["stop_reason"], row.get("relocations"), row["tries"],
                  f"{row['search_cpu_s']:.0f} s", flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("part_name", choices=("run",))
    for name in ("roots", "jobs", "out"):
        ap.add_argument("--" + name, required=True)
    ap.add_argument("--part", default="0/1", help="k/n: every n-th job, for parallel workers")
    args = ap.parse_args(argv)
    part = tuple(int(v) for v in args.part.split("/"))
    jobs = [json.loads(line) for line in Path(args.jobs).read_text().splitlines() if line.strip()]
    run_jobs(jobs, args.roots, args.out, part)


if __name__ == "__main__":
    main()
