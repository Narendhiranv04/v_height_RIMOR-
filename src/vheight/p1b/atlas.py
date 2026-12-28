"""Does the height change what has to be moved? The bound of ``joint`` for one scene at many heights. Development scenes only.

    python -m vheight.p1b.atlas look --pairs PAIRS.jsonl --roots DIR --out FILE [--part K/N]      private output
    python -m vheight.p1b.atlas table --rows FILE ... --out FILE.csv

At each height: the size of the smallest closed set of objects (relocations needed at least, for the sampled motions), all closed
sets of that size, who can be picked at once, and which first steps keep the bound within K = 6. IK starts of three rounds count, so
that a difference between heights is less likely an accident of sampling. The same height with another IK seed is the control.
"""

import argparse
import json
from pathlib import Path

import numpy as np

HEIGHTS = [round(float(h), 3) for h in np.linspace(0.16, 0.67, 9)]
MOST = 6


def look(view, h, seed):
    from ..hp import plan
    from ..hp.clock import Clock
    from .joint import Grammar, Joint, PlacedMotion, Places, State, closed, minimal, peeled
    layer = PlacedMotion(view, h, Clock(None), seed, True)
    plan.quick_ik(layer.env)
    layer.fields = f = Places(view, layer)
    s = Joint(view, f, 0, Grammar(MOST, True, 0))
    picks = {}
    ways = []
    for number in range(3):                                   # rounds of IK starts, their motions kept together
        if number:
            s.more_starts(number)
        s.straight_ways()
        for size in range(1, MOST + 1):
            s.ways_around(size)
        ways += s.blockers(s.way_margins, s.start)
        for o in range(len(s.objects)):
            s.compute(o, s.start[o], {g["azimuth_deg"] for g in f.grasps(s.objects[o]).values()})
            picks.setdefault(o, []).extend(b for b, _, e in s.sets(o, s.start[o], s.start) if e)
    picks, ways = [minimal(picks[o]) for o in range(len(s.objects))], minimal(ways)
    least = closed(ways, picks, len(s.objects))
    sets = []
    if least is not None:
        from itertools import combinations
        for some in combinations(range(len(picks)), least.bit_count()):
            need = sum(1 << o for o in some)
            if any(not w & ~need for w in ways) and not peeled(need, picks)[1]:
                sets.append(need)
    return {"h": h, "needed": None if least is None else least.bit_count(), "sets": sets, "ways": len(ways), "free": sum(1 << o for o, p in enumerate(picks) if 0 in p)}


def table(rows):
    """Per scene: over the heights, and over two IK seeds at one height."""
    out = []
    for name, pick in (("nine heights", lambda r: r["heights"]), ("two IK seeds at one height", lambda r: r["control"])):
        some = [pick(r) for r in rows]
        number = lambda v: [x["needed"] if x["needed"] is not None else 99 for x in v]
        pairs = [(a, b) for v in some for a, b in zip(v, v[1:])] if name.startswith("nine") else [tuple(v) for v in some]
        share = lambda f: round(100 * float(np.mean([f(a, b) for a, b in pairs])), 1)
        out.append({"compared": name, "scenes": len(some), "neighbours": len(pairs),
                    "scenes_where_the_number_changes_pct": round(100 * float(np.mean([len(set(number(v))) > 1 for v in some])), 1),
                    "largest_minus_smallest_mean": round(float(np.mean([max(n) - min(n) for n in ([x for x in number(v) if x < 99] for v in some) if n])), 2),
                    "neighbours_number_differs_pct": share(lambda a, b: a["needed"] != b["needed"]),
                    "neighbours_no_common_smallest_set_pct": share(lambda a, b: not set(a["sets"]) & set(b["sets"]) and (a["needed"] or b["needed"]) is not None),
                    "neighbours_other_objects_free_pct": share(lambda a, b: a["free"] != b["free"])})
    return out


def by_height(rows):
    """The bound at each height over all scenes. ``none``: no closed set among the sampled motions, which is no proof."""
    out = []
    for i, h in enumerate(HEIGHTS):
        v = [r["heights"][i]["needed"] for r in rows]
        found = [x for x in v if x is not None]
        out.append({"h_m": h, "scenes": len(v), "mean": round(float(np.mean(found)), 2), "more_than_5": sum(x > 5 for x in found), "none": len(v) - len(found), "free_objects": round(float(np.mean([r["heights"][i]["free"].bit_count() for r in rows])), 2)})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("look", "table"))
    ap.add_argument("--rows", type=Path, nargs="+")
    ap.add_argument("--pairs", type=Path)
    ap.add_argument("--roots", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--part", default="0/1")
    ap.add_argument("--count", type=int, default=40)
    ap.add_argument("--skip", type=int, default=0, help="scenes at the head of the list that are done already")
    a = ap.parse_args(argv)
    if a.cmd == "table":
        from .table import write
        rows = [json.loads(line) for f in a.rows for line in f.open()]
        write(a.out, table(rows))
        write(a.out.with_name(a.out.stem + "_by_height.csv"), by_height(rows))
        return
    from ..hp import mounts
    from ..hp.motion import warm
    from ..hp.plan import IK_SEED
    from ..hv.bank import query_view
    mounts.select("floor_cabinet")
    warm()
    k, n = map(int, a.part.split("/"))
    roots = list(dict.fromkeys(q["root_id"] for p in map(json.loads, a.pairs.open()) for q in (p["failed"], p["matched"])))[a.skip:a.count]
    for root in roots[k::n]:
        view = query_view(json.loads((a.roots / f"{root}.json").read_text()))
        row = {"scene": root, "objects": len(view["objects"]) - 1, "heights": [look(view, h, IK_SEED) for h in HEIGHTS]}
        row["control"] = [row["heights"][len(HEIGHTS) // 2], look(view, HEIGHTS[len(HEIGHTS) // 2], IK_SEED + 5)]
        with a.out.open("a") as handle:
            handle.write(json.dumps(row) + "\n")


if __name__ == "__main__":
    main()
