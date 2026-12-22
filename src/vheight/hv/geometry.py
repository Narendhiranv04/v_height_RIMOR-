"""Grasp-geometry diagnostics: experiment B of protocol ``rimor-height-v1``.

``run(job, root, ctx)`` evaluates all 32 grasps of one probe without early stop. For every grasp and
every kept IK solution ("branch") it records each planning stage in the teacher's own order

    IK starts -> kept solutions -> approach chain -> free move to hover -> lift -> carry route
    -> carry chain -> lower -> retreat   (-> executed transfer -> connector, on request)

The planner is not changed. The trace calls the environment's own ``ik``, ``plan_free_move`` and
``plan_carry_xy``; only the two loops that hide their reasons (``ik_candidates`` and ``chain``) are
mirrored. ``source_verdict`` then applies ``plan_pick_place``'s stopping rules to the trace, and
``verify`` compares that verdict, reason, branch and joint path with the unmodified method.

One trace serves several IK budgets: they share ``ik_seed`` and differ only in the number of random
starts and kept solutions, so the smaller budget's starts are a prefix of the larger one's.

A plan or a planned endpoint is not an executed transfer. No failure here is an infeasibility proof.
MuJoCo is imported lazily; module import is safe without it.
"""

import argparse
from collections import Counter
from contextlib import contextmanager
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import time

PROBES = ("target_isolated", "target_original_clutter", "target_planned_endpoint", "first_relocation")
RECONSTRUCTED = "reconstructed_relocation"
MODIFIED = ("all_branches", "ceiling_relaxed", "finger_preshape_static")
STAGES = ("ik", "approach", "free_move", "lift", "carry_route", "carry", "lower", "retreat")
TRACED = (None, "ceiling_relaxed", "finger_preshape_static")      # geometry checks that need their own trace
N_GRASPS = 32
PARTS = {"base": "cabinet_base", "ceiling": "real_ceiling", "floor": "world_floor"}  # others keep their name
SLAB = "arm_ceiling"
# SHA-256 (first 16) of the dedented teacher methods that are patched or mirrored here.
PINNED = {
    "_build_static_ck": "3838c3672fbf1987", "_static_hits": "8a39b171cd4ce033",
    "_object_hits": "d47c2dd43cdfefaf", "ik": "c4c83ae9522dbc49", "pose_error": "fb07acdcbe971852",
    "ik_candidates": "e52335e03d011da5", "chain": "1ad40f81fb6679dd", "plan_carry_xy": "e42fab848279783e",
    "plan_free_move": "51794298803807d5", "_plan_approach": "c037ffd19873fcf6",
    "_plan_carry": "0a5a78ef6eb59f92", "_plan_retreat": "e6d0e78ecbdf09fc",
    "plan_pick_place": "579e380287e5304c", "_colliding": "65b991fe20f1e9f0", "rrt_plan": "e487b22287677958",
}
BRANCH_STOP = ('if isinstance(err, ReachError) or ("out of reach" in str(err) and at_ready):',
               "if isinstance(err, ReachError):", 1)
SLAB_RULE = 'if NO_OVERPASS and ARM_CEILING and self.scene["name"] == "confined":'
PHYSICAL = ("base", "floor_board", "back_wall", "ceiling", "front_step")


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def rounded(value, digits=6):
    return None if value is None else round(float(value), digits)


# ------------------------------------------------------------------ labelled changes of the checker


def _adapter():
    from .. import scene_adapter
    return scene_adapter


def source_methods():
    S = _adapter().S
    env, checker, rrt = S.XArm7TableEnv, S.MujocoCollisionChecker, S.RRTConnect.__mro__[1]
    names = ("_build_static_ck", "_static_hits", "_object_hits", "ik", "pose_error", "ik_candidates", "chain",
             "plan_carry_xy", "plan_free_move", "_plan_approach", "_plan_carry", "_plan_retreat", "plan_pick_place")
    return {**{name: getattr(env, name) for name in names}, "_colliding": checker._colliding, "rrt_plan": rrt.plan}


def check_pinned(names=None):
    """Refuse to patch or mirror teacher methods whose source text is not the pinned text."""
    import inspect
    from textwrap import dedent
    methods = source_methods()
    for name in names or methods:
        text = dedent(inspect.getsource(methods[name]))
        if sha256(text.encode()).hexdigest()[:16] != PINNED[name]:
            raise RuntimeError(f"Pinned source text changed: {name}")


@contextmanager
def _patched(name, value):
    cls = _adapter().PoseEnv
    missing = object()
    before = cls.__dict__.get(name, missing)
    setattr(cls, name, value)
    try:
        yield
    finally:
        if before is missing:
            delattr(cls, name)
        else:
            setattr(cls, name, before)


def _static_builder(change):
    """Patch PoseEnv._build_static_ck by ``change(env, build)``; ``build()`` calls the current one."""
    from functools import wraps
    current = _adapter().PoseEnv.__dict__["_build_static_ck"]

    @wraps(current)
    def build(env):
        return change(env, lambda: current(env))

    return _patched("_build_static_ck", build)


def _without_slab(env, build):
    import inspect
    # The adapter's private namespace of this one method, not the teacher module.
    space = inspect.unwrap(_adapter().PoseEnv.__dict__["_build_static_ck"]).__globals__
    before = space["ARM_CEILING"]
    space["ARM_CEILING"] = False
    try:
        return build()
    finally:
        space["ARM_CEILING"] = before


def _all_branches():
    """plan_pick_place without the at_ready stop, always derived from the pinned text."""
    import inspect
    from textwrap import dedent
    from ..ik import edit
    S = _adapter().S
    space = {}
    text = edit(dedent(inspect.getsource(S.XArm7TableEnv.plan_pick_place)), (BRANCH_STOP,))
    exec(compile(text, "<all_branches: plan_pick_place>", "exec"), vars(S).copy(), space)
    return space["plan_pick_place"]


def parse_modified(name):
    names = tuple(name.split("+")) if name else ()
    if len(set(names)) != len(names) or set(names) - set(MODIFIED):
        raise ValueError(f"Unknown modified check: {name}")
    return tuple(sorted(names))


_active = []


def active():
    """Names of the modified checks in force."""
    return tuple(sorted({name for names in _active for name in names}))


@contextmanager
def modified(name=None):
    """Plan under a labelled modified check: one name, or names joined by ``+``.

    Build AND use the environments inside the block. ``None`` changes nothing.

    ``all_branches``: an "out of reach" error no longer ends a grasp when the arm is at the ready
    pose, so every kept IK branch is tried. The ReachError stop stays.
    ``ceiling_relaxed``: the planner-only slab ``arm_ceiling`` is not built. The real ceiling, the
    structure and self margins, object margins and no-overpass columns are unchanged.
    ``finger_preshape_static``: the static check puts the fingers at the commanded pre-shape, as the
    object check already does, instead of the compiled default.
    """
    from contextlib import ExitStack
    names = parse_modified(name)
    if names:
        check_pinned(("plan_pick_place", "_build_static_ck", "_static_hits", "_colliding"))
        S = _adapter().S
        _, text = _adapter().method_text("_build_static_ck")
        if text.count(SLAB_RULE) != 1 or not (S.NO_OVERPASS and S.ARM_CEILING):
            raise RuntimeError("Pinned slab rule changed")
    with ExitStack() as patches:
        if "all_branches" in names:
            patches.enter_context(_patched("plan_pick_place", _all_branches()))
        if "ceiling_relaxed" in names:
            patches.enter_context(_static_builder(_without_slab))
        if "finger_preshape_static" in names:
            patches.enter_context(_static_builder(_preshape_static))
        _active.append(names)
        try:
            yield name or None
        finally:
            _active.pop()


def finger_addresses(checker):
    S = _adapter().S
    return [checker.m.joint(j).qposadr[0] for j in S.GRIP_JOINTS]


def _preshape_static(env, build):
    checker = build()
    colliding, address = checker._colliding, finger_addresses(checker)
    default = checker.m.qpos0[address].copy()

    def check(q):
        width = env._check_width
        checker.d.qpos[address] = default if width is None else env._finger_q(width)
        return colliding(q)

    checker._colliding = check
    return checker


def virtual_ceiling_of(tallest):
    """Build the static checker as if the tallest object had this height (isolation probes)."""
    def change(env, build):
        objects = env.objects
        env.objects = [*objects, {"height": tallest}]
        try:
            return build()
        finally:
            env.objects = objects

    return _static_builder(change)


def isolated_env(root, name, pose, cell=None):
    """One object alone on the shelf under the ORIGINAL scene's virtual ceiling."""
    from ..p2.diag_isolation import isolated
    from ..p2.teacher import build_env

    sub = isolated(root, name, root["initial_cells"][name] if cell is None else cell)
    with virtual_ceiling_of(max(obj["height"] for obj in root["objects"])):
        return build_env(sub, pose), sub


# ------------------------------------------------------------------------------- exact state reset


class Snapshot:
    """Everything a planning query or an execution can change, restored bit for bit.

    MjData is copied whole: after a physics step the body poses lag the joint positions by one step,
    so ``qpos`` plus ``mj_forward`` would not give back the poses the planner reads.
    """

    ATTRIBUTES = ("table_z", "held", "current", "_focus_i", "_check_width", "last_free")

    def __init__(self, env):
        import copy
        self.data = copy.copy(env.data)
        self.checker_qpos = env.static_ck.d.qpos.copy()
        self.geom_pos = env.model.geom_pos.copy()
        self.q_cmd = env.q_cmd.copy()
        self.positions = [obj["pos"].copy() for obj in env.objects]
        self.values = {key: getattr(env, key) for key in self.ATTRIBUTES}
        self.last_free = dict(env.last_free)
        self.fingerprint = fingerprint(env)

    def restore(self, env):
        import mujoco
        mujoco.mj_copyData(env.data, env.model, self.data)
        env.static_ck.d.qpos[:] = self.checker_qpos
        env.model.geom_pos[:] = self.geom_pos
        env.q_cmd = self.q_cmd.copy()
        for obj, position in zip(env.objects, self.positions):
            obj["pos"] = position.copy()
        for key, value in self.values.items():
            setattr(env, key, value)
        env.last_free = dict(self.last_free)
        env._excuse, env._in_free, env._ikc = set(), False, {}
        env.pushed, env._snap = [], {}
        if fingerprint(env) != self.fingerprint:
            raise RuntimeError("Pre-action state was not restored")


def fingerprint(env):
    """Hash of simulation state, derived poses, controls, columns, object records and caches."""
    data = env.data
    result = sha256()
    for array in (data.qpos, data.qvel, data.act, data.ctrl, data.qacc_warmstart, data.xpos, data.xquat,
                  data.geom_xpos, data.site_xpos, env.model.geom_pos, env.static_ck.d.qpos, env.q_cmd,
                  *(obj["pos"] for obj in env.objects)):
        result.update(array.astype("<f8").tobytes())
    result.update(repr((float(data.time), float(env.table_z), env.held, env._focus_i, env._check_width,
                        sorted(env._excuse), len(env._ikc))).encode())
    return result.hexdigest()


def use_budget(env, params):
    """Give an existing environment the sampler parameters it would have been built with."""
    from .. import ik
    params = ik.validate(params)
    env.ik_params = params
    env.ik_seed, env.ik_random_seeds = params["ik_seed"], params["ik_random_seeds"]
    env.n_branches = params["ik_branches"]
    env._ikc = {}


# ------------------------------------------------------------------------------ geometry read-outs


def static_contacts(env, q):
    """(names as in ``_static_hits``, [[part, robot link, signed distance mm], ...]) at q."""
    S, ck = _adapter().S, env.static_ck
    ck.margin = S.STATIC_MARGIN
    mask = ck._colliding(q)
    if not mask.any():
        return [], []
    names, worst = set(), {}
    contact = ck.d.contact
    for pair, dist in zip(contact.geom[:len(mask)][mask], contact.dist[:len(mask)][mask]):
        a, b = sorted(map(int, pair))
        body = [ck.m.body(ck.m.geom_bodyid[g]).name for g in (a, b)]
        fixed = [k for k, g in enumerate((a, b)) if ck.role[g] == 0]
        if fixed:
            k = fixed[0]
            name = ck.m.geom((a, b)[k]).name or body[k]
            names.add(name)
            key = (PARTS.get(name, name), body[1 - k])
        else:
            names.add("itself")
            key = ("self", "|".join(sorted(body)))
        worst[key] = min(worst.get(key, math.inf), float(dist))
    return sorted(names), [[*key, round(1000 * value, 3)] for key, value in sorted(worst.items())]


def preshape_contacts(env, q, width):
    """Static contacts at q with the fingers at the commanded pre-shape (audit of the source gap)."""
    ck, address = env.static_ck, finger_addresses(env.static_ck)
    before = ck.d.qpos[address].copy()
    ck.d.qpos[address] = env._finger_q(width)
    try:
        return static_contacts(env, q)
    finally:
        ck.d.qpos[address] = before


def clearance(env, q, limit=0.3):
    """Smallest robot distance (mm, capped) to the planner-only slab and to the physical shelf."""
    import mujoco
    ck = env.static_ck
    ck.d.qpos[ck.qadr] = q
    mujoco.mj_kinematics(ck.m, ck.d)
    solid = [g for g in range(ck.m.ngeom) if ck.m.geom_contype[g] or ck.m.geom_conaffinity[g]]
    robot = [g for g in solid if ck.role[g] == 1]
    result = {}
    for label, names in (("slab", (SLAB,)), ("shelf", PHYSICAL)):
        static = [g for g in solid if ck.m.geom(g).name in names]
        result[label] = (round(1000 * min(mujoco.mj_geomDistance(ck.m, ck.d, r, s, limit, None)
                                          for r in robot for s in static), 3) if static else None)
    return result


def limit_slack(env, q):
    import numpy as np
    return float(np.min(np.minimum(q - env.jrange[:, 0], env.jrange[:, 1] - q)))


# --------------------------------------------------------------------------- inverse kinematics


def start_list(env, p, n_random, seed):
    """The start configurations of ``ik_candidates`` in source order."""
    import numpy as np
    starts = [env.q_home, env.q_ready]
    base = math.atan2(p[1], p[0])
    for turn in (0.0, 0.5, -0.5):
        s = env.q_home.copy(); s[0] = base + turn
        starts.append(s)
    rng = np.random.default_rng(seed)
    for _ in range(n_random):
        s = env.q_home.copy(); s[0] = base
        starts.append(s + rng.normal(scale=0.9, size=7))
    return starts


def ik_variant(env, p, R, q0, iters, tol, gain=0.1, rest=None):
    """``env.ik`` with an explicit nullspace gain and rest posture (source: 0.1 and q_home).

    With the source values the result is bit-identical to ``env.ik`` (tested), at about half the
    cost: the cross products are written out, and an exact fixed point ends the loop.
    """
    import mujoco
    import numpy as np
    m, d = env.model, env.ik_data
    lo, hi = env.jrange[:, 0], env.jrange[:, 1]
    q = np.minimum(np.maximum(np.asarray(q0, float), lo), hi)
    if rest is None:
        rest = env.q_home.copy(); rest[0] = math.atan2(p[1], p[0])
    base, eye, damping = env.data.qpos.copy(), np.eye(7), 1e-4 * np.eye(6)
    jp, jr = np.zeros((3, m.nv)), np.zeros((3, m.nv))
    for _ in range(iters):
        d.qpos[:] = base
        d.qpos[env.qadr] = q
        mujoco.mj_kinematics(m, d)
        mujoco.mj_comPos(m, d)
        now = d.site_xmat[env.site_id].reshape(3, 3)
        e_p = p - d.site_xpos[env.site_id]
        cross = np.array([now[1] * R[2] - now[2] * R[1], now[2] * R[0] - now[0] * R[2], now[0] * R[1] - now[1] * R[0]])
        e_r = 0.5 * (cross[:, 0] + cross[:, 1] + cross[:, 2])
        if math.sqrt(e_p.dot(e_p)) < tol and math.sqrt(e_r.dot(e_r)) < tol:
            break
        mujoco.mj_jacSite(m, d, jp, jr, env.site_id)
        J = np.concatenate([jp, jr])[:, env.dadr]
        JJt = J @ J.T + damping
        dq = J.T @ np.linalg.solve(JJt, np.concatenate([e_p, 0.5 * e_r]))
        null = (eye - J.T @ np.linalg.solve(JJt, J)) @ (gain * (rest - q))
        new = np.minimum(np.maximum(q + dq + null, lo), hi)
        if np.array_equal(new, q):
            break
        q = new
    return q


def trace_starts(env, p, R, n_random, seed, width=None):
    """Every start of the largest budget: residuals, joint-limit slack and structure contacts."""
    rows = []
    for index, s in enumerate(start_list(env, p, n_random, seed)):
        q = ik_variant(env, p, R, s, 250, 1e-5)
        ep, er = env.pose_error(q, p, R)
        row = {"start": index, "q": q, "ep_mm": 1000 * float(ep), "er": float(er),
               "slack": limit_slack(env, q), "converged": bool(ep < 1e-3 and er < 1e-2)}
        if row["converged"]:
            row["names"], row["contacts"] = static_contacts(env, q)
            if width is not None:
                row["preshape_hit"] = bool(preshape_contacts(env, q, width)[0])
        rows.append(row)
    return rows


def kept_starts(rows, budget, q_prefer):
    """Indices ``ik_candidates`` would keep under this budget, in its returned order, and starts used."""
    import numpy as np
    from ..ik import DETERMINISTIC_SEEDS
    kept, used = [], 0
    for row in rows[:DETERMINISTIC_SEEDS + budget["ik_random_seeds"]]:
        used += 1
        if (row["converged"] and not row["names"]
                and all(np.linalg.norm(row["q"] - rows[k]["q"]) > 0.05 for k in kept)):
            kept.append(row["start"])
            if len(kept) >= budget["ik_limit"]:
                break
    return sorted(kept, key=lambda k: np.linalg.norm(rows[k]["q"] - q_prefer))[:budget["ik_limit"]], used


def ik_control(env, p, R, rows, n=4):
    """Controlled check when no start converged: polish the best residues without the posture pull."""
    best = sorted(rows, key=lambda r: r["ep_mm"] / 1000 + 0.1 * r["er"])[:n]
    for row in best:
        q = ik_variant(env, p, R, row["q"], 250, 1e-5, gain=0.0)
        ep, er = env.pose_error(q, p, R)
        if ep < 1e-3 and er < 1e-2:
            return {"converges_without_pull": True, "start": row["start"], "contacts": static_contacts(env, q)[1]}
    return {"converges_without_pull": False, "tried": len(best)}


# ------------------------------------------------------------------------------- straight segments


def trace_chain(env, q0, p0, points, R, step=0.005, solve=None):
    """``env.chain`` with the failing waypoint, residuals, geometry pairs and slack kept.

    Returns (joint path so far, record). ``record["reason"]`` is the source's exception text or "".
    """
    import numpy as np
    solve = solve or (lambda p, q: ik_variant(env, p, R, q, 60, 2e-4))
    pts = _adapter().S.densify([np.asarray(p0, float)] + [np.asarray(p, float) for p in points], step)
    q = np.asarray(q0, float).copy()
    path, slack = [q.copy()], limit_slack(env, q)

    def fail(kind, reason, at, **detail):
        return path, {"ok": False, "kind": kind, "reason": reason, "waypoint": at, "of": len(pts) - 1,
                      "slack": rounded(slack, 5), **detail}

    for k, p in enumerate(pts[1:], 1):
        new = solve(p, q)
        ep, er = env.pose_error(new, p, R)
        slack = min(slack, limit_slack(env, new))
        where = np.round(p, 3)
        if ep > 2e-3 or er > 2e-2:
            return fail("ik_residual", f"out of reach at {where}", k, ep_mm=rounded(1000 * ep, 3),
                        er=rounded(er, 4), slack_at=rounded(limit_slack(env, new), 5))
        names, contacts = static_contacts(env, new)
        if names:
            return fail("structure", f"the arm / hand would hit the {', '.join(names)} near {where}", k,
                        contacts=contacts)
        objects = env._object_hits(new)
        if objects:
            return fail("object", f"the arm / hand would hit {', '.join(objects)} near {where}", k,
                        objects=sorted(set(objects)))
        jump = float(np.max(np.abs(new - q)))
        if jump > 0.12:
            return fail("ik_jump", f"IK jumps branch near {where}", k, jump=rounded(jump, 4))
        q = new
        path.append(q)
    return path, {"ok": True, "waypoints": len(pts) - 1, "slack": rounded(slack, 5)}


def chain_controls(env, q0, p0, points, R):
    """Repeat a failed segment from the same configuration under other continuations, same checks.

    A variant that completes shows that the failure was solver behaviour. If none does, the cause
    stays unresolved: other continuations or another start of the segment were not excluded.
    """
    import numpy as np
    start = np.asarray(q0, float)
    variants = {
        "no_pull": (0.005, lambda p, q: ik_variant(env, p, R, q, 60, 2e-4, gain=0.0)),
        "hold_start": (0.005, lambda p, q: ik_variant(env, p, R, q, 60, 2e-4, rest=start)),
        "fine_step": (0.001, None),
    }
    result = {}
    for name, (step, solve) in variants.items():
        _, record = trace_chain(env, q0, p0, points, R, step=step, solve=solve)
        result[name] = "completes" if record["ok"] else record["kind"]
    return result


# ------------------------------------------------------------------------------ sampling planners


@contextmanager
def record_rrt(log):
    """Log RRT-Connect statistics of both planner namespaces. Results are unchanged."""
    adapter = _adapter()
    spaces = [vars(adapter.S), adapter.PoseEnv.plan_carry_xy.__globals__]
    originals = [space["RRTConnect"] for space in spaces]

    def recorder(base):
        class Recorded(base):
            def plan(self, *args):
                path = None
                try:
                    path = super().plan(*args)
                    return path
                finally:
                    log.append({"iters": int(self.stats["iters"]), "direct": bool(self.stats["direct"]),
                                "nodes": int(self.stats["nodes"]), "found": path is not None,
                                "cap_reached": path is None and self.stats["iters"] >= self.max_iters})
        return Recorded

    for space, base in zip(spaces, originals):
        space["RRTConnect"] = recorder(base)
    try:
        yield log
    finally:
        for space, base in zip(spaces, originals):
            space["RRTConnect"] = base


def trace_free_move(env, q0, q1, seed, log):
    import numpy as np
    log.clear()
    try:
        path = env.plan_free_move(q0, q1, seed)
    except RuntimeError as error:
        reason, stats = str(error), dict(log[-1])
        record = {"ok": False, "reason": reason, "iters": stats["iters"], "cap_reached": stats["cap_reached"]}
        for end, q in (("start", q0), ("goal", q1)):
            if f"{end} configuration is in collision" in reason:
                record.update(kind=f"endpoint_{end}", contacts=static_contacts(env, q)[1],
                              objects=sorted(set(env._object_hits(q, every=True))),
                              slack=rounded(limit_slack(env, np.asarray(q, float)), 5))
                return None, record
        return None, {**record, "kind": "no_route"}
    stats = log[-1]
    return path, {"ok": True, "iters": stats["iters"], "direct": stats["direct"], "waypoints": len(path)}


def trace_route(env, name, cell, grasp, seed, log):
    """The sideways footprint route. It does not depend on the arm, so once per grasp is enough."""
    S = _adapter().S
    start = grasp["position"][:2]

    def attempt(origin):
        log.clear()
        try:
            return env.plan_carry_xy(name, cell, grasp, seed=seed, start_xy=origin), None
        except (RuntimeError, ValueError) as error:
            return None, error

    route, error = attempt(start)
    stats = dict(log[-1]) if log else {}
    if error is None:
        return route, {"ok": True, "iters": stats["iters"], "direct": stats["direct"], "waypoints": len(route)}
    text = str(error)
    kind = ("goal_occupied" if "is occupied by" in text else "overlap_start" if text.endswith("at the start")
            else "overlap_goal" if text.endswith("at the goal") else "no_route")
    record = {"ok": False, "kind": kind, "reason": text, "reach_error": isinstance(error, S.ReachError)}
    if kind == "no_route":
        record.update(iters=stats["iters"], cap_reached=stats["cap_reached"])
    if kind == "overlap_start":       # the source stops here; also ask whether the goal overlaps
        _, other = attempt(env.cell_xy(cell))
        record["goal_overlaps_too"] = other is not None
    return None, record


# -------------------------------------------------------------------------------------- one branch


def trace_branch(env, name, cell, grasp, q0, q_grasp, seed, route, log):
    """All stages after a kept IK solution, in source order, up to the first failure.

    After a failed free move the later stages, which do not depend on it, are still evaluated and
    reported under ``after_free_move``. They never change ``first_fail``.
    """
    import numpy as np
    S = _adapter().S
    R, axis, pg = grasp["R"], grasp["approach"], grasp["position"]
    stages, segments = {}, []
    result = {"stages": stages, "first_fail": None, "reason": "", "reach_error": False}

    def close(stage, record):
        if result["first_fail"] is None:
            result.update(first_fail=[stage, record["kind"]], reason=record["reason"],
                          reach_error=record.get("reach_error", False))
        else:
            result["after_free_move"] = [stage, record["kind"]]
        return result, None

    def chain(stage, q, origin, points):
        path, record = trace_chain(env, q, origin, points, R)
        if not record["ok"] and record["kind"] in ("ik_residual", "ik_jump", "structure"):
            record["controls"] = chain_controls(env, q, origin, points, R)
        stages[stage] = record
        return path, record

    back, record = chain("approach", q_grasp, pg, [pg - axis * S.PRE_DIST])
    if not record["ok"]:
        return close("approach", record)
    move, stages["free_move"] = trace_free_move(env, q0, back[-1], seed, log)
    if move is None:
        close("free_move", stages["free_move"])
    segments += [move, back[::-1]]
    lift = pg + np.array([0, 0, S.CARRY_LIFT])
    path, record = chain("lift", back[0], pg, [lift])
    if not record["ok"]:
        return close("lift", record)
    segments.append(path)
    xy, stages["carry_route"] = route
    if xy is None:
        return close("carry_route", stages["carry_route"])
    points = [np.array([x, y, lift[2]]) for x, y in xy[1:]]
    path, record = chain("carry", path[-1], lift, points)
    if not record["ok"]:
        return close("carry", record)
    segments.append(path)
    put = np.array([*xy[-1], pg[2]])
    path, record = chain("lower", path[-1], points[-1] if points else lift, [put])
    if not record["ok"]:
        return close("lower", record)
    segments.append(path)
    release = path[-1]
    attempts = []
    for distance in (S.PRE_DIST, 0.11, 0.09, 0.07, 0.05):
        path, record = trace_chain(env, release, put, [put - axis * distance], R)
        if record["ok"]:
            break
        attempts.append([distance, record["kind"]])
    stages["retreat"] = {**record, "distance": distance, "shorter_after": attempts}
    if not record["ok"]:
        return close("retreat", stages["retreat"])
    segments.append(path)
    if result["first_fail"] is not None:
        result["after_free_move"] = None      # everything except the free move works
        return result, None
    result["clearance_put_down_mm"] = clearance(env, release)
    return result, segments


# --------------------------------------------------------------------------- one grasp, all branches


def source_verdict(position, order, branches, n_branches, at_ready):
    """Apply plan_pick_place's branch loop and stopping rules to the trace.

    ``at_ready=False`` gives the ``all_branches`` rule: only a ReachError stops the loop.
    """
    import numpy as np
    first = ""
    for index in range(n_branches):
        if index >= len(order):
            reason, stop = (f"grasp pose {np.round(position, 3)} is out of reach "
                            "(or the arm would hit the structure there)"), False
        else:
            record = branches[order[index]]
            if record["first_fail"] is None:
                return {"feasible": True, "reason": "", "branch": index, "start": order[index]}
            reason, stop = record["reason"], record["reach_error"]
        first = first or reason
        if stop or ("out of reach" in reason and at_ready):
            break
    return {"feasible": False, "reason": first, "branch": None, "start": None}


def furthest(records):
    """The latest first-failing stage over the kept branches (ties: lowest branch)."""
    return max(records, key=lambda r: STAGES.index(r["first_fail"][0]))["first_fail"]


def mechanism(starts, order, branches, budget, used):
    """Why a grasp has no complete plan under one budget. Descriptive, never an infeasibility claim."""
    if not order:
        rows = [r for r in starts[:used] if r["converged"]]
        if not rows:
            return {"class": "ik_not_converged"}
        parts = [sorted({c[0] for c in r["contacts"]}) for r in rows]
        return {"class": "ik_converged_structure_hit", "converged": len(rows),
                "parts": dict(sorted(Counter("+".join(p) for p in parts).items())),
                "slab_only_solution": [SLAB] in parts}
    records = [branches[k] for k in order]
    if any(r["first_fail"] is None for r in records):
        return {"class": "plan_found"}
    stage, kind = furthest(records)
    return {"class": f"{stage}:{kind}",
            "all_branches": dict(sorted(Counter(":".join(r["first_fail"]) for r in records).items()))}


def compact_starts(rows):
    """[converged, position residual mm, rotation residual, joint-limit slack] per start."""
    return [[int(r["converged"]), rounded(r["ep_mm"], 4), rounded(r["er"], 5), rounded(r["slack"], 4)]
            for r in rows]


def converged_solutions(env, rows):
    """Distinct converged configurations (0.05 rad, source rule) with contacts and clearances.

    ``objects`` is information only: the source does not test the grasp pose itself against objects,
    so its merged "out of reach" reason never contains an object hit. Those appear from the first
    approach waypoint on.
    """
    import numpy as np
    distinct = []
    for row in rows:
        if not row["converged"]:
            continue
        same = next((d for d in distinct if np.linalg.norm(d["row"]["q"] - row["q"]) <= 0.05), None)
        if same:
            same["starts"].append(row["start"])
        else:
            distinct.append({"row": row, "starts": [row["start"]]})
    return [{"starts": d["starts"], "contacts": d["row"]["contacts"], "slack": rounded(d["row"]["slack"], 4),
             "objects": sorted(set(env._object_hits(d["row"]["q"]))),
             "preshape_hit": d["row"].get("preshape_hit"), "q": [rounded(v, 5) for v in d["row"]["q"]],
             "clearance_mm": clearance(env, d["row"]["q"])} for d in distinct]


def trace_grasp(env, name, cell, grasp, q0, seed, budgets, log):
    """Full record of one grasp under every budget, and the joint paths of its complete plans."""
    import numpy as np
    env._focus(name)
    at_ready = bool(np.max(np.abs(q0 - env.q_ready)) < 1e-6)
    most = max(b["ik_random_seeds"] for b in budgets.values())
    env._check_width = grasp["open_width"]
    try:
        starts = trace_starts(env, grasp["position"], grasp["R"], most,
                              next(iter(budgets.values()))["ik_seed"], grasp["open_width"])
        orders = {key: kept_starts(starts, b, q0) for key, b in budgets.items()}
        route = trace_route(env, name, cell, grasp, seed, log)
        branches, paths = {}, {}
        for k in sorted({k for order, _ in orders.values() for k in order}):
            branches[k], paths[k] = trace_branch(env, name, cell, grasp, q0, starts[k]["q"], seed, route, log)
        control = None
        if not any(r["converged"] for r in starts):
            control = ik_control(env, grasp["position"], grasp["R"], starts)
        solutions = converged_solutions(env, starts)
    finally:
        env._check_width = None
    verdicts, every = {}, {}
    for key, (order, used) in orders.items():
        def judge(ready):
            return source_verdict(grasp["position"], order, branches, budgets[key]["ik_branches"], ready)
        verdicts[key] = {**judge(at_ready and "all_branches" not in active()), "kept": order, "starts_used": used,
                         "mechanism": mechanism(starts, order, branches, budgets[key], used)}
        every[key] = judge(False)
    record = {"grasp_id": grasp["id"], "azimuth": grasp["azimuth_deg"], "level": grasp["grasp_level"],
              "at_ready": at_ready, "starts": compact_starts(starts), "solutions": solutions,
              "ik_control": control, "route": route[1], "branches": {str(k): v for k, v in branches.items()},
              "verdicts": verdicts, "verdicts_all_branches": every}
    return record, paths


# ------------------------------------------------------------------------ comparison with the source


def path_bytes(segments):
    import numpy as np
    return [np.asarray(s, float).tobytes() for s in segments]


def plan_segments(plan):
    return [s["q"] for s in plan["segments"] if s["kind"] != "grip"]


def compare_plan(plan, verdict, segments):
    """Differences between an unmodified plan_pick_place result and the traced verdict."""
    differences = [key for key, value in (("feasible", plan["feasible"]), ("reason", plan["reason"]))
                   if value != verdict[key]]
    if plan["feasible"] and verdict["feasible"]:
        if plan["branch"] != verdict["branch"]:
            differences.append("branch")
        if path_bytes(plan_segments(plan)) != path_bytes(segments):
            differences.append("path")
    return differences


def first_feasible(records, budget, rule="verdicts"):
    for tried, record in enumerate(records, 1):
        if record[rule][budget]["feasible"]:
            return {"grasp_id": record["grasp_id"], "tried": tried}
    return {"grasp_id": None, "tried": len(records)}


def verify_source(env, snapshot, name, cell, grasps, records, paths, budgets, seed, full, rule="verdicts"):
    """Run the teacher's own A.query (and, if ``full``, all 32 plan_pick_place calls) per budget.

    For ``rule="verdicts_all_branches"`` the caller holds ``modified("all_branches")``.
    """
    A = _adapter().A
    result = {}
    for key, params in budgets.items():
        snapshot.restore(env)
        use_budget(env, params)
        plan, info = A.query(env, name, tuple(cell), seed=seed)
        expected = first_feasible(records, key, rule)
        observed = {"grasp_id": info.get("grasp_id"), "tried": info["tried"]}
        entry = {"query_equal": observed == expected, "observed": observed, "expected": expected}
        reasons = info.get("grasp_reasons")
        if plan is None:
            entry["query_equal"] &= reasons == {r["grasp_id"]: r[rule][key]["reason"][:90] for r in records}
        if full:
            entry["mismatches"] = []
            for grasp, record, path in zip(grasps, records, paths):
                snapshot.restore(env)
                use_budget(env, params)
                env.objects[env.obj_id(name)]["pos"] = env.obj_pos(name)
                source = env.plan_pick_place(name, tuple(cell), grasp, q_start=env.q_now(), seed=seed)
                verdict = record[rule][key]
                found = compare_plan(source, verdict, path.get(verdict["start"]))
                if found:
                    entry["mismatches"].append({"grasp_id": grasp["id"], "fields": found,
                                                "source": source["reason"], "trace": verdict["reason"]})
            entry["compared"] = len(records)
        result[key] = entry
    return result


# -------------------------------------------------------------------------------- physics execution


def execution_choice(records, budgets, count, salt):
    """Deterministic subset: the source's own choice per budget, then feasible grasps in hash order."""
    chosen = []
    for key in budgets:
        first = first_feasible(records, key)["grasp_id"]
        if first is not None:
            chosen.append((first, key))
    for key in budgets:
        others = [r["grasp_id"] for r in records if r["verdicts"][key]["feasible"]]
        others.sort(key=lambda g: sha256(f"{salt}|{g}".encode()).hexdigest())
        chosen += [(g, key) for g in others]
    unique, seen = [], set()
    for gid, key in chosen:
        identity = gid, next(r for r in records if r["grasp_id"] == gid)["verdicts"][key]["start"]
        if identity not in seen:
            seen.add(identity)
            unique.append((gid, key))
    return unique[:count]


def execute(env, snapshot, name, cell, grasp, params, verdict, path, seed, connect):
    """Replay one complete transfer in physics from the restored state, with the contact audit."""
    from ..p2.contact import assurance, observe_execution
    from ..p2.rimor_xy import connector
    S = _adapter().S
    snapshot.restore(env)
    use_budget(env, params)
    index = env.obj_id(name)
    env.objects[index]["pos"] = env.obj_pos(name)
    before = {other: env.cell_of(other) for other in env.obj_index if other != name}
    plan = env.plan_pick_place(name, tuple(cell), grasp, q_start=env.q_now(), seed=seed)
    result = {"grasp_id": grasp["id"], "plan_equal": not compare_plan(plan, verdict, path)}
    events = []
    with observe_execution(env, S, events):
        try:
            env.run_plan(plan)
        except S.GraspFailed as error:
            result.update(ok=False, status=f"GRASP_FAILED:{str(error)[:60]}")
        else:
            z = float(env.obj_pos(name)[2] - env.table_z - env.objects[index]["height"] / 2)
            moved = sorted(other for other, at in before.items() if env.cell_of(other) != at)
            ok = env.cell_of(name) == tuple(cell) and abs(z) <= 0.01 and not moved
            result.update(ok=ok, status="VERIFIED" if ok else "EXECUTION_NOT_VERIFIED",
                          end_cell=env.cell_of(name), z_err=z, displaced=moved, pushed=plan["pushed"])
        if connect and result["ok"]:
            result["connector"], _ = connector(env, S, {**before, name: tuple(cell)}, seed, events)
    result["contact_audit"] = events
    if result["ok"]:
        result.update(assurance(events))
    return result


# --------------------------------------------------------------------------------- probes and jobs


def endpoint_cells(root, sequence):
    return {**{k: tuple(v) for k, v in root["initial_cells"].items()},
            **{k: tuple(v) for k, v in sequence}}


def probe_action(root, sequence, probe, prefix=None):
    """(object, destination, arrangement, provenance) of one probe.

    ``reconstructed_relocation`` with ``prefix`` = k places the first k planned moves at their cells
    by reset and teleport, with the arm at q_ref. No earlier move is executed, so it is a
    counterfactual state, not the state a recorded run reached.
    """
    initial = endpoint_cells(root, [])
    goal = tuple(root["goal"][:2])
    if probe in ("target_isolated", "target_original_clutter"):
        return "t0", goal, initial, "initial_scene"
    if probe == "target_planned_endpoint":
        return "t0", goal, endpoint_cells(root, sequence), "planned_endpoint_not_executed"
    if probe == "first_relocation":
        if not sequence:
            raise ValueError("A direct plan has no first relocation")
        return sequence[0][0], tuple(sequence[0][1]), initial, "initial_scene"
    if probe == RECONSTRUCTED:
        if prefix is None or not 0 < prefix < len(sequence):
            raise ValueError("A reconstructed relocation needs 0 < prefix < number of moves")
        return (sequence[prefix][0], tuple(sequence[prefix][1]),
                endpoint_cells(root, sequence[:prefix]), "reconstructed")
    raise ValueError(f"Unknown probe: {probe}")


def check_budgets(budgets):
    from ..ik import validate
    result = {key: validate(value) for key, value in budgets.items()}
    if len({b["ik_seed"] for b in result.values()}) != 1:
        raise ValueError("Budgets of one probe must share the IK seed")
    return result


def run(job, root, ctx=None):
    """Handler of ``probe`` jobs.

    ``verify``: None; ``query`` (A.query under the source and the all_branches rule); ``source_full``
    (also all 32 plan_pick_place calls, source rule only); ``full`` (all 32 under both rules).
    ``execute``: number of complete plans to replay in physics. Neither changes a planning verdict.
    """
    from .. import ik
    from ..p2.teacher import build_env
    from ..p3.calibrate import placement_m

    began = time.process_time()
    check_pinned()
    budgets = check_budgets(job["budgets"])
    seed, pose = job.get("rrt_seed", 0), placement_m((0.0, job["h_cm"]))
    name, cell, cells, state = probe_action(root, job["sequence"], job["probe"], job.get("prefix"))
    adapter = _adapter()
    largest = max(budgets.values(), key=lambda b: b["ik_random_seeds"])
    with modified(job.get("modified")), ik.sampler(**largest):
        if job["probe"] == "target_isolated":
            env, scene = isolated_env(root, name, pose)
            cells = {name: cells[name]}
        else:
            env, scene = build_env(root, pose), root
        adapter.A.settle(env, cells)
        index = env.obj_id(name)
        env.objects[index]["pos"] = env.obj_pos(name)
        snapshot = Snapshot(env)
        q0 = env.q_now()
        grasps = adapter.S.grasp_poses(env.objects[index], env.table_z)
        if len(grasps) != N_GRASPS:
            raise RuntimeError("Expected the full 32-grasp domain")
        records, paths, log = [], [], []
        with record_rrt(log):
            for grasp in grasps:
                snapshot.restore(env)
                record, path = trace_grasp(env, name, cell, grasp, q0, seed, budgets, log)
                records.append(record)
                paths.append(path)
        traced = time.process_time() - began
        output = {
            "outcome": "PROBED", "probe": job["probe"], "modified": job.get("modified"), "state": state, "object": name,
            "dest": list(cell), "cells": {k: list(v) for k, v in cells.items()},
            "start_static": static_contacts(env, q0)[1],
            "start_objects": sorted(set(env._object_hits(q0, every=True))),
            "slab": slab_geometry(env), "columns": len(env._col_ids),
            "state_sha256": snapshot.fingerprint, "n_grasps": len(records), "grasps": records,
            "first_feasible": {key: first_feasible(records, key) for key in budgets},
            "n_feasible": {key: sum(r["verdicts"][key]["feasible"] for r in records) for key in budgets},
            "all_branches": {key: {"first_feasible": first_feasible(records, key, "verdicts_all_branches"),
                                   "n_feasible": sum(r["verdicts_all_branches"][key]["feasible"] for r in records)}
                             for key in budgets},
            "trace_cpu_s": round(traced, 3)}
        if job.get("verify"):
            check = (env, snapshot, name, cell, grasps, records, paths, budgets, seed, job["verify"] != "query")
            output["verified"] = verify_source(*check)
            if job["verify"] != "source_full":
                with modified("all_branches"):
                    output["verified_all_branches"] = verify_source(*check, rule="verdicts_all_branches")
        if job.get("execute"):
            output["executed"] = []
            for gid, key in execution_choice(records, budgets, job["execute"], job["scene_hash"]):
                verdict = records[gid]["verdicts"][key]
                output["executed"].append({"budget": key, **execute(
                    env, snapshot, name, cell, grasps[gid], budgets[key], verdict,
                    paths[gid][verdict["start"]], seed, job["probe"] == "first_relocation")})
    return json.loads(json.dumps(output, default=_native, allow_nan=False))


def _native(item):
    if hasattr(item, "tolist"):
        return item.tolist()
    raise TypeError(type(item).__name__)


def slab_geometry(env):
    ck = env.static_ck
    for g in range(ck.m.ngeom):
        if ck.m.geom(g).name == SLAB:
            return {"pos": ck.m.geom_pos[g].tolist(), "half_size": ck.m.geom_size[g].tolist()}
    return None


# --------------------------------------------------------------------------------------- job lists


def hash_order(root_ids, prefix):
    return sorted(root_ids, key=lambda rid: sha256((prefix + rid).encode()).hexdigest())


def load_config(path):
    text = Path(path).read_text()
    if Path(path).suffix == ".json":
        return json.loads(text)
    import yaml
    return yaml.safe_load(text)


def sequence_of(root, decision):
    from ..p2.protocol import decode_rimor
    return decode_rimor(root, decision["seq"] or []) if decision["decision"] == "REPAIR" else []


def panel_scenes(config, scenes, decisions, tier, counts):
    """First n scenes per decision length in panel hash order. No outcome is read."""
    chosen = []
    for length, count in sorted((int(k), v) for k, v in counts.items()):
        pool = {s["root_id"]: s for s in scenes if s["tier"] == tier
                and decisions[s["scene_hash"]]["decision"] != "ABSTAIN"
                and len(decisions[s["scene_hash"]]["seq"] or []) == length}
        strata = {int(k): v for k, v in config["source_tier_executed"].get(tier, {}).items()}  # JSON keys are text
        expected = strata.get(length)
        if expected is not None and len(pool) != expected:
            raise ValueError(f"Stratum {tier}/{length}: {len(pool)} scenes, config says {expected}")
        order = hash_order(pool, config["hash_prefix"])[:count]
        if len(order) != count:
            raise ValueError(f"Stratum {tier}/{length} is too small")
        chosen += [(length, pool[rid]) for rid in order]
    return chosen


def job_key(job):
    """The shared runner's canonical key; it refuses a manifest whose keys differ from its own."""
    from .jobs import key_of
    return key_of(job)


def full_budgets(config, seed=7):
    return {name: {"ik_seed": seed, **config["ik_budgets"][name]} for name in config["experiment_B"]["budgets"]}


def probe_jobs(config, scene, sequence, heights, probes=PROBES, checks=TRACED, **extra):
    """Probe jobs of one scene; the second value lists cells that need no job of their own.

    ``all_branches`` changes only which kept branch ends the loop. Every probe already traces all
    kept branches, so each job reports that verdict too, for its own geometry check
    (``verdicts_all_branches``). A separate job would repeat the same planning calls.
    """
    jobs, skipped = [], []
    for h in heights:
        for check in checks:
            for probe in probes:
                if not sequence and probe in ("target_planned_endpoint", "first_relocation"):
                    skipped.append({"scene_hash": scene["scene_hash"], "h_cm": h, "modified": check, "probe": probe,
                                    "reason": "same state as target_original_clutter"
                                    if probe == "target_planned_endpoint" else "direct plan has no relocation"})
                    continue
                job = {"kind": "probe", "exp": "B", "scene_hash": scene["scene_hash"], "h_cm": float(h),
                       "probe": probe, "sequence": sequence, "budgets": full_budgets(config), "rrt_seed": 0,
                       "modified": check, "rules": ["source", "all_branches"], "verify": None, "execute": 0, **extra}
                jobs.append({**job, "key": job_key(job)})
    return jobs, skipped


def reconstructed_jobs(config, scene, sequence, heights, checks=(None, "ceiling_relaxed")):
    """Every later relocation of the plan, from the counterfactual state after the planned earlier moves."""
    jobs = []
    for prefix in range(1, len(sequence)):
        jobs += probe_jobs(config, scene, sequence, heights, (RECONSTRUCTED,), checks, prefix=prefix)[0]
    return jobs


def subset(jobs, count, salt):
    """Keys of a deterministic subset, taken in hash order."""
    return set(sorted((j["key"] for j in jobs), key=lambda k: sha256(f"{salt}|{k}".encode()).hexdigest())[:count])


def flag_matched(jobs, fraction, salt, **fields):
    """Set instrument flags on a hash-chosen fraction of (scene, probe) pairs, at every height."""
    pairs = {(j["scene_hash"], j["probe"]) for j in jobs}
    ranked = sorted(pairs, key=lambda p: sha256(f"{salt}|{p[0]}|{p[1]}".encode()).hexdigest())
    chosen = set(ranked[:math.ceil(fraction * len(pairs))])
    return [{**j, **fields} if (j["scene_hash"], j["probe"]) in chosen else j for j in jobs]


def flag(jobs, fraction, salt, **fields):
    """Set instrument flags on a hash-chosen fraction (they never change a planning verdict)."""
    keys = subset(jobs, math.ceil(fraction * len(jobs)), salt)
    return [{**j, **fields} if j["key"] in keys else j for j in jobs]


def build_panel_jobs(config, scenes, decisions, roots, verify_fraction=0.1, execute_fraction=0.1):
    """Probe jobs of the full B panel under all checks. End-to-end trials are Experiment F (HV-2)."""
    spec = config["experiment_B"]
    if tuple(spec["probes"]) != PROBES or tuple(spec["modified_checks"]) != MODIFIED:
        raise ValueError("Config probes or modified checks differ from this module")
    probes, skipped, later = [], [], []
    for _, scene in panel_scenes(config, scenes, decisions, spec["roots"]["tier"], spec["roots"]["counts"]):
        root = roots(scene)
        sequence = sequence_of(root, decisions[scene["scene_hash"]])
        some, none = probe_jobs(config, scene, sequence, spec["heights_cm"])
        probes += some
        skipped += none
        later += reconstructed_jobs(config, scene, sequence, spec["heights_cm"])
    primary = [j for j in probes if j["modified"] is None]
    others = [j for j in probes if j["modified"] is not None]
    primary = flag_matched(primary, verify_fraction, "verify", verify="query")
    primary = flag_matched(primary, execute_fraction, "execute", execute=2)
    # the flags are part of the canonical key, so the keys are final only now
    return [{**job, "key": job_key(job)} for job in primary + others + later], skipped


def estimate(jobs, costs):
    """CPU hours from mean CPU seconds per ``kind/probe/modified`` measured on the smoke."""
    total, table = 0.0, {}
    for job in jobs:
        key = "/".join(str(job.get(k)) for k in ("kind", "probe", "modified"))
        seconds = costs.get(key, costs.get(job["kind"], 0.0))
        entry = table.setdefault(key, {"jobs": 0, "cpu_h": 0.0})
        entry["jobs"] += 1
        entry["cpu_h"] += seconds / 3600
        total += seconds / 3600
    return {"jobs": len(jobs), "cpu_h": round(total, 2),
            "by_kind": {k: {"jobs": v["jobs"], "cpu_h": round(v["cpu_h"], 2)} for k, v in sorted(table.items())}}


# --------------------------------------------------------------------- small stand-alone smoke runner


def load_inputs(base):
    base = Path(base)
    scenes = [json.loads(line) for line in open(base / "scenes.jsonl")]
    decisions = {d["scene_hash"]: d for d in map(json.loads, open(base / "decisions" / "decisions.jsonl"))}

    def roots(scene):
        data = (base / "roots" / (scene["root_id"] + ".json")).read_bytes()
        if sha256(data).hexdigest() != scene["root_sha256"]:
            raise RuntimeError("Root SHA-256 differs from scene index")
        return json.loads(data)

    return scenes, decisions, roots


def available_gb():
    fields = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())
    return int(fields["MemAvailable"].split()[0]) / 1024**2


def _smoke_child(job, root, out):
    from importlib import import_module
    module = {"probe": "geometry", "refmap": "refmap"}[job["kind"]]
    wall, cpu = time.monotonic(), time.process_time()
    try:
        result = import_module(f"vheight.hv.{module}").run(job, root, {"out": out})
    except Exception as error:                      # recorded, never read as infeasible
        result = {"outcome": "EXCEPTION", "error": f"{type(error).__name__}: {error}"[:300]}
    return {**job, **result, "wall_s": time.monotonic() - wall, "cpu_s": time.process_time() - cpu}


def run_list(jobs, roots, out, workers):
    """Resumable: one fresh forked process per job, at most ``workers`` at a time."""
    from multiprocessing import get_context
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    log = out / "runs.jsonl"
    done = {json.loads(line)["key"] for line in open(log)} if log.exists() else set()
    todo = [j for j in jobs if j["key"] not in done]
    with get_context("fork").Pool(min(workers, 4), maxtasksperchild=1) as pool, log.open("a") as handle:
        pending = []
        while todo or pending:
            while todo and len(pending) < min(workers, 4) and available_gb() >= 8 and not (out / "STOP").exists():
                job = todo.pop(0)
                pending.append(pool.apply_async(_smoke_child, (job, roots(job), str(out))))
            if not pending:
                break
            for item in [p for p in pending if p.ready()]:
                pending.remove(item)
                handle.write(json.dumps(item.get(), sort_keys=True, allow_nan=False) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
            time.sleep(0.2)
    return len(todo)


def failure_split(record, budget):
    """The merged source reason "out of reach (or the arm would hit the structure there)", split.

    An object hit is never inside that reason; it is listed where the source reports it.
    """
    found = record["verdicts"][budget]["mechanism"]
    if found["class"] != "ik_converged_structure_hit":
        return found["class"]
    every = all(SLAB in p.split("+") for p in found["parts"])
    return found["class"] + (":slab_only_solution" if found["slab_only_solution"] else ":slab_in_all" if every
                             else ":physical_or_self")


def flips(before, after, budget, rule="verdicts"):
    """Grasps and first choice that change between two records of the same cell."""
    one, two = ({r["grasp_id"]: r[side][budget]["feasible"] for r in row["grasps"]}
                for row, side in ((before, "verdicts"), (after, rule)))
    return {"gained": sum(two[k] and not one[k] for k in one), "lost": sum(one[k] and not two[k] for k in one),
            "query": f"{int(any(one.values()))}->{int(any(two.values()))}"}


def summarise(rows):
    """Descriptive tables of probe rows: feasibility, split reasons, check flips, equivalence, cost.

    Only PROBED rows enter a table. UNKNOWN rows (wall cap, dead worker, exception) are skipped and counted.
    """
    rows = list(rows)
    failed = [r for r in rows if r.get("outcome") == "EXCEPTION" or r.get("failure_class") == "EXCEPTION"]
    skipped = Counter(str(r.get("failure_class") or r["outcome"]) for r in rows if r.get("outcome", "PROBED") != "PROBED")
    # the first smoke rows of HV-3 carry no outcome field
    rows = [r for r in rows if r.get("outcome", "PROBED") == "PROBED" and "grasps" in r]
    index = {(r["scene_hash"], r["h_cm"], r["probe"], r.get("prefix"), r["modified"]): r for r in rows}
    groups, changes, equal, cost = {}, {}, Counter(), {}
    solutions, controls, executed = Counter(), Counter(), Counter()

    def add(table, key, **values):
        entry = table.setdefault("|".join(map(str, key)), Counter())
        entry.update(values)

    for row in rows:
        check = row["modified"] or "primary"
        cost.setdefault(f"probe/{row['probe']}/{row['modified']}", []).append(row["trace_cpu_s"])
        for budget in row["budgets"]:
            key = check, budget, row["probe"], row["h_cm"]
            add(groups, key, queries=1, query_ok=int(row["n_feasible"][budget] > 0), grasps=row["n_grasps"],
                feasible=row["n_feasible"][budget], feasible_all_branches=row["all_branches"][budget]["n_feasible"],
                **{"why " + k: v for k, v in Counter(failure_split(r, budget) for r in row["grasps"]).items()})
            comparisons = [("all_branches" + (f"+{check}" if row["modified"] else ""), row, "verdicts_all_branches")]
            base = index.get((row["scene_hash"], row["h_cm"], row["probe"], row.get("prefix"), None))
            if row["modified"] and base:
                comparisons.append((check, base, "verdicts"))
            for name, other, rule in comparisons:
                change = flips(other, row, budget, rule)
                add(changes, (name, budget, row["h_cm"]), queries=1, gained=change["gained"], lost=change["lost"],
                    **{"query " + change["query"]: 1})
        for name in ("verified", "verified_all_branches"):
            for entry in row.get(name, {}).values():
                equal.update({f"{name} queries": 1, f"{name} queries equal": int(entry["query_equal"]),
                              f"{name} grasps": entry.get("compared", 0),
                              f"{name} grasp mismatches": len(entry.get("mismatches", []))})
        if row["modified"] is None:
            for record in row["grasps"]:
                for item in record["solutions"]:
                    hit = bool(item["contacts"])
                    solutions.update(solutions=1, hit_to_clear=int(hit and not item["preshape_hit"]),
                                     clear_to_hit=int(item["preshape_hit"] and not hit))
                for branch in record["branches"].values():
                    for stage in branch["stages"].values():
                        if "controls" in stage:
                            controls.update({stage["kind"]: 1, stage["kind"] + " completed by a control":
                                             int("completes" in stage["controls"].values())})
                if record["ik_control"]:
                    controls.update({"ik not converged": 1, "ik converged without pull":
                                     int(record["ik_control"]["converges_without_pull"])})
        for item in row.get("executed", []):
            executed.update({"transfers": 1, item["status"]: 1, item.get("assurance", "no assurance"): 1,
                             "plan equal": int(item["plan_equal"])})
            if "connector" in item:
                executed.update({"connectors": 1, "connectors ok": int(item["connector"]["ok"])})
    return {"rows": len(rows), "skipped_unknown": dict(sorted(skipped.items())),
            "exceptions": [[r["key"], r.get("error") or r.get("unknown_reason")] for r in failed],
            "groups": {k: dict(v) for k, v in sorted(groups.items())},
            "changes": {k: dict(v) for k, v in sorted(changes.items())}, "equivalence": dict(equal),
            "preshape_static_solutions": dict(solutions), "controls": dict(controls), "executed": dict(executed),
            "trace_cpu_s": {k: {"n": len(v), "mean": round(sum(v) / len(v), 1), "max": round(max(v), 1)}
                            for k, v in sorted(cost.items())}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("smoke", "panel"):
        sub = commands.add_parser(name)
        sub.add_argument("--config", type=Path, required=True)
        sub.add_argument("--inputs", type=Path, required=True, help="directory with scenes.jsonl, decisions/, roots/")
        sub.add_argument("--out", type=Path, required=True)
    commands.choices["smoke"].add_argument("--per-length", type=int, default=1)
    commands.choices["smoke"].add_argument("--heights", type=float, nargs="+", default=[-12.5, 0.0, 12.5])
    commands.choices["smoke"].add_argument("--checks", nargs="+", default=["primary", *TRACED[1:]])
    commands.choices["smoke"].add_argument("--workers", type=int, default=4)
    commands.choices["panel"].add_argument("--costs", type=Path, help="JSON: mean CPU s per kind/probe/modified")
    show = commands.add_parser("summary")
    show.add_argument("--runs", type=Path, required=True)
    show.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "summary":
        args.out.write_text(json.dumps(summarise([json.loads(line) for line in args.runs.open()]), indent=1) + "\n")
        return 0
    config = load_config(args.config)
    scenes, decisions, roots = load_inputs(args.inputs)
    if args.command == "panel":                     # builds the list only; the shared runner executes it
        jobs, skipped = build_panel_jobs(config, scenes, decisions, roots)
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "jobs_B.jsonl").write_text("".join(json.dumps(j, sort_keys=True) + "\n" for j in jobs))
        costs = json.loads(args.costs.read_text()) if args.costs else {}
        summary = {"skipped": len(skipped), "manifest_sha256": sha256((args.out / "jobs_B.jsonl").read_bytes()).hexdigest(),
                   **estimate(jobs, costs)}
        (args.out / "jobs_B.summary.json").write_text(json.dumps(summary, indent=1) + "\n")
        print(json.dumps(summary, indent=1))
        return 0
    # The smoke never touches an evaluation tier.
    chosen = panel_scenes(config, scenes, decisions, "B_V34_TRAIN_VAL", {n: args.per_length for n in range(4)})
    jobs, by_hash = [], {s["scene_hash"]: s for _, s in chosen}
    for _, scene in chosen:
        sequence = sequence_of(roots(scene), decisions[scene["scene_hash"]])
        for check in args.checks:
            check = None if check == "primary" else check
            jobs += probe_jobs(config, scene, sequence, args.heights, checks=(check,), exp="PILOT",
                               verify=None if check else "source_full", execute=0 if check else 2)[0]
    jobs = [{**job, "key": job_key(job)} for job in flag(jobs, 0.1, "smoke", verify="full")]
    left = run_list(jobs, lambda job: roots(by_hash[job["scene_hash"]]), args.out, args.workers)
    print(json.dumps({"jobs": len(jobs), "not_run": left}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
