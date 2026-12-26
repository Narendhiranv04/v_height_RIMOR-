"""HP3-A: which differences between M4 and M6 save the time? Runs on scenes of a finished study only.

    python -m vheight.hp.ablation draw --rows OLD_ROWS --count 90 --to PAIRS.jsonl
    python -m vheight.hp.ablation run --scenes DIR --roots DIR --witness DIR --pairs PAIRS.jsonl --cores 10,11
        --cpu-cap-h H --out OUT [--methods ...] [--no-counts] [--limit N]
    python -m vheight.hp.ablation tables --rows OUT/rows.jsonl --out DIR

The jobs are those of ``runner`` (a fresh child per solve, one core per pair); only the method order is
shuffled per pair and the cost counters are on. The tables hold no scene id.
"""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
from statistics import mean, median
import sys

import numpy as np

from . import runner
from .metrics import FULL, best, plans, solved
from .metrics2 import LOW, capped, difference_interval, ratio_interval, write

LADDER = ("M4", "M4s", "M4r", "M4c", "M6C", "M6")
STEPS = (("M4s", "M4"), ("M4r", "M4s"), ("M4c", "M4r"), ("M6C", "M4c"), ("M6", "M6C"),
         ("M4c", "M4s"), ("M4c", "M4"), ("M6C", "M4"), ("M6", "M4"), ("M6", "M4c"))
CHECKPOINTS = (5., 10., 15., 23.43, 46.86, FULL)
SEED = 20261226


# ------------------------------------------------------------------------------------------ sample


def cell(row):
    """Stratum of a pair from its old M4 row: source, low or high, M4's best number of moves (3 or no plan together)."""
    moves = row["relocations"] if row["solved"] else 3
    return row["stratum"], "low" if row["h"] < LOW else "high", min(moves, 3)


def shares(sizes, count):
    """Proportional allocation by largest remainder, at least one per non-empty cell."""
    total = sum(sizes.values())
    if not len(sizes) <= count <= total:
        raise ValueError("Sample size does not fit the strata")
    exact = {k: count * n / total for k, n in sizes.items()}
    found = {k: max(1, int(v)) for k, v in exact.items()}
    order = sorted(sizes, key=lambda k: (found[k] - exact[k], k))
    while sum(found.values()) < count:
        k = next(k for k in order if found[k] < sizes[k])
        found[k] += 1
        order.sort(key=lambda k: (found[k] - exact[k], k))
    while sum(found.values()) > count:
        k = max((k for k in found if found[k] > 1), key=lambda k: (found[k] - exact[k], k))
        found[k] -= 1
    return found


def draw(rows, count, seed=SEED):
    """``count`` pairs that some method solved, in random order: a prefix is a random part of the sample."""
    pairs = defaultdict(dict)
    for row in rows:
        if row["role"] == "method":
            pairs[row["root_id"], float(row["h"])][row["what"]] = row
    cells = defaultdict(list)
    for key in sorted(pairs):
        if any(r["solved"] for r in pairs[key].values()):
            cells[cell(pairs[key]["M4"])].append(key)
    rng, chosen = np.random.default_rng(seed), []
    wanted = shares({k: len(v) for k, v in cells.items()}, count)
    for k in sorted(cells):
        for i in sorted(rng.choice(len(cells[k]), wanted[k], replace=False)):
            root, h = cells[k][i]
            chosen.append({"root_id": root, "h": h, "third": pairs[root, h]["M4"]["third"], "stratum": k[0], "moves": k[2]})
    return [chosen[i] for i in rng.permutation(len(chosen))]


def units(pairs, methods, seed=SEED):
    rng = np.random.default_rng([seed, 1])
    return [[runner.job(p, "method", methods[i], runner.BUDGET, 0, True) for i in rng.permutation(len(methods))]
            for p in pairs]


# ------------------------------------------------------------------------------------------ launch


def work(item, ctx):
    """As ``runner.work``, with the counters."""
    if not ctx["counts"]:
        return runner.work(item, ctx)
    from .counts import counted
    with counted() as counts:
        row, trace = runner.work(item, ctx)
    return {**row, "costs": counts.report()}, trace


def launch(args):
    if any(os.environ.get(name) != "1" for name in runner.THREADS):
        raise SystemExit("One thread per process")
    if not 1 <= len(set(args.cores)) == len(args.cores) <= 2:
        raise SystemExit("One or two different cores")
    scenes, bank, _ = runner.load_scenes(args.scenes)
    jobs = [[{**j, "key": runner.job_key(j)} for j in unit]
            for unit in units(runner.read_jsonl(args.pairs), args.methods)][:args.limit]
    os.nice(max(0, 10 - os.nice(0)))
    os.sched_setaffinity(0, set(args.cores))
    from . import mounts, plan
    from .motion import warm
    mounts.select("floor_cabinet")
    plan.parts()
    warm()
    options = argparse.Namespace(out=args.out, cores=args.cores, cpu_cap_h=args.cpu_cap_h, blind=False, limit=args.limit,
                                 ram_floor_gb=8., disk_floor_gb=20., out_cap_gb=6., wall_extra_s=60., log_every_s=120.,
                                 poll_s=.2)
    provenance = {"code_sha256": runner.code_hash(), "git_commit": runner.git_commit(), "mount": "floor_cabinet",
                  "scenes_sha256": runner.file_sha(args.scenes / "scenes.jsonl"),
                  "pairs_sha256": runner.file_sha(args.pairs), "counts": args.counts}
    ctx = {"roots": args.roots, "bank": bank, "root_sha256": {s["root_id"]: s["root_sha256"] for s in scenes},
           "allow_untested": False, "counts": args.counts,
           "denied": [args.witness, args.roots, args.scenes, args.out / "rows.jsonl", args.out / "traces"]}
    return runner.Runner(options, jobs, ctx, lambda item: {}, provenance, function=work).run()


# ------------------------------------------------------------------------------------------ tables


def proposals(row):
    """Sequences proposed until the first plan was confirmed, that plan's own proposal included."""
    end = row["incumbents"][0]["cpu_s"] if row["incumbents"] else float("inf")
    return [(c["source"], c["sequence"]) for c in row["candidates"] if c["start_cpu_s"] <= end]


def until_first(row):
    """The counters at the first plan, or at the end without one."""
    return row["costs"]["first"] or row["costs"]["end"]


def collect(rows, methods):
    found = defaultdict(dict)
    for row in rows:
        found[row["root_id"], float(row["h"])][row["what"]] = row
    return [{"scene": root, "h": h, "runs": runs, "stratum": runs["M4"]["stratum"], "moves": runs["M4"]["moves"]}
            for (root, h), runs in sorted(found.items()) if set(methods) <= set(runs)]


def groups(pairs):
    tests = [("all", lambda p: True), ("low", lambda p: p["h"] < LOW), ("high", lambda p: p["h"] >= LOW)]
    tests += [(f"source:{s}", lambda p, s=s: p["stratum"] == s) for s in sorted({p["stratum"] for p in pairs})]
    tests += [(f"moves:{k}", lambda p, k=k: p["moves"] == k) for k in sorted({p["moves"] for p in pairs})]
    found = [(name, [p for p in pairs if test(p)]) for name, test in tests]
    return [(name, chosen) for name, chosen in found if chosen]


def ladder(pairs, methods):
    rows = []
    for name, chosen in groups(pairs):
        for m in methods:
            runs, base = [p["runs"][m] for p in chosen], [p["runs"]["M4"] for p in chosen]
            done = [best(r) for r in runs if solved(r, FULL)]
            row = {"group": name, "method": m, "pairs": len(chosen), "scenes": len({p["scene"] for p in chosen}),
                   "capped_mean_s": mean(map(capped, runs)), "capped_median_s": median(map(capped, runs)),
                   **{f"solved_{c:g}": sum(solved(r, c) for r in runs) for c in CHECKPOINTS},
                   **{f"within_{k}_moves": sum(b["relocations"] <= k for b in done) for k in range(4)}}
            pairs_of = list(zip(runs, base))
            row.update(proposals=mean(len(proposals(r)) for r in runs),
                       same_first_proposal=sum(proposals(r)[:1] == proposals(b)[:1] for r, b in pairs_of),
                       same_proposals=sum(proposals(r) == proposals(b) for r, b in pairs_of),
                       same_first_plan=sum(bool(r["incumbents"] and b["incumbents"]) and
                                           r["incumbents"][0]["sequence"] == b["incumbents"][0]["sequence"] for r, b in pairs_of))
            if all("costs" in r for r in runs):
                asked = [until_first(r).get("guidance", {}) for r in runs]
                row.update(questions=mean(a.get("questions", 0) for a in asked),
                           from_memory=mean(a.get("answered_from_memory", 0) for a in asked))
            rows.append(row)
    return rows


def compare(pairs, methods):
    rows = []
    for name, chosen in groups(pairs):
        for new, old in STEPS:
            if not {new, old} <= set(methods):
                continue
            a, b = ([p["runs"][m] for p in chosen] for m in (new, old))
            x, y = ([capped(r) for r in runs] for runs in (a, b))
            change = [u - v for u, v in zip(x, y)]
            low, high = ratio_interval(chosen, x, y)
            less, more = difference_interval(chosen, change)
            row = {"group": name, "new": new, "old": old, "pairs": len(chosen), "time_ratio": sum(x) / sum(y),
                   "ratio_low": low, "ratio_high": high, "saved_s": -mean(change),
                   "saved_low": None if more is None else -more, "saved_high": None if less is None else -less,
                   "faster": sum(v < 0 for v in change), "slower": sum(v > 0 for v in change)}
            for c in CHECKPOINTS:
                won = Counter(solved(u, c) - solved(v, c) for u, v in zip(a, b))
                row.update({f"won_{c:g}": won[1], f"lost_{c:g}": won[-1]})
            moves = [best(u)["relocations"] - best(v)["relocations"] for u, v in zip(a, b) if solved(u, FULL) and solved(v, FULL)]
            row.update(fewer_moves=sum(v < 0 for v in moves), more_moves=sum(v > 0 for v in moves))
            rows.append(row)
    return rows


def costs(pairs, methods):
    """Mean per pair until the first plan, by method and part of the work."""
    rows, names = [], sorted({part for p in pairs for r in p["runs"].values() for part in until_first(r)["parts"]})
    for m in methods:
        runs = [until_first(p["runs"][m])["parts"] for p in pairs]
        for part in names:
            have = [r.get(part, {}) for r in runs]
            keys = dict.fromkeys(k for r in have for k in r)
            if keys:
                rows.append({"method": m, "part": part, "pairs": len(pairs),
                             **{k: mean(r.get(k, 0) for r in have) for k in keys}})
        rows.append({"method": m, "part": "total", "pairs": len(pairs),
                     "cpu_s": mean(sum(v["cpu_s"] for v in r.values()) for r in runs),
                     **{k: mean(sum(v.get(k, 0) for v in r.values()) for r in runs)
                        for k in ("static", "static_s", "object", "object_s", "ik", "ik_s", "physics_steps")}})
        whole = [p["runs"][m] for p in pairs]
        rows.append({"method": m, "part": "counting_estimate", "pairs": len(pairs),
                     "cpu_s": mean(r["costs"]["overhead_s"] / r["cpu_s"] for r in whole) * mean(
                         sum(v["cpu_s"] for v in r.values()) for r in runs)})
    return rows


def tables(rows, methods):
    pairs = collect(rows, methods)
    found = {"ablation_ladder": ladder(pairs, methods), "ablation_comparisons": compare(pairs, methods)}
    if all("costs" in r for p in pairs for r in p["runs"].values()):
        found["ablation_costs"] = costs(pairs, methods)
    return found


# ------------------------------------------------------------------------------------------ CLI


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("draw")
    a.add_argument("--rows", type=Path, required=True)
    a.add_argument("--count", type=int, default=90)
    a.add_argument("--to", type=Path, required=True)
    a = sp.add_parser("run")
    for name in ("scenes", "roots", "witness", "pairs", "out"):
        a.add_argument("--" + name, type=Path, required=True)
    a.add_argument("--methods", nargs="+", default=list(LADDER))
    a.add_argument("--cores", type=lambda s: [int(v) for v in s.split(",")], required=True)
    a.add_argument("--cpu-cap-h", type=float, required=True)
    a.add_argument("--limit", type=int)
    a.add_argument("--no-counts", dest="counts", action="store_false")
    a = sp.add_parser("tables")
    a.add_argument("--rows", type=Path, required=True, nargs="+")
    a.add_argument("--methods", nargs="+", default=list(LADDER))
    a.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    if args.cmd == "draw":
        with args.to.open("x") as handle:
            handle.writelines(json.dumps(p, sort_keys=True) + "\n" for p in draw(runner.read_jsonl(args.rows), args.count))
        print(hashlib.sha256(args.to.read_bytes()).hexdigest())
        return 0
    if args.cmd == "run":
        return launch(args)
    args.out.mkdir(parents=True, exist_ok=True)
    for name, rows in tables([r for p in args.rows for r in runner.read_jsonl(p)], args.methods).items():
        write(args.out / f"{name}.csv", rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
