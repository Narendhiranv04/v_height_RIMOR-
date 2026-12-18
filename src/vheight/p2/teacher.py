"""Pose-specific calls into the original teacher, including the carried-state API."""

from contextlib import contextmanager
from hashlib import sha256

from ..source import teacher
from .contact import assurance, observe_execution
from .protocol import pool_cap


def build_env(root, pose):
    from ..scene_adapter import build_at

    return build_at(root["objects"], root["initial_cells"], pose)


def model_hash(env):
    import mujoco
    import numpy as np

    digest = sha256()
    for model in (env.model, env.static_ck.m):
        buffer = np.empty(mujoco.mj_sizeModel(model), np.uint8)
        mujoco.mj_saveModel(model, None, buffer)
        digest.update(len(buffer).to_bytes(8, "big"))
        digest.update(buffer)
    return digest.hexdigest()


def check_start(root, env):
    import numpy as np

    static = env._static_hits(env.q_ref)
    contacts = env._object_hits(env.q_ref, every=True)
    invalid = []
    for obj in root["objects"]:
        name = obj["id"]
        pos = env.obj_pos(name)
        if (not np.isfinite(pos).all()
                or env.cell_of(name) != tuple(root["initial_cells"][name])
                or abs(float(pos[2]) - env.table_z - obj["height"] / 2) > 0.01):
            invalid.append(name)
    return {"outcome": "INVALID_START" if static or contacts or invalid else "VERIFIED",
            "static_hits": static, "object_hits": contacts, "invalid_objects": invalid}


@contextmanager
def capture_reasons(env, reasons):
    original = env.plan_pick_place

    def record(*args, **kwargs):
        plan = original(*args, **kwargs)
        reasons[plan["grasp_id"]] = plan["reason"]
        return plan

    env.plan_pick_place = record
    try:
        yield
    finally:
        del env.plan_pick_place


def run_sequence(root, pose, steps, store, seed=0, *, audit=True, capture_state=False):
    env = build_env(root, pose)
    events = []
    if audit:
        with observe_execution(env, teacher().A.env()["TS"], events):
            result = _sequence(env, root, steps, store, seed)
        result["contact_audit"] = events
        if result["y"]:
            result.update(assurance(events))
    else:
        result = _sequence(env, root, steps, store, seed)
    if capture_state:
        result["final_state_bits"] = {
            key: getattr(env.data, key).astype("<f8").tobytes().hex()
            for key in ("qpos", "qvel")
        }
    return result


def _sequence(env, root, steps, store, seed):
    """Execute perm3d.seq semantics with a fresh posed environment."""
    A = teacher().A
    objs, cells, goal = root["objects"], root["initial_cells"], root["goal"]
    A.bc.check_sequence(steps)
    A.settle(env, cells)
    info, witnesses = [], []
    for index, (obj, dest) in enumerate(list(steps) + [("t0", goal)]):
        before = {name: env.cell_of(name) for name in env.obj_index if name != obj}
        reasons = {}
        with capture_reasons(env, reasons):
            plan, query = A.query(env, obj, dest, seed=seed)
        step = {"object": obj, "dest": list(dest), **query, "raw_grasp_reasons": reasons}
        failure = None
        if plan is None:
            failure = A.label(None, query)
        else:
            witnesses.append(A.witness(store, plan))
            try:
                env.run_plan(plan)
            except A.env()["TS"].GraspFailed as err:
                failure = A.bc.binary(False, f"GRASP_FAILED:{str(err)[:80]}", "OTHER_FAILURE")
            if failure is None:
                height = next(x["height"] for x in objs if x["id"] == obj)
                z = env.obj_pos(obj)[2] - env.table_z - height / 2
                moved = sorted(name for name in before if env.cell_of(name) != before[name])
                step.update(pushed=plan.get("pushed", []), end_cell=env.cell_of(obj), z_err=float(z))
                if env.cell_of(obj) != tuple(dest) or abs(z) > 0.01 or moved:
                    failure = A.bc.binary(False, f"EXECUTION_NOT_VERIFIED:end={env.cell_of(obj)} z_err={z:.3f} displaced={moved}", "OTHER_FAILURE")
        info.append({**step, "ok": failure is None})
        if failure is not None:
            return {**failure, "failed_step": index if obj != "t0" else "target", "sequence": steps,
                    "n_actions": len(steps) + 1, "steps": info, "witnesses": witnesses}
    return A.bc.binary(True, "executed", failed_step=None, sequence=steps, n_actions=len(steps) + 1,
                       steps=info, witnesses=witnesses,
                       final_cells={name: list(env.cell_of(name)) for name in env.obj_index})


def direct(root, pose, store, seed):
    result = run_sequence(root, pose, [], store, seed)
    env = build_env(root, pose)
    A = teacher().A
    A.settle(env, root["initial_cells"])
    obj = env.obj_id("t0")
    env.objects[obj]["pos"] = env.obj_pos(obj)
    q0 = env.q_now()
    result["all_grasps"] = [
        {"grasp_id": grasp["id"], "azimuth": grasp["azimuth_deg"],
         "height": grasp["grasp_level"], "feasible": plan["feasible"], "reason": plan["reason"]}
        for grasp in A.env()["TS"].grasp_poses(env.objects[obj], env.table_z)
        for plan in [env.plan_pick_place("t0", tuple(root["goal"]), grasp, q_start=q0, seed=seed)]
    ]
    if len({entry["grasp_id"] for entry in result["all_grasps"]}) != 32:
        raise RuntimeError("Expected the full 32-grasp domain")
    return result


def teach(root, pose, store, seed=0):
    from contextlib import ExitStack
    from ..scene_adapter import teacher_at
    from run_shelf66_full import scene_of

    with teacher_at(pose) as A:
        before = A.POOL_CAP
        A.POOL_CAP = pool_cap(root)
        query = A.query
        if seed:
            A.query = lambda env, obj, dest: query(env, obj, dest, seed=seed)
        events = []
        with ExitStack() as instruments:
            build = A.build

            def audited_build(objects, cells):
                env = build(objects, cells)
                instruments.enter_context(observe_execution(env, A.env()["TS"], events))
                return env

            A.build = audited_build
            try:
                result = A.teach(scene_of(root), store, root["ids"]["root_id"])
                # Each B witness has one run_plan audit. Written B sequences form the
                # execution suffix after any earlier, unrecorded search attempts.
                end = len(events)
                for label in reversed(result["labels"]["B"]):
                    count = len(label["witnesses"])
                    moves = events[end - count:end]
                    end -= count
                    expected = [(s["object"], tuple(s["dest"]), s["grasp_id"])
                                for s in label["steps"] if "grasp_id" in s]
                    observed = [(m["object"], tuple(m["dest"]), m["grasp_id"]) for m in moves]
                    if observed != expected:
                        raise RuntimeError("T4 contact audit does not align with B witness steps")
                    if label["y"]:
                        label.update(assurance(moves))
                return {**result, "contact_audit": events}
            finally:
                A.build = build
                A.query = query
                A.POOL_CAP = before
