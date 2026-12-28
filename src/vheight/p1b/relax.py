"""Which restriction keeps the failed pairs from having a plan? One restriction lifted at a time. Exploratory, opened pairs.

    python -m vheight.p1b.relax look --pairs PAIRS.jsonl --roots DIR --out FILE [--part K/N] [--group failed]      private output
    python -m vheight.p1b.relax table --rows FILE ... --out FILE.csv

The search of ``joint`` runs until it has a sequence for which the sampled motions allow every step. The executor is not asked, so
its random path searches add no noise. Three rounds of IK starts, a limit of CPU seconds per variant.

    base        at most five relocations, every object once, cells empty from the start (the grammar of M7)
    vacated     + cells that have become empty
    twice       + one of the relocations may go to an object that moved before
    both        vacated and twice
    half        vacated, + places midway between cells
    no_detour   base with straight carries only
    ghosts      vacated, and an object that was put down is no obstacle any more. It still needs a free cell and a way to it
    six, seven  vacated, with one or two relocations more, every object once
    six_twice   vacated, six relocations, one of which may be a repeat

``ghosts`` is no plan. It separates "there is no way to put it anywhere" from "what was put down is in the way later".
Outcomes: found; exhausted (the search ended without one, which does not mean that none exists: THEORY, proposition 12); time.
"""

import argparse
import json
from pathlib import Path
import time

ROUNDS, LIMIT = 3, 45.0
VARIANTS = {"base": (5, False, 0), "vacated": (5, True, 0), "twice": (5, False, 1), "both": (5, True, 1), "half": (5, True, 0), "no_detour": (5, False, 0),
            "ghosts": (5, True, 0), "six": (6, True, 0), "six_twice": (6, True, 1), "seven": (7, True, 0)}
IMPLIED = {"vacated": ("base", "no_detour"), "twice": ("base", "no_detour"), "both": ("base", "vacated", "twice", "no_detour"), "half": ("vacated", "base", "no_detour"), "ghosts": ("vacated", "base", "no_detour"),
           "six": ("vacated", "base", "no_detour"), "six_twice": ("six", "both", "vacated", "base", "twice", "no_detour"), "seven": ("six", "vacated", "base", "no_detour"), "base": ("no_detour",)}
ORDER = ("no_detour", "base", "vacated", "twice", "both", "half", "ghosts", "six", "six_twice", "seven")


def ghosts(base):
    import numpy as np

    class Ghosts(base):
        def need(self, where):
            return np.where(np.array(where) != self.start, -1.0, self.r)

        def _solid(self, where):
            return tuple(c if c == d else None for c, d in zip(where, self.start))

        def reach(self, name, azimuth, at, where, but):
            keep = self.start
            solid = [k for k, c in enumerate(where) if c == keep[k] or k == but]
            names, bits_, self.objects = self.objects, self.bit, [self.objects[k] for k in solid]
            try:
                return super().reach(name, azimuth, at, tuple(where[k] for k in solid), solid.index(but) if but >= 0 else -1).copy()
            finally:
                self.objects, self.bit = names, bits_
                self._reach.clear()

        def step(self, s, o, c):
            there = {**{self.objects[k]: d for k, d in enumerate(s.where) if k != o and d == self.start[k]}, "t0": self.from_}
            from ..hp.shadow import CELLS
            return self.fields.act(self.fields.at(self.objects[o], s.where[o]), CELLS[c], there)

        def finish(self, s):
            there = {self.objects[k]: d for k, d in enumerate(s.where) if d == self.start[k]}
            good = [m for m in self._ways if not self.fields.obstructed(m.margin, there)]
            return good[:1] or self.fields.act("t0", tuple(self.fields.goal), there)
    return Ghosts


def straight(base):
    class Straight(base):
        def ways_around(self, size):
            pass

        def finish(self, s):
            there = {self.objects[k]: d for k, d in enumerate(s.where)}
            return [m for m in self._ways if not self.fields.obstructed(m.margin, there)][:1]

        def step(self, s, o, c):
            return [m for m in super().step(s, o, c) if len(m.route) == 2]
    return Straight


def one(view, h, what, limit=LIMIT, seed=1):
    from ..hp import plan
    from ..hp.clock import Clock, Deadline
    from .fine import between
    from . import joint
    moves, vacated, repeats = VARIANTS[what]
    kind = {"ghosts": ghosts, "no_detour": straight}.get(what, lambda b: b)(joint.Joint)
    out = {"outcome": "exhausted"}
    with between(what == "half"):
        clock = Clock(limit)
        try:
            layer = joint.PlacedMotion(view, h, clock, plan.IK_SEED + seed, True)
            plan.quick_ik(layer.env)
            layer.fields = f = joint.Places(view, layer)
            s = kind(view, f, seed, joint.Grammar(moves, vacated, repeats))
            for number in range(ROUNDS):
                if number:
                    s.more_starts(number)
                path = next(s.search(), None)
                if path is not None:
                    out = {"outcome": "found", "path": [[s.objects[o], list(joint.CELLS[c])] for o, c in path[0]], "round": number}
                    break
        except Deadline:
            out = {"outcome": "time"}
        return {**out, "cpu_s": round(clock.spent(), 1), "needed": s.counters.get("needed_at_start"), "expanded": s.counters["expanded"], "steps": s.counters["steps_asked"]}


def look(view, h, limit):
    out = {}
    for what in ORDER:
        given = next((w for w in IMPLIED.get(what, ()) if out.get(w, {}).get("outcome") == "found"), None)
        out[what] = {"outcome": "found", "implied_by": given, "cpu_s": 0, "path": out[given]["path"]} if given else one(view, h, what, limit)
    return out


def table(rows):
    out = []
    for group in ("failed", "matched"):
        some = [r for r in rows if r["group"] == group]
        for what in ORDER if some else ():
            kinds = [r["variants"][what]["outcome"] for r in some]
            base = [r["variants"]["base"]["outcome"] for r in some]
            out.append({"group": group, "variant": what, "moves": VARIANTS[what][0], "pairs": len(some), **{k: kinds.count(k) for k in ("found", "exhausted", "time")},
                        "more_than_base": sum(k == "found" and b != "found" for k, b in zip(kinds, base)),
                        "cpu_s_mean": round(sum(r["variants"][what]["cpu_s"] for r in some) / len(some), 1)})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("look", "table"))
    ap.add_argument("--rows", type=Path, nargs="+")
    ap.add_argument("--pairs", type=Path)
    ap.add_argument("--roots", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--part", default="0/1")
    ap.add_argument("--group", default="failed")
    ap.add_argument("--limit", type=float, default=LIMIT)
    ap.add_argument("--first", type=int, default=1000)
    a = ap.parse_args(argv)
    if a.cmd == "table":
        from .table import write
        result = table([json.loads(line) for f in a.rows for line in f.open()])
        write(a.out, result)
        for r in result:
            print(r)
        return
    from ..hp import mounts
    from ..hp.motion import warm
    from ..hv.bank import query_view
    mounts.select("floor_cabinet")
    warm()
    k, n = map(int, a.part.split("/"))
    done = {(r["scene"], r["h"]) for r in map(json.loads, a.out.open())} if a.out.exists() else set()
    for i, pair in enumerate(map(json.loads, a.pairs.open())):
        q = pair[a.group]
        if i % n == k and i < a.first and (q["root_id"], q["h"]) not in done:
            began = time.process_time()
            view = query_view(json.loads((a.roots / f"{q['root_id']}.json").read_text()))
            row = {"scene": q["root_id"], "h": q["h"], "group": a.group, "pair": i, "variants": look(view, q["h"], a.limit)}
            with a.out.open("a") as handle:
                handle.write(json.dumps({**row, "cpu_s": round(time.process_time() - began, 1)}) + "\n")


if __name__ == "__main__":
    main()
