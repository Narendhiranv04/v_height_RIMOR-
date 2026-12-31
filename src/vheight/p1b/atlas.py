"""Does the height change what has to be moved? The bound of ``joint`` for one scene at many heights. Development scenes only.

    python -m vheight.p1b.atlas look --pairs PAIRS.jsonl --roots DIR --out FILE [--part K/N]      private output
    python -m vheight.p1b.atlas again ... --heights 6 8        another IK seed at the 7th and 9th height, private output
    python -m vheight.p1b.atlas table --rows FILE ... --out FILE.csv

    python -m vheight.p1b.atlas frozen --pairs FROZEN/crowded/scenes.jsonl --roots DIR --out FILE  the two heights of a frozen scene, two IK seeds each
                                                                                                  --nominal: at 0.55 m as well
    python -m vheight.p1b.atlas changes --rows FILE ... --out FILE.csv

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


def look(view, h, seed, rounds=3):
    from ..hp import plan
    from ..hp.clock import Clock
    from .joint import Grammar, Joint, PlacedMotion, Places, State, closed, minimal, peeled
    layer = PlacedMotion(view, h, Clock(None), seed, True)
    plan.quick_ik(layer.env)
    layer.fields = f = Places(view, layer)
    s = Joint(view, f, 0, Grammar(MOST, True, 0))
    picks = {}
    ways = []
    for number in range(rounds):                              # rounds of IK starts, their motions kept together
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


CLASSES = (("0 to 2", 0, 2), ("3 or 4", 3, 4), ("5 or 6", 5, MOST))


def by_height(rows):
    """How large the smallest closed set is at each height. Ways around objects are looked for with sets of up to ``MOST``. A larger
    set, or none, only says that nothing of that size was found."""
    out = []
    for i, h in enumerate(HEIGHTS):
        v = [r["heights"][i]["needed"] for r in rows]
        v = [MOST + 1 if x is None or x > MOST else x for x in v]
        out.append({"h_m": h, "scenes": len(v), "median": float(np.median(v)), **{name: sum(low <= x <= high for x in v) for name, low, high in CLASSES}, f"more than {MOST} or none found": sum(x > MOST for x in v),
                    "free_objects_mean": round(float(np.mean([r["heights"][i]["free"].bit_count() for r in rows])), 2)})
    return out


def seeds(rows, again):
    """The same scene and height with another IK seed: does the size change?"""
    first, size = {r["scene"]: r for r in rows}, lambda x: MOST + 1 if x["needed"] is None or x["needed"] > MOST else x["needed"]
    pairs = {HEIGHTS[len(HEIGHTS) // 2]: [r["control"] for r in rows]}
    for r in again:
        pairs.setdefault(r["h"], []).append((first[r["scene"]]["heights"][HEIGHTS.index(r["h"])], r["look"]))
    return [{"h_m": h, "scenes": len(v), "size_differs": sum(size(a) != size(b) for a, b in v), "no_common_smallest_set": sum(not set(a["sets"]) & set(b["sets"]) and min(size(a), size(b)) <= MOST for a, b in v)} for h, v in sorted(pairs.items())]


def changes(rows):
    """Between the two heights of a scene, and between two IK seeds at one height. A height without any smallest set (no motion, or no
    way to free one) is counted on its own: it is no change of a number. Ways around objects are looked for with sets of up to ``MOST``,
    so a larger size is only known to be larger and all of them are one class. A scene differs if it does with one of its IK seeds."""
    out = []
    for name, pairs in (("two heights", [(r["looks"][0][k], r["looks"][1][k]) for r in rows for k in (0, 1)]), ("two IK seeds at one height", [tuple(v) for r in rows for v in r["looks"]])):
        size = lambda x: None if x["needed"] is None else min(x["needed"], MOST + 1)
        scenes = lambda differ: len({i // 2 for i, (a, b) in enumerate(pairs) if size(a) is not None and size(b) is not None and differ(a, b)})
        both = [(a, b) for a, b in pairs if size(a) is not None and size(b) is not None]
        n = max(len(both), 1)
        out.append({"compared": name, "scenes": len(rows), "comparisons": len(pairs), "a_set_on_both_sides": len(both), "missing_on_one_side": sum((size(a) is None) != (size(b) is None) for a, b in pairs),
                    "missing_on_both_sides": sum(size(a) is None and size(b) is None for a, b in pairs), "size_differs": sum(size(a) != size(b) for a, b in both), "size_differs_pct": round(100 * sum(size(a) != size(b) for a, b in both) / n, 1),
                    "mean_abs_difference": round(sum(abs(size(a) - size(b)) for a, b in both) / n, 2), "no_common_smallest_set": sum(not set(a["sets"]) & set(b["sets"]) for a, b in both),
                    "scenes_size_differs": scenes(lambda a, b: size(a) != size(b)), "scenes_no_common_smallest_set": scenes(lambda a, b: not set(a["sets"]) & set(b["sets"]))})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("look", "again", "table", "frozen", "changes"))
    ap.add_argument("--rows", type=Path, nargs="+")
    ap.add_argument("--pairs", type=Path)
    ap.add_argument("--roots", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--part", default="0/1")
    ap.add_argument("--count", type=int, default=40)
    ap.add_argument("--skip", type=int, default=0, help="scenes at the head of the list that are done already")
    ap.add_argument("--nominal", action="store_true", help="frozen: the sets at 0.55 m too, for what guidance at the wrong height believes")
    ap.add_argument("--only-nominal", action="store_true")
    ap.add_argument("--seeds", type=int, nargs="+", default=[0, 5], help="frozen: IK seeds, added to the one of the planner")
    ap.add_argument("--heights", type=int, nargs="+", default=[6, 8], help="again: numbers of the heights that get another IK seed")
    a = ap.parse_args(argv)
    if a.cmd == "table":
        from .table import write
        rows = [json.loads(line) for f in a.rows for line in f.open()]
        again = [r for r in rows if "look" in r]
        rows = [r for r in rows if "look" not in r]
        write(a.out, table(rows))
        write(a.out.with_name(a.out.stem + "_seeds.csv"), seeds(rows, again))
        write(a.out.with_name(a.out.stem + "_by_height.csv"), by_height(rows))
        return
    if a.cmd == "changes":
        from .table import write
        write(a.out, changes([json.loads(line) for f in a.rows for line in f.open()]))
        return
    from ..hp import mounts
    from ..hp.heights import NOMINAL
    from ..hp.motion import warm
    from ..hp.plan import IK_SEED
    from ..hv.bank import query_view
    mounts.select("floor_cabinet")
    warm()
    k, n = map(int, a.part.split("/"))
    if a.cmd == "frozen":
        for scene in [json.loads(line) for line in a.pairs.open()][:a.count][k::n]:
            view = query_view(json.loads((a.roots / f"{scene['root_id']}.json").read_text()))
            row = {"scene": scene["root_id"], "seeds": a.seeds, "objects": scene["n_objects"], "at": scene["heights"], "looks": [[look(view, h, IK_SEED + d) for d in a.seeds] for h in ([] if a.only_nominal else scene["heights"])]}
            if a.nominal or a.only_nominal:
                row["nominal"] = [look(view, NOMINAL, IK_SEED + d) for d in a.seeds]
            with a.out.open("a") as handle:
                handle.write(json.dumps(row) + "\n")
        return
    roots = list(dict.fromkeys(q["root_id"] for p in map(json.loads, a.pairs.open()) for q in (p["failed"], p["matched"])))[a.skip:a.count]
    for root in roots[k::n]:
        view = query_view(json.loads((a.roots / f"{root}.json").read_text()))
        if a.cmd == "again":
            for i in a.heights:
                with a.out.open("a") as handle:
                    handle.write(json.dumps({"scene": root, "h": HEIGHTS[i], "look": look(view, HEIGHTS[i], IK_SEED + 5)}) + "\n")
            continue
        row = {"scene": root, "objects": len(view["objects"]) - 1, "heights": [look(view, h, IK_SEED) for h in HEIGHTS]}
        row["control"] = [row["heights"][len(HEIGHTS) // 2], look(view, HEIGHTS[len(HEIGHTS) // 2], IK_SEED + 5)]
        with a.out.open("a") as handle:
            handle.write(json.dumps(row) + "\n")


if __name__ == "__main__":
    main()
