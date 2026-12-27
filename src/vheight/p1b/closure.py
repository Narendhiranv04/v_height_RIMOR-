"""A lower bound on relocations that is at least as strong as ``planar.fewest`` and holds at every height. Pure numpy.

``planar.fewest`` asks which objects must leave so that hand and target have a route. Those objects have to be picked too,
and what stands around them may have to leave first. A set of objects is *closed* if the target has a route once it is
gone, and if its objects can leave one after another, each with a hand direction and a route in the plane to some cell,
past everything outside the set and whatever has not left yet. The size of the smallest closed set bounds the relocations
of every plan in which each object moves at most once (docs/p1b/THEORY.md, proposition 3).

    python -m vheight.p1b.closure --roots DIR --rows ROWS ... --out DIR      private roots, aggregated output

Leaving is monotone: if an object can leave, it can also leave after others have. So a greedy order decides.
"""

import argparse
from collections import defaultdict
from itertools import combinations
import json
from pathlib import Path
import time

from ..hp.planar import AZIMUTHS, SIDE, SLACK, STANDING, TARGET, Planar, Routes

CELLS = [(r, c) for r in range(SIDE) for c in range(SIDE)]


class Closure:
    def __init__(self, view):
        self.exact, self.loose = Planar(view, STANDING), Planar(view, SLACK + STANDING)
        self.routes, self.goal = Routes(self.loose), tuple(view["goal"])
        self.where = {n: c for n, c in self.exact.start.items() if n != TARGET}
        self._leaves, self._near = {}, {}

    def near(self, name, azimuth):
        """What stops the hand at ``name`` itself; the target counts as something that stands there."""
        if (name, azimuth) not in self._near:
            self._near[name, azimuth] = self.exact.end_blockers(name, self.exact.start[name], azimuth, self.exact.start)
        return self._near[name, azimuth]

    def leaves(self, name, gone):
        """Can ``name`` be picked and carried in the plane to some cell, everything not in ``gone`` at its start?"""
        key = name, gone
        if key not in self._leaves:
            self._leaves[key] = any(self.near(name, a) <= gone and self._somewhere(name, a, gone) for a in AZIMUTHS)
        return self._leaves[key]

    def _somewhere(self, name, azimuth, gone):
        there = {n: c for n, c in self.exact.start.items() if n != name and n not in gone}
        taken = set(there.values()) | {self.exact.start[name]}
        for cell in CELLS:                                # any other cell, also the goal and cells that became free
            if cell not in taken and not self.exact.end_blockers(name, cell, azimuth, there) and self.routes.connected(name, cell, azimuth, there):
                return True
        return False

    def can_leave(self, objects):
        """Does some order let all of ``objects`` leave?"""
        gone, left = frozenset(), set(objects)
        while left:
            ready = [n for n in sorted(left) if self.leaves(n, gone)]
            if not ready:
                return False
            gone, left = gone | set(ready), left - set(ready)
        return True

    def bounds(self, largest):
        """(as ``planar.fewest``, smallest closed set); ``largest + 1`` means more than ``largest``."""
        plain, names = None, sorted(self.where)
        ways = [(a, self.exact.end_blockers(TARGET, self.goal, a, self.exact.start)) for a in AZIMUTHS]
        for size in range(largest + 1):
            for subset in combinations(names, size):
                gone = frozenset(subset)
                rest = {o: c for o, c in self.where.items() if o not in gone}
                if any(must <= gone and self.routes.connected(TARGET, self.goal, a, rest) for a, must in ways):
                    plain = size if plain is None else plain
                    if self.can_leave(gone):
                        return plain, size
        return (largest + 1 if plain is None else plain), largest + 1


def main(argv=None):
    from ..hv.bank import query_view
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--roots", type=Path, required=True)
    ap.add_argument("--rows", type=Path, nargs="+", required=True)
    ap.add_argument("--largest", type=int, default=5)
    ap.add_argument("--part", default="0/1")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    best = defaultdict(list)                              # root: fewest relocations of any verified plan at any height
    objects = {}
    for r in (json.loads(line) for f in a.rows for line in f.open()):
        objects[r["root_id"]] = r["n_objects"]
        best[r["root_id"]] += [r["relocations"]] if r.get("solved") else []
    k, n = map(int, a.part.split("/"))
    with a.out.open("w") as handle:
        for i, root in enumerate(sorted(objects)[k::n]):
            view, began = query_view(json.loads((a.roots / f"{root}.json").read_text())), time.process_time()
            plain, closed = Closure(view).bounds(a.largest)
            handle.write(json.dumps({"scene": i * n + k, "objects": objects[root], "plain": plain, "closed": closed, "found": min(best[root], default=None),
                                     "cpu_s": round(time.process_time() - began, 2)}) + "\n")
            handle.flush()


if __name__ == "__main__":
    main()
