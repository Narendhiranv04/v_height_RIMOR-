"""After the first plan: use what is left of the budget to look for one with fewer relocations.

``Tightening``   the ordinary way. A plan with K relocations was found: draw more IK starts, ask the slow postures as well, and search
                 again for a plan of at most K - 1. The first plan is found exactly as in ``joint``.

``Rerouting``    Tightening that does not take the bound for more than it is. ``joint`` drops a step if every known way of the target is
                 shut by what was put down. That says nothing about ways that were never asked, because ways are asked around objects at
                 their *start*. Here such a step is put off. When the ordinary steps are used up, the plane says for each of them which
                 sets of objects still have to go for *some* way of the hand around what was put down (``cuts``). If no such set can leave
                 with the relocations that are left, the step stays out until new picks are sampled: whatever route the arm can follow,
                 these picks do not allow the plan. If there is one, the arm is asked for a way around, and the step comes back with it.

``Guessing``     Ablation of Rerouting: as many ways are asked for the same steps, around sets of objects drawn at random.

The executor keeps every prefix that it has carried out, so a shorter plan pays only for its new steps and its replay.
"""

from heapq import heappop, heappush
import random

import numpy as np

from ..hp.obstruct import CHUNK
from ..hp.streams import TARGET
from .joint import GRID, NODE, Joint, State, closed, cuts, minimal

TRIES = 4                                            # sets of objects whose way around is asked of the arm, per step that was put off


class Tightening(Joint):
    patient = True                                   # slow postures from the first new pass on, not from the third
    chance = False
    improving, reroutes, off, _told = False, False, None, None

    def next(self):
        if self.limit < self.grammar.moves and self.limit != self._told:       # a plan was found: what is left of this pass is dropped
            self._told, self.improving, self._pass = self.limit, True, None
            self.passes = max(self.passes, 1)
        while True:
            self.fields.layer.clock.check()
            item = super().next()
            if item is not None or not self.improving:
                return item

    def more_starts(self, number):
        super().more_starts(number)
        self._routed = {}
        if self.improving and self.patient:
            self.fields.chains.patient = True

    def search(self):
        if not self.improving:
            yield from super().search()
            if self.reroutes and self.passes:
                yield from self.within(State(self.start, 0, ()), self.grammar.moves, True)
            return
        self.counters["passes_improving"] += 1
        self.straight_ways()
        root = State(self.start, 0, ())
        if (last := self.finish(root)):
            yield from self.propose(root, last)
        for most in range(1, self.limit + 1):
            self.ways_around(most)
        if self.limit:
            yield from self.within(root, self.limit, self.reroutes)

    def guesses(self, a, free, moved, left):
        """Ablation: sets drawn at random instead of read from the plane, as many as could be asked."""
        others = [o for o in range(len(self.objects)) if not moved >> o & 1]
        drawn = {sum(1 << o for o in self.dice.sample(others, min(left, len(others)))) for _ in range(TRIES)}
        return [(self.dice.random(), a, gone, [p for p, b in free if not b & ~gone]) for gone in sorted(drawn)]

    # -- steps that were put off

    def within(self, root, most, late=False):
        """As in ``joint``. ``late``: afterwards the steps that the known ways of the target ruled out, cheapest first."""
        self.off = None
        if not late:
            yield from super().within(root, most)
            return
        best, heap, count = {}, [], 0

        def expand(s):
            nonlocal count
            self.counters["expanded"] += 1
            done, self.off = len(s.path), []
            steps = [(False, *x) for x in self.successors(s, most - done - 1)] + [(True, *x) for x in self.off]
            for put_off, size, share, o, c in steps:
                count += 1
                heappush(heap, (put_off, done + 1 + size, size, share, count, s, o, c))

        expand(root)
        while heap:
            self.fields.layer.clock.check()
            put_off, _, _, _, _, s, o, c = heappop(heap)
            where, moved, length = tuple(c if k == o else d for k, d in enumerate(s.where)), s.moved | 1 << o, len(s.path) + 1
            seen = best.setdefault(where, [])
            if self.broken(s.path) or any(len(p) <= length and not m & ~moved and not self.broken(p) for m, p in seen):
                continue
            if put_off and not self.reroute(where, moved, most - length):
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

    def shut(self, s, o, c, least, share):
        if self.off is not None:
            self.off.append((least.bit_count(), share, o, c))

    def reroute(self, where, moved, left):
        """Is there a new way of the target in this arrangement for which at most ``left`` further objects have to go?"""
        if (where, left) in self._routed:
            return self._routed[where, left]
        f, n = self.fields, len(where)
        self.counters["reroutes"] += 1
        masks = [[] if moved >> o & 1 else minimal(b for b, *_ in self.sets(o, c, where)) for o, c in enumerate(where)]
        todo = []
        for a, (_, of) in self._cuts.items():
            free = [(p, b) for (p, _), b in zip(of, self.blockers(np.array([p.margin for p, _ in of]).reshape(-1, len(NODE)), where)) if not b & moved]
            if not free:
                continue
            if self.chance:
                todo += self.guesses(a, free, moved, left)
                continue
            cover = np.zeros((GRID, GRID), int)
            for o, c in enumerate(where):
                cover |= self.mask(TARGET, a, self.objects[o], c).astype(int) << o
            cover[cover & moved > 0] = (1 << n + 1) - 1                    # nobody clears these: more than ``left`` objects
            for u in cuts(cover, NODE[self.from_], NODE[self.goal], left):
                for need in minimal(u | b for _, b in free):
                    if (gone := closed([need], masks, left)) is not None:
                        todo.append((gone.bit_count(), a, gone, [p for p, b in free if not b & ~gone]))
        found = False
        if not todo:
            self.counters["ruled_out"] += 1
        for _, a, gone, picks in sorted(todo, key=lambda x: x[0])[:TRIES]:
            if not picks:
                continue
            there = {self.objects[o]: c for o, c in enumerate(where) if not gone >> o & 1}
            route = f.route(TARGET, a, tuple(f.goal), there)
            if route is None:
                continue
            for k in range(0, len(picks), CHUNK):
                f.layer.clock.check()
                ways = [m for m in f.moves([(p, route) for p in picks[k:k + CHUNK]], tuple(f.goal)) if m]
                self._ways += ways
                if any(not b & ~gone for b in self.blockers(np.array([m.margin for m in ways]), where)):
                    found = True
                    break
            if found:
                self.counters["ways_after_moves"] += 1
                break
        self._routed[where, left] = found
        return found


class Rerouting(Tightening):
    reroutes = True


class Guessing(Rerouting):
    """Ablation: the same steps are put off and as many ways are asked, but around sets of objects drawn at random."""

    chance = True

    def __init__(self, view, fields, seed, *rest):
        super().__init__(view, fields, seed, *rest)
        self.dice = random.Random(seed)
