"""One plan evaluation through the unchanged `rimor_xy.evaluate`, with read-only counters.

`run_trial` is the only way hv code scores a plan. It performs the P3 sequence exactly: IK sampler
parameters set, start check, then `evaluate` (X = relocations + connector, Y = target from q_ref at
the planned endpoint). Instrumentation and the optional grasp order patch module or class attributes
through `patched`, which always restores them; `guard` restores them again after an interruption.
"""

from collections import Counter
from contextlib import contextmanager, nullcontext
from hashlib import sha256
import os
from pathlib import Path
import signal
import time

from .. import ik
from ..p3.calibrate import placement_m
from ..p3.sweep import classify_row, grasp_summary, v34_outcome
from .bank import query_view
from .config import normal_sequence, plan_hash, tagged

NO_FIELD = object()
READY_TOL = 1e-6

# ---------------------------------------------------------------------------- patching


@contextmanager
def patched(owner, name, value):
    """Set an attribute on a module or class; restore the previous own attribute on exit."""
    before = vars(owner).get(name, NO_FIELD)
    setattr(owner, name, value)
    try:
        yield
    finally:
        _restore(owner, name, before)


def _restore(owner, name, before):
    if before is NO_FIELD:
        if name in vars(owner):
            delattr(owner, name)
    elif vars(owner).get(name, NO_FIELD) is not before:
        setattr(owner, name, before)


def hook_points():
    """Every (owner, attribute) hv code may patch during a trial."""
    from .. import scene_adapter
    from ..p2 import rimor_xy

    api, scene, env = scene_adapter.A, scene_adapter.S, scene_adapter.PoseEnv
    return [(api, "query"), (api, "build"), (scene, "grasp_poses"), (scene.RRTConnect, "plan"),
            (env, "plan_pick_place"), (env, "_ik_candidates"), (rimor_xy, "build_env")]


@contextmanager
def guard(points=None):
    """Snapshot hook points, IK parameters and SIGALRM; put them back however the block ends."""
    points = hook_points() if points is None else points
    saved = [(owner, name, vars(owner).get(name, NO_FIELD)) for owner, name in points]
    params, text = ik._current, os.environ.get(ik.ENV)
    alarm = signal.getsignal(signal.SIGALRM)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, alarm)
        for owner, name, before in saved:
            _restore(owner, name, before)
        ik._current = params
        if text is None:
            os.environ.pop(ik.ENV, None)
        else:
            os.environ[ik.ENV] = text

# ---------------------------------------------------------------------------- grasp order


def order_key(seed, name, grasp_id):
    return tagged("grasp-order", int(seed), name, int(grasp_id))


def permute(grasps, seed, name):
    """The same grasp dictionaries, IDs unchanged, in an order fixed by (seed, object name)."""
    return sorted(grasps, key=lambda g: order_key(seed, name, g["id"]))


@contextmanager
def grasp_order(seed, used=None):
    """Reorder the teacher's `grasp_poses` output (seed None = untouched source order)."""
    if seed is None:
        yield
        return
    from .. import scene_adapter

    scene = scene_adapter.S
    source = scene.grasp_poses

    def reordered(obj, table_z, *args, **kwargs):
        grasps = source(obj, table_z, *args, **kwargs)
        result = permute(grasps, seed, obj["name"])
        if used is not None:
            used[obj["name"]] = [g["id"] for g in result]
        return result

    with patched(scene, "grasp_poses", reordered):
        yield

# ---------------------------------------------------------------------------- counters


@contextmanager
def instrument(stats):
    """Count teacher queries, grasp plans, IK pose solves and RRT calls without changing results.

    ``stats["queries"]`` gets one entry per teacher query, with the counter increments made inside
    it, so an RRT iteration cap is visible even when the first recorded reason was another one, and
    with the planning CPU and wall time of that query (execution is not included).
    """
    from .. import scene_adapter

    api, scene, env = scene_adapter.A, scene_adapter.S, scene_adapter.PoseEnv
    total = stats.setdefault("total", Counter())
    queries = stats.setdefault("queries", [])
    query, plan = api.query, scene.RRTConnect.plan
    pick, candidates = env.plan_pick_place, env._ik_candidates

    def counted_query(e, name, dst, *args, **kwargs):
        before = Counter(total)
        entry = {"object": name, "complete": False, **readiness(e)}
        queries.append(entry)
        total["queries"] += 1
        cpu, wall = time.process_time(), time.monotonic()
        try:
            result = query(e, name, dst, *args, **kwargs)
            entry["complete"] = True
            entry["planned"] = result[0] is not None
            return result
        finally:
            entry.update({k: v - before[k] for k, v in total.items() if v != before[k]})
            entry.update(cpu_s=time.process_time() - cpu, wall_s=time.monotonic() - wall)

    def counted_plan(self, start, goal):
        kind = "rrt_free" if len(self.lo) == 7 else "rrt_carry"
        total[kind] += 1
        path = plan(self, start, goal)
        if path is None:
            total[kind + "_cap"] += 1
        elif not self.stats.get("direct"):
            total[kind + "_sampled"] += 1
        return path

    def counted_pick(self, *args, **kwargs):
        total["grasp_plans"] += 1
        return pick(self, *args, **kwargs)

    def counted_candidates(self, p, R, q_prefer, limit):
        size = len(self._ikc)
        result = candidates(self, p, R, q_prefer, limit)
        if len(self._ikc) != size:
            total["ik_poses"] += 1
            total["ik_solutions"] += len(result)
            total["ik_pose_limit_reached"] += len(result) >= limit
        return result

    with patched(api, "query", counted_query), patched(scene.RRTConnect, "plan", counted_plan), \
            patched(env, "plan_pick_place", counted_pick), \
            patched(env, "_ik_candidates", counted_candidates):
        yield stats


def modified_check(name):
    """Labelled modified checks owned by hv.geometry; ``+`` joins names in alphabetical order.

    None imports and patches nothing. The whole name goes to one `geometry.modified(name)` call."""
    if name is None:
        return nullcontext()
    names = name.split("+")
    if names != sorted(set(names)) or not all(names):
        raise ValueError(f"Modified checks must be distinct and alphabetical: {name!r}")
    from . import geometry

    return geometry.modified(name)


def readiness(env):
    """The planner's own at_ready test (plan_pick_place): max |q - q_ready| < 1e-6 rad."""
    deviation = float(abs(env.q_now() - env.q_ready).max())
    return {"at_ready": deviation < READY_TOL, "ready_dev_rad": deviation}

# ---------------------------------------------------------------------------- one trial


def first_and_target(queries, xy):
    """Readiness at the first executed action and at the Y query (None if it was not reached)."""
    keep = ("at_ready", "ready_dev_rad")
    target = queries[-1] if xy["y"]["steps"] else None
    return {name: query and {k: query[k] for k in keep}
            for name, query in (("first_action", queries[0] if queries else None), ("y_query", target))}


def failure_class(result, queries):
    """How a failed trial failed, without claiming infeasibility.

    ADMIN_WALL; EXECUTION (a plan was found and run); NO_START_QUERY (connector); otherwise a finite
    grasp list was exhausted, separated by whether any RRT call inside that query hit its cap.
    """
    if result["outcome"] in ("X_FAIL", "Y_FAIL"):
        detail = result["x_fail" if result["outcome"] == "X_FAIL" else "y_fail"]
        if detail["phase"] == "connector":
            return "CONNECTOR"
        index = -1 if result["outcome"] == "Y_FAIL" else int(detail["step"])
        query = queries[index]
        if query["planned"]:
            return "EXECUTION"
        cap = query.get("rrt_free_cap", 0) + query.get("rrt_carry_cap", 0)
        return "RRT_CAP_REACHED" if cap else "CANDIDATES_EXHAUSTED"
    if result["outcome"] == "UNKNOWN":
        return "ADMIN_WALL" if "ADMIN_WALL" in result.get("unknown_reason", "") else "UNKNOWN"
    return None


def run_trial(root, scene_hash, sequence, h_cm, ik_params, rrt_seed, order, store, modified=None,
              stats=None):
    """Score one plan at one height. ``root`` may be a full root; only its query view is used.
    ``stats`` may be passed in to keep the counters of a trial that gets interrupted."""
    from ..p2.rimor_xy import evaluate
    from ..p2.teacher import build_env, check_start

    view, sequence = query_view(root), normal_sequence(sequence)
    pose = placement_m((0.0, float(h_cm)))
    kind = "REPAIR" if sequence else "NOOP"
    stats, used, xy = {} if stats is None else stats, {}, None
    with ik.sampler(**ik_params), modified_check(modified), grasp_order(order, used), \
            instrument(stats):
        env = build_env(view, pose)
        actual = {**env.ik_params, "env_branches": env.n_branches}
        start = check_start(view, env)
        if start["outcome"] != "INVALID_START":
            xy = evaluate(view, {"root_id": view["ids"]["root_id"], "label": scene_hash[:12],
                                 "decision": kind, "sequence": sequence}, pose, int(rrt_seed),
                          Path(store))
    result = {"decision": kind, "start": start, "pose_m": list(pose), "ik_actual": actual,
              "grasp_order_used": used or None, "plan_hash": plan_hash(sequence),
              "x_bit": None, "y_bit": None, "max_penetration_mm": None, "xy": xy,
              "counters": {"total": dict(stats["total"]), "queries": stats["queries"]},
              **classify_row(start, kind, xy or {})}
    if xy is not None:
        result.update(
            x_bit=xy["x"]["x"], y_bit=xy["y"]["y"], xy_status=xy["xy_status"],
            v34_outcome=v34_outcome(xy["x"]["x"], xy["y"]["y"]),
            grasps=grasp_summary("x", xy["x"]["steps"]) + grasp_summary("y", xy["y"]["steps"]),
            max_penetration_mm=xy.get("max_penetration_mm"))
        result["ready"] = first_and_target(stats["queries"], xy)
        result["failure_class"] = failure_class(result, stats["queries"])
    return result


def run(job, root, ctx):
    result = run_trial(root, job["scene_hash"], job["sequence"], job["h_cm"], job["ik"],
                       job["rrt_seed"], job["grasp_order"], ctx["store"], job["modified"])
    if result["plan_hash"] != job["plan_hash"]:
        raise RuntimeError("Plan hash differs from the job")
    return result


def record_hash(xy):
    """SHA-256 of a rimor_xy record without its timing fields."""
    from ..p2.protocol import canonical

    return sha256(canonical(strip_timing(xy)).encode()).hexdigest()


def strip_timing(value, fields=("wall_s", "cpu_s", "peak_rss_kib")):
    if isinstance(value, dict):
        return {k: strip_timing(v, fields) for k, v in value.items() if k not in fields}
    if isinstance(value, (list, tuple)):
        return [strip_timing(v, fields) for v in value]
    return value
