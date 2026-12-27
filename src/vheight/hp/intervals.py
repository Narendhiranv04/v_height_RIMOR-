"""Project 1B: is a rearrangement problem over shelf height a small set of height intervals? Pure, from ``tracks`` rows.

    python -m vheight.hp.intervals --tracks FILE ... [--against FILE ...] --out DIR

A track is one grasp of the target and one arm branch, continued through the heights (see ``tracks``). Asked here:
    causes     why the smallest blocking set changes size: a posture appears or ends, or one posture comes nearer to an object;
               and what ends the posture: see ``ending``
    runs       do the heights at which a track works form one interval? how long is it?
    constancy  does a track block the same objects over its whole interval?
    pieces     how many pieces has the map from height to the family of minimal blocking sets, and how many sets in all
    cover      with how few (posture, interval) entries is the smallest set size right at every height
``--against`` is the sample in which the hypothesis was found; it is reported apart and never pooled.
Everything holds for the sampled grasps, branches and straight carries of the target. An absent posture is no proof.
Output is aggregated: no scene or object names.
"""

import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import mean, median

import numpy as np

from .metrics2 import write

SHELF = ("board", "ceiling", "wall", "side", "back", "post", "floor", "cabinet", "shelf")


def ending(cause):
    """Group of a recorded (stage, reason). ``tracks`` leaves the reason out where the posture at the grasp could not be followed
    to that height: IK found nothing near, or only a solution more than ``tracks.JUMP`` away."""
    text = cause[1]
    named = {"no IK solution": "grasp posture ends", "reach": "path out of reach", "branch jump": "IK jumps along the path", "arm with itself": "arm with itself"}
    return named.get(text) or ("arm or hand with the shelf" if any(w in text for w in SHELF) else "other")


def runs(levels):
    """Maximal runs of consecutive integers, [(first, last)]."""
    out = []
    for k in sorted(levels):
        if out and k == out[-1][1] + 1:
            out[-1][1] = k
        else:
            out.append([k, k])
    return [tuple(r) for r in out]


def blocked(scene, track):
    """{level: objects at their starts that stop the track}."""
    return {int(k): frozenset(o for o, m in margin.items() if m < scene["radius"][o]) for k, margin in track["margin"].items()}


def minimal(sets):
    return frozenset(s for s in sets if not any(t < s for t in sets))


def cover(sets, count):
    """Greedy number of (track, run of heights with one set) entries that give the smallest size at every height that has one."""
    smallest = {k: min(len(s[k]) for s in sets if k in s) for k in range(count) if any(k in s for s in sets)}
    entries = []
    for s in sets:
        good = [k for k in s if len(s[k]) == smallest[k]]
        by_set = {}
        for k in good:
            by_set.setdefault(s[k], []).append(k)
        entries += [set(range(a, b + 1)) for levels in by_set.values() for a, b in runs(levels)]
    left, used = set(smallest), 0
    while left:
        best = max(entries, key=lambda e: len(e & left))
        left -= best
        used += 1
    return used


def scene_facts(scene):
    n, sets = len(scene["levels"]), [blocked(scene, t) for t in scene["tracks"]]
    sets = [s for s in sets if s]
    families = [minimal({s[k] for s in sets if k in s}) for k in range(n)]
    sizes = [min(map(len, f), default=None) for f in families]
    pieces = lambda x: 1 + sum(a != b for a, b in zip(x, x[1:]))
    return {"objects": scene["objects"], "levels": n, "tracks": len(scene["tracks"]), "tracks_that_work_somewhere": len(sets),
            "pieces_of_the_family": pieces(families), "pieces_of_the_size": pieces(sizes), "minimal_sets_over_all_heights": len(frozenset().union(*families)),
            "entries_that_cover": cover(sets, n), "evaluations_on_a_grid": sum(len(t["ik"]) for t in scene["tracks"]),
            "runs": [runs(s) for s in sets], "distinct": [len(set(s.values())) for s in sets],
            "distinct_per_run": [len({s[k] for k in range(a, b + 1)}) for s in sets for a, b in runs(s)]}


def interval(values, draws=10000, seed=20261227):
    """95% bootstrap of a mean over scenes."""
    x = np.asarray(values, float)
    pick = np.random.default_rng(seed).integers(0, len(x), (draws, len(x)))
    return [float(v) for v in np.percentile(x[pick].mean(1), (2.5, 97.5))]


def report(label, scenes):
    changes = [(k, c) for k, s in enumerate(scenes) for c in s["changes"]]
    size = lambda v: 99 if v is None else v
    causes = []
    for direction, test in (("both", lambda c: True), ("more objects on the way up", lambda c: size(c["to"]) > size(c["from"])),
                            ("fewer objects on the way up", lambda c: size(c["to"]) < size(c["from"]))):
        chosen = [(k, c) for k, c in changes if test(c)]
        posture = [c for _, c in chosen if c["cause"] == "posture"]
        why = Counter("+".join(sorted({ending(r) for r in c["reasons"]})) for c in posture)
        causes.append({"sample": label, "direction": direction, "changes": len(chosen), "scenes": len({k for k, _ in chosen}), "posture": len(posture),
                       "crossing": len(chosen) - len(posture), **{f"ended_by {w}": why.get(w, 0) for w in
                       sorted({"+".join(sorted({ending(r) for r in c["reasons"]})) for _, c in changes if c["cause"] == "posture"})}})
    facts = [scene_facts(s) for s in scenes]
    one = [mean(len(r) == 1 for r in f["runs"]) for f in facts if f["runs"]]
    same = [mean(d == 1 for d in f["distinct_per_run"]) for f in facts if f["runs"]]
    lengths = [b - a + 1 for f in facts for r in f["runs"] for a, b in r]
    rows = []
    for what, values in (("share of tracks with one interval of working heights", one), ("share of intervals with one blocking set throughout", same),
                         *((k.replace("_", " "), [f[k] for f in facts]) for k in ("tracks", "tracks_that_work_somewhere", "pieces_of_the_family", "pieces_of_the_size",
                                                                                "minimal_sets_over_all_heights", "entries_that_cover", "evaluations_on_a_grid"))):
        low, high = interval(values)
        rows.append({"sample": label, "scenes": len(values), "what": what, "mean": mean(values), "low95": low, "high95": high, "median": median(values), "largest": max(values)})
    rows.append({"sample": label, "scenes": len(facts), "what": "levels per interval (1 cm each)", "mean": mean(lengths), "median": median(lengths), "largest": max(lengths)})
    ends = Counter(ending(t["reason"].get(str(k), ["grasp", "no IK solution"])) for s in scenes for t in s["tracks"] for a, b in runs(map(int, t["margin"]))
                   for k in (a - 1, b + 1) if 0 <= k < len(s["levels"]))
    return causes, rows, [{"sample": label, "interval_ends_by": k, "count": v, "share": v / sum(ends.values())} for k, v in ends.most_common()]


def height_map(label, scenes):
    """Scene number, height, smallest number of objects in the way, number of the minimal family (counted upward). No names."""
    rows = []
    for n, s in enumerate(scenes, 1):
        family, last = 0, None
        for h, size, now in zip(s["levels"], s["smallest"], s["minimal"]):
            family, last = family + (now != last), now
            rows.append({"sample": label, "scene_number": n, "h": h, "smallest": size, "family_piece": family})
    return rows


def read(files):
    return [json.loads(line) for f in files for line in open(f) if line.strip()]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tracks", nargs="+", required=True)
    ap.add_argument("--against", nargs="+", default=[])
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    new, old = read(a.tracks), read(a.against)
    if {s["scene"] for s in new} & {s["scene"] for s in old}:
        raise SystemExit("The two samples share scenes")
    a.out.mkdir(parents=True, exist_ok=True)
    tables = [report("new scenes", new)] + ([report("scenes of the original finding", old)] if old else [])
    write(a.out / "map.csv", height_map("new scenes", new) + height_map("scenes of the original finding", old))
    for name, parts in zip(("causes", "structure", "ends"), zip(*tables)):
        rows = [r for part in parts for r in part]
        write(a.out / f"{name}.csv", rows)
        print(f"-- {name}")
        for r in rows:
            print("  ".join(f"{k}={v:.3f}" if isinstance(v, float) else f"{k}={v}" for k, v in r.items()))


if __name__ == "__main__":
    main()
