"""Clearance fields of the actions of one scene at one shelf height, and the search over them (method M7).

An action moves object ``j`` from its start to a cell. A *realisation* x of it is a grasp, an IK branch and a carry
route. Its clearance field is one number per cell,

    M_x(c) = min over the motion of min(arm shadow - 5 mm, hand and carried object - 6 mm)      (distance to c),

and an object with footprint radius r at cell c obstructs x exactly when M_x(c) < r. So

    O_h(x) = {(o, c) : M_x(c) < r_o}

is known for all objects and cells after one evaluation, and an action is possible among objects ``where`` iff some
realisation has no pair of ``where`` in its O_h(x). Everything the shelf height does to the discrete problem is in
the set of realisations and in these numbers.

``Fields`` computes them lazily. ``Search`` chooses objects, order and cells with them. Both predict: the executor
plans and checks every step again with the source functions, and a prediction that fails is taken back.
"""

from itertools import combinations, permutations
import math
import time

import numpy as np

from .hypo import REMOVED, Guide, Shared, more_solutions
from .motion import DISTINCT, N_RANDOM, RETREATS, Failure, Motion, solve_ik
from .planar import BANDS, GAP, PITCH, SIDE, X0, Planar, cell_xy, half_widths
from .shadow import CENTRES, NUMBER, Chains, Shadow
from .streams import MAX_MOVES, REPAIRS, TARGET, Sweep, as_sequence

ARM = 0.005                       # OBJECT_MARGIN of the source
CHUNK = 8                         # realisations evaluated together
RES = 15                          # route grid points per cell pitch (5 mm)
EDGE = 11                         # grid points beyond the outer cell centres; the source allows 11.25
WIDE = 0.002                      # m, extra room asked from a searched route before it is straightened
SPACING = 0.08                    # rad between tested poses of a free move (the source's own check uses 0.02)
PLACED = 0.003                    # m, allowance for where a moved object really stands
SEEDS = 3                         # enterable branches used as IK starts per other grasp
STARTS = 20                       # random IK starts per grasp in the first pass; later passes use N_RANDOM
HINTS = 6                         # realisations handed to the executor per step
QUERIES = 60                      # actions evaluated per set of objects in the first pass; grows with the pass


class Planned(Motion):
    """The executor's motion layer with two shortcuts in front of the source's random searches: a carry route from the
    grid in the plane, and free moves that leave the shelf the way the hand came. Both pass the source's checks, or
    the source searches as before."""

    fields = None

    def _route(self, name, cell, grasp, seed, iters):
        if self.fields is not None:
            where = {o: c for o, c in self.fields.standing().items() if o != name}
            route = self.fields.route(name, grasp["azimuth_deg"], cell, where)
            if route is not None and self._route_ok(name, grasp, route):
                return route
        return super()._route(name, cell, grasp, seed, iters)

    def _route_ok(self, name, grasp, route):
        """The source's footprint rule every 3 mm, with the objects where they really stand."""
        points = np.concatenate([[a + (b - a) * k / n for k in range(n + 1)] for a, b in zip(route, route[1:])
                                 for n in [max(2, int(np.linalg.norm(b - a) / 0.003))]])
        planar = self.fields.planar
        return not any(planar.blocks(name, grasp["azimuth_deg"], self.env.obj_pos(o)[:2] - points, o).any()
                       for o in planar.names if o != name)

    # -- free moves

    def _free(self, q0, q1, seed, iters=None):
        """The source's free move, with one kind of path tried before its random search: pull the hand straight back
        out of the shelf, cross in front of it, go straight in. Same checks, same smoothing."""
        if not (self.free_iters if iters is None else iters):
            return super()._free(q0, q1, seed, iters)
        from ..scene_adapter import S
        before = S.RRTConnect

        def planner(*args, **options):
            made = before(*args, **options)
            search = made.plan
            made.plan = lambda a, b: self._ways(made, search, a, b) or search(a, b)
            return made

        S.RRTConnect = planner
        try:
            return super()._free(q0, q1, seed, iters)
        finally:
            S.RRTConnect = before

    def _ways(self, made, search, a, b):
        self.counters["ways"] = self.counters.get("ways", 0) + 1
        if not made.is_free(a) or not made.is_free(b):
            return None
        sides = []
        for q in (a, b):
            path = [q]
            for p in self.out(q):
                if not made.is_free(p) or not made.edge_free(path[-1], p):
                    break
                path.append(p)
            sides.append(path)
        one, two = sides
        for middle in ([], [self.env.q_ready]):
            line = [one[-1], *middle, two[-1]]
            if all(made.is_free(q) for q in middle) and all(made.edge_free(p, q) for p, q in zip(line, line[1:])):
                self.counters["ways_found"] = self.counters.get("ways_found", 0) + 1
                return [*one, *middle, *two[::-1]]
        home = self.env.q_ready                 # random search only for the part that is left: usually the way in
        by_home = made.is_free(home) and made.edge_free(one[-1], home)
        if not by_home and len(one) + len(two) == 2:
            return None
        middle = search(home if by_home else one[-1], two[-1])
        if middle:
            self.counters["ways_searched"] = self.counters.get("ways_searched", 0) + 1
            return [*one, *middle[0 if by_home else 1:-1], *two[::-1]]
        return None

    def out(self, q):
        """Arm poses that take the level hand of ``q`` straight back, away from the grid, as far as the arm can."""
        if not hasattr(self, "_outs"):
            self._outs, self._chains_out = {}, Chains(self)
            self._chains_out.patient = True
        key = q.tobytes()
        if key not in self._outs:
            p, R, _ = self.kinematics(q[None])
            p, R = p[0], R[0]
            path = []
            if abs(R[2, 2]) < 0.05 and self.OUT[0] < p[0] and abs(p[1]) < self.OUT[1]:
                away = [t for t in np.arange(0.015, 0.45, 0.015)
                        if self.OUT[0] < (p - R[:, 2] * (t - 0.015))[0] and abs((p - R[:, 2] * (t - 0.015))[1]) < self.OUT[1]]
                row = q, p, [p - R[:, 2] * away[-1]], R
                path = self._chains_out.reach([row])[0][1:][2::3]
            self._outs[key] = path
        return self._outs[key]

    OUT = 0.17, 0.33              # m: a pad centre nearer to the base, or farther to a side, is out of the grid


class Pick:
    __slots__ = "name", "grasp", "branch", "grasp_q", "path", "lifted", "margin"

    def __init__(self, *values):
        self.name, self.grasp, self.branch, self.grasp_q, self.path, self.lifted, self.margin = values

    @property
    def hover(self):
        return self.path[0]


class Move:
    """A realisation: ``pick`` carried along ``route`` and put down, with its clearance field."""
    __slots__ = "pick", "route", "margin", "path"

    def __init__(self, *values):
        self.pick, self.route, self.margin, self.path = values

    @property
    def end(self):
        return self.path[-1]

    @property
    def hint(self):
        return self.pick.grasp["id"], self.pick.branch


class Fields:
    def __init__(self, view, layer):
        self.view, self.layer, self.env = view, layer, layer.env
        layer.n_random = STARTS
        self.planar, self.shadow, self.chains = Planar(view), Shadow(layer.env), Chains(layer)
        self.radius, self.goal = self.planar.radius, tuple(view["goal"])
        self.start = {n: NUMBER[tuple(c)] for n, c in view["initial_cells"].items()}
        self._maps, self._picks, self._grasps, self._moves, self._routes, self._templates = {}, {}, {}, {}, {}, {}
        self.counters = {"picks": 0, "moves": 0, "routes": 0}
        self._enter = {}

    # -- numbers

    def obstructed(self, margin, where):
        """Does any object of ``where`` {name: cell number} stop a motion with this field? A moved object counts as
        a little larger, because it is put down a little beside its cell centre."""
        return any(margin[c] < self.radius[o] + (PLACED if c != self.start[o] else 0) for o, c in where.items())

    def blockers(self, margin, where=None):
        return frozenset(o for o, c in (where or self.start).items() if margin[c] < self.radius[o])

    def hand(self, name, azimuth, points):
        """Field of the hand and the carried object with its centre at ``points``: [cell]."""
        d = CENTRES[None] - np.atleast_2d(points)[:, None]
        return self._outline(name, azimuth, d).min(0) - GAP

    def _outline(self, name, azimuth, d):
        a = math.radians(azimuth)
        across = np.abs(d @ np.array([-math.sin(a), math.cos(a)]))
        along = d @ np.array([math.cos(a), math.sin(a)])
        out = np.hypot(d[..., 0], d[..., 1]) - self.radius[name]
        for (lo, hi), ey in zip(BANDS, half_widths(self.planar.width(name, azimuth))):
            out = np.minimum(out, np.hypot(np.maximum(across - ey, 0),
                                           np.maximum(np.abs(along - (lo + hi) / 2) - (hi - lo) / 2, 0)))
        return out

    def along(self, name, azimuth, route):
        """The same field over a whole route, sampled every 3 mm as in the source."""
        points = []
        for a, b in zip(route, route[1:]):
            n = max(2, int(np.linalg.norm(b - a) / 0.003))
            points += [a + (b - a) * k / n for k in range(n + 1)]
        return self.hand(name, azimuth, np.array(points))

    # -- arm motions, many at a time

    def _arm(self, rows, widths, skip=1):
        """[(path, field of the arm) or None, ...] for chains ``rows``. The first pose belongs to the chain before."""
        paths = self.chains(rows)
        keys = [(self.chains.key(*row), w) for row, w in zip(rows, widths)]
        new = {k: p for k, p in zip(keys, paths) if p is not None and k not in self._maps}
        if new:
            lengths = [len(p) - skip for p in new.values()]
            all_ = self.shadow([q for p in new.values() for q in p[skip:]],
                               np.repeat([k[1] for k in new], lengths)) if sum(lengths) else np.empty((0, len(CENTRES)))
            for key, part in zip(new, np.split(all_, np.cumsum(lengths)[:-1])):
                self._maps[key] = part.min(0) - ARM if len(part) else np.full(len(CENTRES), np.inf)
        return [None if p is None else (p, self._maps[k]) for p, k in zip(paths, keys)]

    def grasps(self, name):
        if name not in self._grasps:
            self._grasps[name] = self.layer.grasps(name)
        return self._grasps[name]

    def restrict(self, name, most):
        """Leave out the grasp directions that need more than ``most`` neighbours gone: the hand overlaps them at
        every height. Saves their IK. Must come before the first question about ``name``."""
        grasps, there = self.grasps(name), {o: c for o, c in self.start.items() if o != name}
        at = CENTRES[self.start[name]]
        self._grasps[name] = {g: v for g, v in grasps.items()
                              if len(self.blockers(self.hand(name, v["azimuth_deg"], at), there)) <= most}

    def solve(self, name):
        """IK of the kept grasps only, stored where ``Motion.solutions`` looks for it."""
        layer = self.layer
        if name not in layer._solved:
            kept = self.grasps(name)
            found = layer._solve(kept) if kept else {}
            layer._solved[name] = layer.initial[name][:2].copy(), {g: found.get(g, []) for g in layer.grasps(name)}
        return layer._solved[name][1]

    def picks(self, name):
        """Every grasp and branch of ``name`` whose approach and lift work for the arm alone, with its field."""
        if name not in self._picks:
            grasps, solved = self.grasps(name), self.solve(name)
            found = self._pick([(grasps[g], k, q) for g, kept in solved.items() if g in grasps
                                for k, q in enumerate(kept) if q is not None], name)
            self._picks[name] = found + self._pick(self.spread(name, found), name)
        return self._picks[name]

    def _pick(self, todo, name):
        from ..scene_adapter import S
        found, hands = [], {}
        self.counters["picks"] += len(todo)
        back = self._arm([(q, g["position"], [g["position"] - g["approach"] * S.PRE_DIST], g["R"]) for g, _, q in todo],
                         [g["open_width"] for g, *_ in todo], 0)
        todo = [(*item, b) for item, b in zip(todo, back) if b]
        lift = self._arm([(q, g["position"], [g["position"] + np.array([0, 0, S.CARRY_LIFT])], g["R"]) for g, _, q, _ in todo],
                         [g["open_width"] for g, *_ in todo])
        for (g, k, q, b), l in zip(todo, lift):
            if l:
                a = g["azimuth_deg"]
                if a not in hands:
                    hands[a] = self.hand(name, a, g["position"][:2])
                found.append(Pick(name, g, k, q, [*b[0][::-1], *l[0][1:]], l[0][-1], np.minimum(np.minimum(b[1], l[1]), hands[a])))
        return found

    def moves(self, pairs, cell):
        """[Move or None, ...] for (pick, route) pairs that end at ``cell``: carry, lower and retreat of the arm alone."""
        from ..scene_adapter import S
        keys = [(p.name, p.grasp["id"], p.branch, p.lifted.tobytes(), cell, np.asarray(r).tobytes()) for p, r in pairs]
        new = {k: pair for k, pair in zip(keys, pairs) if k not in self._moves}
        self.counters["moves"] += len(new)
        state = {}
        for key, (p, route) in new.items():
            up = p.grasp["position"] + np.array([0, 0, S.CARRY_LIFT])
            points = [np.array([x, y, up[2]]) for x, y in route[1:]]
            state[key] = p, route, p.margin, [p.lifted], up, points
            self._moves[key] = None
        for stage in ("carry", "lower", "retreat"):
            rows, live = [], list(state)
            for p, route, _, path, origin, points in state.values():
                rows.append((path[-1], origin, points, p.grasp["R"]))
            done = self._arm(rows, [state[k][0].grasp["open_width"] for k in live]) if rows else []
            for key, result in zip(live, done):
                p, route, margin, path, origin, points = state.pop(key)
                if result is None:
                    continue
                part, field = result
                margin, put = np.minimum(margin, field), np.array([*route[-1], p.grasp["position"][2]])
                following = [put] if stage == "carry" else [put - p.grasp["approach"] * RETREATS[-1]]
                state[key] = p, route, margin, path + part[1:], points[-1], following
        for key, (p, route, margin, path, *_) in state.items():
            hand = self.along(p.name, p.grasp["azimuth_deg"], route)
            self._moves[key] = Move(p, route, np.minimum(margin, hand), path)
        return [self._moves[k] for k in keys]

    # -- routes in the plane

    def route(self, name, azimuth, cell, where):
        """Carry route of the object's centre among ``where``: straight if possible, else the shortest one on a 5 mm
        grid, straightened. None if the grid has no connection."""
        key = name, azimuth, cell, frozenset(where.items())
        if key not in self._routes:
            a, b = self._grasp_xy(name), cell_xy(cell)
            straight = [a, b]
            if not self.obstructed(self.along(name, azimuth, straight), where):
                self._routes[key] = straight
            else:
                self.counters["routes"] += 1
                self._routes[key] = self._around(name, azimuth, a, b, where)
        return self._routes[key]

    def _grasp_xy(self, name):
        return next(iter(self.layer.grasps(name).values()))["position"][:2].copy() if name not in self._grasps or not \
            self._grasps[name] else next(iter(self._grasps[name].values()))["position"][:2].copy()

    def _around(self, name, azimuth, a, b, where):
        if self.obstructed(self.hand(name, azimuth, np.array([a, b])), where):
            return None
        side = RES * (SIDE - 1) + 1 + 2 * EDGE
        if (name, azimuth) not in self._templates:
            step = PITCH / RES * np.arange(-(side - 1), side)
            offsets = np.stack(np.meshgrid(step, step, indexing="ij"), -1)              # other's centre minus ours
            self._templates[name, azimuth] = self._outline(name, azimuth, offsets) - GAP
        template = self._templates[name, azimuth]
        for extra in (WIDE, 0.0):
            free = np.ones((side, side), bool)
            for o, c in where.items():
                r, k = EDGE + RES * (c // SIDE), EDGE + RES * (c % SIDE)
                # offset index = other - ours + side - 1, for ours = 0 .. side - 1
                part = template[r:r + side, k:k + side][::-1, ::-1]
                free &= part >= self.radius[o] + extra
            corner = np.array([X0, 0.0]) - PITCH * (SIDE - 1) / 2 - EDGE * PITCH / RES
            ends = [tuple(np.clip(np.rint((p - corner) * RES / PITCH).astype(int), 0, side - 1)) for p in (a, b)]
            nodes = shortest(free, *ends)
            if nodes is None:
                continue
            path = [a, *(corner + np.array(n) * PITCH / RES for n in nodes[1:-1]), b]
            path = self._straighten(name, azimuth, path, where)
            if path is not None:
                return path
        return None

    def _straighten(self, name, azimuth, path, where):
        clear = lambda p, q: not self.obstructed(self.along(name, azimuth, [p, q]), where)
        out, at = [path[0]], 0
        while at < len(path) - 1:
            low, high = at + 1, len(path) - 1
            if clear(path[at], path[high]):
                low = high
            else:                                   # visibility is nearly monotone along a shortest path
                while high - low > 1:
                    middle = (low + high) // 2
                    low, high = (middle, high) if clear(path[at], path[middle]) else (low, middle)
                if low == at + 1 and not clear(path[at], path[low]):
                    return None
            out.append(path[low])
            at = low
        return out

    # -- questions

    def act(self, name, cell, where, arm=None, easy_only=False):
        """Realisations of ``name`` -> ``cell`` that nothing in ``where`` stops, the closest to ``arm`` first.

        Evaluates in chunks and stops at the first chunk with a hit. ``easy_only``: only those with a simple free
        move from ``arm``. An empty list is a miss of the sampled grasps, branches and routes, not a proof."""
        where = {o: c for o, c in where.items() if o != name}
        arm = self.env.q_ready if arm is None else arm
        end, rest, room = cell_xy(cell), [], {}
        for p in self.picks(name):
            a = p.grasp["azimuth_deg"]
            if not self.obstructed(p.margin, where):
                if a not in room:
                    room[a] = not self.obstructed(self.hand(name, a, end), where)
                if room[a]:
                    rest.append(p)
        rest.sort(key=lambda p: (not self.enterable(p.hover), np.abs(p.hover - arm).max()))
        for simple in (True, False):               # the free move first: it is cheap and does not depend on ``cell``
            for chunk in self._chunks(name, cell, where, (p for p in rest if self.simple(p, where, arm) == simple)):
                found = [m for m in self.moves(chunk, cell) if m and not self.obstructed(m.margin, where)]
                if found:
                    return found[:HINTS]
            if easy_only:
                break
        return []

    def _chunks(self, name, cell, where, picks):
        """(pick, route) pairs in groups: straight carries as they come, then those that go around something."""
        straight, around = [], []
        for p in picks:
            line = self.route(name, p.grasp["azimuth_deg"], cell, where)
            if line is not None:
                (straight if len(line) == 2 else around).append((p, line))
            if len(straight) == CHUNK:
                yield straight
                straight = []
        for group in (straight, around):
            for k in range(0, len(group), CHUNK):
                yield group[k:k + CHUNK]

    def simple(self, pick, where, arm):
        """Does a simple free move lead from ``arm`` to this pick?"""
        return self.transit(arm, pick.hover, pick.grasp["open_width"], {**where, pick.name: self.start[pick.name]})

    # -- free moves

    def standing(self):
        """The cell every object is in now, in the executor's world."""
        return {o: int(np.abs(CENTRES - self.env.obj_pos(o)[:2]).max(1).argmin()) for o in self.start}

    def transit(self, a, b, width, where):
        """Is one of the simple free moves open: straight in joint space, or out of the shelf, across (perhaps by way
        of the ready pose) and in? A quick test of what ``Planned._ways`` does later with the source checks."""
        free = lambda field: field is not None and not self.obstructed(field, where)
        if free(self.line(a, b, width, a, b)):
            return True
        sides = [[a, *self.layer.out(a)], [b, *self.layer.out(b)]]
        if not all(free(self.polyline(p, width)) for p in sides if len(p) > 1):
            return False
        c, d, home = sides[0][-1], sides[1][-1], self.env.q_ready
        return free(self.line(c, d, width)) or free(self.line(c, home, width)) and free(self.line(home, d, width))

    def enterable(self, hover):
        """Can the arm get from the ready pose to this hover pose and back along a straight joint motion, with
        nothing but the shelf there?"""
        key = hover.tobytes()
        if key not in self._enter:
            home, hits = self.env.q_ready, self.env._static_hits
            n = max(2, int(np.ceil(np.abs(hover - home).max() / SPACING)))
            self._enter[key] = not any(hits(home + (hover - home) * k / n) for k in range(n, 0, -1))
        return self._enter[key]

    def spread(self, name, found):
        """More branches from the enterable ones: each serves as IK start for the other grasps of the object, the
        nearest directions first. A pose near an enterable one usually is enterable too."""
        good = [p for p in found if self.enterable(p.hover)]
        have = {p.grasp["id"] for p in good}
        turn = lambda a, b: abs((a["azimuth_deg"] - b["azimuth_deg"] + 180) % 360 - 180)
        rows = [(g, p) for g in self.grasps(name).values() if g["id"] not in have
                for p in sorted(good, key=lambda p: (turn(p.grasp, g), p.grasp["grasp_level"] != g["grasp_level"]))[:SEEDS]]
        if not rows:
            return []
        q, e_p, e_r = solve_ik(self.layer.kinematics, self.env.jrange, self.env.q_home, np.array([g["position"] for g, _ in rows]),
                               np.array([g["R"] for g, _ in rows]), np.array([p.grasp_q for _, p in rows]), clock=self.layer.clock)
        kept, new = self.layer._solved[name][1], []
        for (g, _), q, ep, er in zip(rows, q, e_p, e_r):
            branches = kept[g["id"]]
            if ep < 1e-4 and er < 1e-4 and all(np.linalg.norm(q - b) > DISTINCT for b in branches if b is not None) \
                    and not self.env._static_hits(q):
                branches.append(q.copy())
                new.append((g, len(branches) - 1, q))
        return new

    def line(self, a, b, width, *ends):
        """Field of a straight joint motion; ``ends`` (default: none) are the ends of the whole free move, near
        which the source asks for less room. None if the arm meets the shelf or itself."""
        if not ends and a.tobytes() > b.tobytes():
            a, b = b, a
        n = max(2, int(np.ceil(np.abs(b - a).max() / SPACING)))
        return self._sweep_of([a + (b - a) * k / n for k in range(n + 1)], width, ends)

    def polyline(self, path, width):
        return self._sweep_of(path, width, path[:1])

    def _sweep_of(self, path, width, ends):
        key = "free", path[0].tobytes(), path[-1].tobytes(), width, len(ends)
        if key not in self._maps:
            self.counters["sweeps"] = self.counters.get("sweeps", 0) + 1
            if any(self.env._static_hits(q) for q in path):
                self._maps[key] = None
            else:
                near = np.array([min((np.abs(q - e).max() for e in ends), default=1.0) for q in path])
                room = ARM + (0.02 - ARM) * np.minimum(1.0, near / 0.2)
                self._maps[key] = (self.shadow(path, width) - room[:, None]).min(0)
        return self._maps[key]

    def new_starts(self, names, seed):
        """More IK solutions. Known branches keep their number."""
        kept = {n: self.grasps(n) for n in names}
        self.layer.grasps = lambda name, position=None: kept[name]
        try:
            for name in names:
                self.solve(name)
                at, known = self.layer._solved[name]
                self.layer._solved[name] = at, {g: v for g, v in known.items() if g in kept[name]}
                more_solutions(self.layer, name, seed)
                at, now = self.layer._solved[name]
                self.layer._solved[name] = at, {g: now.get(g, []) for g in known}
        finally:
            del self.layer.grasps
        self._picks.clear()


def shortest(free, start, goal):
    """Nodes of a shortest 8-neighbour path on a boolean grid, or None. Wave front in numpy."""
    if not (free[start] and free[goal]):
        free = free.copy()
        free[start] = free[goal] = True              # the ends were checked exactly
    number, front, n = np.full(free.shape, -1, np.int32), np.zeros(free.shape, bool), 0
    front[start] = True
    left = free.copy()
    while front.any():
        number[front] = n
        if front[goal]:
            break
        left &= ~front
        wide = front.copy()
        wide[1:] |= front[:-1]
        wide[:-1] |= front[1:]
        out = wide.copy()
        out[:, 1:] |= wide[:, :-1]
        out[:, :-1] |= wide[:, 1:]
        front, n = out & left, n + 1
    if number[goal] < 0:
        return None
    path = [goal]
    while path[-1] != start:
        r, c = path[-1]
        options = [(r + i, c + j) for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1))
                   if 0 <= r + i < free.shape[0] and 0 <= c + j < free.shape[1]]
        path.append(next(o for o in options if number[o] == number[r, c] - 1))
    return path[::-1]


class Search(Sweep):
    """M7. The loop over passes, sizes and repairs is the one of M6; what is new is how a set of objects, an order and
    cells are chosen.

    Sets: O_h(x) of every target realisation, so the smallest sets come out directly instead of by asking for every
    combination. Orders: an object can only move after the blockers of one of its picks. Cells: a cell is scored by
    the share of target realisations, and of picks of the objects still to move, that survive an object there.
    A first round asks for a simple free move at every step and for cells that leave a known target realisation
    alive; the second drops the first demand, the third both. ``rank=False`` takes the cells in random order.
    """

    def __init__(self, view, fields, seed, max_moves=MAX_MOVES, rank=True):
        super().__init__(view, self, seed, max_moves, lazy=True, repairs=REPAIRS)
        self.fields, self.rank, self.hints, self._next, self._family = fields, rank, None, None, None
        self._learned, self._news = {}, False
        self.number_of = {c: NUMBER[c] for c in self.cells}
        self.counters.update(cpu_s=0.0, actions=0, sets_from_fields=0, sets_with_detour=0, orders_refused=0)
        for name in self.objects:
            fields.restrict(name, max_moves - 1)          # what is moved before it, at most
        fields.restrict(TARGET, max_moves)

    def next(self):
        began = time.process_time()
        try:
            item = super().next()
            self.hints = self._next if item and item[1] == "sweep" else None
            return item
        finally:
            self.counters["cpu_s"] += time.process_time() - began

    def new_pass(self, number):
        """More IK starts; from the second new pass on slow branches too."""
        fields = self.fields
        fields.chains.patient, fields.layer.n_random = number > 1, N_RANDOM
        names = [TARGET, *(n for n in self.objects if n in fields._picks)]
        fields.new_starts(names, fields.layer.ik_seed + 1000 * number)
        self._family, self._learned = None, {}

    # -- which objects

    def family(self):
        """[(realisation, objects at their start that stop it), ...] for the target on a straight carry."""
        if self._family is None:
            f, pairs, lines = self.fields, [], {}
            others = {o: c for o, c in f.start.items() if o != TARGET}
            for p in f.picks(TARGET):
                a = p.grasp["azimuth_deg"]
                if a not in lines:
                    line = [p.grasp["position"][:2].copy(), cell_xy(f.goal)]
                    lines[a] = line, f.along(TARGET, a, line)
                if len(f.blockers(np.minimum(p.margin, lines[a][1]), others)) <= self.limit:
                    pairs.append((p, lines[a][0]))
            self._family = [(m, f.blockers(m.margin, others)) for m in f.moves(pairs, f.goal) if m]
        return self._family

    def _others(self, gone=()):
        return {o: c for o, c in self.fields.start.items() if o != TARGET and o not in gone}

    def _as_found(self, size, number):
        subsets = [frozenset(s) for s in combinations(self.objects, size)]
        count = {s: sum(b <= s for _, b in self.family()) for s in subsets}
        direct = sorted((s for s in subsets if count[s]), key=lambda s: -count[s])
        f = self.fields
        hands = {a: f.blockers(f.hand(TARGET, a, cell_xy(f.goal)), self._others())
                 for a in {p.grasp["azimuth_deg"] for p in f.picks(TARGET)}}
        need = {f.blockers(p.margin, self._others()) | hands[p.grasp["azimuth_deg"]] for p in f.picks(TARGET)}
        for subset in direct:
            if size > self.limit:
                return
            self.counters["subsets_asked"] += 1
            self.counters["sets_from_fields"] += 1
            yield tuple(sorted(subset))
        for subset in subsets:
            if size > self.limit:
                return
            if count[subset] or not any(b <= subset for b in need):
                continue
            self.counters["subsets_asked"] += 1
            if f.act(TARGET, f.goal, self._others(subset)):
                self.counters["sets_with_detour"] += 1
                yield tuple(sorted(subset))

    # -- in which order, and where to

    def orders(self, subset):
        """Orders in which every object can be picked once those before it are gone, the freest first."""
        f, result = self.fields, []
        for order in permutations(subset):
            free = [sum(not f.obstructed(p.margin, {o: c for o, c in f.start.items() if o != n and o not in order[:k]})
                        for p in f.picks(n)) for k, n in enumerate(order)]
            if all(free):
                result.append((-min(free, default=0), order))
            else:
                self.counters["orders_refused"] += 1
        return [order for _, order in sorted(result)]

    def _learn(self, gone, name):
        """``name`` had no move left among the cells chosen for ``gone``. Look at all its moves with ``gone`` out of
        the shelf. From now on the cells for ``gone`` are chosen so that one of these survives; if there is none, no
        choice of cells can help and the order is given up."""
        f = self.fields
        rest = {o: c for o, c in f.start.items() if o not in gone and o != name}
        self._learned[gone, name] = [(NUMBER[c], m) for c in self.cells for m in f.act(name, c, rest)]
        self._news = True
        self.counters["lessons"] = self.counters.get("lessons", 0) + 1

    def _place(self, subset, number, dead=()):
        f, rng = self.fields, self._rng(number, *(self.objects.index(n) for n in subset))
        targets = [m for m, b in self.family() if b <= set(subset)] or f.act(TARGET, f.goal, self._others(subset))

        def search(order, moved, alive, arm, before, strict, easy):
            where = {**f.start, **moved}
            if not order:
                if (before, TARGET) in dead:
                    return None
                there, pose = {o: c for o, c in where.items() if o != TARGET}, f.env.q_ready if arm is None else arm
                last = sorted((m for m in alive if not f.obstructed(m.margin, there)),
                              key=lambda m: (not f.enterable(m.pick.hover), np.abs(m.pick.hover - pose).max()))
                last = [m for m in last if f.simple(m.pick, there, pose)] or f.act(TARGET, f.goal, there, pose, True) or (
                    [] if easy else last or f.act(TARGET, f.goal, there, pose))
                return [(TARGET, f.goal, last[:HINTS])] if last else None
            name, later = order[0], order[1:]
            if (before, name) in dead:
                return None
            r, score, usable = f.radius[name], np.zeros(len(CENTRES)), np.ones(len(CENTRES), bool)
            groups, gone = [[m.margin for m in alive]], {n for n, _ in before} | {name}
            for k, other in enumerate(later):
                first = frozenset(gone | set(later[:k]))
                present = {o: c for o, c in where.items() if o != other and (o not in first or o in moved)}
                known = self._learned.get((first, other)) if strict else None
                group = f.picks(other) if known is None else [m for c, m in known if c not in moved.values()]
                groups.append([x.margin for x in group if not f.obstructed(x.margin, present)])
            for k, group in enumerate(groups):
                share = (np.array(group) >= r + PLACED).mean(0) if group else np.zeros(len(CENTRES))
                score += share
                usable &= (share > 0) if k or strict else True
            cells = [self.cells[k] for k in rng.permutation(len(self.cells))]
            cells = [c for c in cells if NUMBER[c] not in moved.values() and usable[NUMBER[c]]]
            if self.rank:
                home = CENTRES[f.start[name]]
                cells.sort(key=lambda c: (-round(10 * score[NUMBER[c]] / len(groups)), np.linalg.norm(cell_xy(c) - home)))
            stuck = True
            for cell in cells:
                if (before, name, cell) in dead:
                    continue
                k = NUMBER[cell]
                left_alive = [m for m in alive if m.margin[k] >= r + PLACED]
                if not left_alive and not f.act(TARGET, f.goal, {o: c for o, c in {**where, name: k}.items() if o not in later}):
                    continue                              # no way for the target around this cell either
                if left[0] <= 0:
                    return None
                left[0] -= 1
                self.asked += 1
                self.counters["actions"] += 1
                moves = f.act(name, cell, where, arm, easy)
                if not moves:
                    continue
                stuck = False
                rest = search(later, {**moved, name: k}, left_alive, moves[0].end, (*before, (name, cell)), strict, easy)
                if rest is not None:
                    return [(name, cell, moves), *rest]
                if self._news:
                    return None
            if stuck and before and not easy and (frozenset(moved), name) not in self._learned:
                self._learn(frozenset(moved), name)
            return None

        orders = self.orders(subset)
        for strict, easy in ((True, True), (True, False), (False, False)):
            left = [QUERIES * (number + 1)]
            for order in orders:
                self._news, found = True, None
                while self._news and found is None:                    # again after each lesson
                    self._news = False
                    found = search(order, {}, targets, None, (), strict, easy)
                if found is not None:
                    self._next = [[m.hint for m in moves] for *_, moves in found]
                    return as_sequence([(n, c) for n, c, _ in found[:-1]])
        return None


class FastGuide(Guide):
    """The guidance layer of M6 with the primitives of M7: clearance maps instead of contact queries per object and
    place, chains of all branches at once, carry routes on the grid. The questions and the search stay those of M6."""

    fields = None

    def __init__(self, *args, **options):
        super().__init__(*args, **options)
        self._seen, self._ready = {}, set()

    def _touches(self, path, key):
        *head, name, at = key
        head = *head, self.env._check_width
        if head not in self._seen:
            self._seen[head] = self.fields.shadow(path[1:], self.env._check_width).min(0) - ARM
        cell = self.fields.start[name] if at is None else NUMBER[tuple(at)]
        self._touch[key] = bool(self._seen[head][cell] < self.fields.radius[name])
        return self._touch[key]

    def _route(self, name, cell, grasp, seed, iters):
        where = {o: self.fields.start[o] if at is None else NUMBER[tuple(at)] for o, at in self.where
                 if o != name and at != REMOVED}
        route = self.fields.route(name, grasp["azimuth_deg"], cell, where)
        if route is None:
            raise Failure("carry_route", "route", self._route_objects(name, cell, grasp, ""), "no route on the grid")
        return route

    def prefetch(self, name):
        """Approach and lift of all branches at once, into the shared cache of arm chains."""
        from ..scene_adapter import S
        grasps, rows = self.grasps(name), []
        for g, kept in self.solutions(name).items():
            at, axis = grasps[g]["position"], grasps[g]["approach"]
            for q in kept:
                rows += [(q, at, [at - axis * S.PRE_DIST], grasps[g]["R"]), (q, at, [at + np.array([0, 0, S.CARRY_LIFT])], grasps[g]["R"])]
        self.fields.chains(rows)

    def plan(self, name, *args, **options):
        if name not in self._ready:
            self._ready.add(name)
            self.prefetch(name)
        return super().plan(name, *args, **options)


class Fast(Shared):
    """M6F: the guidance of M6 on ``FastGuide``."""
    Layer = FastGuide

    def __init__(self, view, h, clock, ik_seed, ceiling_relaxed=False, *, layer, **options):
        super().__init__(view, h, clock, ik_seed, ceiling_relaxed, layer=layer, **options)
        self.layer.fields, self.layer.n_random = layer.fields, STARTS

    def new_pass(self, number):
        self.layer.n_random = N_RANDOM
        super().new_pass(number)
