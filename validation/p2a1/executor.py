"""P2-A1 independent executor (MuJoCo; compute host only).

Imports only the P1 adapter (build_at) and the pinned teacher. It does NOT call the harness's
run_sequence / run_action / rimor_xy. Each job gets a fresh posed environment.

  python -B validation/p2a1/executor.py --inputs INPUTS --jobs jobs.json --out out.jsonl --store STORE --workers 6
"""

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
import os
from pathlib import Path
import signal
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

WALL_S = 1800
FROZEN_RRT_ITERS = 5000   # bd_3dt.RRT_ITERS in the pinned source (asserted in job())


class Wall(BaseException):
    pass


def _api():
    from vheight.source import teacher
    return teacher().A


def _env(root, pose, objects=None, cells=None):
    from vheight.scene_adapter import build_at
    return build_at(objects or root["objects"], cells or root["initial_cells"], tuple(pose))


def _step(A, env, objs, obj, dest, seed, store, target_check=True):
    """One teacher step: bd_3dt.teach.seq body (query -> witness -> run_plan -> end/z/displacement)."""
    before = {n: env.cell_of(n) for n in env.obj_index if n != obj}
    plan, info = A.query(env, obj, tuple(dest), seed=seed)
    rec = {"object": obj, "dest": list(dest), "grasp_id": info.get("grasp_id"), "tried": info.get("tried")}
    if plan is None:
        rec["grasp_reasons"] = info["grasp_reasons"]
        return False, "no feasible side grasp", rec, None
    wid = A.witness(store, plan)
    try:
        env.run_plan(plan)
    except A.env()["TS"].GraspFailed as err:
        return False, f"GRASP_FAILED:{str(err)[:80]}", rec, wid
    h = next(x["height"] for x in objs if x["id"] == obj)
    z = float(env.obj_pos(obj)[2] - env.table_z - h / 2)
    moved = sorted(n for n in before if env.cell_of(n) != before[n])
    rec.update(end_cell=list(env.cell_of(obj)), z_err=z, displaced=moved)
    if env.cell_of(obj) != tuple(dest) or abs(z) > 0.01 or moved:
        return False, f"EXECUTION_NOT_VERIFIED:end={env.cell_of(obj)} z_err={z:.3f} displaced={moved}", rec, wid
    return True, "executed", rec, wid


def run_seq(root, pose, steps, seed, store):
    """Mirror of bd_3dt.teach.seq with a fresh env, carried arm state between steps."""
    A = _api()
    env = _env(root, pose)
    A.bc.check_sequence([(o, tuple(d)) for o, d in steps])
    A.settle(env, root["initial_cells"])
    wids, recs = [], []
    for j, (obj, dest) in enumerate(list(steps) + [("t0", root["goal"])]):
        ok, reason, rec, wid = _step(A, env, root["objects"], obj, dest, seed, store)
        recs.append(rec)
        if wid:
            wids.append(wid)
        if not ok:
            return {"y": 0, "reason": reason, "failed_step": j if obj != "t0" else "target",
                    "witnesses": wids, "steps": recs}
    return {"y": 1, "reason": "executed", "failed_step": None, "witnesses": wids, "steps": recs,
            "final_cells": {n: list(env.cell_of(n)) for n in env.obj_index}}


def run_isolated(root, pose, obj, source, dest, seed, store):
    """D1 action: only `obj` on the shelf at `source`, arm at q_ref, one teacher step."""
    A = _api()
    entry = [o for o in root["objects"] if o["id"] == obj]
    env = _env(root, pose, entry, {obj: list(source)})
    A.settle(env, {obj: list(source)})
    ok, reason, rec, wid = _step(A, env, entry, obj, dest, seed, store)
    return {"y": int(ok), "reason": reason, "witnesses": [wid] if wid else [], "steps": [rec]}


def run_xy(root, pose, order, seed, store):
    """RIMOR X/Y: X = relocations from initial cells + free move to q_ready with endpoint checks;
    Y = fresh env at the X endpoint cells, arm at q_ready, target to goal."""
    import numpy as np
    A = _api()
    S = A.env()["TS"]
    cells = {**{n: tuple(c) for n, c in root["initial_cells"].items()}, **{n: tuple(c) for n, c in order}}
    wids = []
    env = _env(root, pose)
    A.bc.check_sequence([(o, tuple(d)) for o, d in order])
    A.settle(env, root["initial_cells"])
    x = {"ok": True}
    for j, (obj, dest) in enumerate(order):
        ok, reason, rec, wid = _step(A, env, root["objects"], obj, dest, seed, store)
        if wid:
            wids.append(wid)
        if not ok:
            x = {"ok": False, "phase": f"relocation:{j}", "reason": reason}
            break
    if x["ok"]:
        start = {n: env.obj_pos(n).copy() for n in env.obj_index}
        try:
            path = env.plan_free_move(env.q_now(), env.q_ready, seed=seed)
        except RuntimeError as err:
            x = {"ok": False, "phase": "connector", "reason": "CONNECTOR_NO_PLAN " + str(err)[:80]}
            path = None
        if path is not None:
            traj = S.time_parameterize(path, S.PLAN_VMAX, S.PLAN_AMAX, env.model.opt.timestep)
            env.execute(traj)
            env.set_gripper(True)
            env.wait(200)
            wids.append(store.witness({"connector_q": np.asarray(path)}))
            robot = set(map(int, env._robot_geoms))
            objg = {int(g) for gs in env._obj_geoms for g in gs}
            ncont = sum((c.geom1 in robot and c.geom2 in objg) or (c.geom2 in robot and c.geom1 in objg)
                        for c in env.data.contact[:env.data.ncon])
            dq = float(np.max(np.abs(env.q_now() - env.q_ready)))
            pushed = [n for n in start if np.linalg.norm(env.obj_pos(n) - start[n]) > 0.004]
            cells_ok = all(env.cell_of(n) == c for n, c in cells.items())
            if not (dq <= 0.02 and not pushed and cells_ok and env.held is None and ncont == 0):
                x = {"ok": False, "phase": "connector", "reason": "CONNECTOR_EXECUTION_NOT_VERIFIED",
                     "dq": dq, "pushed": pushed, "cells_ok": cells_ok, "contacts": int(ncont)}
    if not x["ok"]:
        return {"xy_status": "FAIL_X", "y": 0, "x": x, "witnesses": wids}
    env = _env(root, pose)
    A.settle(env, {n: list(c) for n, c in cells.items()})
    ok, reason, rec, wid = _step(A, env, root["objects"], "t0", root["goal"], seed, store)
    if wid:
        wids.append(wid)
    return {"xy_status": "SUCCESS" if ok else "FAIL_Y", "y": int(ok), "x": x,
            "y_reason": reason, "witnesses": wids}


def job(spec, inputs, store_dir):
    if not hasattr(job, "pinned"):           # first job in this worker: record the source value
        job.pinned = _api().RRT_ITERS
        assert job.pinned == FROZEN_RRT_ITERS, job.pinned

    def expired(*_):
        raise Wall()
    signal.signal(signal.SIGALRM, expired)
    signal.alarm(WALL_S)
    t = time.monotonic()
    try:
        A = _api()
        # Module constant read whenever the RRT is built. Set it on EVERY job: worker processes are
        # reused, so a budget change must not leak into later jobs (a v1 bug, see the report).
        A.RRT_ITERS = int(spec.get("rrt_iters") or FROZEN_RRT_ITERS)
        store = A.bc.Store(Path(store_dir))
        root = json.loads((Path(inputs) / "roots" / f"{spec['root_id']}.json").read_text())
        if spec["kind"] == "seq":
            out = run_seq(root, spec["pose"], spec["sequence"], spec["seed"], store)
        elif spec["kind"] == "d1":
            out = run_isolated(root, spec["pose"], spec["object"], spec["source"], spec["dest"], spec["seed"], store)
        else:
            out = run_xy(root, spec["pose"], spec["sequence"], spec["seed"], store)
        out["outcome"] = "VERIFIED" if out["y"] == 1 else "UNKNOWN"
    except Wall:
        out = {"outcome": "UNKNOWN", "reason": "ADMIN_WALL"}
    finally:
        signal.alarm(0)
    return json.loads(json.dumps({**spec, "result": out, "wall_s": time.monotonic() - t},
                                 default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inputs", required=True)
    ap.add_argument("--jobs", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--store", required=True)
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()
    os.nice(10)
    specs = json.loads(args.jobs.read_text())
    done = set()
    if args.out.exists():
        done = {json.loads(l)["job_id"] for l in args.out.read_text().splitlines()}
    specs = [s for s in specs if s["job_id"] not in done]
    with ProcessPoolExecutor(min(6, args.workers)) as pool, args.out.open("a") as handle:
        futures = [pool.submit(job, s, args.inputs, args.store) for s in specs]
        for f in as_completed(futures):
            row = f.result()
            handle.write(json.dumps(row, sort_keys=True) + "\n")
            handle.flush()
            print(row["job_id"], row["result"]["outcome"], round(row["wall_s"], 1), flush=True)


if __name__ == "__main__":
    main()
