"""Shared motion layer: batched IK, cached per object, and single-move planning at height ``h``.

What is ours: damped least squares over all grasps and starts of one object at once, the cache, and
the order in which stages are tried. What decides validity is the pinned source: ``pose_error`` and
``_static_hits`` for every kept IK solution, ``chain``, ``plan_carry_xy`` and ``plan_free_move`` for
every path, with source margins and the pre-shaped fingers (``_check_width``).

A failure here means "not found by this finite search", never infeasible.
MuJoCo is imported lazily; module import is safe without it.
"""

from contextlib import contextmanager
import math
import time

import numpy as np

from . import heights, mounts
from .clock import Clock

STAGES = ("ik", "approach", "free_move", "lift", "carry_route", "carry", "lower", "retreat")
KINDS = ("no_solution", "reach", "structure", "object", "jump", "route")
PHASES = ("open", "to_hover", "approach", "close", "lift", "carry", "lower", "release", "retreat")
VIEW_KEYS = {"ids", "objects", "initial_cells", "goal"}
OBJECT_KEYS = {"id", "shape", "size", "height", "color"}
SOURCE_ITERS = 5000            # bd_3dt.RRT_ITERS
RETREATS = (None, 0.11, 0.09, 0.07, 0.05)     # None = PRE_DIST, as in _plan_retreat
DISTINCT = 0.05                # rad, norm: source rule for two IK solutions being the same
SAME_POSE = 1e-4               # m: the source caches IK per position rounded to this
N_RANDOM = 63                  # random IK starts per grasp after the five fixed ones


def check_view(view):
    """A query sees objects, cells and goal only. Raises on anything else (labels, parking, roles)."""
    extra = set(view) - VIEW_KEYS | {k for o in view["objects"] for k in set(o) - OBJECT_KEYS}
    if extra or set(view["ids"]) != {"root_id"}:
        raise ValueError(f"Not a query view, extra fields: {sorted(extra)}")
    return view


def warm():
    """Module import and the cached nominal reference pose: outside every query clock."""
    from .. import scene_adapter
    scene_adapter.nominal_reference()


# ------------------------------------------------------------------------------ batched kinematics


class Kinematics:
    """Grasp-site forward kinematics and Jacobian for many configurations, read from an MjModel."""

    def __init__(self, model, qadr, site_id):
        joints = {int(a): k for k, a in enumerate(qadr)}
        body, bodies = int(model.site_bodyid[site_id]), []
        while body:
            bodies.append(body)
            body = int(model.body_parentid[body])
        position, rotation = np.zeros(3), np.eye(3)      # fixed part since the previous joint
        self.links, order = [], []
        for body in reversed(bodies):
            position = position + rotation @ model.body_pos[body]
            rotation = rotation @ quat_matrix(model.body_quat[body])
            for j in range(model.body_jntadr[body], model.body_jntadr[body] + model.body_jntnum[body]):
                address = int(model.jnt_qposadr[j])
                if address not in joints or model.jnt_type[j] != 3:      # mjJNT_HINGE
                    raise RuntimeError("Unexpected joint between the base and the grasp site")
                order.append(joints[address])
                axis, anchor = model.jnt_axis[j].copy(), model.jnt_pos[j].copy()
                K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
                self.links.append((position + rotation @ anchor, rotation, rotation @ K, rotation @ K @ K,
                                   rotation @ axis, float(model.qpos0[address])))
                position, rotation = -anchor, np.eye(3)
        if order != list(range(len(qadr))):
            raise RuntimeError("Arm joints are not in chain order")
        self.tool_p = position + rotation @ model.site_pos[site_id]
        self.tool_R = rotation @ quat_matrix(model.site_quat[site_id])

    def __call__(self, q):
        """(site position [N,3], site rotation [N,3,3], Jacobian [N,6,7])."""
        n = len(q)
        p, R = np.zeros((n, 3)), np.broadcast_to(np.eye(3), (n, 3, 3))
        anchors, axes = np.empty((n, len(self.links), 3)), np.empty((n, len(self.links), 3))
        s, c = np.sin, np.cos
        for k, (offset, A0, A1, A2, axis, reference) in enumerate(self.links):
            angle = (q[:, k] - reference)[:, None, None]
            p = p + R @ offset
            anchors[:, k], axes[:, k] = p, R @ axis
            R = R @ (A0 + s(angle) * A1 + (1 - c(angle)) * A2)
        p = p + R @ self.tool_p
        arm = p[:, None] - anchors
        J = np.empty((n, 6, len(self.links)))
        J[:, 0] = axes[..., 1] * arm[..., 2] - axes[..., 2] * arm[..., 1]
        J[:, 1] = axes[..., 2] * arm[..., 0] - axes[..., 0] * arm[..., 2]
        J[:, 2] = axes[..., 0] * arm[..., 1] - axes[..., 1] * arm[..., 0]
        J[:, 3:] = axes.transpose(0, 2, 1)
        return p, R @ self.tool_R, J


def quat_matrix(quat):
    w, x, y, z = quat / np.linalg.norm(quat)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                     [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                     [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])


def rotation_error(now, goal):
    """0.5 * sum of column cross products (now x goal), as in the source."""
    a, b = now, goal
    return 0.5 * np.stack([(a[:, 1] * b[:, 2] - a[:, 2] * b[:, 1]).sum(-1),
                           (a[:, 2] * b[:, 0] - a[:, 0] * b[:, 2]).sum(-1),
                           (a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]).sum(-1)], axis=1)


def solve_ik(kinematics, jrange, q_home, P, R, starts, iters=250, tol=1e-5, every=20, clock=None):
    """Source update rule (damping 1e-4, half rotation step, 0.1 pull to q_home) for N rows at once.

    A row stops at the source tolerance, at a fixed point, or when its error is still large and has
    not dropped by a tenth over ``every`` iterations. Returns (q, position error, rotation error).
    """
    lo, hi = jrange[:, 0], jrange[:, 1]
    q = np.clip(starts, lo, hi)
    rest = np.tile(q_home, (len(q), 1))
    rest[:, 0] = np.arctan2(P[:, 1], P[:, 0])
    live = np.arange(len(q))
    last = np.full(len(q), np.inf)
    damping = 1e-4 * np.eye(6)
    for step in range(iters):
        if clock is not None:
            clock.check()
        x = q[live]
        p, now, J = kinematics(x)
        e_p, e_r = P[live] - p, rotation_error(now, R[live])
        n_p, n_r = np.sqrt((e_p ** 2).sum(1)), np.sqrt((e_r ** 2).sum(1))
        going = ~((n_p < tol) & (n_r < tol))
        if step % every == every - 1:
            error = n_p + 0.2 * n_r
            going &= (error < 5e-3) | (error < 0.9 * last[live])
            last[live] = error
        pull = 0.1 * (rest[live] - x)
        target = np.concatenate([e_p, 0.5 * e_r], 1) - np.einsum("nij,nj->ni", J, pull)
        y = np.linalg.solve(J @ J.transpose(0, 2, 1) + damping, target[..., None])[..., 0]
        new = np.clip(x + pull + np.einsum("nij,ni->nj", J, y), lo, hi)
        moved = np.abs(new - x).max(1)
        q[live[going]] = new[going]
        live = live[going & (moved > 1e-7)]
        if not len(live):
            break
    p, now, _ = kinematics(q)
    return q, np.linalg.norm(P - p, axis=1), np.linalg.norm(rotation_error(now, R), axis=1)


def ik_starts(q_home, q_ready, p, n_random, seed):
    """Starts of the source sampler in source order: five fixed, then ``n_random`` perturbed ones."""
    base = math.atan2(p[1], p[0])
    starts = np.tile(q_home, (5 + n_random, 1))
    starts[1] = q_ready
    starts[2:5, 0] = base + np.array([0.0, 0.5, -0.5])
    starts[5:, 0] = base
    if n_random:
        starts[5:] += np.random.default_rng(seed).normal(scale=0.9, size=(n_random, 7))
    return starts


def distinct_add(kept, q):
    if all(np.linalg.norm(q - other) > DISTINCT for other in kept):
        kept.append(q)
        return True
    return False


# ------------------------------------------------------------------------------------ failure text


def classify_chain(text):
    """(kind, object names) of a source ``chain`` error."""
    if "out of reach" in text:
        return "reach", []
    if "would hit the " in text:
        return "structure", []
    if "would hit " in text:
        return "object", sorted(set(text.split("would hit ")[1].split(" near ")[0].split(", ")))
    if "jumps branch" in text:
        return "jump", []
    raise RuntimeError(f"Unknown chain error: {text}")


@contextmanager
def rrt_iterations(iters):
    """The source's RRT iteration cap, which its planner reads at every construction."""
    from ..scene_adapter import A
    before = A.RRT_ITERS
    A.RRT_ITERS = int(iters)
    try:
        yield
    finally:
        A.RRT_ITERS = before


@contextmanager
def smoothing_rounds(rounds):
    """Rounds of the source's smoothing of a free move. ``None`` keeps its 300."""
    from ..scene_adapter import S
    if rounds is None:
        yield
        return
    before = S.shortcut
    S.shortcut = lambda path, edge_free, iters=None, seed=None: before(path, edge_free, iters=rounds, seed=seed)
    try:
        yield
    finally:
        S.shortcut = before


def carry_overlaps(env, name, grasp, xy):
    """Objects whose column the carried object or the level hand overlaps with its centre at ``xy``.

    Mirrors the footprint rule inside ``plan_carry_xy`` to name the objects; it never decides
    validity. Tested against the source verdict at start and goal.
    """
    from ..scene_adapter import S
    closing = np.asarray(grasp["closing"][:2], float)
    closing = closing / np.linalg.norm(closing)
    angle = math.radians(grasp["azimuth_deg"])
    side = np.array([math.cos(angle), math.sin(angle)])
    me = env.obj_id(name)
    names = []
    for j, other in enumerate(env.objects):
        if j == me:
            continue
        delta, r = env.obj_pos(j)[:2] - xy, S.footprint_radius(other) + S.CARRY_GAP
        hit = np.linalg.norm(delta) < S.footprint_radius(env.objects[me]) + r
        for k, (lo, hi) in enumerate(S.HAND_BANDS):
            d = delta - side * (lo + hi) / 2
            a, b = abs(d @ closing), abs(d @ side)
            hit = hit or math.hypot(max(a - S._HAND_EY[k](grasp["open_width"]), 0.0),
                                    max(b - (hi - lo) / 2, 0.0)) < r
        if hit:
            names.append(other["name"])
    return names


# ------------------------------------------------------------------------------------ motion layer


class Failure(Exception):
    """``capped``: a path search used all its iterations, so another seed or a larger cap may help."""

    def __init__(self, stage, kind, objects=(), reason="", capped=False):
        super().__init__(reason)
        self.capped = capped
        self.stage, self.kind, self.objects, self.reason = stage, kind, sorted(set(objects)), reason


class Motion:
    """One settled environment at height ``h`` and single-move planning from its current state.

    ``grasp`` ids are the source ids at the object's initial pose. A ``branch`` is an index into
    ``solutions(name)[grasp]``; it keeps its meaning wherever the arm is.
    """

    def __init__(self, view, h, clock=None, ik_seed=7, ceiling_relaxed=False, *, n_random=N_RANDOM,
                 free_iters=SOURCE_ITERS, carry_iters=SOURCE_ITERS, allow_untested=False):
        from ..hv.geometry import modified
        from ..p2.teacher import build_env, check_start
        from ..scene_adapter import A
        self.view, self.h = check_view(view), heights.check(h, allow_untested, ceiling_relaxed)
        self.clock = clock or Clock()
        self.ik_seed, self.n_random = int(ik_seed), int(n_random)
        self.free_iters, self.carry_iters = free_iters, carry_iters
        self.smoothing = None                      # rounds for free moves; None = the source's 300
        self.footprint_first = False               # M6: refuse hands without room before their chains are built
        self.ceiling_relaxed = bool(ceiling_relaxed)
        self.mount = mounts.current()
        with modified("ceiling_relaxed" if ceiling_relaxed else None), mounts.building(self.h):   # only the build
            self.env = env = build_env(view, heights.pose(h, allow_untested, ceiling_relaxed))
        A.settle(env, view["initial_cells"])
        self.start = check_start(view, env)
        env._focus_i = None
        self.kinematics = Kinematics(env.model, env.qadr, env.site_id)
        self.initial = {name: env.obj_pos(name) for name in env.obj_index}
        self.counters = {"ik_objects": 0, "ik_cpu_s": 0.0, "moves": 0, "branches": 0, "free_moves": 0,
                         "free_move_failures": 0, "routes": 0}
        self._solved, self._routes, self._frees = {}, {}, {}
        self._arm_chains, self._chains = {}, {}
        source_hits = env._static_hits

        def static_hits(q):                  # called at every waypoint and sample of the source planners
            self.clock.check()
            return source_hits(q)

        env._static_hits = static_hits
        source_fingers, fingers = env._finger_q, {}

        def finger_q(width):                 # interpolated per object check in the source; fixed per width
            if width not in fingers:
                fingers[width] = source_fingers(width)
            return fingers[width]

        env._finger_q = finger_q

    # -- grasps and inverse kinematics

    def grasps(self, name, position=None):
        """{id: source grasp} at ``position`` (default: the initial pose), ids of the initial pose."""
        from ..scene_adapter import S
        env, record = self.env, self.env.objects[self.env.obj_id(name)]
        floor = env.levels[0]["z"]

        def poses(at):
            return S.grasp_poses({**record, "pos": np.asarray(at, float)}, floor)

        first = {(g["azimuth_deg"], g["grasp_level"]): g["id"] for g in poses(self.initial[name])}
        found = poses(self.initial[name] if position is None else position)
        for grasp in found:
            grasp["id"] = first[grasp["azimuth_deg"], grasp["grasp_level"]]
        return {g["id"]: g for g in sorted(found, key=lambda g: g["id"])}

    def solutions(self, name):
        """{grasp id: [q, ...]} at the object's initial pose, in start order."""
        if name not in self._solved:
            self._solved[name] = (self.initial[name][:2].copy(),
                                  self._solve(self.grasps(name)))
        return self._solved[name][1]

    def _solutions_here(self, name, position):
        """As ``solutions`` at the present pose; a branch that is lost there becomes None."""
        at_start = self.solutions(name)
        if np.abs(position[:2] - self._solved[name][0]).max() < SAME_POSE:
            return at_start
        key = name, tuple(np.round(position[:2], 5))
        if key not in self._solved:
            self._solved[key] = self._solve(self.grasps(name, position), at_start)
        return self._solved[key]

    def _solve(self, grasps, known=None):
        env, began = self.env, time.process_time()
        P, R, starts, owner = [], [], [], []
        for gid, grasp in grasps.items():
            rows = ik_starts(env.q_home, env.q_ready, grasp["position"], self.n_random, self.ik_seed)
            old = [q for q in (known or {}).get(gid, []) if q is not None]
            if old:
                rows = np.concatenate([old, rows])
            starts.append(rows)
            owner += [(gid, k if k < len(old) else None) for k in range(len(rows))]
            P += [grasp["position"]] * len(rows)
            R += [grasp["R"]] * len(rows)
        q, e_p, e_r = solve_ik(self.kinematics, env.jrange, env.q_home, np.array(P), np.array(R),
                               np.concatenate(starts), clock=self.clock)
        result = {gid: [None] * len((known or {}).get(gid, [])) for gid in grasps}
        seen = {gid: [] for gid in grasps}
        for k in np.flatnonzero((e_p < 1e-3) & (e_r < 1e-2)):
            gid, slot = owner[k]
            if not distinct_add(seen[gid], q[k]):
                continue
            ep, er = env.pose_error(q[k], grasps[gid]["position"], grasps[gid]["R"])
            if ep < 1e-3 and er < 1e-2 and not env._static_hits(q[k]):
                if slot is None:
                    result[gid].append(q[k].copy())
                else:
                    result[gid][slot] = q[k].copy()
        self.counters["ik_objects"] += 1
        self.counters["ik_rows"] = self.counters.get("ik_rows", 0) + len(owner)
        self.counters["ik_cpu_s"] += time.process_time() - began
        return result

    # -- one move

    def plan(self, name, cell, grasps=None, seed=0, first=True, avoid=()):
        """Plan ``name`` -> ``cell`` from the present state. -> (plan or None, failures).

        ``first=True`` goes over all branches twice: with straight carry routes and free moves only,
        then with path searches (``carry_iters``, ``free_iters``) where a straight one was blocked,
        beginning with the branches that lack only the free move.
        ``first=False`` tries everything and returns the plan with the shortest execution time; the
        others are under ``alternatives``, in the same order.
        ``avoid``: (grasp, branch) pairs left out.
        """
        self.clock.check()
        env, cell = self.env, tuple(int(v) if v == int(v) else float(v) for v in cell)     # between two cells: vheight.p1b.fine
        index = env.obj_id(name)
        env._focus(index)
        env.objects[index]["pos"] = env.obj_pos(index)       # what query() refreshes
        here = env.objects[index]["pos"]
        if np.abs(here - self.initial[name]).max() < SAME_POSE:
            here = self.initial[name]                        # resting objects drift by nanometres to micrometres
        table, found = self.grasps(name, here), self._solutions_here(name, here)
        q0, plans, failures, waiting = env.q_now(), [], [], []
        self.counters["moves"] += 1

        def fail(gid, branch, failure):
            failures.append({"grasp": gid, "branch": branch, "stage": failure.stage, "kind": failure.kind,
                             "objects": failure.objects, "capped": failure.capped,
                             "reason": failure.reason[:160]})

        for gid, branch in ([(g, None) for g in table] if grasps is None else grasps):
            blocked = self.footprint_first and self._no_room(name, cell, table[gid])
            if blocked:
                fail(gid, branch, blocked)
                continue
            kept = found[gid]
            if branch is None:
                order = sorted((k for k, q in enumerate(kept) if q is not None),
                               key=lambda k: np.linalg.norm(kept[k] - q0))
            else:
                order = [branch] if branch < len(kept) and kept[branch] is not None else []
            if not order:
                fail(gid, branch, Failure("ik", "no_solution"))
            for k in order:
                blocked = self.footprint_first and self._known_block(name, kept[k])
                if blocked:
                    fail(gid, k, blocked)
                elif (gid, k) not in avoid:
                    waiting.append((0, gid, k))
        searches = (self.carry_iters, self.free_iters)
        for iters in ([(0, 0), searches] if first else [searches]):
            tried, waiting = sorted(waiting, key=lambda item: item[0]), []          # stable
            self._upcoming(name, cell, table, found, [(g, k) for _, g, k in tried], seed)
            for _, gid, k in tried:
                self.clock.check()
                self.counters["branches"] += 1
                env._check_width = table[gid]["open_width"]
                try:
                    plan = self._branch(name, cell, table[gid], k, found[gid][k], q0, seed, iters)
                except Failure as failure:
                    if failure.capped and iters != searches:
                        waiting.append((failure.stage != "free_move", gid, k))
                        continue
                    fail(gid, k, failure)
                    continue
                finally:
                    env._check_width = None
                if first:
                    return plan, failures
                plans.append(plan)
        if not plans:
            return None, failures
        plans.sort(key=self.duration)
        return {**plans[0], "alternatives": plans[1:]}, failures

    def _upcoming(self, name, cell, table, found, order, seed):
        """The branches that ``plan`` is about to try, in this order. For a layer that computes ahead."""

    def _no_room(self, name, cell, grasp):
        """The failure of a carry route whose hand or object has no room where it starts or ends, else None.
        ``_route`` would say the same, but only after the approach and lift chains of every IK branch."""
        env = self.env
        for xy, where in ((grasp["position"][:2], "start"), (env.cell_xy(cell), "goal")):
            hit = carry_overlaps(env, name, grasp, xy)
            if hit:
                return Failure("carry_route", "route", hit, f"no room for the hand at the {where}")
        return None

    def _known_block(self, name, q):
        """What an earlier question already showed about this branch and the present placement, or None."""
        return None

    def duration(self, plan):
        """Moving time of a plan at the source speed limits, in seconds."""
        env = self.env
        return sum(len(env.segment_traj(s)) for s in plan["segments"]
                   if s["kind"] != "grip") * env.model.opt.timestep

    def _world(self):
        """Exact object poses as the source checks read them: part of every cache key."""
        env = self.env
        return b"".join([*(env.data.qpos[a:a + 7].tobytes() for a in env.obj_qadr),
                         *(env.obj_pos(j).tobytes() for j in range(len(env.objects)))])

    @staticmethod
    def _cached(cache, key, iters, compute):
        """A result found with a cap holds for every cap; a capped miss only up to its own."""
        entry = cache.get(key)
        if entry is None or (isinstance(entry[1], Failure) and entry[1].capped and entry[0] < iters):
            try:
                entry = iters, compute()
            except Failure as failure:
                entry = iters, failure
            cache[key] = entry
        if isinstance(entry[1], Failure):
            raise entry[1].with_traceback(None)
        return entry[1]

    def arm_chain(self, stage, q, origin, points, grasp):
        """-> (cache key, path) of the source chain without its object check: reach, structure, branch jumps."""
        env = self.env
        key = tuple(np.asarray(v, float).tobytes() for v in (q, [origin, *points], grasp["R"]))
        path = self._arm_chains.get(key)
        if path is None:
            env.object_check = False
            try:
                path = env.chain(q, origin, points, grasp["R"])
            except RuntimeError as error:
                path = classify_chain(str(error)), str(error)
            finally:
                env.object_check = True
            self._arm_chains[key] = path
        if isinstance(path, tuple):
            raise Failure(stage, *path[0], path[1])
        return key, path

    def _chain(self, stage, q, origin, points, grasp):
        """The source chain, with its arm part kept for every placement.

        The path itself, reach, structure and branch jumps do not depend on other objects: that part is
        ``chain`` with the source's own object switch off. The object check of every waypoint is then
        made in the present world. The two give the verdict and the path of one ``chain`` call.
        """
        key, path = self.arm_chain(stage, q, origin, points, grasp)
        hit = self._in_the_way(key, path)
        if hit:
            raise Failure(stage, "object", hit, "the arm / hand would hit " + ", ".join(hit))
        return path

    def _in_the_way(self, key, path):
        """Objects at the first blocked waypoint of a chain in the present world."""
        key = key, self._world(), self.env._focus_i, self.env._check_width
        if key not in self._chains:
            self._chains[key] = next((hit for q in path[1:] if (hit := self.env._object_hits(q))), [])
        return self._chains[key]

    def _route(self, name, cell, grasp, seed, iters):
        """Carry route of the object centre. It does not depend on the grasp level: with NO_OVERPASS
        the source checks every hand band against every neighbour."""
        from ..scene_adapter import S
        env, start = self.env, grasp["position"][:2]

        def compute():
            self.counters["routes"] += 1
            try:
                with rrt_iterations(iters):
                    return env.plan_carry_xy(name, cell, grasp, seed=seed, start_xy=start)
            except (RuntimeError, ValueError) as error:
                raise Failure("carry_route", "route", self._route_objects(name, cell, grasp, str(error)),
                              str(error), capped="no sideways route" in str(error)) from None

        level = None if S.NO_OVERPASS else grasp["grasp_level"]
        key = (name, cell, grasp["azimuth_deg"], grasp["open_width"], level, start.tobytes(), seed, self._world())
        return self._cached(self._routes, key, iters, compute)

    def _route_objects(self, name, cell, grasp, text):
        env, start, goal = self.env, grasp["position"][:2], self.env.cell_xy(cell)
        if "is occupied by" in text:
            return [text.rsplit(" ", 1)[1]]
        if text.endswith("at the start"):
            return carry_overlaps(env, name, grasp, start)
        if text.endswith("at the goal"):
            return carry_overlaps(env, name, grasp, goal)
        n = max(2, int(np.linalg.norm(goal - start) / 0.01))        # what stands on the straight route
        return [o for k in range(n + 1) for o in carry_overlaps(env, name, grasp, start + (goal - start) * k / n)]

    def _free(self, q0, q1, seed, iters=None):
        env, iters = self.env, self.free_iters if iters is None else iters
        q0, q1 = np.asarray(q0, float), np.asarray(q1, float)

        def compute():
            self.counters["free_moves"] += 1
            try:
                with rrt_iterations(iters), smoothing_rounds(self.smoothing):
                    return env.plan_free_move(q0, q1, seed)
            except RuntimeError as error:
                self.counters["free_move_failures"] += 1
                text = str(error)
                for end, q in (("start", q0), ("goal", q1)):
                    if f"{end} configuration is in collision" in text:
                        raise Failure("free_move", "structure" if env._static_hits(q) else "object",
                                      env._object_hits(q, every=True), text) from None
                n = max(2, int(np.abs(q1 - q0).max() / 0.1))         # what stands on the straight move
                objects = {o for k in range(n + 1) for o in env._object_hits(q0 + (q1 - q0) * k / n, every=True)}
                raise Failure("free_move", "route", objects, text, capped=True) from None

        key = (q0.tobytes(), q1.tobytes(), seed, env._check_width, env.data.qpos[env.grip_qadr].tobytes(),
               self._world())
        return self._cached(self._frees, key, iters, compute)

    def _branch(self, name, cell, grasp, branch, q_grasp, q0, seed, iters):
        """The source's segments for one IK solution, cheap stages first and the free move last."""
        from ..scene_adapter import S
        axis, at = grasp["approach"], grasp["position"]
        up = at + np.array([0, 0, S.CARRY_LIFT])
        back = self._chain("approach", q_grasp, at, [at - axis * S.PRE_DIST], grasp)
        lift = self._chain("lift", q_grasp, at, [up], grasp)
        route = self._route(name, cell, grasp, seed, iters[0])
        points = [np.array([x, y, up[2]]) for x, y in route[1:]]
        carry = self._chain("carry", lift[-1], up, points, grasp)
        put = np.array([*route[-1], at[2]])
        lower = self._chain("lower", carry[-1], points[-1] if points else up, [put], grasp)
        for distance in RETREATS:
            try:
                retreat = self._chain("retreat", lower[-1], put,
                                      [put - axis * (distance or S.PRE_DIST)], grasp)
                break
            except Failure:
                if distance == RETREATS[-1]:
                    raise
        move = self._free(q0, back[-1], seed, iters[1])
        width = grasp["open_width"]
        segments = [("open", "grip", width), ("to_hover", "joint", move), ("approach", "cart", back[::-1]),
                    ("close", "grip", None), ("lift", "cart", lift), ("carry", "cart", carry),
                    ("lower", "cart", lower), ("release", "grip", width), ("retreat", "cart", retreat)]
        return {"feasible": True, "reason": "", "name": name, "goal": cell, "grasp_id": grasp["id"],
                "branch": branch, "carry_xy": route, "seed": seed, "azimuth": grasp["azimuth_deg"],
                "level": grasp["grasp_level"],
                "segments": [{"phase": p, "kind": k, "grip" if k == "grip" else "q": v}
                             for p, k, v in segments]}

    def free_to_ready(self, seed=0):
        """Joint path from the present arm pose to ``q_ref``, or None. Fingers as they are now."""
        try:
            return self._free(self.env.q_now(), self.env.q_ready, seed)
        except Failure:
            return None
