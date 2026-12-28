"""Where does the guided search over blocking sets lose its time and its chances? (protocol `p1b-table-v1`)

``parts(variant)`` gives ``plan.solve`` the same planner as method M7S or M7X, with a meter and a diary around it:

    S   M7S: carries one by one. The baseline.
    X   M7X: batched carries. The same decisions as S.
    P   M7X in which slow arm postures near a joint limit are asked at once for every straight motion. The postures of M7T.
    K   as P, but the run goes on until the clock "kernels" is at the budget: every motion is free, in all passes. Added after
        the independent review, because X and P end when that clock has used about 13 of 94 s.
    F, T   a real table, built before the search and not charged: with the postures of X, with those of P (this is M7T).
           They give the real cost, size and memory of a table, and check that X and P on the clock "table" stand for it.

**Free motions.** A stored table of motions would answer a question about a straight motion at once. X and P measure
what that is worth without building a table: they compute a motion when it is asked for, and book its CPU time
separately. One run then has three clocks,

    charged     all CPU: what the planner really needs
    table       without IK, approach, lift and straight transfers of the first pass, and without arm motions in the
                executor: the clock of M7T, a table for this height made before the query
    kernels     without any IK, arm motion or clearance map: more than any stored library of motions could save

and since no decision looks at the clock, the run up to any time on one of the clocks is the run of a planner that
really has that clock. A run ends when its ``table`` clock (S: the charged one) reaches the budget, or the charged one
several times the budget (``LEADING``).

**Diary.** For every kept set and order: how far the guided search got and why it went no further. Random attempts, which
fill every fifth turn and all time after a pass without a candidate, are never mixed in.
"""

from collections import Counter, defaultdict
from contextlib import contextmanager
import math
import time

import numpy as np

from ..hp import plan
from ..hp.clock import Clock, Deadline
from ..hp.obstruct import HINTS, PER_ORDER, PLACED, QUERIES, Fields, Planned, Search
from ..hp.planar import cell_xy
from ..hp.shadow import CENTRES, NUMBER
from ..hp.streams import TARGET, as_sequence

VARIANTS = {"S": "M7S", "X": "M7X", "P": "M7X", "K": "M7X", "F": "M7T", "T": "M7T"}
LEADING = {"X": ("table", 2.0), "P": ("table", 2.0), "K": ("kernels", 8.0)}       # the clock that ends a run, and the most charged CPU in budgets
KERNELS = ("ik", "picks", "straight", "detour", "executor_arm")        # what a library of motions could hold at most
clock = time.process_time


class Meter:
    """Exclusive CPU time by name: a part does not count what it calls under another name."""

    def __init__(self):
        self.time, self.calls, self.stack = Counter(), Counter(), []
        self.credit = Counter()                      # of one clock: seconds that it does not count

    @contextmanager
    def __call__(self, name, *free):
        """``free``: the clocks that do not count this time (without its named parts)."""
        now = clock()
        if self.stack:
            self._book(now)
        self.stack.append([name, free, now])
        self.calls[name] += 1
        try:
            yield
        finally:
            now = clock()
            self._book(now)
            self.stack.pop()
            if self.stack:
                self.stack[-1][2] = now

    def _book(self, now):
        name, free, since = self.stack[-1]
        self.time[name] += now - since
        for c in free:
            self.credit[c] += now - since
        self.stack[-1][2] = now

    def free(self, which):
        """Seconds not counted by clock ``which`` up to this moment."""
        return self.credit[which] + (clock() - self.stack[-1][2] if self.stack and which in self.stack[-1][1] else 0.0)


class Metered(Clock):
    """``spent`` stays the charged CPU, without the time of the diagnosis itself."""
    meter, leading, most = None, "charged", 1.0

    def spent(self):
        return clock() - self.start - (self.meter.free("diary") if self.meter else 0.0)

    def on(self, which):
        return self.spent() - (self.meter.free(which) if which != "charged" else 0.0)

    def check(self):
        if self.on(self.leading) >= self.budget_s or self.spent() >= self.most * self.budget_s:
            raise Deadline(f"{self.budget_s:g} CPU s spent on the clock {self.leading}")


class MeteredFields(Fields):
    eager = False                  # P
    meter, first = None, True      # first: the first pass, whose motions a table would hold

    def __init__(self, *args):
        super().__init__(*args)
        self.works = set()         # (object, cell) that some arm motion reaches, objects aside

    def _names(self, straight=True):
        return ("table", "kernels") if self.first and straight else ("kernels",)

    @contextmanager
    def _patient(self, yes):
        before = self.chains.patient
        self.chains.patient = before or yes
        try:
            yield
        finally:
            self.chains.patient = before

    def solve(self, name, wanted=None):
        with self.meter("ik", *self._names()):
            return super().solve(name, wanted)

    def _pick(self, todo, name):
        if not todo:
            return []
        with self._patient(self.eager), self.meter("picks", *self._names()):
            return super()._pick(todo, name)

    def spread(self, name, found, ids):
        with self.meter("ik", *self._names()):
            return super().spread(name, found, ids)

    def new_starts(self, names, seed):
        with self.meter("ik", "kernels"):
            super().new_starts(names, seed)

    def _moves_to(self, pairs, cell):
        straight = all(len(r) == 2 for _, r in pairs)
        with self._patient(self.eager and straight), self.meter("straight" if straight else "detour", *self._names(straight)):
            found = super()._moves_to(pairs, cell)
        self.works.update((m.pick.name, cell) for m in found if m)
        return found

    def _around(self, *args):
        with self.meter("routes"):
            return super()._around(*args)


class MeteredPlanned(Planned):
    meter = None

    def arm_chain(self, *args):
        with self.meter("executor_arm", "table", "kernels"):
            return super().arm_chain(*args)

    def _solve(self, *args, **options):
        if self.meter.stack and self.meter.stack[-1][0] == "ik":
            return super()._solve(*args, **options)
        with self.meter("executor_ik", "table", "kernels"):
            return super()._solve(*args, **options)

    def _free(self, *args, **options):
        with self.meter("executor_free"):
            return super()._free(*args, **options)

    def _in_the_way(self, *args):
        with self.meter("executor_objects"):
            return super()._in_the_way(*args)

    def plan(self, *args, **options):
        with self.meter("executor_other"):
            return super().plan(*args, **options)


class Quick:
    """Chains that never ask slow postures, whatever they are told: for the smaller table F."""

    def __init__(self, chains):
        object.__setattr__(self, "chains", chains)

    def __getattr__(self, name):
        return getattr(self.chains, name)

    def __setattr__(self, name, value):
        if name != "patient":
            setattr(self.chains, name, value)

    def __call__(self, rows):
        return self.chains(rows)


class Diary(Search):
    """``Search`` with notes. ``_place`` repeats the original line by line; the test compares the two."""
    meter, whole = None, True

    def __init__(self, *args, **options):
        super().__init__(*args, **options)
        self.notes = Counter()                    # guided search only
        self.sets = []                            # one row per kept set: size, orders, steps done, why it ended
        self.sources = defaultdict(float)

    def new_pass(self, number):
        self.fields.first = False
        super().new_pass(number)

    def next(self):
        with self.meter("search"):
            return super().next()

    def family(self, size):
        with self.meter("sets"):
            return super().family(size)

    def _sets(self, size, number):
        source = super()._sets(size, number)
        while True:
            with self.meter("sets"):
                item = next(source, None)
            if item is None:
                return
            yield item

    def tabulate(self):
        if self.whole:
            return super().tabulate()
        chains, self.fields.chains = self.fields.chains, Quick(self.fields.chains)
        try:
            super().tabulate()
        finally:
            self.fields.chains = chains

    def orders(self, subset):
        with self.meter("orders"):
            return super().orders(subset)

    def why(self, name, cells, where, usable, first):
        """Why ``name`` cannot leave: the first of these that holds. Reads only what is computed already."""
        f = self.fields
        there = {o: c for o, c in where.items() if o != name}
        with self.meter("diary", "diary"):
            if not f.grasps(name):
                return "no grasp has room for the hand"
            if not any(not f.obstructed(p.margin, there) for p in f._picks.get(name, ())):
                return "no pick is free"
            if not usable.any():
                return "no cell keeps the later steps open"
            if not cells:
                return "the open cells are taken"
            azimuths = {g["azimuth_deg"] for g in f.grasps(name).values() if not f.obstructed(f.at_pick(name, g["azimuth_deg"]), there)}
            routes = [c for c in cells for a in azimuths if f._routes.get((name, a, c, frozenset(there.items()))) is not None]
            if not routes:
                return "no route in the plane"
            if not any((name, c) in f.works for c in cells):
                return "the arm cannot follow any route"
            return "objects stop the arm on every route"

    def _place(self, subset, number, dead=()):
        f, rng = self.fields, self._rng(number, *(self.objects.index(n) for n in subset))
        targets = subset and [m for m, b in self.family(len(subset)) if b <= set(subset)] or f.act(TARGET, f.goal, self._others(subset))
        deepest = [-1, None]                       # of this set: steps done, reason

        def note(depth, reason):
            self.notes[depth, reason] += 1
            if depth > deepest[0]:
                deepest[:] = [depth, reason]

        def search(order, moved, alive, arm, before, strict, easy, left):
            where = {**f.start, **moved}
            if not order:
                if (before, TARGET) in dead:
                    note(len(before), "the executor refused the target's step")
                    return None
                there, pose = {o: c for o, c in where.items() if o != TARGET}, f.env.q_ready if arm is None else arm
                last = sorted((m for m in alive if not f.obstructed(m.margin, there)),
                              key=lambda m: (not f.enterable(m.pick.hover), np.abs(m.pick.hover - pose).max()))
                last = [m for m in last if f.simple(m.pick, there, pose)] or f.act(TARGET, f.goal, there, pose, True) or (
                    [] if easy else last or f.act(TARGET, f.goal, there, pose))
                note(len(before), "complete" if last else "the target has no motion")
                return [(TARGET, f.goal, last[:HINTS])] if last else None
            name, later = order[0], order[1:]
            if (before, name) in dead:
                note(len(before), "the executor refused this step")
                return None
            r, score, usable = f.radius[name], np.zeros(len(CENTRES)), np.ones(len(CENTRES), bool)
            groups, gone = [[m.margin for m in alive]], {n for n, _ in before} | {name}
            for k, other in enumerate(later):
                first = frozenset(gone | set(later[:k]))
                present = {o: c for o, c in where.items() if o != other and (o not in first or o in moved)}
                known = self._learned.get((first, other)) if strict else None
                groups.append([p.margin for p in f.picks(other, present)] if known is None else
                              [m.margin for c, m in known if c not in moved.values() and not f.obstructed(m.margin, present)])
            for k, group in enumerate(groups):
                share = (np.array(group) >= r + PLACED).mean(0) if group else np.zeros(len(CENTRES))
                score += share
                usable &= (share > 0) if k or strict else True
            cells = self._open_cells(name, where)
            cells = [cells[k] for k in rng.permutation(len(cells))]
            cells = [c for c in cells if NUMBER[c] not in moved.values() and usable[NUMBER[c]]]
            if self.rank:
                home = CENTRES[f.start[name]]
                cells.sort(key=lambda c: self._cell_key(name, c, score[NUMBER[c]] / len(groups), home))
            stuck, closed, tried = True, 0, 0
            for cell in cells:
                if (before, name, cell) in dead:
                    continue
                k = NUMBER[cell]
                left_alive = [m for m in alive if m.margin[k] >= r + PLACED]
                if not left_alive and not f.act(TARGET, f.goal, {o: c for o, c in {**where, name: k}.items() if o not in later}):
                    closed += 1
                    continue                              # no way for the target around this cell either
                if left[0] <= 0:
                    note(len(before), "the limit of tries for this order is used up")
                    return None
                left[0] -= 1
                self.asked += 1
                self.counters["actions"] += 1
                tried += 1
                moves = f.act(name, cell, where, arm, easy)
                if not moves:
                    continue
                stuck = False
                rest = search(later, {**moved, name: k}, left_alive, moves[0].end, (*before, (name, cell)), strict, easy, left)
                if rest is not None:
                    return [(name, cell, moves), *rest]
                if self._news:
                    return None
            if self.lessons and stuck and before and not easy and (frozenset(moved), name) not in self._learned:
                self._learn(frozenset(moved), name)
            if stuck:
                note(len(before), "every open cell stops the target" if cells and not tried else
                     self.why(name, cells, {o: c for o, c in where.items()}, usable, not before))
            return None

        with self.meter("placing"):
            orders = self.orders(subset)
            result = None
            for strict, easy in ((True, True), (True, False), (False, False))[not f.entry:]:
                total = [QUERIES * (number + 1)]
                for order in orders:
                    left = [min(total[0], PER_ORDER * (number + 1))]
                    spare = total[0] - left[0]
                    self._news, found = True, None
                    while self._news and found is None:                    # again after each lesson
                        self._news = False
                        found = search(order, {}, targets, None, (), strict, easy, left)
                    total[0] = spare + left[0]
                    if found is not None:
                        self._next = [[m.hint for m in moves] for *_, moves in found]
                        result = as_sequence([(n, c) for n, c, _ in found[:-1]])
                        break
                if result is not None:
                    break
        self.sets.append({"pass": number, "size": len(subset), "orders": math.factorial(len(subset)), "orders_left": len(orders),
                          "steps": deepest[0], "why": "no order can begin" if not orders else deepest[1], "found": result is not None,
                          "charged": round(self.clock.spent(), 3), "table": round(self.clock.on("table"), 3)})
        return result


def parts(variant):
    """The ``use`` of ``plan.solve`` for one query, and the function that reads the notes afterwards."""
    base, made = plan.parts(), {}
    source_replay = base.replay
    meter = Meter()

    class QueryClock(Metered):
        def __init__(self, budget_s):
            super().__init__(budget_s)
            self.meter, self.leading, self.most = meter, *LEADING.get(variant, ("charged", 1.0))
            made["clock"] = self

    def fields(view, layer):
        f = MeteredFields(view, layer)
        f.meter, f.eager = meter, variant in ("P", "K")
        return f

    def planned(*args, **options):
        MeteredPlanned.meter = meter
        return MeteredPlanned(*args, **options)

    def search(*args, **options):
        Diary.meter = meter
        s = Diary(*args, **options)
        s.clock, s.whole = made["clock"], variant != "F"
        made["search"] = s
        return s

    def replay(*args, **options):
        made.setdefault("found", {c: made["clock"].on(c) for c in ("charged", "table", "kernels")})
        with meter("replay"):
            return source_replay(*args, **options)

    base.Clock, base.Fields, base.Planned, base.Search, base.replay = QueryClock, fields, planned, search, replay

    def notes():
        s, c = made.get("search"), made["clock"]
        fields = s.fields if s else None
        return {"clocks_at_first_plan": made.get("found"), "clocks_at_the_end": {k: c.on(k) for k in ("charged", "table", "kernels")},
                "exclusive_cpu_s": dict(meter.time), "calls": dict(meter.calls),
                "why": [[d, r, n] for (d, r), n in sorted(s.notes.items())] if s else [], "sets": s.sets[:4000] if s else [],
                "sets_noted": len(s.sets) if s else 0,
                "held": {"picks": sum(map(len, fields._picks.values())), "moves": sum(m is not None for m in fields._moves.values()),
                         "moves_asked": len(fields._moves), "maps": len(fields._maps), "waypoints": sum(len(m.path) for m in fields._moves.values() if m),
                         "table": {k: s.counters[k] for k in ("table_cpu_s", "table_moves") if k in s.counters}} if s else None}
    return base, notes
