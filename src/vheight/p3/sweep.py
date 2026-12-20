"""P3 placement sweep of RIMOR V3.4's original decisions under the P2 X/Y protocol (resumable).

A job is (scene, placement, seed). Each job runs in a freshly forked process:
T0 start check (P2 `check_start`) → ABSTAIN rows are recorded without execution → otherwise the
unchanged `vheight.p2.rimor_xy.evaluate`. The parent appends one JSON line per finished job to
`runs.jsonl` (single O_APPEND write + fsync), skips jobs already recorded, enforces a per-job
wall cap (UNKNOWN / ADMIN_WALL, never infeasible), and pauses on low RAM or stops on low disk.

    python -m vheight.p3.sweep run --scenes S --decisions D --roots DIR --out OUT --part A|B|AB
           [--jobs FILE] [--workers 8] [--busy-pattern P --busy-workers 8] [--wall-cap-s 3600] [--ram-floor-gb 8] [--disk-floor-gb 20]
           [--out-cap-gb 5] [--ik-seed 7] [--limit N] [--tiers A0_SEALED_BENCH,...]
    python -m vheight.p3.sweep plan    ...same selection flags...   (print job counts only)
    python -m vheight.p3.sweep status --out OUT
    python -m vheight.p3.sweep parity --out OUT --reference P2E2_RUNS

Create OUT/STOP to stop launching; running jobs finish and are recorded. SIGTERM/SIGINT kill
running jobs without recording them (they rerun on restart).
"""

import argparse
from collections import Counter
from fcntl import LOCK_EX, LOCK_NB, flock
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import resource
import shutil
import signal
import subprocess
import sys
import time

from .calibrate import placement_m
from .inventory import PLACEMENTS

NOMINAL_CM = (0.0, 0.0)
DEFAULT_IK_SEED = 7
SEEDS = {"A": (0,), "B": (1, 2)}
OUTCOMES = ("INVALID_START", "ABSTAIN", "X_FAIL", "Y_FAIL", "VERIFIED_CONTACT_FREE",
            "VERIFIED_WITH_CONTACT", "UNKNOWN")
TIMING = ("wall_s", "cpu_s", "peak_rss_kib")

# ---------------------------------------------------------------------------------- job plan


def placement_order():
    """Nominal first, then the other 20 placements in sorted order."""
    return [NOMINAL_CM] + [p for p in PLACEMENTS if p != NOMINAL_CM]


IK_BUDGET_FIELDS = ("ik_random_seeds", "ik_limit", "ik_branches")


def ik_budget(job):
    """Non-seed IK sampler parameters of a job ({} = the pinned source budget)."""
    return {k: int(v) for k, v in (job.get("ik") or {}).items() if k in IK_BUDGET_FIELDS}


def job_key(scene_hash, placement_cm, seed, ik_seed, ik=None):
    """Stable job key. A non-default IK budget is appended, so default-budget keys are unchanged."""
    u, h = (round(float(v), 4) for v in placement_cm)
    key = f"{scene_hash}|{u:+.4f}|{h:+.4f}|{int(seed)}|{int(ik_seed)}"
    budget = ik_budget({"ik": ik})
    if budget:
        key += "|" + ",".join(f"{k}={budget[k]}" for k in sorted(budget))
    return key


def key_of(job):
    return job_key(job["scene_hash"], job["placement_cm"], job["seed"], job["ik_seed"], job.get("ik"))


def plan_jobs(scenes, part, ik_seed=DEFAULT_IK_SEED, tiers=None, placements=None, seeds=None):
    """Jobs in tier order (scenes.jsonl is already sorted by tier rank, then scene hash).
    Part "AB" is all of Part A followed by all of Part B."""
    if part == "AB":
        scenes = list(scenes)
        return (plan_jobs(scenes, "A", ik_seed, tiers, placements)
                + plan_jobs(scenes, "B", ik_seed, tiers, placements))
    placements = placements or placement_order()
    seeds = seeds or SEEDS[part]
    jobs = []
    for scene in sorted(scenes, key=lambda s: (s["tier_rank"], s["scene_hash"])):
        if tiers and scene["tier"] not in tiers:
            continue
        if part == "B" and not scene["robust"]:
            continue
        for seed in seeds:
            for placement in placements:
                jobs.append({"scene_hash": scene["scene_hash"], "placement_cm": list(placement),
                             "seed": seed, "ik_seed": ik_seed, "part": part})
    return jobs


def explicit_jobs(path, ik_seed):
    """A JSON list of {scene_hash, placement_cm, seed[, part, ik_seed, ik]} (smoke, parity and the
    P3-E2 IK robustness pass; `ik` holds non-seed sampler parameters, e.g. the 4x budget)."""
    return [{"part": "X", "ik_seed": ik_seed, **job} for job in json.loads(Path(path).read_text())]

# ---------------------------------------------------------------------------------- outcomes


REASON_CLASSES = (
    ("feasible", re.compile(r"^$")),
    ("neighbour_overlap", re.compile(r"would overlap a neighbour")),
    ("goal_occupied", re.compile(r"goal cell .* is occupied")),
    ("grasp_pose_unreachable", re.compile(r"^grasp pose .* is out of reach")),
    ("hover_unreachable", re.compile(r"^hover pose .* is out of reach")),
    ("chain_out_of_reach", re.compile(r"^out of reach at")),
    ("arm_ceiling", re.compile(r"would hit the .*arm_ceiling")),
    ("floor_board", re.compile(r"would hit the .*floor_board")),
    ("self_collision", re.compile(r"would hit the itself")),
    ("other_static", re.compile(r"would hit the ")),
    ("object_collision", re.compile(r"would hit [ot]\d")),
    ("ik_branch_jump", re.compile(r"IK jumps branch")),
    ("no_sideways_route", re.compile(r"no sideways route")),
    ("rrt_no_route", re.compile(r"RRT-Connect found no")),
)


def reason_class(reason):
    for name, pattern in REASON_CLASSES:
        if pattern.search(reason or ""):
            return name
    return "other"


def grasp_summary(phase, steps):
    """Per executed query: grasps tried, feasible found, blocked counts by reason class."""
    out = []
    for index, step in enumerate(steps):
        reasons = step.get("raw_grasp_reasons", {})
        classes = Counter(reason_class(r) for r in reasons.values())
        out.append({"phase": phase, "step": "target" if phase == "y" else index,
                    "object": step.get("object"), "dest": step.get("dest"),
                    "tried": len(reasons), "feasible": classes.pop("feasible", 0),
                    "blocked": dict(sorted(classes.items())), "ok": step.get("ok"),
                    "status": step.get("status"), "grasp_id": step.get("grasp_id"),
                    "azimuth": step.get("azimuth")})
    return out


def v34_outcome(xbit, ybit):
    """The V3.4 benchmark's own label rule (scripts/v32b_phys.py outcome): Y failure first."""
    if ybit == 0:
        return "FAIL_Y"
    if ybit == 1 and xbit == 1:
        return "SUCCESS"
    if ybit == 1 and xbit == 0:
        return "FAIL_X"
    return "UNKNOWN"


def classify_row(start, decision, xy):
    """Outcome class and its detail fields from the T0 record and the rimor_xy row."""
    if start["outcome"] == "INVALID_START":
        return {"outcome": "INVALID_START"}
    if decision == "ABSTAIN":
        return {"outcome": "ABSTAIN"}
    x, y = xy["x"], xy["y"]
    if x["x"] == 0:
        return {"outcome": "X_FAIL", "x_fail": {
            "phase": x["phase"], "step": x["phase"].split(":")[1] if ":" in (x["phase"] or "") else None,
            "reason": x.get("status"), "evidence": x["outcome"]}}
    if x["x"] is None:
        return {"outcome": "UNKNOWN", "unknown_reason": f"X:{x.get('status')}"}
    if y["y"] == 0:
        return {"outcome": "Y_FAIL", "y_fail": {"phase": y["phase"], "reason": y.get("status"),
                                                "evidence": y["outcome"]}}
    if y["y"] is None:
        return {"outcome": "UNKNOWN", "unknown_reason": f"Y:{y.get('status')}"}
    return {"outcome": xy["assurance"]}

# ---------------------------------------------------------------------------------- one job


def ik_context(ik_seed, budget=None):
    """P3-K1's IK-sampler hook if installed (`vheight.ik.sampler`); else only the source seed 7."""
    from contextlib import nullcontext
    try:
        from .. import ik
    except ImportError:
        ik = None
    if ik is not None:
        return ik.sampler(ik_seed=ik_seed, **(budget or {})), "vheight.ik"
    if ik_seed != DEFAULT_IK_SEED or budget:
        raise RuntimeError("IK-seed hook not installed; only the source seed 7 is available")
    return nullcontext(), "source_default"


def run_job(job, scene, decision, ctx):
    """Executed inside the forked child. Returns the row (without parent-side fields)."""
    from ..p2.protocol import decode_rimor
    from ..p2.rimor_xy import evaluate
    from ..p2.teacher import build_env, check_start

    wall, cpu = time.monotonic(), time.process_time()
    path = Path(ctx["roots"]) / (scene["root_id"] + ".json")
    data = path.read_bytes()
    if sha256(data).hexdigest() != scene["root_sha256"]:
        raise RuntimeError("Root SHA-256 differs from scene index")
    root = json.loads(data)
    pose = placement_m(job["placement_cm"])
    kind = decision["decision"]
    sequence = decode_rimor(root, decision["seq"] or []) if kind == "REPAIR" else []
    context, hook = ik_context(job["ik_seed"], ik_budget(job))
    xy = None
    with context as params:
        ik_params = params
        start = check_start(root, build_env(root, pose))
        if start["outcome"] != "INVALID_START" and kind != "ABSTAIN":
            xy = evaluate(root, {"root_id": scene["root_id"], "label": scene["scene_hash"][:12],
                                 "decision": kind, "sequence": sequence},
                          pose, job["seed"], Path(ctx["out"]) / "witnesses")
    row = {"start": start, "ik_hook": hook, "ik_params": ik_params, "sequence": sequence, "pose_m": list(pose),
           **classify_row(start, kind, xy or {})}
    if xy is not None:
        row.update(x_bit=xy["x"]["x"], y_bit=xy["y"]["y"], xy_status=xy["xy_status"],
                   v34_outcome=v34_outcome(xy["x"]["x"], xy["y"]["y"]),
                   grasps=grasp_summary("x", xy["x"]["steps"]) + grasp_summary("y", xy["y"]["steps"]),
                   max_penetration_mm=xy.get("max_penetration_mm"), xy=xy)
    row.update(cpu_s=time.process_time() - cpu, wall_s=time.monotonic() - wall,
               peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    return row


def child(job, scene, decision, ctx, result_path):
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    try:
        row = run_job(job, scene, decision, ctx)
    except Exception as err:  # recorded as UNKNOWN, never as infeasible
        row = {"outcome": "UNKNOWN", "unknown_reason": f"EXCEPTION:{type(err).__name__}:{str(err)[:200]}"}
    tmp = Path(str(result_path) + ".tmp")
    tmp.write_text(json.dumps(row, sort_keys=True, allow_nan=False, default=_native))
    os.replace(tmp, result_path)
    os._exit(0)


def _native(item):
    if hasattr(item, "tolist"):
        return item.tolist()
    raise TypeError(type(item).__name__)

# ---------------------------------------------------------------------------------- log file


def repair_tail(path):
    """Drop a partial last line left by a crash mid-write. Returns bytes removed."""
    if not path.exists() or path.stat().st_size == 0:
        return 0
    with path.open("rb+") as handle:
        handle.seek(0, os.SEEK_END)
        size = handle.tell()
        handle.seek(max(0, size - 1))
        if handle.read(1) == b"\n":
            return 0
        handle.seek(0)
        data = handle.read()
        keep = data.rfind(b"\n") + 1
        handle.truncate(keep)
        return size - keep


def read_done(path):
    done = {}
    if path.exists():
        for line in path.open():
            if line.strip():
                row = json.loads(line)
                done[row["job_key"]] = row
    return done


def append_line(path, row):
    data = (json.dumps(row, sort_keys=True, allow_nan=False, default=_native) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        written = os.write(fd, data)
        if written != len(data):
            raise OSError("Short append")
        os.fsync(fd)
    finally:
        os.close(fd)

# ---------------------------------------------------------------------------------- guards


def mem_available_gb():
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) / 1024 ** 2
    raise RuntimeError("MemAvailable missing")


def dir_size_gb(path):
    total = 0
    for base, _, files in os.walk(path):
        for name in files:
            try:
                total += os.lstat(os.path.join(base, name)).st_size
            except FileNotFoundError:
                pass
    return total / 1e9


def busy(pattern):
    """True if a process of this user matches `pattern`, ignoring sweep runners and their forks
    (whose own command line contains the pattern)."""
    pids = subprocess.run(["pgrep", "-u", str(os.getuid()), "-f", pattern],
                          capture_output=True, text=True).stdout.split()
    for pid in pids:
        try:
            cmd = Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode()
        except OSError:
            continue
        if "vheight.p3.sweep" not in cmd:
            return True
    return False


def code_hash():
    """SHA-256 over the vheight package sources (sorted relative path + bytes)."""
    base = Path(__file__).resolve().parents[1]
    digest = sha256()
    for path in sorted(base.rglob("*.py")):
        digest.update(str(path.relative_to(base)).encode() + b"\0" + path.read_bytes())
    return digest.hexdigest()


def git_commit():
    if os.environ.get("VHEIGHT_COMMIT"):
        return os.environ["VHEIGHT_COMMIT"]
    try:
        return subprocess.run(["git", "-C", str(Path(__file__).parent), "rev-parse", "HEAD"],
                              capture_output=True, text=True, timeout=10).stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None

# ---------------------------------------------------------------------------------- runner


class Runner:
    def __init__(self, args, jobs, scenes, decisions, provenance, clock=time.monotonic):
        self.args, self.jobs, self.clock = args, jobs, clock
        self.scenes, self.decisions, self.provenance = scenes, decisions, provenance
        self.out = Path(args.out)
        self.log = self.out / "runs.jsonl"
        self.events = self.out / "events.log"
        self.running = {}
        self.stopping = False
        self.counts = Counter()

    def event(self, message):
        line = f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {message}"
        print(line, flush=True)
        with self.events.open("a") as handle:
            handle.write(line + "\n")

    def base_row(self, job):
        scene = self.scenes[job["scene_hash"]]
        decision = self.decisions[job["scene_hash"]]
        return {"job_key": key_of(job),
                "scene_hash": scene["scene_hash"], "root_id": scene["root_id"],
                "root_sha256": scene["root_sha256"], "tier": scene["tier"], "split": scene["split"],
                "K": scene["K"], "category": scene["category"], "n_objects": scene["n_objects"],
                "robust": scene["robust"], "part": job["part"],
                "placement_cm": list(job["placement_cm"]), "seed": job["seed"],
                "ik_seed": job["ik_seed"], "ik": ik_budget(job), "variant": job.get("variant"),
                "ref_job_key": job.get("ref_job_key"), "decision": decision["decision"],
                "decision_source": decision["source"], "seq": decision["seq"],
                "provenance": self.provenance}

    def launch(self, job):
        import multiprocessing

        key = key_of(job)
        result = self.out / "pending" / (sha256(key.encode()).hexdigest()[:24] + ".json")
        result.unlink(missing_ok=True)
        ctx = {"roots": str(self.args.roots), "out": str(self.out)}
        proc = multiprocessing.get_context("fork").Process(
            target=child, args=(job, self.scenes[job["scene_hash"]],
                                self.decisions[job["scene_hash"]], ctx, result))
        proc.start()
        self.running[proc.pid] = (proc, job, self.clock(), result)

    def finish(self, pid, row_fields):
        proc, job, started, result = self.running.pop(pid)
        row = {**self.base_row(job), **row_fields}
        row.setdefault("wall_s", self.clock() - started)
        append_line(self.log, row)
        self.counts[row["outcome"]] += 1
        result.unlink(missing_ok=True)
        proc.join(timeout=5)

    def reap(self):
        now = self.clock()
        for pid, (proc, job, started, result) in list(self.running.items()):
            if proc.exitcode is not None:
                if result.exists():
                    self.finish(pid, json.loads(result.read_text()))
                else:  # exited without a result (crash): recorded UNKNOWN, never infeasible
                    self.finish(pid, {"outcome": "UNKNOWN",
                                      "unknown_reason": f"WORKER_EXIT:{proc.exitcode}"})
            elif now - started > self.args.wall_cap_s:
                proc.kill()
                proc.join(timeout=10)
                self.finish(pid, {"outcome": "UNKNOWN", "unknown_reason": "ADMIN_WALL",
                                  "wall_s": now - started})

    def kill_all(self):
        for proc, _, _, _ in self.running.values():
            proc.kill()
        for proc, _, _, _ in self.running.values():
            proc.join(timeout=10)
        self.running.clear()

    def run(self):
        args = self.args
        (self.out / "pending").mkdir(parents=True, exist_ok=True)
        (self.out / "witnesses").mkdir(exist_ok=True)
        lock = (self.out / "runner.lock").open("w")
        flock(lock, LOCK_EX | LOCK_NB)
        removed = repair_tail(self.log)
        if removed:
            self.event(f"TRUNCATED_PARTIAL_TAIL bytes={removed}")
        done = read_done(self.log)
        todo = [j for j in self.jobs if key_of(j) not in done]
        if args.limit is not None:
            todo = todo[:args.limit]
        total, started_at = len(todo), self.clock()
        self.event(f"START jobs={len(self.jobs)} done={len(done)} todo={total} "
                   f"workers={args.workers} wall_cap_s={args.wall_cap_s}")

        def terminate(signum, _):
            self.stopping = True
            self.event(f"SIGNAL {signum}: killing {len(self.running)} running jobs (not recorded)")
            self.kill_all()
            sys.exit(128 + signum)

        signal.signal(signal.SIGTERM, terminate)
        signal.signal(signal.SIGINT, terminate)
        position, last_log, last_size, size_gb, paused = 0, 0., 0., 0., False
        exit_code, last_check, workers = 0, -1e9, args.workers
        while True:
            self.reap()
            now = self.clock()
            if now - last_check >= 60:
                last_check, previous = now, workers
                workers = self.worker_target()
                if workers != previous:
                    self.event(f"WORKERS {previous} -> {workers}")
            if now - last_size > 300:
                size_gb, last_size = dir_size_gb(self.out), now
            stop_file = (self.out / "STOP").exists()
            disk_free = shutil.disk_usage(self.out).free / 1e9
            if disk_free < args.disk_floor_gb or size_gb > args.out_cap_gb:
                if not self.stopping:
                    self.event(f"DISK_GUARD free={disk_free:.1f}GB out={size_gb:.2f}GB: stop launching")
                self.stopping, exit_code = True, 3
            if stop_file and not self.stopping:
                self.event("STOP file: stop launching")
                self.stopping = True
            mem = mem_available_gb()
            low_mem = mem < args.ram_floor_gb
            if low_mem != paused:
                self.event(f"RAM_GUARD {'pause' if low_mem else 'resume'} available={mem:.1f}GB")
                paused = low_mem
            while (not self.stopping and not low_mem and len(self.running) < workers
                   and position < total):
                self.launch(todo[position])
                position += 1
                time.sleep(0.05)
            finished = sum(self.counts.values())
            idle = not self.running and (self.stopping or position >= total)
            if now - last_log >= args.log_every_s or idle:
                rate = finished / max(now - started_at, 1e-9)
                eta = (total - finished) / rate / 3600 if rate > 0 else float("nan")
                self.event(f"PROGRESS {finished}/{total} running={len(self.running)} "
                           f"rate={rate * 3600:.0f}/h eta={eta:.2f}h mem={mem:.0f}GB "
                           f"disk={disk_free:.0f}GB out={size_gb:.2f}GB "
                           + " ".join(f"{k}={v}" for k, v in sorted(self.counts.items())))
                last_log = now
            if idle:
                break
            time.sleep(0.5)
        self.event(f"END recorded={sum(self.counts.values())} exit={exit_code}")
        if exit_code == 0 and not self.stopping and args.limit is None:
            self.write_done()
        return exit_code

    def worker_target(self):
        """args.workers, or args.busy_workers while a process matches args.busy_pattern."""
        pattern = getattr(self.args, "busy_pattern", None)
        if not pattern:
            return self.args.workers
        found = busy(pattern)
        return min(self.args.busy_workers, self.args.workers) if found else self.args.workers

    def write_done(self):
        """DONE marker and summary once every planned job has a row."""
        done = read_done(self.log)
        keys = {key_of(j) for j in self.jobs}
        if not keys <= set(done):
            self.event(f"NOT_DONE missing={len(keys - set(done))}")
            return False
        rows = [done[k] for k in keys]
        summary = {"jobs": len(keys), "runs_sha256": sha256(self.log.read_bytes()).hexdigest(),
                   "outcomes": dict(Counter(r["outcome"] for r in rows)),
                   "by_part": {p: dict(Counter(r["outcome"] for r in rows if r["part"] == p))
                               for p in sorted({r["part"] for r in rows})},
                   "cpu_h": sum(r.get("cpu_s", 0) for r in rows) / 3600,
                   "unknown_reasons": dict(Counter(r.get("unknown_reason") for r in rows
                                                   if r["outcome"] == "UNKNOWN")),
                   "provenance": self.provenance,
                   "finished_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        tmp = self.out / "summary.json.tmp"
        tmp.write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n")
        os.replace(tmp, self.out / "summary.json")
        (self.out / "DONE").write_text(summary["finished_utc"] + "\n")
        self.event(f"DONE jobs={len(keys)}")
        return True


def load_inputs(args):
    scenes = {s["scene_hash"]: s for s in map(json.loads, open(args.scenes))}
    decisions = {d["scene_hash"]: d for d in map(json.loads, open(args.decisions))}
    missing = [h for h in scenes if h not in decisions or decisions[h]["decision"] is None]
    if missing:
        raise SystemExit(f"{len(missing)} scenes have no decision")
    return scenes, decisions


def provenance(args, decisions):
    from ..source import PROTOCOL, SOURCE_COMMIT

    first = next(iter(decisions.values()))
    return {"scenes_sha256": sha256(Path(args.scenes).read_bytes()).hexdigest(),
            "decisions_sha256": sha256(Path(args.decisions).read_bytes()).hexdigest(),
            "teacher_commit": SOURCE_COMMIT, "protocol": PROTOCOL,
            "v34_commit": first.get("v34_commit"), "checkpoint_sha256": first.get("checkpoint_sha256"),
            "code_sha256": code_hash(), "git_commit": git_commit()}


def select_jobs(args, scenes):
    if args.jobs:
        return explicit_jobs(args.jobs, args.ik_seed)
    tiers = set(args.tiers.split(",")) if args.tiers else None
    return plan_jobs(scenes.values(), args.part, args.ik_seed, tiers)


VOLATILE = {"wall_s", "cpu_s", "peak_rss_kib", "label"}


def strip_volatile(value):
    """Drop timing/RSS fields and the free-text label, recursively (parity comparison)."""
    if isinstance(value, dict):
        return {k: strip_volatile(v) for k, v in value.items() if k not in VOLATILE}
    if isinstance(value, list):
        return [strip_volatile(v) for v in value]
    return value


def parity(rows, reference):
    """Exact comparison of sweep rows' rimor_xy record with P2-E2 rows at the same (root, pose, seed)."""
    ref = {(r["root_id"], tuple(r["pose"]), r["seed"]): r for r in reference}
    checks = []
    for row in rows:
        key = (row["root_id"], tuple(row["pose_m"]), row["seed"])
        if key not in ref or "xy" not in row:
            continue
        a, b = strip_volatile(row["xy"]), strip_volatile(ref[key])
        diff = sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))
        checks.append({"scene_hash": row["scene_hash"], "pose_m": row["pose_m"], "seed": row["seed"],
                       "xy_status": row["xy_status"], "exact": not diff, "differing_fields": diff})
    return checks


def status(out):
    rows = list(read_done(Path(out) / "runs.jsonl").values())
    print(json.dumps({"rows": len(rows), "outcomes": Counter(r["outcome"] for r in rows),
                      "cpu_h": sum(r.get("cpu_s", 0) for r in rows) / 3600}, indent=1))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    for name in ("run", "plan"):
        a = sp.add_parser(name)
        a.add_argument("--scenes", required=True)
        a.add_argument("--decisions", required=True)
        a.add_argument("--roots", type=Path, required=True)
        a.add_argument("--out", type=Path, required=True)
        a.add_argument("--part", choices=("A", "B", "AB"), default="A")
        a.add_argument("--jobs")
        a.add_argument("--tiers")
        a.add_argument("--workers", type=int, default=8, choices=range(1, 17))
        a.add_argument("--wall-cap-s", type=float, default=3600.)
        a.add_argument("--ram-floor-gb", type=float, default=8.)
        a.add_argument("--disk-floor-gb", type=float, default=20.)
        a.add_argument("--out-cap-gb", type=float, default=5.)
        a.add_argument("--ik-seed", type=int, default=DEFAULT_IK_SEED)
        a.add_argument("--limit", type=int)
        a.add_argument("--log-every-s", type=float, default=60.)
        a.add_argument("--nice", type=int, default=10)
        a.add_argument("--busy-pattern", help="pgrep -f pattern; while it matches, use --busy-workers")
        a.add_argument("--busy-workers", type=int, default=8)
    a = sp.add_parser("status")
    a.add_argument("--out", required=True)
    a = sp.add_parser("parity")
    a.add_argument("--out", required=True)
    a.add_argument("--reference", required=True)
    args = ap.parse_args(argv)
    if args.cmd == "status":
        return status(args.out)
    if args.cmd == "parity":
        rows = list(read_done(Path(args.out) / "runs.jsonl").values())
        checks = parity(rows, map(json.loads, open(args.reference)))
        print(json.dumps({"n": len(checks), "exact": sum(c["exact"] for c in checks),
                          "checks": checks}, indent=1))
        return 0 if checks and all(c["exact"] for c in checks) else 1
    scenes, decisions = load_inputs(args)
    jobs = select_jobs(args, scenes)
    if args.cmd == "plan":
        print(json.dumps({"jobs": len(jobs), "by_tier": Counter(scenes[j["scene_hash"]]["tier"]
                                                                for j in jobs)}, indent=1))
        return 0
    for var in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        if os.environ.get(var) != "1":
            raise SystemExit(f"Set {var}=1 before launching")
    os.nice(args.nice)
    args.out.mkdir(parents=True, exist_ok=True)
    from ..p2 import rimor_xy, teacher  # noqa: F401  (import once in the parent; forks share it)
    from .. import scene_adapter
    scene_adapter.nominal_reference()  # the cached, checked q_ref; each fork inherits it
    return Runner(args, jobs, scenes, decisions, provenance(args, decisions)).run()


if __name__ == "__main__":
    sys.exit(main())
