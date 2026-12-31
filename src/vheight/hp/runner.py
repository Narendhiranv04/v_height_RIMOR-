"""Bounded, resumable launch of methods, witness sources and the audit (protocol sections 7 to 11).

    python -m vheight.hp.runner run --scenes DIR --roots DIR --witness DIR --out OUT --cpu-cap-h H [--blind]
        [--methods M1 M2 M3 M4] [--budget 93.72] [--seed 0] [--cores 4,5,6,7] [--limit PAIRS]
    python -m vheight.hp.runner jobs constructive --scenes DIR --budget S --to FILE
    python -m vheight.hp.runner jobs unguided --scenes DIR --budget S --rows METHOD_ROWS WITNESS_ROWS --to FILE
    python -m vheight.hp.runner jobs audit --scenes DIR --budget 300 --count N --rows ... --to FILE
    python -m vheight.hp.runner run --jobs FILE ... (the same options; --out is then the witness or audit directory)
    python -m vheight.hp.runner status --out OUT

``--scenes`` is a frozen set: scenes.jsonl, bank.jsonl, optionally decisions.jsonl and MANIFEST.json.

The unit of scheduling is a pair (scene, height). All jobs of a pair run one after another on one pinned
core, each in a freshly forked child, the method order rotated by a hash of the pair. Pairs start in a
fixed hash order that keeps stratum and height third balanced, so a stop leaves a balanced sample.

One line per job is appended to OUT/rows.jsonl (single write + fsync); traces go to OUT/traces. The same
command resumes. OUT/STOP, the CPU cap and low disk stop new pairs; running pairs are finished. SIGTERM
(``kill $(cat OUT/runner.pid)``) kills the running jobs without recording them. The wall watchdog gives UNKNOWN / ADMIN_WALL.

``--blind`` shows counts of finished jobs, harness crashes and total CPU, nothing else. It is
mandatory for every stratum except ``development``.
"""

import argparse
from collections import Counter, defaultdict
import ctypes
from fcntl import LOCK_EX, LOCK_NB, flock
import gzip
from hashlib import sha256
import json
import multiprocessing
import os
from pathlib import Path
import resource
import shutil
import signal
import sys
import time

from .mounts import LEGACY, MOUNTS
from .streams import METHODS as ALL_METHODS
from ..p3.sweep import (_native, append_line, code_hash, dir_size_gb, git_commit, mem_available_gb,
                        repair_tail)

SALT = "rimor-hp-v1"             # also the launch order of later studies
METHODS = ("M1", "M2", "M3", "M4")
BUDGET = 93.72
AUDIT_SEED = 1001
DEVELOPMENT = "development"
THREADS = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")
FREE = "VERIFIED_CONTACT_FREE"
CRASHES = ("EXCEPTION", "WORKER_EXIT")
WORST = 1.05, 10.0             # reserve per job: budget times this, plus this (last replay, start-up)
PR_SET_PDEATHSIG = 1


def digest(*parts):
    return sha256("|".join([SALT, *map(str, parts)]).encode()).hexdigest()


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


def file_sha(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def job_key(job):
    return json.dumps([job["role"], job["root_id"], float(job["h"]), job["what"], int(job["seed"]),
                       float(job["budget_s"]), bool(job["ceiling_relaxed"]),
                       *([job["max_moves"]] if "max_moves" in job else []), *(["first"] if job.get("first_only") else []),
                       *([["search_h", float(job["search_h"])]] if "search_h" in job else [])], separators=(",", ":"))


# --------------------------------------------------------------------------------- frozen input


def load_scenes(folder):
    """(scenes, bank by root id, manifest or None) with every recorded hash checked."""
    folder = Path(folder)
    manifest = json.loads((folder / "MANIFEST.json").read_text()) if (folder / "MANIFEST.json").exists() else None
    for name, wanted in (manifest or {}).get("sha256", {}).items():
        if file_sha(folder / name) != wanted:
            raise SystemExit(f"{name} differs from the frozen manifest")
    scenes = read_jsonl(folder / "scenes.jsonl")
    bank = {b["root_id"]: b for b in read_jsonl(folder / "bank.jsonl")}
    if len({s["root_id"] for s in scenes}) != len(scenes) or not {s["root_id"] for s in scenes} <= set(bank):
        raise SystemExit("Scenes repeat or have no plan bank")
    if (folder / "decisions.jsonl").exists():
        first = {d["root_id"]: d["sequence"] or [] for d in read_jsonl(folder / "decisions.jsonl")}
        if any(first[s["root_id"]] != bank[s["root_id"]]["plans"][0]["sequence"] for s in scenes):
            raise SystemExit("The first bank plan is not the frozen decision")
    return scenes, bank, manifest


def pairs_of(scenes):
    """One entry per (scene, height). ``third`` 0, 1, 2 = lower, middle, upper."""
    return [{"root_id": s["root_id"], "h": float(h), "third": third, "stratum": s["stratum"]}
            for s in scenes for third, h in enumerate(s["heights"])]


def balanced(pairs):
    """Hash order within each (stratum, third), merged so that every prefix holds the cells in
    proportion to their sizes. Depends on nothing but the frozen input."""
    cells = defaultdict(list)
    for pair in pairs:
        cells[pair["stratum"], pair["third"]].append(pair)
    ranked = []
    for cell, members in cells.items():
        shift = int(digest("cell", *cell)[:8], 16) / 16 ** 8
        members.sort(key=lambda p: digest("pair", p["root_id"], p["h"]))
        ranked += [((rank + shift) / len(members), digest("pair", p["root_id"], p["h"]), p)
                   for rank, p in enumerate(members)]
    return [p for *_, p in sorted(ranked, key=lambda item: item[:2])]


def rotated(methods, pair):
    shift = int(digest("order", pair["root_id"], pair["h"])[:8], 16) % len(methods)
    return [*methods[shift:], *methods[:shift]]


def job(pair, role, what, budget_s, seed, ceiling_relaxed=False):
    return {**pair, "role": role, "what": what, "budget_s": float(budget_s), "seed": int(seed),
            "ceiling_relaxed": bool(ceiling_relaxed)}


def method_units(scenes, methods, budget_s, seed, ceiling_relaxed=False, max_moves=None, first_only=False):
    """``max_moves``: only if it is not the three of the primary grammar. ``first_only``: end with the first plan."""
    more = {**({} if max_moves in (None, 3) else {"max_moves": int(max_moves)}), **({"first_only": True} if first_only else {})}
    return [[{**job(p, "method", m, budget_s, seed, ceiling_relaxed), **more} for m in rotated(list(methods), p)]
            for p in balanced(pairs_of(scenes))]


# ------------------------------------------------------------------------------------ job lists


def in_units(jobs):
    """Jobs of a list that name the same ``unit`` run one after another on one core, in the order of the list. Others are alone."""
    units = {}
    for k, j in enumerate(jobs):
        units.setdefault(j.get("unit", ("alone", k)), []).append(j)
    return list(units.values())


def by_pair(rows):
    found = defaultdict(dict)
    for row in rows:
        found[row["root_id"], float(row["h"])][row["role"], row["what"]] = row
    return found


def is_plan(row):
    return bool(row) and row.get("class") == FREE and row.get("solved") is True


def invalid_start(rows):
    return any(r.get("stop_reason") == "INVALID_START" for r in rows)


def unwitnessed(scenes, rows, sources):
    """Pairs, in launch order, for which every one of ``sources`` has run and none gave a plan."""
    found, result = by_pair(rows), []
    for pair in balanced(pairs_of(scenes)):
        have = found[pair["root_id"], pair["h"]]
        got = [have.get(s) for s in sources]
        if all(got) and not invalid_start(got) and not any(map(is_plan, got)):
            result.append(pair)
    return result


OFFLINE = [("witness", "constructive"), ("method", "M1"), ("method", "M2")]


def job_list(kind, scenes, rows, budget_s, seed, count=None, ceiling_relaxed=False, offline=OFFLINE):
    if kind == "constructive":
        return [job(p, "witness", kind, budget_s, seed, ceiling_relaxed) for p in balanced(pairs_of(scenes))]
    if any(bool(r["ceiling_relaxed"]) != ceiling_relaxed for r in rows):
        raise SystemExit("Rows of the other track")
    if kind == "unguided":
        return [job(p, "witness", kind, budget_s, seed, ceiling_relaxed) for p in unwitnessed(scenes, rows, offline)]
    pairs = unwitnessed(scenes, rows, [*OFFLINE, ("witness", "unguided")])
    pairs.sort(key=lambda p: digest("audit", p["root_id"], p["h"]))
    return [job(p, "audit", "M4", budget_s, seed, ceiling_relaxed) for p in pairs[:count]]


# ---------------------------------------------------------------------------------------- child


def total_cpu():
    usage = [resource.getrusage(who) for who in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)]
    return sum(u.ru_utime + u.ru_stime for u in usage)


def work(item, ctx, method=None, **options):
    """Run one job in the child. -> (row fields, trace or None). A method sees ``witness.query`` output
    and its own frozen record; private directories are closed before it starts. ``method`` and ``options``: for the
    runners of the projects, which give their own names to variants of a method and pass their own ``use``."""
    from . import heights, witness
    if ctx["allow_untested"]:                     # development only: ``Hypothetical`` has no such option
        heights.REGION = heights.PLAUSIBLE
    text = (Path(ctx["roots"]) / (item["root_id"] + ".json")).read_bytes()
    if sha256(text).hexdigest() != ctx["root_sha256"][item["root_id"]]:
        raise RuntimeError("Root SHA-256 differs from the frozen scene list")
    root = json.loads(text)
    if item["role"] == "witness":
        return witness.search(root, item["h"], item["what"], item["budget_s"], item["seed"],
                              item["ceiling_relaxed"], allow_untested=ctx["allow_untested"])
    asked = witness.query(root, item["h"], item["budget_s"], item["seed"])
    plans = [p["sequence"] for p in ctx["bank"][item["root_id"]]["plans"]]
    record = {"M1": {"sequence": plans[0]}, "M2": {"plans": [{"sequence": s} for s in plans]}}.get(item["what"])
    del root, text, plans
    ctx["bank"] = None
    from .plan import solve
    for folder in ctx["denied"]:
        witness.deny(folder)
    result = solve(asked["view"], asked["h"], asked["budget_s"], asked["seed"], method or item["what"], record=record,
                   ceiling_relaxed=item["ceiling_relaxed"], allow_untested=ctx["allow_untested"],
                   **{k: item[k] for k in ("max_moves", "first_only") if k in item}, **options)
    return result, result.pop("trace")


def child(item, core, ctx, function, base, parent):
    for number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(number, signal.SIG_DFL)
    ctypes.CDLL(None, use_errno=True).prctl(PR_SET_PDEATHSIG, signal.SIGKILL)
    if os.getppid() != parent:
        os._exit(1)
    if core is not None:
        os.sched_setaffinity(0, {core})
    sink = os.open(os.devnull, os.O_WRONLY)       # nothing a method prints may reach a blind log
    os.dup2(sink, 1), os.dup2(sink, 2)
    cpu, wall = total_cpu(), time.monotonic()
    try:
        row, trace = function(item, ctx)
        if trace is not None:
            text = json.dumps(trace, sort_keys=True, separators=(",", ":"), allow_nan=False, default=_native).encode()
            Path(str(base) + ".trace").write_bytes(gzip.compress(text, 6, mtime=0))
            row["trace_sha256"] = sha256(text).hexdigest()
    except Exception as error:                    # UNKNOWN, never infeasible
        row = {"solved": False, "class": None, "stop_reason": "EXCEPTION", "outcome": "UNKNOWN",
               "unknown_reason": f"{type(error).__name__}:{str(error)[:300]}"}
    row = {**row, "process_cpu_s": total_cpu() - cpu, "wall_s": time.monotonic() - wall,
           "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    tmp = Path(str(base) + ".tmp")
    tmp.write_text(json.dumps(row, sort_keys=True, allow_nan=False, default=_native))
    os.replace(tmp, str(base) + ".json")
    os._exit(0)


def process_cpu(pid):
    try:
        fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")
    except (OSError, IndexError):
        return None


# --------------------------------------------------------------------------------------- runner


def recorded(path):
    """({key}, CPU seconds, crashes) of a row file. Repeated keys are an error."""
    keys, cpu, crashes = set(), 0.0, 0
    if Path(path).exists():
        with Path(path).open() as handle:
            for line in handle:
                if line.strip():
                    row = json.loads(line)
                    if row["key"] in keys:
                        raise RuntimeError("Repeated key in rows.jsonl")
                    keys.add(row["key"])
                    cpu += row["process_cpu_s"] or 0.0
                    crashes += row["stop_reason"] in CRASHES
    return keys, cpu, crashes


class Slot:
    """One worker core and the pair it is busy with."""

    def __init__(self, core):
        self.core, self.queue, self.proc = core, [], None


class Runner:
    """``units``: lists of jobs, one list per pair, in launch order."""

    def __init__(self, args, units, ctx, extra, provenance, function=work, clock=time.monotonic):
        self.args, self.units, self.ctx, self.extra = args, units, ctx, extra
        self.provenance, self.function, self.clock = provenance, function, clock
        self.out, self.session = Path(args.out), time.strftime("%Y%m%dT%H%M%S")
        self.rows = self.out / "rows.jsonl"
        self.slots = [Slot(core) for core in args.cores]
        self.stopping, self.code, self.finished, self.cpu, self.crashes = None, 0, 0, 0.0, 0
        self.counts = Counter()

    def event(self, message):
        line = f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {message}"
        print(line, flush=True)
        with (self.out / "events.log").open("a") as handle:
            handle.write(line + "\n")

    # -- jobs

    def launch(self, slot):
        slot.item, slot.at = slot.queue.pop(0), self.clock()
        slot.base = self.out / "pending" / sha256(slot.item["key"].encode()).hexdigest()[:24]
        for suffix in (".json", ".trace", ".tmp"):
            Path(str(slot.base) + suffix).unlink(missing_ok=True)
        slot.proc = multiprocessing.get_context("fork").Process(
            target=child, args=(slot.item, slot.core, self.ctx, self.function, slot.base, os.getpid()))
        slot.proc.start()

    def reap(self, slot):
        if slot.proc is None:
            return
        result, waited = Path(str(slot.base) + ".json"), self.clock() - slot.at
        if slot.proc.exitcode is not None:
            fields = json.loads(result.read_text()) if result.exists() else {
                "solved": False, "class": None, "outcome": "UNKNOWN", "stop_reason": "WORKER_EXIT",
                "unknown_reason": f"exit {slot.proc.exitcode}", "process_cpu_s": None, "wall_s": waited}
        elif waited > 3 * slot.item["budget_s"] + self.args.wall_extra_s:
            cpu = process_cpu(slot.proc.pid)
            slot.proc.kill()
            fields = {"solved": False, "class": None, "outcome": "UNKNOWN", "stop_reason": "ADMIN_WALL",
                      "unknown_reason": "ADMIN_WALL", "process_cpu_s": cpu, "wall_s": waited}
        else:
            return
        slot.proc.join(timeout=10)
        trace = Path(str(slot.base) + ".trace")
        if fields.get("trace_sha256"):
            name = f"{fields['trace_sha256']}.json.gz"
            fields.update(trace_file=name, trace_file_sha256=file_sha(trace))
            os.replace(trace, self.out / "traces" / name)
        fields.setdefault("outcome", fields.get("class") or "UNKNOWN")
        append_line(self.rows, {**slot.item, **self.extra(slot.item), "core": slot.core, "session": self.session,
                                "provenance": self.provenance, **fields})
        result.unlink(missing_ok=True)
        slot.proc = None
        self.finished += 1
        self.cpu += fields["process_cpu_s"] or 0.0
        self.crashes += fields["stop_reason"] in CRASHES
        self.counts[slot.item["what"], fields["outcome"]] += 1

    def kill_all(self):
        for slot in self.slots:
            if slot.proc is not None:
                slot.proc.kill()
                slot.proc.join(timeout=10)
                slot.proc = None

    def terminate(self, number, _):
        self.kill_all()
        self.event(f"SIGNAL {number}: running jobs killed, not recorded")
        sys.exit(128 + number)

    # -- limits

    def reserve(self, jobs):
        return sum(WORST[0] * j["budget_s"] + WORST[1] for j in jobs)

    def fits(self, unit):
        """Can this pair still finish under the CPU cap if every open job uses its whole budget?"""
        going = [j for s in self.slots for j in s.queue + ([s.item] if s.proc is not None else [])]
        return self.cpu + self.reserve(going) + self.reserve(unit) <= 3600 * self.args.cpu_cap_h

    def stop(self, reason, code=0):
        if self.stopping is None:
            self.stopping, self.code = reason, code
            self.event(f"{reason}: no new pairs")

    # -- main loop

    def run(self):
        for folder in ("pending", "traces"):
            (self.out / folder).mkdir(parents=True, exist_ok=True)
        os.chmod(self.out, 0o700)
        with (self.out / "runner.lock").open("w") as lock:
            flock(lock, LOCK_EX | LOCK_NB)
            self.check_same_launch()
            (self.out / "runner.pid").write_text(f"{os.getpid()}\n")
            removed = repair_tail(self.rows)
            if removed:
                self.event(f"TRUNCATED_PARTIAL_TAIL bytes={removed}")
            for number in (signal.SIGTERM, signal.SIGINT):
                signal.signal(number, self.terminate)
            return self.loop()

    def check_same_launch(self):
        """A resume must continue the same experiment: same input, settings and code."""
        path, now = self.out / "launch.json", {"provenance": self.provenance, "blind": self.args.blind}
        if path.exists():
            before = json.loads(path.read_text())
            if before != now:
                raise SystemExit("This output directory belongs to another launch (input, settings, code or --blind)")
        else:
            path.write_text(json.dumps(now, indent=1, sort_keys=True) + "\n")

    def progress(self, total):
        text = f"PROGRESS finished={self.done + self.finished}"
        if total is not None:
            text += f"/{total}"
        text += f" cpu_h={self.cpu / 3600:.2f} crashes={self.crashes}"
        if not self.args.blind:
            text += "".join(f" {what}:{outcome}={n}" for (what, outcome), n in sorted(self.counts.items()))
        self.event(text)

    def loop(self):
        args = self.args
        (self.out / "DONE").unlink(missing_ok=True)
        done, self.cpu, self.crashes = recorded(self.rows)
        self.done = len(done)
        units = [[j for j in unit if j["key"] not in done] for unit in self.units]
        waiting, total = [u for u in units if u], sum(map(len, self.units))
        shown = None if args.blind and any(j.get("derived") for u in self.units for j in u) else total
        self.event(f"START session={self.session} blind={args.blind} cores={args.cores} done={self.done}"
                   + ("" if shown is None else f" jobs={total}"))
        last_log, last_size, size_gb, paused = self.clock(), -1e9, 0.0, False
        while True:
            for slot in self.slots:
                self.reap(slot)
            now = self.clock()
            if now - last_size > 60:
                size_gb, last_size = dir_size_gb(self.out), now
            if shutil.disk_usage(self.out).free / 1e9 < args.disk_floor_gb or size_gb > args.out_cap_gb:
                self.stop("DISK_GUARD", 3)
            if (self.out / "STOP").exists():
                self.stop("STOP file")
            memory = mem_available_gb()
            if (memory < args.ram_floor_gb) != paused:
                paused = not paused
                self.event(f"RAM_GUARD {'pause' if paused else 'resume'} available={memory:.1f}GB")
            for slot in self.slots:
                if slot.proc is not None or paused:
                    continue
                if not slot.queue and waiting and self.stopping is None and self.fits(waiting[0]):
                    slot.queue = waiting.pop(0)
                if slot.queue:
                    self.launch(slot)
            busy = any(s.proc is not None or s.queue for s in self.slots)
            if not busy and waiting and self.stopping is None and not paused:
                self.stop("CPU_CAP")
            idle = not busy and (self.stopping is not None or not waiting)
            if now - last_log >= args.log_every_s or idle:
                self.progress(shown)
                last_log = now
            if idle:
                break
            time.sleep(args.poll_s)
        complete = not waiting
        if complete and args.limit is None:
            (self.out / "DONE").write_text(file_sha(self.rows) + "\n" if self.rows.exists() else "")
        self.event(f"END {'complete' if complete else 'stopped: ' + str(self.stopping)}")
        return self.code


def status(out):
    out = Path(out)
    keys, cpu, crashes = recorded(out / "rows.jsonl")
    launch = json.loads((out / "launch.json").read_text())
    result = {"finished": len(keys), "cpu_h": round(cpu / 3600, 3), "crashes": crashes,
              "done": (out / "DONE").exists(), "blind": launch["blind"]}
    if not launch["blind"]:
        result["outcomes"] = dict(sorted(Counter(
            f"{r['what']}:{r['outcome']}" for r in read_jsonl(out / "rows.jsonl")).items()))
    return result


# ------------------------------------------------------------------------------------------ CLI


def parser(methods=ALL_METHODS):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("run")
    for name in ("scenes", "roots", "witness", "out"):
        a.add_argument("--" + name, type=Path, required=True)
    a.add_argument("--jobs", type=Path, help="job list instead of the methods")
    a.add_argument("--methods", nargs="+", default=list(METHODS), choices=methods)
    a.add_argument("--budget", type=float, default=BUDGET)
    a.add_argument("--seed", type=int, default=0)
    a.add_argument("--cores", type=lambda s: [int(v) for v in s.split(",")], default=[4, 5, 6, 7])
    a.add_argument("--cpu-cap-h", type=float, required=True, help="total of this output directory")
    a.add_argument("--limit", type=int, help="only the first N pairs of the launch order")
    a.add_argument("--blind", action="store_true")
    a.add_argument("--ceiling-relaxed", action="store_true", help="sensitivity track")
    a.add_argument("--max-moves", type=int, help="relocations of the grammar, if not three")
    a.add_argument("--first-only", action="store_true", help="end each query with its first confirmed plan")
    a.add_argument("--allow-untested", action="store_true", help="development: heights outside the region")
    a.add_argument("--mount", choices=MOUNTS, default=LEGACY)
    for name, value in (("ram-floor-gb", 8.), ("disk-floor-gb", 20.), ("out-cap-gb", 6.), ("wall-extra-s", 60.),
                        ("log-every-s", 60.), ("poll-s", .1)):
        a.add_argument("--" + name, type=float, default=value)
    a.add_argument("--nice", type=int, default=10)
    a = sp.add_parser("jobs")
    a.add_argument("kind", choices=("constructive", "unguided", "audit"))
    a.add_argument("--scenes", type=Path, required=True)
    a.add_argument("--budget", type=float, required=True)
    a.add_argument("--seed", type=int)
    a.add_argument("--rows", type=Path, nargs="*", default=[])
    a.add_argument("--count", type=int, help="audit: sample size")
    a.add_argument("--after-constructive", action="store_true",
                   help="unguided: wherever the constructive source alone found nothing (M1 and M2 not run)")
    a.add_argument("--ceiling-relaxed", action="store_true")
    a.add_argument("--to", type=Path, required=True)
    a = sp.add_parser("status")
    a.add_argument("--out", required=True)
    return ap


def write_jobs(args):
    """Prints no number: how many pairs remain is an outcome."""
    if args.kind != "constructive" and not args.rows:
        raise SystemExit("--rows is needed")
    if args.kind == "audit" and not args.count:
        raise SystemExit("--count is needed")
    scenes, *_ = load_scenes(args.scenes)
    seed = args.seed if args.seed is not None else AUDIT_SEED if args.kind == "audit" else 0
    jobs = job_list(args.kind, scenes, [r for p in args.rows for r in read_jsonl(p)], args.budget, seed,
                    args.count, args.ceiling_relaxed, OFFLINE[:1] if args.after_constructive else OFFLINE)
    with args.to.open("x") as handle:
        handle.writelines(json.dumps({**j, "derived": args.kind != "constructive"}, sort_keys=True) + "\n"
                          for j in jobs)
    print(f"written: {args.to}")
    return 0


def main(argv=None, *, function=work, methods=ALL_METHODS):
    """``function`` and ``methods``: a project runs its own variants with the same scheduling, limits and records."""
    args = parser(methods).parse_args(argv)
    if args.cmd == "status":
        print(json.dumps(status(args.out), indent=1, sort_keys=True))
        return 0
    if args.cmd == "jobs":
        return write_jobs(args)
    for name in THREADS:
        if os.environ.get(name) != "1":
            raise SystemExit(f"Set {name}=1 before launching")
    scenes, bank, manifest = load_scenes(args.scenes)
    if not args.blind and any(s["stratum"] != DEVELOPMENT for s in scenes):
        raise SystemExit("Evaluation scenes run only with --blind")
    if args.allow_untested and any(s["stratum"] != DEVELOPMENT for s in scenes):
        raise SystemExit("--allow-untested is for development scenes")
    if len(set(args.cores)) != len(args.cores) or not 1 <= len(args.cores) <= 6:
        raise SystemExit("One to six different cores")
    units = in_units(read_jsonl(args.jobs)) if args.jobs else method_units(
        scenes, args.methods, args.budget, args.seed, args.ceiling_relaxed, args.max_moves, args.first_only)
    units = [[{**j, "key": job_key(j)} for j in unit] for unit in units]
    keys = [j["key"] for unit in units for j in unit]
    if len(set(keys)) != len(keys):
        raise SystemExit("A job appears twice")
    units = units[:args.limit]
    os.nice(max(0, args.nice - os.nice(0)))       # absolute, also under an outer nice
    os.sched_setaffinity(0, set(os.sched_getaffinity(0)) - set(args.cores) or set(args.cores))
    from . import mounts, plan, witness
    from .motion import warm
    mounts.select(args.mount)                     # every fork inherits it; traces record it
    plan.parts()                                  # imported once here; every fork shares it
    warm()
    provenance = {"code_sha256": code_hash(), "git_commit": git_commit(), "validator_sha256": witness.validator_hash(),
                  "scenes_sha256": file_sha(args.scenes / "scenes.jsonl"),
                  "bank_sha256": file_sha(args.scenes / "bank.jsonl"),
                  "jobs_sha256": sha256("\n".join(keys).encode()).hexdigest(),
                  "allow_untested": args.allow_untested, "mount": args.mount}
    info = {s["root_id"]: {k: s.get(k) for k in ("n_objects", "requested_class")} for s in scenes}

    def extra(item):
        plans = bank[item["root_id"]]["plans"]
        return {**info[item["root_id"]], "bank_sequences": [p["sequence"] for p in plans]}

    ctx = {"roots": args.roots, "bank": bank, "root_sha256": {s["root_id"]: s["root_sha256"] for s in scenes},
           "allow_untested": args.allow_untested,
           "denied": [args.witness, args.roots, args.scenes, args.out / "rows.jsonl", args.out / "traces"]}
    return Runner(args, units, ctx, extra, provenance, function).run()


if __name__ == "__main__":
    sys.exit(main())
