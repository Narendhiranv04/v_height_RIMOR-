"""Experiment E: plan and execute the target from the state X + connector actually reached.

`evaluate` is run unchanged and its X environment is kept. That environment is therefore exactly the
state after the relocations and the connector, and its reset-protocol Y result is the reference. The
target is then queried and executed in the kept environment with the same `execute_step` (same grasp
query, contact audit, displacement and goal checks). `reset` and `teleport` are disabled meanwhile.

The planner drops a grasp's other IK branches after an "out of reach" error only while the arm is at
q_ready to 1e-6 rad. That holds after a reset but not after a connector, so the reset-based Y is also
run once with the `all_branches` modified check as the like-for-like comparison (PA5; labelled).
"""

from contextlib import contextmanager
from pathlib import Path

from .. import ik
from ..p3.calibrate import placement_m
from ..p3.sweep import classify_row
from .bank import query_view
from .config import VERIFIED, normal_sequence, plan_hash
from .trial import instrument, modified_check, patched, readiness, record_hash

ALL_BRANCHES = "all_branches"

# ---------------------------------------------------------------------------- state


def state(env):
    """Object poses, arm and gripper joints of a live environment."""
    import numpy as np

    objects = {}
    for item, address in zip(env.objects, env.obj_qadr):
        pose = np.array(env.data.qpos[address:address + 7], float)
        objects[item["name"]] = {"pos": pose[:3].tolist(), "quat": pose[3:].tolist()}
    return {"objects": objects, "q": env.q_now().tolist(),
            "gripper": np.array(env.data.qpos[env.grip_qadr], float).tolist(),
            "max_speed": float(np.max(np.abs(env.data.qvel)))}


def drift(reached, reference):
    """Per object: planar and vertical offset (mm) and rotation (deg) between two states."""
    import numpy as np

    out = {}
    for name, a in reached["objects"].items():
        b = reference["objects"][name]
        delta = np.subtract(a["pos"], b["pos"])
        cosine = min(1.0, abs(float(np.dot(a["quat"], b["quat"]))))
        out[name] = {"xy_mm": float(1000 * np.linalg.norm(delta[:2])), "z_mm": float(1000 * delta[2]),
                     "rotation_deg": float(np.degrees(2 * np.arccos(cosine)))}
    return out


@contextmanager
def no_reset(env):
    """Make any rebuild-like call on this environment an error while the block runs."""
    def refuse(*_, **__):
        raise AssertionError("Continuous replay must not reset or teleport")

    names = ("reset", "reset_all", "teleport")
    for name in names:
        setattr(env, name, refuse)
    try:
        yield
    finally:
        for name in names:
            delattr(env, name)

# ---------------------------------------------------------------------------- classification


def x_stage(x):
    """Stage at which X stopped, or None when relocations and connector both passed."""
    return None if x["x"] == 1 else "X:" + str(x["phase"])


def y_stage(step, root_goal):
    """Stage of a target step: PLAN, GRASP, DISPLACEMENT, GOAL, or None if it passed."""
    if step["ok"]:
        return None
    if step["status"].startswith("GRASP_FAILED"):
        return "Y:GRASP"
    if step["status"] == "EXECUTION_NOT_VERIFIED":
        return "Y:DISPLACEMENT" if step.get("displaced") and tuple(step["end_cell"] or ()) == tuple(
            root_goal) and abs(step["z_err"]) <= 0.01 else "Y:GOAL"
    return "Y:PLAN"


def same_grasp(a, b):
    """Whether two target queries chose one grasp ID; None unless both chose one."""
    first, second = a.get("target_grasp"), b.get("target_grasp")
    return None if first is None or second is None else first == second


def compare(reset, continuous):
    """Agreement of two outcomes, with the stage that broke it."""
    a, b = reset["outcome"], continuous["outcome"]
    if a == b:
        return {"agree": True, "agree_verified": True, "mismatch_stage": None}
    stage = continuous["stage"] or reset["stage"] or "CONTACT"
    return {"agree": False, "agree_verified": (a in VERIFIED) == (b in VERIFIED),
            "mismatch_stage": stage}

def branch_comparison(view, pose, sequence, seed, store_path):
    """Reset-based Y with every kept IK branch tried (modified check, never a primary outcome)."""
    from ..p2 import rimor_xy
    from ..scene_adapter import A

    stats = {}
    with modified_check(ALL_BRANCHES), instrument(stats):
        y = rimor_xy.run_phase(view, pose, sequence, A.bc.Store(store_path), seed, "y")
    step = y["steps"][-1] if y["steps"] else {}
    return {"modified": ALL_BRANCHES, "y_bit": y["y"], "target_grasp": step.get("grasp_id"),
            "stage": y_stage(step, view["goal"]) if step else "Y:NONE", "y": y,
            "ready": {k: stats["queries"][-1][k] for k in ("at_ready", "ready_dev_rad")}
            if stats["queries"] else None}

# ---------------------------------------------------------------------------- run


def run(job, root, ctx):
    from ..p2 import rimor_xy
    from ..p2.contact import assurance, observe_execution
    from ..p2.run import normalized
    from ..p2.teacher import build_env, check_start
    from ..scene_adapter import A, S

    view, sequence = query_view(root), normal_sequence(job["sequence"])
    if plan_hash(sequence) != job["plan_hash"]:
        raise RuntimeError("Plan hash differs from the job")
    pose, kind = placement_m((0.0, float(job["h_cm"]))), "REPAIR" if sequence else "NOOP"
    goal, seed, kept = tuple(view["goal"]), int(job["rrt_seed"]), []

    def keep(*args):
        kept.append(build_env(*args))
        return kept[-1]

    with ik.sampler(**job["ik"]) as params:
        start = check_start(view, build_env(view, pose))
        if start["outcome"] == "INVALID_START":
            return {"outcome": "INVALID_START", "start": start}
        with patched(rimor_xy, "build_env", keep):
            xy = rimor_xy.evaluate(view, {"root_id": view["ids"]["root_id"], "decision": kind,
                                          "label": job["scene_hash"][:12], "sequence": sequence},
                                   pose, seed, Path(ctx["store"]))
        reset_row = classify_row(start, kind, xy)
        y_steps = xy["y"]["steps"]
        reset = {"outcome": reset_row["outcome"],
                 "stage": x_stage(xy["x"]) or (y_stage(y_steps[-1], goal) if y_steps else "Y:NONE"),
                 "y_bit": xy["y"]["y"], "target_grasp": y_steps[-1].get("grasp_id") if y_steps else None}
        env = kept[0]  # the X environment, untouched since the connector finished
        reference = build_env(view, pose)
        A.settle(reference, rimor_xy.endpoint(view, sequence))
        reached, settled = state(env), state(reference)
        result = {"start": start, "ik_actual": params, "pose_m": list(pose), "xy": xy,
                  "xy_sha256": record_hash(xy), "reset": reset,
                  "drift": drift(reached, settled),
                  "arm_error_rad": max(abs(a - b) for a, b in zip(reached["q"], env.q_ready)),
                  "reset_arm_error_rad": max(abs(a - b) for a, b in zip(settled["q"], env.q_ready)),
                  "gripper_error_rad": max(abs(a - b) for a, b in zip(reached["gripper"],
                                                                      settled["gripper"])),
                  "residual_speed": reached["max_speed"], "ready": readiness(env),
                  "reset_ready": readiness(reference),
                  "reset_all_branches": branch_comparison(view, pose, sequence, seed, ctx["store"])}
        stage = x_stage(xy["x"])
        if stage:
            continuous = {"outcome": reset_row["outcome"], "stage": stage, "y_bit": None, "step": None}
        else:
            events, witnesses, data = [], [], env.data
            before = {name: env.obj_pos(name).copy() for name in env.obj_index if name != "t0"}
            store = A.bc.Store(ctx["store"])
            with no_reset(env), observe_execution(env, S, events):
                step = rimor_xy.execute_step(env, A, S, {**view, "store": store}, "t0", goal, seed,
                                             witnesses, target=True)
            if env.data is not data or len(kept) != 2:
                raise RuntimeError("Continuous replay did not stay in the X environment")
            moved = {name: float(1000 * sum((env.obj_pos(name) - p) ** 2) ** 0.5)
                     for name, p in before.items()}
            audit = assurance(xy["x"]["contact_audit"] + events)
            continuous = {"outcome": audit["assurance"] if step["ok"] else "Y_FAIL",
                          "stage": y_stage(step, goal), "y_bit": int(step["ok"]), "step": step,
                          "contact_audit": events, "witnesses": witnesses,
                          "max_penetration_mm": audit["max_penetration_mm"] if step["ok"] else None,
                          "others_moved_mm": moved, "target_grasp": step.get("grasp_id")}
    same = same_grasp(continuous, reset)
    return normalized({**result, "continuous": continuous, "outcome": continuous["outcome"],
                       "x_bit": xy["x"]["x"], "y_bit": continuous["y_bit"],
                       "same_target_grasp": same,
                       "same_target_grasp_all_branches": same_grasp(
                           continuous, result["reset_all_branches"]),
                       "agree_y_all_branches": None if continuous["y_bit"] is None else
                       continuous["y_bit"] == result["reset_all_branches"]["y_bit"],
                       **compare(reset, continuous)})
