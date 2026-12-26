"""Clearance maps: what a motion of the arm leaves free, for every cell at once.

In this benchmark an object is a column: the arm may not pass over it. So an object with footprint radius r at cell c
stops an arm configuration exactly when the arm, projected on the table plane, comes closer to c than r + margin.
``Shadow`` computes the distance of that projection to all cells. One evaluation of a motion then answers "is it
stopped?" for every object at every cell. The source asks the same question object by object and place by place.

``Chains`` is the source's Cartesian chain (sequential IK, structure check, jump rule) for many rows in lockstep.
Both only predict. The executor checks every segment of a plan again with the source functions.
"""

import numpy as np

from .motion import classify_chain, rotation_error
from .planar import SIDE, cell_xy

CELLS = [(r, c) for r in range(SIDE) for c in range(SIDE)]
NUMBER = {cell: k for k, cell in enumerate(CELLS)}
CENTRES = np.array([cell_xy(c) for c in CELLS])
FAR = 0.25                   # m: a geometry whose bounding sphere is farther from every cell is skipped
AXES = 16                    # projection axes over half a circle; both ends of each are used
SLOW = 20                    # IK iterations at one point after which a row counts as slow (most need 2 to 5)
KEPT = 120                   # directions on the sphere whose extreme vertices represent a hull


def sphere(n):
    k = np.arange(n) + 0.5
    z, a = 1 - 2 * k / n, np.pi * (1 + 5 ** 0.5) * k
    return np.stack([np.sqrt(1 - z * z) * np.cos(a), np.sqrt(1 - z * z) * np.sin(a), z], 1)


def corners(model, geom):
    """Points whose hull is the collision shape of a mesh or box geometry, in its own frame."""
    kind, size = int(model.geom_type[geom]), model.geom_size[geom]
    if kind == 6:                                                                   # mjGEOM_BOX
        return np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]) * size
    if kind != 7:                                                                   # mjGEOM_MESH
        raise RuntimeError(f"Unexpected collision shape {kind}")
    mesh = int(model.geom_dataid[geom])
    at, first = int(model.mesh_graphadr[mesh]), int(model.mesh_vertadr[mesh])
    points = model.mesh_vert[first:first + int(model.mesh_vertnum[mesh])]
    if at >= 0:                                                                     # its convex hull
        n = int(model.mesh_graph[at])
        points = points[model.mesh_graph[at + 2 + n:at + 2 + 2 * n]]
    return points[np.unique((sphere(KEPT) @ points.T).argmax(1))].astype(float)


class Shadow:
    def __init__(self, env):
        import mujoco
        self.kinematics, self.model, self.data = mujoco.mj_kinematics, env.model, mujoco.MjData(env.model)
        self.env, self.geoms = env, np.asarray(env._robot_geoms)
        self.points = [corners(env.model, g).astype(np.float32).T for g in self.geoms]
        self.bound = env.model.geom_rbound[self.geoms]
        self.links = [env.model.body(env.model.geom_bodyid[g]).name for g in self.geoms]
        self.board = float(env.levels[0]["z"])
        angle = np.pi * np.arange(AXES) / AXES
        self.axes = np.concatenate([np.stack([np.cos(angle), np.sin(angle), 0 * angle], 1), [[0, 0, 1]]]).astype(np.float32)
        self.along = (self.axes[:AXES, :2] @ CENTRES.T).astype(np.float32)           # [axis, cell]
        self.data.qpos[:] = env.data.qpos
        self.waypoints = 0

    def poses(self, path, widths):
        """(positions [waypoint, geometry, 3], rotations [waypoint, geometry, 3, 3]). ``widths``: finger opening, one
        number or one per waypoint."""
        d, env, g = self.data, self.env, self.geoms
        p, R = np.empty((len(path), len(g), 3), np.float32), np.empty((len(path), len(g), 9), np.float32)
        widths = np.broadcast_to(widths, len(path))
        for k, (q, width) in enumerate(zip(path, widths)):
            if not k or width != widths[k - 1]:
                d.qpos[env.grip_qadr] = env._finger_q(width)
            d.qpos[env.qadr] = q
            self.kinematics(self.model, d)
            p[k], R[k] = d.geom_xpos[g], d.geom_xmat[g]
        return p, R.reshape(len(path), len(g), 3, 3)

    def __call__(self, path, widths, by_link=False):
        """Distance (m) of the arm's shadow to each cell centre: [waypoint, cell], or [waypoint, geometry, cell]."""
        self.waypoints += len(path)
        p, R = self.poses(path, widths)
        out = np.full((len(path), len(self.geoms), len(CELLS)), FAR, np.float32)
        gap = np.linalg.norm(p[:, :, None, :2] - CENTRES[None, None].astype(np.float32), axis=-1).min(-1) - self.bound
        for g, points in enumerate(self.points):
            near = np.flatnonzero(gap[:, g] < 0.06)
            if not len(near):
                continue
            along = np.matmul(np.matmul(self.axes, R[near, g]), points)              # [waypoint, axis, vertex]
            shift = p[near, g] @ self.axes.T
            high, low = along.max(-1) + shift, along.min(-1) + shift
            part = np.maximum(self.along[None] - high[:, :AXES, None], low[:, :AXES, None] - self.along[None]).max(1)
            part[high[:, AXES] < self.board - 0.005] = FAR                           # all of it below the board
            out[near, g] = part
        return out if by_link else out.min(1)


class Creeping(Exception):
    """A chain that needs more than ``SLOW`` IK iterations at one point."""


class Chains:
    """The source's ``chain`` without its object check, many rows at once. Results go into the layer's own cache
    of arm chains, under the key and in the form ``Motion.arm_chain`` uses.

    About one row in ten sits at a joint limit, where the IK creeps for its full 60 iterations at every point. Such
    a row is put aside (``slow``, no verdict) until ``patient`` is set."""

    def __init__(self, layer):
        self.layer, self.rows, self.steps, self.ones = layer, 0, 0, 0
        self.patient, self.slow, self.partial = False, set(), {}

    @staticmethod
    def key(q, origin, points, R):
        return tuple(np.asarray(v, float).tobytes() for v in (q, [origin, *points], R))

    def __call__(self, rows):
        """``rows``: [(q, origin, points, R), ...] -> [path or None, ...]. None: no path for the arm alone, or slow."""
        cache, keys = self.layer._arm_chains, [self.key(*row) for row in rows]
        new = {k: row for k, row in zip(keys, rows) if k not in cache and (self.patient or k not in self.slow)}
        if new:
            self._run(new)
        return [None if isinstance(cache.get(k, ()), tuple) else cache[k] for k in keys]

    def one(self, row):
        """The same verdict for a single row, from the source's own ``chain``: what a planner without batches does."""
        cache, key, env = self.layer._arm_chains, self.key(*row), self.layer.env
        if key not in cache and (self.patient or key not in self.slow):
            ik, checks = env.ik, env.object_check

            def capped(p, R, q, iters=60, tol=2e-4):
                q = ik(p, R, q, iters=iters if self.patient else SLOW, tol=tol)
                if not self.patient and max(env.pose_error(q, p, R)) > tol:
                    raise Creeping
                return q

            env.ik, env.object_check = capped, False
            try:
                cache[key] = env.chain(*row)
            except Creeping:
                self.slow.add(key)
            except RuntimeError as error:
                cache[key] = classify_chain(str(error)), str(error)
            finally:
                env.ik, env.object_check = ik, checks
            self.ones += 1
        return None if isinstance(cache.get(key, ()), tuple) else cache[key]

    def reach(self, rows):
        """The part of each chain before its first problem."""
        keys = [self.key(*row) for row in rows]
        self.partial = {}
        self._run({k: row for k, row in zip(keys, rows) if not isinstance(self.layer._arm_chains.get(k), list)})
        return [self.partial.get(k) or self.layer._arm_chains[k] for k in keys]

    def _run(self, new):
        """Every row walks along its own points at its own pace, so that a slow row holds up nobody. The update rule
        and the stopping rules are those of the source's ``ik`` and ``chain``. One addition: an iteration that no
        longer moves (1e-9 rad) is not repeated up to the source's cap of 60; it would return the same pose."""
        from ..scene_adapter import S
        layer, env, cache = self.layer, self.layer.env, self.layer._arm_chains
        lo, hi, keys, damping = env.jrange[:, 0], env.jrange[:, 1], list(new), 1e-4 * np.eye(6)
        if not new:
            return
        points = [S.densify([np.asarray(o, float), *(np.asarray(p, float) for p in ps)], 0.005) for _, o, ps, _ in new.values()]
        paths = [[np.asarray(q, float).copy()] for q, *_ in new.values()]
        R = np.array([row[3] for row in new.values()])
        now = np.array([p[0] for p in paths])
        q, at, tries = np.clip(now, lo, hi), np.ones(len(keys), int), np.zeros(len(keys), int)
        P, rest = np.array([p[min(1, len(p) - 1)] for p in points]), np.tile(env.q_home, (len(keys), 1))
        rest[:, 0], still = np.arctan2(P[:, 1], P[:, 0]), np.zeros(len(keys), bool)
        for k, p in enumerate(points):
            if len(p) < 2:
                cache[keys[k]] = paths[k]
        live = np.array([k for k, p in enumerate(points) if len(p) > 1], int)
        self.rows += len(keys)
        while len(live):
            layer.clock.check()
            p, rot, J = layer.kinematics(q[live])
            dp, dr = P[live] - p, rotation_error(rot, R[live])
            e_p, e_r = np.sqrt((dp ** 2).sum(1)), np.sqrt((dr ** 2).sum(1))
            there = (e_p < 2e-4) & (e_r < 2e-4) | (tries[live] >= 60) | still[live]
            stay = np.ones(len(live), bool)
            if not self.patient:
                stay = tries[live] < SLOW
                self.slow.update(keys[k] for k in live[~stay])
            for i in np.flatnonzero(there & stay):
                k, text = live[i], None
                self.steps += 1
                if e_p[i] > 2e-3 or e_r[i] > 2e-2:
                    text = f"out of reach at {np.round(P[k], 3)}"
                elif hit := env._static_hits(q[k]):
                    text = f"the arm / hand would hit the {', '.join(hit)} near {np.round(P[k], 3)}"
                elif np.max(np.abs(q[k] - now[k])) > 0.12:
                    text = f"IK jumps branch near {np.round(P[k], 3)}"
                if text:
                    cache[keys[k]], stay[i] = (classify_chain(text), text), False
                    self.partial[keys[k]] = paths[k]
                    continue
                now[k] = q[k]
                paths[k].append(q[k].copy())
                at[k], tries[k], still[k] = at[k] + 1, 0, False
                if at[k] >= len(points[k]):
                    cache[keys[k]], stay[i] = paths[k], False
                else:
                    P[k] = points[k][at[k]]
                    rest[k, 0] = np.arctan2(P[k, 1], P[k, 0])
                    dp[i] += P[k] - points[k][at[k] - 1]
            live, dp, dr, J = live[stay], dp[stay], dr[stay], J[stay]
            if not len(live):
                break
            x = q[live]
            pull = 0.1 * (rest[live] - x)
            target = np.concatenate([dp, 0.5 * dr], 1) - np.einsum("nij,nj->ni", J, pull)
            y = np.linalg.solve(J @ J.transpose(0, 2, 1) + damping, target[..., None])[..., 0]
            q[live] = np.clip(x + pull + np.einsum("nij,ni->nj", J, y), lo, hi)
            still[live] = np.abs(q[live] - x).max(1) < 1e-9
            tries[live] += 1
