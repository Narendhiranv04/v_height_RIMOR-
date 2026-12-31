"""Input of ``p1b-resolution-v1``: scenes, heights, assumed heights and job lists. Private outputs. Nothing here plans.

    python -m vheight.p1b.resolution freeze   --build DIR --frozen DIR                          scenes, one height each
    python -m vheight.p1b.resolution scan     --frozen DIR --roots DIR --out FILE [--part K/N]  smallest sets at the height and at five levels (one
                                                                                               round of IK starts), or, --offset, at h -+ 8 cm
    python -m vheight.p1b.resolution panel    --frozen DIR --out JOBS                           stage 2, and --offset for stage 3a
    python -m vheight.p1b.resolution confirm  ... --case triple|crossed --scan FILE ... --out FILE      stage 3b: all cases of the scan, looked at
                                                                                                       again with three rounds of other IK starts
    python -m vheight.p1b.resolution cases    --frozen DIR --case ... --scan CONFIRMED ... --count N --out JOBS

A run is a scene, its real height h and the height a that the *search* reads (``search_h``, method JDH8). Conditions with the same a are
the same program with the same seed. They are run once and count for each of them.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import random

from .final_freeze import BANDS, ranks

SALT = "rimor-p1b-resolution-v1"
LOW, HIGH, FIXED, OFFSET, BUDGET, MOVES = .15, .68, .55, .08, 93.72, 8
NAMES = {"exact": None, "fixed": None, "three": 3, "five": 5, "nine": 9}
SECONDARY, OFFSETS = 64, 6            # per density: scenes that get all five conditions; per band and density: scenes with h -+ 8 cm
KINDS = ("frg9", "frg11")            # how the two builds are called: 9 or 10, 11 or 12 other objects


def levels(n):
    return [round(LOW + (HIGH - LOW) * k / (n - 1), 6) for k in range(n)]


def nearest(h, n):
    """The nearest of ``n`` levels, the lower one if two are equally near."""
    return min(levels(n), key=lambda a: (round(abs(a - h), 9), a))


def assumed(h):
    """{condition: height that the search reads}."""
    return {name: h if name == "exact" else FIXED if name == "fixed" else nearest(h, n) for name, n in NAMES.items()}


def digest(*parts):
    return sha256("|".join([SALT, *map(str, parts)]).encode()).hexdigest()


def draw(scene, rank):
    """The bands in turn, uniform inside, to 0.1 mm. From the content of the scene only."""
    return round(random.Random(digest("height", scene)).uniform(*BANDS[list(BANDS)[rank % len(BANDS)]]), 4)


def band(h):
    return next(b for b, (lo, hi) in BANDS.items() if lo <= h < hi or h == hi == HIGH)


def eligible(h):
    return LOW <= round(h - OFFSET, 6) and round(h + OFFSET, 6) <= HIGH


def freeze(build, frozen):
    from ..hp import freeze2
    from ..hp.generate import ledger_rows
    at = ranks([e for e in ledger_rows(build) if e["accepted"]], SALT)
    out = freeze2.freeze(build, frozen, SALT, {"panel": True}, lambda track, scene, _: [draw(scene, at[scene][1])], lambda track, s: True)
    scenes = read(Path(frozen) / "panel/scenes.jsonl")
    taken, extra = {}, {}
    for s in sorted(scenes, key=lambda s: digest("offset", s["scene_hash"])):
        cell = band(s["heights"][0]), at[s["scene_hash"]][0]
        extra[s["root_id"]] = {"rank": at[s["scene_hash"]][1], "build": at[s["scene_hash"]][0], "offset": eligible(s["heights"][0]) and at[s["scene_hash"]][1] < SECONDARY and taken.setdefault(cell, 0) < OFFSETS}
        taken[cell] = taken.get(cell, 0) + extra[s["root_id"]]["offset"]
    (Path(frozen) / "design.json").write_text(json.dumps(extra, indent=0, sort_keys=True) + "\n")
    return out


def read(path):
    return [json.loads(line) for line in Path(path).open() if line.strip()]


def job(root, stratum, h, a, seed, unit):
    return {"role": "method", "root_id": root, "stratum": stratum, "h": h, "third": 0, "what": f"JDH{MOVES}", "seed": seed, "budget_s": BUDGET,
            "ceiling_relaxed": True, "search_h": a, "unit": unit}


def turned(jobs, *key):
    k = int(digest("order", *key)[:8], 16) % len(jobs)
    return [*jobs[k:], *jobs[:k]]


def ordered(scenes, design):
    """A fixed order in which every beginning holds the eight cells (band x density) equally often: scenes with all conditions first."""
    return sorted(scenes, key=lambda s: (design[s["root_id"]]["rank"] // len(BANDS), digest("launch", s["root_id"])))


def panel(scenes, design, offsets=False):
    """Stage 2: exact and five for every scene, the other conditions for the first ``SECONDARY`` ranks of each density. ``offsets``: h -+ 8 cm
    for the scenes marked in the frozen design, all of them among those with all conditions."""
    jobs = []
    for s in ordered(scenes, design):
        h, d = s["heights"][0], design[s["root_id"]]
        if offsets:
            heights = [round(h - OFFSET, 6), round(h + OFFSET, 6)] if d["offset"] else []
        else:
            a = assumed(h)
            heights = list(dict.fromkeys(a.values() if d["rank"] < SECONDARY else (a["exact"], a["five"])))
        if heights:
            unit = f"{s['root_id']}|{'offset' if offsets else 'panel'}"
            jobs += turned([job(s["root_id"], s["stratum"], h, x, 0, unit) for x in heights], unit)
    return jobs


def triple(looks):
    """(too bold, real, too careful) as heights, lowest first, or None. ``looks`` {height: number of objects that have to leave, None without a
    set}. The smallest set grows from one to the next. At the middle height, which becomes the real one, the lower level asks for fewer
    objects and the higher one for more. Of all such triples the one whose two errors are most alike in size, then the smallest ones. A size
    above 6 is only known to be larger, so it is taken last, and never in the middle."""
    found = [(looks[o] > 6, round(abs((o - h) - (h - u)), 6), round(max(o - h, h - u), 6), u, h, o)
             for u in looks for h in looks for o in looks if u < h < o and None not in (looks[u], looks[h], looks[o]) and looks[u] < looks[h] < looks[o] and looks[h] <= 6]
    return min(found)[3:] if found else None


def crossed(looks):
    """(lower level, higher level) where the *lower* one asks for more objects, or None: here too careful is too low and too bold is too high,
    against the common direction. The nearest two levels, then the lower ones."""
    found = [(looks[a] > 6, round(b - a, 6), a, b) for a in looks for b in looks if a < b and None not in (looks[a], looks[b]) and looks[a] > looks[b] and looks[b] <= 6]
    return min(found)[2:] if found else None


CASES = {"triple": (triple, lambda k: k[0] < k[1] < k[2] and k[1] <= 6), "crossed": (crossed, lambda k: k[0] > k[1] and k[1] <= 6)}


def candidates(scenes, scans, what):
    """[(scene record, heights)] in a hash order, from the quick scan."""
    by = {x["scene"]: x for x in scans}
    out = [(s, CASES[what][0]({v["h"]: v["needed"] for v in by[s["root_id"]]["levels"]})) for s in sorted(scenes, key=lambda s: digest(what, s["root_id"])) if s["root_id"] in by]
    return [(s, t) for s, t in out if t]


def cases(scenes, confirmed, what, count, seeds=(0, 1)):
    """Job list and cases: the first ``count`` in hash order for which three rounds of other IK starts say the same as the quick scan.
    triple: one real height, two assumed ones, every seed. crossed: each of the two heights is real once and assumed once, first seed."""
    by, jobs, chosen = {s["root_id"]: s for s in scenes}, [], []
    for x in sorted(confirmed, key=lambda x: digest(what, x["scene"])):
        need = [v["needed"] for v in x["levels"]]
        if None in need or not CASES[what][1](need) or len(chosen) == count:
            continue
        at = [v["h"] for v in x["levels"]]
        if what == "triple":
            u, h, o = at
            some = [(h, a, s) for s in seeds for a in (h, u, o)]
            sides = {"careful": [h, o], "bold": [h, u]}                         # [real height, assumed one]
        else:
            low, high = at
            some = [(h, a, seeds[0]) for h in at for a in at]
            sides = {"careful": [high, low], "bold": [low, high]}
        chosen.append({"scene": x["scene"], "case": what, "needed": dict(zip(map(str, at), need)), **sides})
        unit = f"{x['scene']}|{what}"
        jobs += turned([job(x["scene"], by[x["scene"]]["stratum"], h, a, s, unit) for h, a, s in some], unit)
    return jobs, chosen


def looks(scene, view, rounds, seed, heights, at=True):
    from .atlas import look
    h = scene["heights"][0]
    return {"scene": scene["root_id"], "h": h, "objects": scene["n_objects"], "rounds": rounds, **({"at": look(view, h, seed, rounds)} if at else {}), "levels": [look(view, a, seed, rounds) for a in heights]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("cmd", choices=("freeze", "scan", "confirm", "panel", "cases"))
    for name in ("build", "frozen", "roots", "out"):
        ap.add_argument("--" + name, type=Path)
    ap.add_argument("--scan", nargs="+")
    ap.add_argument("--part", default="0/1")
    ap.add_argument("--case", choices=list(CASES))
    ap.add_argument("--count", type=int)
    ap.add_argument("--offset", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "freeze":
        print(json.dumps(freeze(a.build, a.frozen), indent=1, sort_keys=True))
        return
    scenes, design = read(a.frozen / "panel/scenes.jsonl"), json.loads((a.frozen / "design.json").read_text())
    if a.cmd in ("scan", "confirm"):
        from ..hp import mounts
        from ..hp.motion import warm
        from ..hp.plan import IK_SEED
        from ..hv.bank import query_view
        mounts.select(mounts.FLOOR)
        warm()
        k, n = map(int, a.part.split("/"))
        done = {x["scene"] for x in read(a.out)} if a.out.exists() else set()
        if a.cmd == "confirm":                                         # all candidates; their heights are levels, not the height of the panel
            todo = [(s, 3, IK_SEED + 6, m, False) for s, m in candidates(scenes, [x for f in a.scan for x in read(f)], a.case)]
        elif a.offset:
            todo = [(s, 1, IK_SEED + 5, [round(s["heights"][0] + z * OFFSET, 6) for z in (-1, 1)], True) for s in ordered(scenes, design) if design[s["root_id"]]["offset"]]
        else:
            todo = [(s, 1, IK_SEED + 5, levels(5), True) for s in ordered(scenes, design)]
        for s, rounds, seed, at, own in todo[k::n]:                    # seeds + 5 and + 6: starts that no planner here uses
            if s["root_id"] not in done:
                view = query_view(json.loads((a.roots / f"{s['root_id']}.json").read_text()))
                with a.out.open("a") as handle:
                    handle.write(json.dumps(looks(s, view, rounds, seed, at, own)) + "\n")
        return
    if a.cmd == "panel":
        jobs = panel(scenes, design, a.offset)
    else:
        jobs, chosen = cases(scenes, [x for f in a.scan for x in read(f)], a.case, a.count)
        a.out.with_suffix(".chosen").write_text("".join(json.dumps(c) + "\n" for c in chosen))
        print("cases", len(chosen))
    with a.out.open("x") as handle:
        handle.writelines(json.dumps(j, sort_keys=True) + "\n" for j in jobs)
    print("jobs", len(jobs), "sha256", sha256(a.out.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
