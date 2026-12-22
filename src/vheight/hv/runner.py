"""One resumable scheduler for every hv job kind (semantics of `vheight.p3.sweep`).

    python -m vheight.hv.runner run --config C --panel P --roots DIR --out OUT --jobs M1 [M2 ...]
           [--workers 12] [--blind] [--limit N]
    python -m vheight.hv.runner status --out OUT

Each job runs in a freshly forked child that dies with the runner. The parent appends one JSON line per
finished job to OUT/runs.jsonl (single O_APPEND write + fsync), skips recorded keys, enforces the
wall cap (UNKNOWN / ADMIN_WALL, never infeasible), pauses on low RAM and stops on low disk or output
size. OUT/STOP stops launching; SIGTERM/SIGINT kill running jobs without recording them. Jobs whose
manifest entry has ``reuse`` are never run. DONE + summary.json appear once every other job has a row.

`--blind` writes no outcome, no per-outcome count and no CPU total to the log, the summary or
`status`; it is mandatory for A, C, D and F jobs of the sealed tier. OUT/BLIND keeps `status` blind.
"""

import argparse
from collections import Counter
import ctypes
from fcntl import LOCK_EX, LOCK_NB, flock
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

from ..p2.protocol import canonical
from ..p3.sweep import (_native, append_line, code_hash, dir_size_gb, git_commit, mem_available_gb,
                        repair_tail)
from .bank import root_reader
from .config import evaluator_files, file_sha, load, read_jsonl, sha, teacher_files
from .jobs import SEALED, key_of, order_key

THREADS = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")
SCENE_FIELDS = ("root_id", "root_sha256", "tier", "L", "n_objects")
BLIND_EXPERIMENTS = ("A", "C", "D", "F")
PR_SET_PDEATHSIG = 1


def _lazy(module, name="run"):
    def handler(job, root, ctx):
        from importlib import import_module

        return getattr(import_module(f"vheight.hv.{module}"), name)(job, root, ctx)
    return handler


HANDLERS = {"trial": _lazy("trial"), "policy": _lazy("policies"), "continuity": _lazy("continuity"),
            "probe": _lazy("geometry"), "refmap": _lazy("refmap")}

# ---------------------------------------------------------------------------- child


def total_cpu():
    usage = [resource.getrusage(who) for who in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)]
    return sum(u.ru_utime + u.ru_stime for u in usage)


def child(job, item, ctx, result_path, parent):
    for number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(number, signal.SIG_DFL)
    ctypes.CDLL(None, use_errno=True).prctl(PR_SET_PDEATHSIG, signal.SIGKILL)
    if os.getppid() != parent:
        os._exit(1)
    cpu, wall = total_cpu(), time.monotonic()
    try:
        root = root_reader(ctx["roots"])(item) if item else None
        row = HANDLERS[job["kind"]](job, root, ctx)
    except Exception as err:  # recorded as UNKNOWN, never as infeasible
        row = {"outcome": "UNKNOWN", "failure_class": "EXCEPTION",
               "unknown_reason": f"EXCEPTION:{type(err).__name__}:{str(err)[:300]}"}
    row.update(cpu_s=total_cpu() - cpu, wall_s=time.monotonic() - wall,
               peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    tmp = Path(str(result_path) + ".tmp")
    tmp.write_text(json.dumps(row, sort_keys=True, allow_nan=False, default=_native))
    os.replace(tmp, result_path)
    os._exit(0)


def process_cpu(pid):
    """User + system CPU of a live process, for jobs killed at the wall cap."""
    try:
        fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")
    except (OSError, IndexError):
        return None

# ---------------------------------------------------------------------------- log


def done_keys(path):
    """Recorded keys; duplicate rows are an error."""
    keys = set()
    if path.exists():
        with path.open() as handle:
            for line in handle:
                if line.strip():
                    key = json.loads(line)["key"]
                    if key in keys:
                        raise RuntimeError("Duplicate key in runs.jsonl")
                    keys.add(key)
    return keys


def merge(manifests):
    """Jobs of several manifests in the global hash order. A key shared by two arms runs once."""
    jobs, shared = {}, 0
    for manifest in manifests:
        for job in manifest:
            if key_of(job) != job["key"]:
                raise ValueError("Manifest key does not match its job")
            shared += job["key"] in jobs
            jobs.setdefault(job["key"], job)
    return sorted(jobs.values(), key=order_key), shared

# ---------------------------------------------------------------------------- runner


class Runner:
    def __init__(self, args, jobs, panel, provenance, config=None, clock=time.monotonic):
        self.args, self.clock, self.provenance = args, clock, provenance
        self.jobs = [j for j in jobs if not j.get("reuse")]
        self.n_reused = len(jobs) - len(self.jobs)
        self.panel, self.out = {i["scene_hash"]: i for i in panel}, Path(args.out)
        self.log, self.events = self.out / "runs.jsonl", self.out / "events.log"
        self.ctx = {"out": self.out, "store": self.out / "witnesses", "roots": str(args.roots),
                    "config": config}
        self.running, self.counts, self.finished, self.stopping = {}, Counter(), 0, False

    def event(self, message):
        line = f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {message}"
        print(line, flush=True)
        with self.events.open("a") as handle:
            handle.write(line + "\n")

    def launch(self, job):
        name = sha256(job["key"].encode()).hexdigest()[:24] + ".json"
        result = self.out / "pending" / name
        result.unlink(missing_ok=True)
        proc = multiprocessing.get_context("fork").Process(
            target=child, args=(job, self.panel.get(job["scene_hash"]), self.ctx, result, os.getpid()))
        proc.start()
        self.running[proc.pid] = (proc, job, self.clock(), result)

    def finish(self, pid, fields):
        proc, job, started, result = self.running.pop(pid)
        item = self.panel.get(job["scene_hash"]) or {}
        row = {**job, **{k: item.get(k, job.get(k)) for k in SCENE_FIELDS}, "reused_from": None,
               "provenance": self.provenance, **fields}
        row.setdefault("wall_s", self.clock() - started)
        append_line(self.log, row)
        self.finished += 1
        self.counts[row["outcome"]] += 1
        result.unlink(missing_ok=True)
        proc.join(timeout=5)

    def reap(self):
        now = self.clock()
        for pid, (proc, _, started, result) in list(self.running.items()):
            if proc.exitcode is not None:
                self.finish(pid, json.loads(result.read_text()) if result.exists() else {
                    "outcome": "UNKNOWN", "failure_class": "WORKER_EXIT", "cpu_s": None,
                    "unknown_reason": f"WORKER_EXIT:{proc.exitcode}"})
            elif now - started > self.args.wall_cap_s:
                cpu = process_cpu(pid)
                proc.kill()
                proc.join(timeout=10)
                self.finish(pid, {"outcome": "UNKNOWN", "failure_class": "ADMIN_WALL",
                                  "unknown_reason": "ADMIN_WALL", "cpu_s": cpu, "wall_s": now - started})

    def kill_all(self):
        for proc, *_ in self.running.values():
            proc.kill()
        for proc, *_ in self.running.values():
            proc.join(timeout=10)
        self.running.clear()

    def terminate(self, number, _):
        self.stopping = True
        self.event(f"SIGNAL {number}: killing {len(self.running)} running jobs (not recorded)")
        self.kill_all()
        sys.exit(128 + number)

    def run(self):
        args = self.args
        (self.out / "pending").mkdir(parents=True, exist_ok=True)
        (self.out / "witnesses").mkdir(exist_ok=True)
        if args.blind:
            (self.out / "BLIND").touch()
        elif (self.out / "BLIND").exists():
            raise SystemExit("This output directory is blind; resume it with --blind")
        with (self.out / "runner.lock").open("w") as lock:
            flock(lock, LOCK_EX | LOCK_NB)
            return self.run_locked()

    def run_locked(self):
        args = self.args
        removed = repair_tail(self.log)
        if removed:
            self.event(f"TRUNCATED_PARTIAL_TAIL bytes={removed}")
        done = done_keys(self.log)
        todo = [j for j in self.jobs if j["key"] not in done][:args.limit]
        self.event(f"START jobs={len(self.jobs)} reused={self.n_reused} done={len(done)} "
                   f"todo={len(todo)} workers={args.workers} blind={args.blind}")
        for number in (signal.SIGTERM, signal.SIGINT):
            signal.signal(number, self.terminate)
        exit_code = self.loop(todo)
        self.event(f"END recorded={self.finished} exit={exit_code}")
        if exit_code == 0 and not self.stopping and args.limit is None:
            self.write_done()
        return exit_code

    def loop(self, todo):
        args, position, exit_code = self.args, 0, 0
        started, last_log, last_size, size_gb, paused = self.clock(), -1e9, -1e9, 0., False
        while True:
            self.reap()
            now = self.clock()
            if now - last_size > args.size_every_s:
                size_gb, last_size = dir_size_gb(self.out), now
            disk = shutil.disk_usage(self.out).free / 1e9
            if (disk < args.disk_floor_gb or size_gb > args.out_cap_gb) and exit_code == 0:
                self.event(f"DISK_GUARD free={disk:.1f}GB out={size_gb:.2f}GB: stop launching")
                self.stopping, exit_code = True, 3
            if (self.out / "STOP").exists() and not self.stopping:
                self.event("STOP file: stop launching")
                self.stopping = True
            memory = mem_available_gb()
            if (memory < args.ram_floor_gb) != paused:
                paused = not paused
                self.event(f"RAM_GUARD {'pause' if paused else 'resume'} available={memory:.1f}GB")
            while (not self.stopping and not paused and len(self.running) < args.workers
                   and position < len(todo)):
                self.launch(todo[position])
                position += 1
            idle = not self.running and (self.stopping or position >= len(todo))
            if now - last_log >= args.log_every_s or idle:
                rate = self.finished / max(now - started, 1e-9)
                eta = (len(todo) - self.finished) / rate / 3600 if rate else float("nan")
                text = (f"PROGRESS {self.finished}/{len(todo)} running={len(self.running)} "
                        f"rate={rate * 3600:.0f}/h eta={eta:.2f}h mem={memory:.0f}GB disk={disk:.0f}GB "
                        f"out={size_gb:.2f}GB")
                if not args.blind:
                    text += "".join(f" {k}={v}" for k, v in sorted(self.counts.items()))
                self.event(text)
                last_log = now
            if idle:
                return exit_code
            time.sleep(args.poll_s)

    def write_done(self):
        missing = {j["key"] for j in self.jobs} - done_keys(self.log)
        if missing:
            self.event(f"NOT_DONE missing={len(missing)}")
            return False
        summary = {"jobs": len(self.jobs), "reused": self.n_reused, "blind": self.args.blind,
                   "runs_sha256": file_sha(self.log), "provenance": self.provenance,
                   "finished_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        if not self.args.blind:
            summary.update(outcome_summary(self.log))
        tmp = self.out / "summary.json.tmp"
        tmp.write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n")
        os.replace(tmp, self.out / "summary.json")
        (self.out / "DONE").write_text(summary["finished_utc"] + "\n")
        self.event(f"DONE jobs={len(self.jobs)}")
        return True


def outcome_summary(log):
    outcomes, reasons, cpu = Counter(), Counter(), 0.
    with log.open() as handle:
        for line in handle:
            row = json.loads(line)
            outcomes[f"{row['exp']}|{row['outcome']}"] += 1
            cpu += row.get("cpu_s") or 0.
            if row.get("unknown_reason"):
                reasons[row["unknown_reason"][:120]] += 1
    return {"outcomes": dict(outcomes), "unknown_reasons": dict(reasons), "cpu_h": cpu / 3600}


def harness_errors(log):
    """Rows without an evaluation because the harness crashed (exception or dead worker)."""
    with log.open() as handle:
        return sum(json.loads(line).get("failure_class") in ("EXCEPTION", "WORKER_EXIT")
                   for line in handle)


def status(out):
    """Progress. A blind run shows only rows and harness crashes, which are not outcomes."""
    out = Path(out)
    result = {"rows": len(done_keys(out / "runs.jsonl")), "done": (out / "DONE").exists(),
              "blind": (out / "BLIND").exists(), "harness_errors": harness_errors(out / "runs.jsonl")}
    if not result["blind"]:
        result.update(outcome_summary(out / "runs.jsonl"))
    return result


def check_blind(jobs, blind):
    if not blind and any(j.get("tier") == SEALED and j["exp"] in BLIND_EXPERIMENTS for j in jobs):
        raise SystemExit("Sealed-tier A, C, D and F jobs run only with --blind")


def parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("run")
    for name in ("config", "panel", "roots", "out"):
        a.add_argument("--" + name, type=Path, required=True)
    a.add_argument("--jobs", nargs="+", required=True)
    a.add_argument("--workers", type=int, default=12, choices=range(1, 13))
    a.add_argument("--blind", action="store_true")
    a.add_argument("--limit", type=int)
    for name, value in (("wall-cap-s", 3600.), ("ram-floor-gb", 8.), ("disk-floor-gb", 20.),
                        ("out-cap-gb", 6.), ("log-every-s", 60.), ("size-every-s", 300.), ("poll-s", .1)):
        a.add_argument("--" + name, type=float, default=value)
    a.add_argument("--nice", type=int, default=10)
    a = sp.add_parser("status")
    a.add_argument("--out", required=True)
    return ap


def main(argv=None):
    args = parser().parse_args(argv)
    if args.cmd == "status":
        print(json.dumps(status(args.out), indent=1, sort_keys=True))
        return 0
    jobs, shared = merge([read_jsonl(path) for path in args.jobs])
    check_blind(jobs, args.blind)
    for name in THREADS:
        if os.environ.get(name) != "1":
            raise SystemExit(f"Set {name}=1 before launching")
    os.nice(args.nice)
    config, cpu, wall = load(args.config), total_cpu(), time.monotonic()
    from .. import scene_adapter  # imported once in the parent; every fork shares it
    from ..p2 import rimor_xy, run, teacher  # noqa: F401
    from . import continuity, policies, trial  # noqa: F401

    scene_adapter.nominal_reference()  # the cached, checked q_ref
    from ..source import PROTOCOL, SOURCE_COMMIT

    provenance = {"code_sha256": code_hash(), "git_commit": git_commit(), "protocol": PROTOCOL,
                  "teacher_commit": SOURCE_COMMIT, "evaluator_sha256": sha(canonical(evaluator_files())),
                  "teacher_files_sha256": sha(canonical(teacher_files())), "config_sha256": config.get("config_sha256"),
                  "panel_sha256": file_sha(args.panel), "manifests_sha256": [file_sha(p) for p in args.jobs],
                  "shared_import_cpu_s": round(total_cpu() - cpu, 3),
                  "shared_import_wall_s": round(time.monotonic() - wall, 3), "workers": args.workers}
    args.out.mkdir(parents=True, exist_ok=True)
    runner = Runner(args, jobs, read_jsonl(args.panel), provenance, config)
    if shared:
        runner.event(f"SHARED {shared} jobs appear in more than one manifest and run once")
    return runner.run()


if __name__ == "__main__":
    sys.exit(main())
