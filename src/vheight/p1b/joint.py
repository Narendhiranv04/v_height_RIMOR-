"""Search over arrangements: which object next, where to, and by which way of the target, decided together (method J).

M7 fixes a set of objects first, then an order, then cells, all different and all empty from the start. Here a state is an
arrangement, a step is one relocation, and the grammar says which steps exist:

    moves      most relocations
    vacated    may a cell be used that was occupied at the start and is empty now?
    repeats    how many relocations may go to objects that have moved before. The goal cell is then open for a stay in between

**Bound.** In arrangement W every known way of the target and every known pick of an object is stopped by a set of objects.
A set U of objects is *closed* if it contains all that stop one way of the target and can be picked empty one after another.
``Bound.of`` gives the smallest closed set: the relocations still needed if every object that is picked vanished. For the known
motions no plan is shorter (docs/p1b/THEORY.md, proposition 8), so a step is dropped when done + needed exceeds ``moves``.

**Order.** Best first by done + needed, then the deeper one, then the cells that leave most ways and picks of U open. The bound
of a successor needs only look-ups in clearance fields, so it is known before the motion of the step is computed. A motion is
computed when its step is the best one left (lazy).

**Reach.** Where an object can be carried in the plane is one flood fill per hand direction, for all cells at once. Ways of the
target around something come from the smallest sets of objects whose removal connects start and goal in the plane.
"""

from collections import Counter, namedtuple
from heapq import heappop, heappush
import time

import numpy as np

from ..hp.motion import N_RANDOM
from ..hp.obstruct import EDGE, HINTS, PLACED, RES, Fields, Planned
from ..hp.planar import GAP, PITCH, SIDE
from ..hp.shadow import CELLS, CENTRES, NUMBER
from ..hp.streams import TARGET, Stream

GRID = RES * (SIDE - 1) + 1 + 2 * EDGE
NODE = [(EDGE + int(RES * r), EDGE + int(RES * c)) for r, c in CELLS]          # grid point of each cell centre

Grammar = namedtuple("Grammar", "moves vacated repeats", defaults=(5, True, 0))


# ------------------------------------------------------------------------------- motions from any cell


class PlacedMotion(Planned):
    """The executor's layer, which also knows an object that stands somewhere else, under the name ``object@cell``."""

    def ghost(self, name, cell):
        key = f"{name}@{cell}"
        if key not in self.initial:
            at = self.initial[name].copy()
            at[:2] = CENTRES[cell]
            self.initial[key] = at
        return key

    def grasps(self, name, position=None):
        base, _, cell = name.partition("@")
        return super().grasps(base, self.initial[name] if cell and position is None else position)


class Places(Fields):
    """Clearance fields for objects at their start and at other cells."""

    def at(self, name, cell):
        """The name under which the motions of ``name`` standing on ``cell`` are kept."""
        if cell == self.start.get(name):
            return name
        key = self.layer.ghost(name, cell)
        if key not in self.radius:
            self.radius[key], self.planar.objects[key] = self.radius[name], self.planar.objects[name]
            self._grasps[key] = self.layer.grasps(key)
        return key


# -------------------------------------------------------------------------------------------- bound


def minimal(masks):
    """The masks that contain no other one."""
    out = []
    for m in sorted(set(masks), key=lambda m: (m.bit_count(), m)):
        if not any(k & m == k for k in out):
            out.append(m)
    return out


def peeled(needed, picks):
    """(objects of ``needed`` that can be picked one after another, those left). ``picks`` [[mask, ...] per object]."""
    gone, left = 0, needed
    while left:
        free = 0
        for o in bits(left):
            if any(not b & ~gone for b in picks[o]):
                free |= 1 << o
        if not free:
            break
        gone, left = gone | free, left & ~free
    return gone, left


def bits(mask):
    while mask:
        low = mask & -mask
        yield low.bit_length() - 1
        mask ^= low


def closed(ways, picks, limit):
    """Smallest closed set (mask) of at most ``limit`` objects, or None. Best first over sets that must grow.

    If the peeling of U stops with S left, a closed set that contains U picks some object of S before the others of S. The
    objects that stop this pick are not in S, and not all of them have left. So one of these picks has to be added to U."""
    heap, seen = [], set()
    for b in minimal(ways):
        if b.bit_count() <= limit:
            heappush(heap, (b.bit_count(), b))
    while heap:
        size, need = heappop(heap)
        if need in seen:
            continue
        seen.add(need)
        gone, stuck = peeled(need, picks)
        if not stuck:
            return need
        for o in bits(stuck):
            for b in picks[o]:
                more = need | b
                if not b & stuck and more != need and more.bit_count() <= limit and more not in seen:
                    heappush(heap, (more.bit_count(), more))
    return None


def cuts(cover, start, goal, most):
    """Smallest sets of objects whose removal connects two grid points: [mask, ...], each minimal, at most ``most`` objects.
    ``cover`` [grid]: mask of the objects that stop the hand there. Minimum constraint removal on the regions of equal cover."""
    from scipy.ndimage import label
    region, info = np.zeros(cover.shape, int), []
    for value in np.unique(cover):
        if int(value).bit_count() > most:
            continue
        parts, n = label(cover == value, np.ones((3, 3), int))
        region[parts > 0] = parts[parts > 0] + len(info)
        info += [int(value)] * n
    a, b = region[start], region[goal]
    if not a or not b:
        return []
    edges = [set() for _ in range(len(info) + 1)]
    for one, two in ((region[1:], region[:-1]), (region[:, 1:], region[:, :-1]), (region[1:, 1:], region[:-1, :-1]), (region[1:, :-1], region[:-1, 1:])):
        for i, j in np.unique(np.stack([one[one != two], two[one != two]], 1), axis=0):
            edges[i].add(int(j)), edges[j].add(int(i))
    best, heap, found = [[] for _ in edges], [(info[a - 1].bit_count(), info[a - 1], int(a))], []
    while heap:
        _, mask, at = heappop(heap)
        if any(k & mask == k for k in best[at]) or any(k & mask == k for k in found):
            continue
        best[at].append(mask)
        if at == b:
            found.append(mask)
            continue
        for to in edges[at]:
            if to:
                more = mask | info[to - 1]
                if more.bit_count() <= most:
                    heappush(heap, (more.bit_count(), more, to))
    return found


# ------------------------------------------------------------------------------------------- search


class State:
    __slots__ = "where", "moved", "path", "ways", "picks", "told"

    def __init__(self, where, moved, path, told=()):
        self.where, self.moved, self.path, self.told, self.ways, self.picks = where, moved, path, told, None, {}


class Joint(Stream):
    """Proposes sequences for ``plan.solve``. The frontier is kept between two proposals: a step that the executor refuses is
    closed in the arrangement in which it failed, and the search goes on. When nothing is left, more IK starts are drawn."""

    silent = False                                   # no hints for the executor
    plain = False                                    # ablation: the bound counts what stops the target and forgets the picks

    def __init__(self, view, fields, seed, grammar=Grammar()):
        self.fields, self.grammar, self.seed, self.limit = fields, grammar, seed, grammar.moves
        fields.entry = False
        self.objects = sorted(n for n in fields.start if n != TARGET)
        self.bit = {n: k for k, n in enumerate(self.objects)}
        for n in self.objects:
            fields.restrict(n, grammar.moves - 1)              # what has left before it, at most
        fields.restrict(TARGET, grammar.moves)
        self.r = np.array([fields.radius[n] for n in self.objects])
        self.slack, self.nth = np.stack([fields.slack[n] for n in self.objects]) if self.objects else np.zeros((0, len(CENTRES))), np.arange(len(self.objects))
        self.start = tuple(fields.start[n] for n in self.objects)
        self.goal, self.from_ = NUMBER[tuple(fields.goal)], fields.start[TARGET]
        self.passes, self.hints, self.counters, self.exhausted = 0, None, Counter(cpu_s=0.0), False
        self._pass, self._masks, self._reach, self._shut, self._ways, self._stack, self._tables = None, {}, {}, set(), [], None, {}
        self._report = None

    # -- interface of a stream

    def next(self):
        began = time.process_time()
        try:
            if self._pass is None:
                if self.passes:
                    self.more_starts(self.passes)
                self._pass = self.search()
            for path, hints in self._pass:
                self.hints = None if self.silent else hints
                return [[self.objects[o], list(CELLS[c])] for o, c in path], "joint"
            self._pass, self.passes = None, self.passes + 1
            return None
        finally:
            self.counters["cpu_s"] += time.process_time() - began

    def tell(self, source, report):
        self._report = report

    def more_starts(self, number):
        f = self.fields
        f.chains.patient, f.layer.n_random = number > 1, N_RANDOM
        f.new_starts([n for n in f._picks if f._picks[n]], f.layer.ik_seed + 1000 * number)
        self._ways, self._stack, self._shut, self._tables = [], None, set(), {}

    def smallest(self, ways, picks, limit):
        """The set on which the bound rests."""
        if not self.plain:
            return closed(ways, picks, limit)
        least = min(ways, key=lambda b: (b.bit_count(), b), default=None)
        return least if least is not None and least.bit_count() <= limit else None

    # -- what stops what

    def need(self, where):
        """Room that each object asks for: a moved one a little more, it stands a little beside its cell centre."""
        return self.r + self.slack[self.nth, list(where)]

    def blockers(self, margins, where):
        """[mask of the objects that stop it] per motion."""
        if not len(margins):
            return []
        return [int(v) for v in (margins[:, list(where)] < self.need(where)) @ (1 << np.arange(len(where)))]

    def table(self, o, cell):
        """(margins, hand direction of each, is it exact?) of the picks of ``o`` on ``cell``. A direction that was not computed
        yet stands there with its hand alone, which stops at least as little: the bound stays a bound."""
        f, key = self.fields, self.fields.at(self.objects[o], cell)
        done = f._asked.get(key, ())
        if self._tables.get(key, (None,))[0] != len(done):
            grasps, rows = f.grasps(key), []
            for a in sorted({g["azimuth_deg"] for g in grasps.values()}):
                if not all(i in done for i, g in grasps.items() if g["azimuth_deg"] == a):
                    rows.append((f.at_pick(key, a), a, False))
                rows += [(p.margin, a, True) for p in f._picks.get(key, ()) if p.grasp["azimuth_deg"] == a]
            self._tables[key] = len(done), (np.array([m for m, *_ in rows]).reshape(-1, len(CENTRES)), [a for _, a, _ in rows], [e for *_, e in rows])
        return self._tables[key][1]

    def compute(self, o, cell, azimuths):
        f, key = self.fields, self.fields.at(self.objects[o], cell)
        f.evaluate(key, [i for i, g in f.grasps(key).items() if g["azimuth_deg"] in azimuths])

    def sets(self, o, cell, where):
        """[(mask of the others that stop it, hand direction, exact)] of the picks that the target leaves open."""
        margins, azimuths, exact = self.table(o, cell)
        out = self.fields.radius[TARGET]
        return [(b & ~(1 << o), a, e) for b, m, a, e in zip(self.blockers(margins, where), margins, azimuths, exact) if m[self.from_] >= out]

    def may_move(self, s, o):
        """Under the grammar: a first move, or one more of the repeated ones."""
        return not s.moved >> o & 1 or len(s.path) - s.moved.bit_count() < self.grammar.repeats

    @property
    def way_margins(self):
        if self._stack is None or len(self._stack) != len(self._ways):
            self._stack = np.array([m.margin for m in self._ways]).reshape(-1, len(CENTRES))
        return self._stack

    def prepare(self, s, limit):
        """Blocking sets in this arrangement. Picks on which the bound rests are computed until it rests on computed ones."""
        s.ways = self.blockers(self.way_margins, s.where)
        s.picks = [self.sets(o, c, s.where) if self.may_move(s, o) else [] for o, c in enumerate(s.where)]
        while True:
            masks = [minimal(b for b, *_ in p) for p in s.picks]
            least = self.smallest(s.ways, masks, limit)
            if least is None or self.plain:
                return least
            gone, left, changed = 0, least, False
            while left:
                free = [q for q in bits(left) if any(not b & ~gone for b in masks[q])]
                for q in free:
                    open_ = [(a, e) for b, a, e in s.picks[q] if not b & ~gone]
                    if not any(e for _, e in open_):
                        self.compute(q, s.where[q], {a for a, _ in open_})
                        s.picks[q], changed = self.sets(q, s.where[q], s.where), True
                for q in free:
                    gone, left = gone | 1 << q, left & ~(1 << q)
            if not changed:
                return least

    # -- the plane

    def mask(self, name, azimuth, other, cell):
        """[grid]: may the centre of ``name`` in the hand not be here because ``other`` stands on ``cell``?"""
        base, more = name.partition("@")[0], self.fields.slack[other][cell]
        key = base, azimuth, other, cell, more
        if key not in self._masks:
            f = self.fields
            if (base, azimuth) not in f._templates:
                step = PITCH / RES * np.arange(-(GRID - 1), GRID)
                f._templates[base, azimuth] = f._outline(base, azimuth, np.stack(np.meshgrid(step, step, indexing="ij"), -1)) - GAP
            r, c = NODE[cell]
            self._masks[key] = f._templates[base, azimuth][r:r + GRID, c:c + GRID][::-1, ::-1] < f.radius[other] + more
        return self._masks[key]

    def reach(self, name, azimuth, at, where, but):
        """[cell]: can the hand carry ``name`` from cell ``at`` there? One flood fill for all cells."""
        standing = tuple(None if k == but else c for k, c in enumerate(where))
        key = name.partition("@")[0], azimuth, at, standing
        if key not in self._reach:
            from scipy.ndimage import label
            blocked = np.zeros((GRID, GRID), bool)
            for k, c in enumerate(standing):
                if c is not None:
                    blocked |= self.mask(name, azimuth, self.objects[k], c)
            if but >= 0:
                blocked |= self.mask(name, azimuth, TARGET, self.from_)
            blocked[NODE[at]] = False                          # the pick itself is checked by its own field
            parts, _ = label(~blocked, np.ones((3, 3), int))
            here = parts[NODE[at]]
            self._reach[key] = np.array([parts[n] == here for n in NODE])
            self.counters["floods"] += 1
        return self._reach[key]

    # -- ways of the target

    def straight_ways(self):
        """All straight carries that work for the arm alone, and the smallest cuts of the plane for every hand direction."""
        f = self.fields
        picks = f.evaluate(TARGET, list(f.grasps(TARGET)))
        line = [f._grasp_xy(TARGET), CENTRES[self.goal]] if f.grasps(TARGET) else None
        self._ways = [m for m in f.moves([(p, line) for p in picks], tuple(f.goal)) if m] if picks else []
        self.counters["ways_straight"], self._asked_ways, self._cuts = len(self._ways), set(), {}
        for a in sorted({p.grasp["azimuth_deg"] for p in picks}):
            cover = np.zeros((GRID, GRID), int)
            for o, c in enumerate(self.start):
                cover |= self.mask(TARGET, a, self.objects[o], c).astype(int) << o
            of = [p for p in picks if p.grasp["azimuth_deg"] == a]
            self._cuts[a] = cuts(cover, NODE[self.from_], NODE[self.goal], self.grammar.moves), list(zip(of, self.blockers(np.array([p.margin for p in of]), self.start)))

    def ways_around(self, size):
        """One carry per hand direction for every set of ``size`` objects that can be picked empty one after another: the shortest
        route in the plane with this set gone. Sets with the same route share it, and a set that already has a way in this
        direction is not asked. So the bound at the start knows, up to ``size``, all sets that this family of carries can free."""
        f, n = self.fields, len(self.objects)
        known = {a: [b for b, m in zip(self.blockers(self.way_margins, self.start), self._ways) if m.pick.grasp["azimuth_deg"] == a] for a in self._cuts}
        picks = [self.sets(o, c, self.start) for o, c in enumerate(self.start)]
        for gone in self.leaving(picks, size):
            for a, (found, of) in self._cuts.items():
                if any(k & gone == k for k in known[a]) or not any(k & gone == k for k in found) or not any(b & ~gone == 0 for _, b in of):
                    continue
                if not self.leaves(gone, picks):
                    break
                there = {q: c for q, c in f.start.items() if q != TARGET and not gone >> self.bit[q] & 1}
                route = f.route(TARGET, a, tuple(f.goal), there)
                if route is None:
                    continue
                key = a, np.asarray(route).tobytes()
                todo = [(p, b) for p, b in of if not b & ~gone and (key, p.grasp["id"], p.branch) not in self._asked_ways]
                self._asked_ways |= {(key, p.grasp["id"], p.branch) for p, _ in todo}
                self.counters["routes_asked"] += bool(todo)
                for k in range(0, len(todo), 8):
                    self.fields.layer.clock.check()
                    ways = [m for m in f.moves([(p, route) for p, _ in todo[k:k + 8]], tuple(f.goal)) if m]
                    masks = self.blockers(np.array([m.margin for m in ways]), self.start)
                    self._ways += ways
                    known[a] += masks
                    if any(not b & ~gone for b in masks):
                        break
        self.counters["ways_around"] = sum(len(m.route) > 2 for m in self._ways)

    def leaving(self, picks, size):
        """[mask]: the sets of ``size`` objects that can be picked one after another, as far as is known now."""
        masks, front = [minimal(b for b, *_ in p) for p in picks], {0}
        for _ in range(size):
            front = {gone | 1 << o for gone in front for o in range(len(masks)) if not gone >> o & 1 and any(not b & ~gone for b in masks[o])}
        return sorted(front)

    def leaves(self, gone, picks):
        """Can this set leave by computed picks? Computes those on which it depends. Changes ``picks``."""
        left, out = gone, 0
        while left:
            free = 0
            for o in bits(left):
                open_ = {a: e for b, a, e in picks[o] if not b & ~out}
                if open_ and not any(e for b, _, e in picks[o] if not b & ~out):
                    self.compute(o, self.start[o], set(open_))
                    picks[o] = self.sets(o, self.start[o], self.start)
                free |= any(e for b, _, e in picks[o] if not b & ~out) << o
            if not free:
                return False
            out, left = out | free, left & ~free
        return True

    # -- steps

    def cells(self, s, o):
        """Cells that the grammar opens for object ``o`` now."""
        taken, first = {*s.where, self.from_}, set(self.start)
        after = self.grammar.repeats - (len(s.path) - s.moved.bit_count()) - (s.moved >> o & 1)      # repeated moves left after this one
        return [c for c in range(len(CENTRES)) if c not in taken and (self.grammar.vacated or c not in first) and (c != self.goal or after > 0)]

    def successors(self, s, limit):
        """[(needed afterwards, -share of open motions, object, cell)] of every step that the bound and the plane allow, if at
        most ``limit`` relocations may follow it."""
        if self.prepare(s, limit + 1) is None:
            return []
        out, f = [], self.fields
        for o, here in enumerate(s.where):
            if not any(not b for b, *_ in s.picks[o]):
                continue
            bit, name = 1 << o, f.at(self.objects[o], here)
            ways, sets = [b & ~bit for b in s.ways], [[(b & ~bit, a, e) for b, a, e in p] for p in s.picks]
            after = self.grammar.repeats - (len(s.path) - s.moved.bit_count()) - (s.moved >> o & 1)
            sets[o] = []
            if after <= 0:                                     # no moved object may move again after this step
                sets = [[] if s.moved >> q & 1 else p for q, p in enumerate(sets)]
            masks = [minimal(b for b, *_ in p) for p in sets]
            least = self.smallest(ways, masks, limit)
            if least is None:
                self.counters["dropped_by_bound"] += 1
                continue
            self.compute(o, here, {a for b, a, e in s.picks[o] if not b and not e})
            free = {a for b, a, e in self.sets(o, here, s.where) if e and not b}
            reached = np.any([self.reach(name, a, here, s.where, o) for a in sorted(free)], 0) if free else np.zeros(len(CENTRES), bool)
            cells = [c for c in self.cells(s, o) if reached[c]]
            if not cells:
                continue
            room = self.r[o] + np.where(self.slack[o] > 0, self.slack[o], PLACED)
            tables = {q: (self.table(q, s.where[q])[0], self.sets_all(q, s.where[q], s.where, bit)) for q in bits(least)}
            groups = [self.way_margins[[not b & ~least for b in ways]], *(m[[not b & ~least for b in bs]] for m, bs in tables.values())]
            share = np.mean([(g[:, cells] >= room[cells]).mean(0) if len(g) else np.zeros(len(cells)) for g in groups], 0)
            for c, open_ in zip(cells, share):
                size = least.bit_count()
                if not self.keeps(least, ways, tables, c, room[c]):
                    where = tuple(c if k == o else d for k, d in enumerate(s.where))
                    ways2 = self.blockers(self.way_margins, where)
                    masks2 = [masks[q] if not sets[q] else minimal(b for b, *_ in self.sets(q, s.where[q], where)) for q in range(len(where))]
                    if after > 0:
                        masks2[o] = [0]                        # it may be moved again: assume that nothing stops that
                    more = self.smallest(ways2, masks2, limit)
                    if more is None:
                        self.counters["dropped_by_bound"] += 1
                        self.shut(s, o, c, least, -round(float(open_), 3))
                        continue
                    size = more.bit_count()
                out.append((size, -round(float(open_), 3), o, c))
        return out

    def shut(self, s, o, c, least, share):
        """A step was dropped because of the cell alone. Of interest to ``anytime``."""

    def sets_all(self, q, cell, where, bit):
        """As ``sets``, one mask per row of the table; rows that the target stops hold a bit that no object has."""
        margins, *_ = self.table(q, cell)
        never = 1 << len(where)
        return [(b & ~(1 << q) & ~bit) | (never if m[self.from_] < self.fields.radius[TARGET] else 0) for b, m in zip(self.blockers(margins, where), margins)]

    def keeps(self, least, ways, tables, c, room):
        """Quick test: does the closed set stay closed with an object that asks for ``room`` on cell ``c``?"""
        if not any(not b & ~least for b, m in zip(ways, self.way_margins[:, c] >= room) if m):
            return False
        if self.plain:
            return True
        sets = {q: [b for b, m in zip(bs, margins[:, c] >= room) if m] for q, (margins, bs) in tables.items()}
        gone, left = 0, least
        while left:
            free = sum(1 << q for q in bits(left) if any(not b & ~gone for b in sets[q]))
            if not free:
                return False
            gone, left = gone | free, left & ~free
        return True

    def step(self, s, o, c):
        """Motions of one step, or []."""
        key = o, s.where[o], c, s.where
        if key in self._shut:
            return []
        self.counters["steps_asked"] += 1
        there = {**{self.objects[k]: d for k, d in enumerate(s.where) if k != o}, TARGET: self.from_}
        moves = self.fields.act(self.fields.at(self.objects[o], s.where[o]), CELLS[c], there)
        if not moves:
            self._shut.add(key)
        return moves

    def finish(self, s):
        """Motions of the target in this arrangement, or []."""
        f, there = self.fields, {self.objects[k]: d for k, d in enumerate(s.where)}
        if (TARGET, s.where) in self._shut:
            return []
        good = [m for m in self._ways if not f.obstructed(m.margin, there)]
        if good:
            return good[:HINTS]
        free = {p.grasp["azimuth_deg"] for p in f._picks.get(TARGET, ()) if not f.obstructed(p.margin, there)}
        if not any(self.reach(TARGET, a, self.from_, s.where, -1)[self.goal] for a in sorted(free)):
            return []
        self.counters["target_asked"] += 1
        return f.act(TARGET, tuple(f.goal), there)

    def hint(self, o, cell, moves):
        """What the executor may start with. Away from the start the numbers of the branches are its own."""
        if cell == self.start[o]:
            return [m.hint for m in moves]
        return [(g, None) for g in dict.fromkeys(m.pick.grasp["id"] for m in moves)]

    # -- the search

    def search(self):
        """Yields (path, hints) of complete plans, shorter ones first. Ends when the grammar has no step left."""
        self.straight_ways()
        root = State(self.start, 0, ())
        if (last := self.finish(root)):
            yield from self.propose(root, last)
        for most in range(1, self.grammar.moves + 1):
            self.ways_around(most)
            if most <= self.limit:
                yield from self.within(root, most)
        self.exhausted = True

    def within(self, root, most):
        """All plans of at most ``most`` relocations that the known motions allow. What was computed for a smaller number is kept."""
        best, heap, count = {}, [], 0

        def expand(s):
            nonlocal count
            self.counters["expanded"] += 1
            done = len(s.path)
            for size, share, o, c in self.successors(s, most - done - 1):
                count += 1
                heappush(heap, (done + 1 + size, size, share, count, s, o, c))

        expand(root)
        if heap and "needed_at_start" not in self.counters:
            self.counters["needed_at_start"] = most
        while heap:
            self.fields.layer.clock.check()
            _, _, _, _, s, o, c = heappop(heap)
            where, moved, length = tuple(c if k == o else d for k, d in enumerate(s.where)), s.moved | 1 << o, len(s.path) + 1
            seen = best.setdefault(where, [])
            again = length - moved.bit_count()                     # relocations of objects that had moved before
            if self.broken(s.path) or any(len(p) <= length and not m & ~moved and len(p) - m.bit_count() <= again and not self.broken(p) for m, p in seen):
                continue
            moves = self.step(s, o, c)
            if not moves:
                self.counters["steps_refused"] += 1
                continue
            child = State(where, moved, (*s.path, (o, c)), (*s.told, self.hint(o, s.where[o], moves)))
            seen.append((moved, child.path))
            if length <= self.limit and (last := self.finish(child)):
                yield from self.propose(child, last)
            if length < most and not self.broken(child.path):
                expand(child)

    def steps_of(self, path):
        where, out = list(self.start), []
        for o, c in path:
            out.append((o, where[o], c, tuple(where)))
            where[o] = c
        return out

    def broken(self, path):
        return bool(self._shut) and any(k in self._shut for k in self.steps_of(path))

    def propose(self, s, last):
        """The plan, a second time if a path search was cut short. A step that fails is closed in its arrangement."""
        for _ in range(2):
            self._report = None
            yield s.path, [*s.told, [m.hint for m in last]]
            if self._report is None or self._report["solved"]:
                return
            if self._report["needs"] != "path":
                break
        self.close(s, self._report["depth"])
        self.counters["closed_by_executor"] += 1

    def close(self, s, k):
        """The executor refused step ``k`` of this plan. Closed for every way to reach the arrangement (tested in ``history``)."""
        steps = self.steps_of(s.path)
        self._shut.add(steps[k] if k < len(steps) else (TARGET, s.where))
