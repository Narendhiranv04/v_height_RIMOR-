"""Fixed A4 workload, pilot candidate freeze and host-budgeted scheduler."""

from collections import deque
from fcntl import LOCK_EX, LOCK_NB, flock
import json
import multiprocessing
import os
import resource
import signal
import time
from types import SimpleNamespace

from .. import ik
from ..source import PROTOCOL, SOURCE_COMMIT, SOURCE_FILES, teacher
from .protocol import POSES, candidates, digest
from .run import StopWork, pin, run_pose, shard_path, verify_inputs

MAX_WORKERS = 10
WALL_LIMIT_S = 8 * 3600
CPU_LIMIT_S = 95 * 3600
RAM_FLOOR_KIB = 8 * 1024**2


def read_lines(path):
    with path.open() as handle:
        return [json.loads(line) for line in handle]


def freeze(args):
    roots, hashes = verify_inputs(args, pilot=True)
    manifest = json.loads((args.inputs / "P2_root_manifest_FROZEN.json").read_text())
    decisions = read_lines(args.inputs / "rimor_sealed_pilot.jsonl")
    sealed = {entry["root_id"]: entry for entry in decisions}
    if len(sealed) != len(decisions) or sealed.keys() != roots.keys():
        raise ValueError("Sealed decisions do not match the frozen pilot roots")
    frozen = {}
    for stratum, entries in manifest["pilot"].items():
        for entry in entries:
            rid = entry["root_id"]
            decision, sequence = sealed[rid]["decision"], sealed[rid].get("seq")
            if (decision not in ("REPAIR", "NOOP", "ABSTAIN")
                    or bool(sequence) != (decision == "REPAIR")):
                raise ValueError("Sealed decision and sequence are inconsistent")
            frozen[rid] = {"stratum": stratum, "decision": decision,
                           **candidates(roots[rid][0], sequence if decision == "REPAIR" else None)}
    path = args.out / "candidates.json"
    pin(path, frozen)
    candidate_hash = digest(path)
    pin(args.out / "candidates.sha256.json", candidate_hash)
    provenance = {"commit": args.commit, "source_commit": SOURCE_COMMIT, "source_files": SOURCE_FILES,
                  "protocol": PROTOCOL, "input_hashes": {**hashes, "candidates": candidate_hash}}
    pin(args.out / "provenance.json", provenance)
    return roots, frozen, provenance


def run_shard(out, rid, root, root_hash, frozen, provenance, pose_index, seed):
    signal.signal(signal.SIGUSR1, signal.SIG_IGN)
    store = teacher().A.bc.Store(out / "store")
    metadata = {**provenance, "stratum": frozen["stratum"], "root_id": rid, "ik": ik.current(),
                "input_hashes": {**provenance["input_hashes"], "root": root_hash}}
    try:
        run_pose(SimpleNamespace(out=out, pose_index=pose_index, seed=seed),
                 root, frozen, metadata, store, pilot=True)
    except StopWork:
        pass


def free_kib():
    with open("/proc/meminfo") as handle:
        return next(int(line.split()[1]) for line in handle if line.startswith("MemFree:"))


def live_cpu(pid):
    try:
        with open(f"/proc/{pid}/stat") as handle:
            fields = handle.read().rsplit(")", 1)[1].split()
        return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")
    except FileNotFoundError:
        return 0.


def finished(out, rid, pose_index, seed, count):
    path = shard_path(out, rid, pose_index, seed)
    return path.exists() and len(read_lines(path)) == count + (5 if seed == 0 else 3)


def schedule(args, roots, frozen, provenance):
    out = args.out
    stop_file = out / "STOP"
    budget_path = out / "budget.json"
    prior = json.loads(budget_path.read_text()) if budget_path.exists() else {}
    began = time.monotonic()
    active = {}
    peaks = {"workers": prior.get("max_workers", 0), "free": prior.get("min_free_kib", free_kib())}
    stop_reason = None
    last_sample = 0.
    cpu_start = resource.getrusage(resource.RUSAGE_CHILDREN)

    def checkpoint():
        usage = resource.getrusage(resource.RUSAGE_CHILDREN)
        cpu = (prior.get("cpu_s", 0.) + usage.ru_utime + usage.ru_stime
               - cpu_start.ru_utime - cpu_start.ru_stime + sum(live_cpu(pid) for pid in active))
        elapsed = prior.get("wall_s", 0.) + time.monotonic() - began
        free = free_kib()
        peaks["free"] = min(peaks["free"], free)
        report = {"wall_s": elapsed, "cpu_s": cpu, "max_workers": peaks["workers"],
                  "min_free_kib": peaks["free"], "stop_reason": stop_reason}
        tmp = budget_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(report) + "\n")
        tmp.replace(budget_path)
        return report, free

    def stop(reason, interrupt=False):
        nonlocal stop_reason
        if stop_reason is None:
            stop_reason = reason
            stop_file.touch()
            print(f"STOP {reason}", flush=True)
            if interrupt:
                for proc in active.values():
                    if proc.is_alive():
                        try:
                            os.kill(proc.pid, signal.SIGUSR1)
                        except ProcessLookupError:
                            pass

    def handle_signal(signum, _):
        stop(f"SIGNAL_{signum}", interrupt=True)

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)
    order = sorted(roots, key=lambda rid: roots[rid][0]["teacher_wall_s"]
                   + 20 * len(frozen[rid]["candidates"]), reverse=True)
    total = len(roots) * len(POSES)
    for seed in (0, 1, 2):
        pending = deque((rid, i) for rid in order for i in range(len(POSES))
                        if not finished(out, rid, i, seed, len(frozen[rid]["candidates"])))
        print(f"seed={seed} shards_remaining={len(pending)} of {total}", flush=True)
        while pending or active:
            for pid, proc in list(active.items()):
                if proc.exitcode is not None:
                    proc.join()
                    del active[pid]
                    if proc.exitcode:
                        stop(f"WORKER_EXIT_{proc.exitcode}", interrupt=True)
            report, free = checkpoint()
            load = os.getloadavg()[0]
            if report["wall_s"] >= WALL_LIMIT_S:
                stop("WALL_LIMIT", interrupt=True)
            if report["cpu_s"] >= CPU_LIMIT_S:
                stop("CPU_LIMIT", interrupt=True)
            if free < RAM_FLOOR_KIB and active:
                stop("RAM_FLOOR", interrupt=True)
            if stop_file.exists() and stop_reason is None:
                stop("STOP_FILE")
            limit = 4 if load - len(active) >= 18 else MAX_WORKERS
            while (pending and stop_reason is None and len(active) < limit
                   and free >= RAM_FLOOR_KIB + (len(active) + 1) * 1024**2):
                rid, i = pending.popleft()
                proc = multiprocessing.Process(target=run_shard, args=(
                    out, rid, *roots[rid], frozen[rid], provenance, i, seed))
                proc.start()
                active[proc.pid] = proc
                peaks["workers"] = max(peaks["workers"], len(active))
            now = time.monotonic()
            if now - last_sample >= 60:
                last_sample = now
                with (out / "resources.jsonl").open("a") as file:
                    print(json.dumps({**report, "seed": seed, "pending": len(pending),
                                      "active": len(active), "load_1m": load, "free_kib": free}), file=file)
                print(f"seed={seed} active={len(active)} pending={len(pending)} "
                      f"load={load:.1f} free_GiB={free/1024**2:.1f} cpu_h={report['cpu_s']/3600:.2f}",
                      flush=True)
            if not active and (stop_reason is not None or not pending):
                break
            time.sleep(2)
        if stop_reason is not None:
            break
    report, _ = checkpoint()
    print(json.dumps(report), flush=True)


def drive(args):
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "driver.lock").open("a") as handle:
        flock(handle, LOCK_EX | LOCK_NB)
        roots, frozen, provenance = freeze(args)
        print(f"candidates_sha256={provenance['input_hashes']['candidates']}", flush=True)
        if not args.freeze_only:
            schedule(args, roots, frozen, provenance)
