"""Why does a crowded pair stay without a plan: what to move, or where to put it? Exploratory, after `p1b-table-v1`.

    python -m vheight.p1b.peel look --scenes SET --roots DIR --out FILE [--part K/N]       private output
    python -m vheight.p1b.peel table --rows FILE ... --out FILE.csv                       aggregated

Every object may be taken *out of the shelf* here, so no place has to be found for it. An object can leave if one of its
sampled picks (approach and lift, slow postures and two more rounds of IK starts included) is free of everything that still
stands. The search goes through all sets of objects that can leave one after another. Reported is the size of the smallest
one that frees a sampled carry of the target: ``straight``, or ``any`` with ways around, and whether there is one at all.

    none        even with everything gone that can leave, no carry of the target is free
    many        the smallest set has more than five objects
    few         at most five: then the search failed over places, routes, or steps that depend on both

These are statements about sampled motions. "None" is not a proof that the scene has no plan.
"""

import argparse
import json
from pathlib import Path
import time

TARGET, MOST, ASKED = "t0", 5, 120


def reachable(names, picks):
    """{frozenset of objects gone: depth}, all sets that can leave one after another. ``picks`` {object: [blockers, ...]}."""
    depth, front = {frozenset(): 0}, [frozenset()]
    while front:
        new = []
        for gone in front:
            for n in names:
                if n not in gone and any(b <= gone for b in picks[n]) and (more := gone | {n}) not in depth:
                    depth[more] = len(more)
                    new.append(more)
        front = new
    return depth


def minimal(sets):
    sets = set(sets)
    return [s for s in sets if not any(t < s for t in sets)]


def kind(size):
    return "none" if size is None else "many" if size > MOST else "few"


def look(view, h, limit=ASKED):
    from ..hp.critical import layer_at
    from ..hp.planar import cell_xy
    began, f = time.process_time(), layer_at(view, h).fields
    f.chains.patient = True
    names = [n for n in f.start if n != TARGET]
    for number in range(1, 3):
        for n in [TARGET, *names]:
            f.evaluate(n, list(f.grasps(n)))
        f.new_starts([TARGET, *names], f.layer.ik_seed + 1000 * number)
    standing = lambda n: {o: c for o, c in f.start.items() if o != n}
    picks = {n: minimal(f.blockers(p.margin, standing(n)) for p in f.evaluate(n, list(f.grasps(n)))) for n in names}
    line = [f._grasp_xy(TARGET), cell_xy(f.goal)]
    target = f.evaluate(TARGET, list(f.grasps(TARGET)))
    carries = minimal(f.blockers(m.margin, standing(TARGET)) for m in f.moves([(p, line) for p in target], f.goal) if m)
    sets = sorted(reachable(names, picks), key=lambda s: (len(s), sorted(s)))
    straight = next((len(s) for s in sets if any(b <= s for b in carries)), None)
    lift = minimal(f.blockers(p.margin, standing(TARGET)) for p in target)
    any_, asked, cut = straight, 0, False
    for s in sets:                                           # a way around may need fewer
        if any_ is not None and len(s) >= any_:
            break
        if any(b <= s for b in lift):
            if asked >= limit:
                cut = True
                break
            asked += 1
            if f.act(TARGET, f.goal, {o: c for o, c in standing(TARGET).items() if o not in s}):
                any_ = len(s)
    if any_ is None and any(b <= sets[-1] for b in lift) and f.act(TARGET, f.goal, {o: c for o, c in standing(TARGET).items() if o not in sets[-1]}):
        any_ = len(sets[-1])                                 # an upper bound: everything gone that can leave
    return {"objects": len(names), "can_leave": len(sets[-1]), "no_pick_at_all": sum(not p for p in picks.values()), "first_can_leave": sum(frozenset() in p for p in picks.values()),
            "target_carries": len(carries), "straight": straight, "any": any_, "not_all_asked": cut, "kind": kind(any_), "cpu_s": round(time.process_time() - began, 1)}


def table(rows):
    out = []
    for group in ("failed", "matched"):
        some = [r for r in rows if r["group"] == group]
        for family, size in (("any carry", lambda r: r["any"]), ("straight carry", lambda r: r["straight"])):
            kinds = [kind(size(r)) for r in some]
            out.append({"group": group, "carries": family, "pairs": len(some), **{k: kinds.count(k) for k in ("few", "many", "none")},
                        **{f"needs_{n}": sum(size(r) == n for r in some) for n in range(9)}, "objects_mean": round(sum(r["objects"] for r in some) / len(some), 2),
                        "free_to_leave_at_once_mean": round(sum(r["first_can_leave"] for r in some) / len(some), 2), "stopped_asking": sum(r["not_all_asked"] for r in some)})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("look", "table"))
    ap.add_argument("--rows", type=Path, nargs="+")
    for name in ("scenes", "roots", "out"):
        ap.add_argument("--" + name, type=Path, required=name == "out")
    ap.add_argument("--part", default="0/1")
    ap.add_argument("--asked", type=int, default=ASKED, help="most questions about ways around per pair")
    ap.add_argument("--again", type=Path, nargs="+", help="rows of an earlier look: only the pairs in which it stopped asking")
    ap.add_argument("--mount", default="floor_cabinet")
    a = ap.parse_args(argv)
    if a.cmd == "table":
        from .table import write
        write(a.out, table(list({(r["scene"], r["h"], r["group"]): r for f in a.rows for r in map(json.loads, f.open())}.values())))      # a later look replaces an earlier one
        return
    from ..hp import mounts
    from ..hp.motion import warm
    from ..hv.bank import query_view
    mounts.select(a.mount)
    warm()
    k, n = map(int, a.part.split("/"))
    pairs = [(s["root_id"], h, s["stratum"]) for s in map(json.loads, (a.scenes / "scenes.jsonl").open()) for h in s["heights"]]
    if a.again:
        cut = {(r["scene"], r["h"]) for f in a.again for r in map(json.loads, f.open()) if r["not_all_asked"]}
        pairs = [p for p in pairs if p[:2] in cut]
    for i, (root, h, group) in enumerate(pairs):
        if i % n == k:
            view = query_view(json.loads((a.roots / f"{root}.json").read_text()))
            with a.out.open("a") as handle:
                handle.write(json.dumps({"scene": root, "h": h, "group": group, **look(view, h, a.asked)}) + "\n")


if __name__ == "__main__":
    main()
