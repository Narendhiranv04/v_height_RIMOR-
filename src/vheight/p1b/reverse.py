"""Search from the last action back to the first, after Stilman, Schamburek, Kuffner and Asfour (ICRA 2007), on our motions.

Their ``ResolveSpatialConstraints`` plans the last motion first, through objects if it must. What this motion touches has to
leave earlier, to a place outside everything that later motions sweep, by a motion that may touch objects again: these leave
earlier still. Every object moves at most once. Kept here: the order from last to first, the growing list of objects, the
growing swept area, depth-first search with backtracking.

Adapted, so that only the search differs from the other methods:

- motions, clearances, cells, IK starts, executor, replay and clock are those of ``joint``; the swept area is a clearance per cell;
- the number of relocations is limited and raised one by one (theirs is not limited);
- a motion is asked first with nothing new to remove, then with new objects. Cells with most clearance come first (theirs are random).

An earlier object may take the start cell of an object that left before it. That is part of their method: V is always on.
"""

import numpy as np

from ..hp.obstruct import PLACED
from ..hp.shadow import CELLS, CENTRES
from ..hp.streams import TARGET
from .joint import Joint, State, bits

FIRST = 6                                            # cells per object that are tried before all others


class Reverse(Joint):

    def search(self):
        self.straight_ways()
        for most in range(self.grammar.moves + 1):
            if most:
                self.ways_around(most)
            for few in (True, False):                    # a narrow pass first: depth-first search gets stuck in the first branch
                yield from self.last(most, FIRST if few else len(CENTRES))
        self.exhausted = True

    def last(self, most, width):
        """Depth-first search below every way of the target that at most ``most`` objects stop."""
        self._dead = set()
        order = sorted(zip((b.bit_count() for b in self.blockers(self.way_margins, self.start)), range(len(self._ways))))
        done = set()
        for size, k in order:
            way = self._ways[k]
            remove = self.blockers(way.margin[None], self.start)[0]
            if size > most or (key := (remove, way.margin.tobytes())) in done:
                continue
            done.add(key)
            yield from self.before(way, remove, 0, way.margin, (), most, width)

    def before(self, way, remove, fixed, room, later, most, width):
        """``later``: ((object, cell, motions), ...), the next one first. ``fixed``: objects that move later and stand at their start.
        ``remove``: objects that have to leave earlier. ``room`` [cell]: what the later motions leave free there."""
        self.fields.layer.clock.check()
        if not remove:
            if len(later) == most:                       # shorter ones were proposed before
                path = tuple((o, c) for o, c, _ in later)
                if not self.broken(path):
                    where = list(self.start)
                    for o, c in path:
                        where[o] = c
                    yield from self.propose(State(tuple(where), fixed, path, tuple(self.hint(o, self.start[o], m) for o, _, m in later)), [way])
            return
        if len(later) + remove.bit_count() > most:
            return
        key = remove, fixed, room.tobytes()
        if key in self._dead:
            return
        self._dead.add(key)
        self.counters["expanded"] += 1
        stand = lambda mask: {TARGET: self.from_, **{self.objects[k]: self.start[k] for k in bits(mask)}}
        everything = (1 << len(self.objects)) - 1
        for o in bits(remove):
            rest = remove & ~(1 << o)
            cells = [c for c in range(len(CENTRES)) if c not in (self.from_, self.goal, self.start[o]) and room[c] >= self.r[o] + PLACED
                     and not any(self.start[k] == c for k in bits(fixed))]
            for c in sorted(cells, key=lambda c: (-min(room[c], 2 * self.r[o]), c))[:width]:
                there = sum(1 << k for k, d in enumerate(self.start) if d == c and k != o)      # who stands on this cell leaves earlier
                free = everything & ~(1 << o) & ~rest & ~there
                moves = self.asked(o, c, stand(free))
                extra = there & ~rest
                if not moves and len(later) + 1 + rest.bit_count() < most:
                    moves = self.asked(o, c, stand(fixed))
                    if moves:
                        # the motion that needs the fewest new objects
                        moves = sorted(moves, key=lambda m: (self.stopped(m, o) & ~rest).bit_count())[:1]
                        extra |= self.stopped(moves[0], o) & ~rest
                if not moves:
                    continue
                need = rest | extra
                if need & fixed or len(later) + 1 + need.bit_count() > most:
                    continue
                move = moves[0]
                yield from self.before(way, need, fixed | 1 << o, np.minimum(room, move.margin), ((o, c, [move]), *later), most, width)

    def stopped(self, move, o):
        return self.blockers(move.margin[None], self.start)[0] & ~(1 << o)

    def asked(self, o, c, standing):
        self.counters["steps_asked"] += 1
        return self.fields.act(self.objects[o], CELLS[c], standing)
