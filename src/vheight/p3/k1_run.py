"""P3-K1 executor: re-run planned cells under explicit IK sampler parameters (compute host only).

python -m vheight.p3.k1_run --plan PLAN.json --inputs P2_INPUTS --out OUT --commit SHA [--workers N]

Append-only ``rows.jsonl``; resumable (completed job ids are skipped). ``touch OUT/STOP`` stops
cleanly between jobs. Each row records the IK parameters, RRT seed and source/input hashes.
"""

import argparse
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from fcntl import LOCK_EX, LOCK_NB, flock
from hashlib import sha256
import json
import multiprocessing
import os
from pathlib import Path
import resource
import signal
import time

from .. import ik
from ..p2.protocol import canonical, classify, digest

JOB_WALL_S = 1800
RAM_FLOOR_GIB = 8
MAX_WORKERS = 14


class JobWall(Exception):
    pass


def available_gib():
    with open("/proc/meminfo") as handle:
        fields = dict(line.split(":", 1) for line in handle)
    return int(fields["MemAvailable"].split()[0]) / 1024**2


def step_summary(step):
    reasons = step.get("raw_grasp_reasons", {})
    return {"object": step.get("object"), "dest": step.get("dest"), "ok": step.get("ok"),
            "grasp_id": step.get("grasp_id"), "tried": step.get("tried"),
            "n_failed_grasps": len(reasons), "end_cell": step.get("end_cell"),
            "z_err": step.get("z_err")}


def failed_reasons(steps):
    return dict(steps[-1].get("raw_grasp_reasons", {})) if steps and not steps[-1].get("ok") else {}


def run_t5(job, cell, root, store):
    from ..p2.teacher import run_sequence

    result = run_sequence(root, tuple(cell["pose"]), cell["sequence"], store, job["rrt_seed"])
    steps = result.get("steps", [])
    return {"outcome": classify(result), "failed_step": result.get("failed_step"),
            "reason": result.get("reason"), "witnesses": result.get("witnesses", []),
            "assurance": result.get("assurance"),
            "max_penetration_mm": result.get("max_penetration_mm"),
            "steps": [step_summary(s) for s in steps], "failed_grasp_reasons": failed_reasons(steps)}


def run_t6(job, root, decision, store_path):
    from ..p2.rimor_xy import evaluate

    row = evaluate(root, decision, tuple(job["pose"]), job["rrt_seed"], store_path)
    keep = ("phase", "status", "outcome", "witnesses")
    return {"outcome": row["outcome"], "xy_status": row["xy_status"],
            "x": {k: row["x"].get(k) for k in (*keep, "x")},
            "y": {k: row["y"].get(k) for k in (*keep, "y")},
            "assurance": row.get("assurance"), "max_penetration_mm": row.get("max_penetration_mm"),
            "row_ik": row["ik"]}


_STATE = {}


def init_worker(inputs, out):
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    os.nice(10)
    _STATE.update(inputs=Path(inputs), out=Path(out))


def execute(job, cell, provenance):
    from ..source import PROTOCOL, SOURCE_COMMIT, SOURCE_FILES, teacher
    from ..scene_adapter import PoseEnv  # noqa: F401  (fail early if the adapter cannot bind)

    inputs, out = _STATE["inputs"], _STATE["out"]
    wall, cpu = time.monotonic(), time.process_time()
    rid = cell["root_id"] if cell else job["root_id"]
    root_path = inputs / "roots" / f"{rid}.json"
    root = json.loads(root_path.read_text())
    root_sha = digest(root_path)
    if root_sha != provenance["root_sha256"][rid]:
        raise RuntimeError("Frozen root checksum mismatch")

    def expired(*_):
        raise JobWall()

    previous = signal.signal(signal.SIGALRM, expired)
    try:
        with ik.sampler(**job["ik"]) as params:
            if job["kind"] == "T5":
                signal.alarm(JOB_WALL_S)
                try:
                    data = run_t5(job, cell, root, teacher().A.bc.Store(out / "store"))
                finally:
                    signal.alarm(0)
            else:
                from ..p2.rimor_xy import load_inputs

                roots = _STATE.setdefault("rimor", None) or load_inputs(inputs)
                _STATE["rimor"] = roots
                frozen_root, decision = roots[rid]
                data = run_t6(job, frozen_root, decision, out / "witnesses_t6")
                if data.pop("row_ik") != params:
                    raise RuntimeError("T6 row IK parameters do not match the job")
    except JobWall:
        data = {"outcome": "UNKNOWN", "reason": "ADMIN_WALL"}
    finally:
        signal.signal(signal.SIGALRM, previous)
    return {**job, **({k: cell[k] for k in ("side", "root_id", "label", "pose", "candidate",
                                            "sequence", "K")} if cell else {}),
            **data, "ik": params, "ik_seed": params["ik_seed"],
            "source_commit": SOURCE_COMMIT, "source_files": SOURCE_FILES, "protocol": PROTOCOL,
            "root_sha256": root_sha, **{k: provenance[k] for k in ("commit", "plan_sha256",
                                                                    "input_sha256sums")},
            "wall_s": time.monotonic() - wall, "cpu_s": time.process_time() - cpu,
            "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}


def verify_inputs(inputs, plan):
    sums = {}
    for line in (inputs / "SHA256SUMS").read_text().splitlines():
        expected, name = line.split(maxsplit=1)
        name = name.lstrip("*")
        if digest(inputs / name) != expected:
            raise ValueError(f"Input checksum mismatch: {name}")
        sums[name] = expected
    if sums["P2_root_manifest_FROZEN.json"] != plan["inputs"]["manifest_sha256"]:
        raise ValueError("Plan was built from another manifest")
    return {name[len("roots/"):-len(".json")]: value for name, value in sums.items()
            if name.startswith("roots/")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--budget-s", type=int, default=4 * 3600 - 900)
    parser.add_argument("--limit", type=int, help="Run only the first N pending jobs (smoke)")
    parser.add_argument("--only", nargs="+", help="Run only these job ids")
    args = parser.parse_args()
    if not 1 <= args.workers <= MAX_WORKERS:
        raise ValueError("Worker count outside the P3-K1 cap")
    plan = json.loads(args.plan.read_text())
    cells = {cell["cell_id"]: cell for cell in plan["cells"]}
    provenance = {"commit": args.commit, "plan_sha256": digest(args.plan),
                  "input_sha256sums": digest(args.inputs / "SHA256SUMS"),
                  "root_sha256": verify_inputs(args.inputs, plan)}
    args.out.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + args.budget_s
    log = args.out / "rows.jsonl"
    with log.open("a+") as handle:
        flock(handle, LOCK_EX | LOCK_NB)
        handle.seek(0)
        done = {json.loads(line)["job_id"] for line in handle if line.strip()}
        pending = [job for job in plan["jobs"] if job["job_id"] not in done
                   and (args.only is None or job["job_id"] in args.only)]
        if args.limit is not None:
            pending = pending[:args.limit]
        print(json.dumps({"pending": len(pending), "done": len(done), "workers": args.workers,
                          "plan_sha256": provenance["plan_sha256"]}), flush=True)
        context = multiprocessing.get_context("fork")
        queue, running = iter(pending), {}
        with ProcessPoolExecutor(args.workers, mp_context=context, initializer=init_worker,
                                 initargs=(str(args.inputs), str(args.out))) as pool:
            while True:
                stop = (args.out / "STOP").exists() or time.monotonic() >= deadline
                while not stop and len(running) < args.workers and available_gib() >= RAM_FLOOR_GIB:
                    job = next(queue, None)
                    if job is None:
                        break
                    cell = cells.get(job.get("cell_id"))
                    running[pool.submit(execute, job, cell, provenance)] = job
                if not running:
                    break
                finished, _ = wait(running, timeout=5, return_when=FIRST_COMPLETED)
                for future in finished:
                    job = running.pop(future)
                    try:
                        row = future.result()
                    except Exception as error:  # recorded, never silently dropped
                        row = {**job, "ik_seed": job["ik"]["ik_seed"], "outcome": "ERROR",
                               "error": f"{type(error).__name__}: {error}"[:300]}
                    handle.write(canonical(row) + "\n")
                    handle.flush()
                    os.fsync(handle.fileno())
                    print(json.dumps({"job": row["job_id"], "outcome": row["outcome"],
                                      "wall_s": round(row.get("wall_s", 0), 1),
                                      "avail_gib": round(available_gib(), 1)}), flush=True)
                if stop and not running:
                    break
    print("finished", sha256(log.read_bytes()).hexdigest(), flush=True)


if __name__ == "__main__":
    main()
