"""Checks of ``p1b-resolution-v1`` that were added after its result (amendments 1 and 2 of the protocol). They do not change its decision.

    python -m vheight.p1b.resolution_after jobs   --frozen DIR --panel ROWS --out DIR                         again, mirror, swap .jobs
    python -m vheight.p1b.resolution_after tables --frozen DIR --panel ROWS [--again ROWS] [--mirror ROWS] [--swap ROWS] [--scan FILE ...] --out DIR

again:  every scene where five levels and the exact height ended differently, both once more with the other seed.
swap:   the same scenes as again, same seed as the panel, but the one of the two that had run later on the core now runs first.
mirror: every scene of the high band, where the nearest of five levels is above the shelf, with an error of the same size *below* it.
"""

import argparse
import json
from pathlib import Path

import numpy as np

from . import resolution as R, resolution_result as Q

pair = lambda runs, s, a, seed=0: (runs[s["root_id"], s["heights"][0]].get((s["heights"][0], seed)), runs[s["root_id"], s["heights"][0]].get((a, seed)))
five = lambda s: R.assumed(s["heights"][0])["five"]
below = lambda h: round(2 * h - five({"heights": [h]}), 6)                  # as far below as the level is above


def differing(scenes, runs):
    return [s for s in scenes if Q.loss(*pair(runs, s, five(s))) != 0]


def high(scenes):
    return [s for s in scenes if R.band(s["heights"][0]) == "high"]


def jobs(scenes, design, runs):
    again, mirror = [], []
    keep = {s["root_id"] for s in differing(scenes, runs)}
    for s in R.ordered(scenes, design):
        h, root = s["heights"][0], s["root_id"]
        if root in keep:
            again += R.turned([R.job(root, s["stratum"], h, a, 1, f"{root}|again") for a in (h, five(s))], f"{root}|again")
        if R.band(h) == "high":
            mirror.append(R.job(root, s["stratum"], h, below(h), 0, f"{root}|mirror"))
    return again, mirror


def order(scenes, design):
    """{scene: True if five levels ran before the exact height in the panel}"""
    at = {(j["root_id"], j["search_h"]): i for i, j in enumerate(R.panel(scenes, design))}
    return {s["root_id"]: at[s["root_id"], five(s)] < at[s["root_id"], s["heights"][0]] for s in scenes}


def swapped(scenes, design, runs):
    first, keep = order(scenes, design), {s["root_id"] for s in differing(scenes, runs)}
    return [R.job(s["root_id"], s["stratum"], s["heights"][0], a, 0, f"{s['root_id']}|swap") for s in R.ordered(scenes, design) if s["root_id"] in keep
            for a in ((s["heights"][0], five(s)) if first[s["root_id"]] else (five(s), s["heights"][0]))]


def sign(b, c):
    """Two-sided sign test."""
    from math import comb
    n, k = b + c, min(b, c)
    return min(1., 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n) if n else 1.


def line(what, pairs, **more):
    c = Q.compare(pairs)
    return {"what": what, **more, **{k: c[k] for k in ("scenes", "exact_better", "equal", "assumed_better", "loss_points", "loss_low", "loss_high", "loss_lower_one_sided", "loss_upper_one_sided", "solved_exact", "solved_assumed", "only_exact", "only_assumed", "assumed_longer", "assumed_shorter")},
            "sign_test_p": round(sign(c["exact_better"], c["assumed_better"]), 5), "refused_mean_exact": round(float(np.mean([Q.refused(e) for e, _ in pairs])), 1), "refused_mean_assumed": round(float(np.mean([Q.refused(r) for _, r in pairs])), 1)}


def per_centimetre(scenes, runs, draws=20000):
    """Loss if every centimetre of height counted the same, instead of every band. Scenes are drawn again inside their band and density."""
    rng, out, total = np.random.default_rng(0), np.zeros(draws), sum(b - a for a, b in R.BANDS.values())
    mean = 0.
    for name, (lo, hi) in R.BANDS.items():
        for dense in (False, True):
            v = np.array([Q.loss(*pair(runs, s, five(s))) for s in scenes if R.band(s["heights"][0]) == name and (s["n_objects"] > 10) == dense], float)
            w = (hi - lo) / total / 2
            mean += w * v.mean()
            out += w * v[rng.integers(0, len(v), (draws, len(v)))].mean(1)
    return {"points": round(100 * mean, 1), "low": round(100 * np.percentile(out, 2.5), 1), "high": round(100 * np.percentile(out, 97.5), 1), "lower_one_sided": round(100 * np.percentile(out, 5), 1)}


def main(argv=None):
    from .table import write
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("cmd", choices=("jobs", "tables"))
    for name in ("frozen", "out"):
        ap.add_argument("--" + name, type=Path, required=True)
    ap.add_argument("--panel", nargs="+", required=True)
    for name in ("again", "mirror", "swap", "scan"):
        ap.add_argument("--" + name, nargs="*", default=[])
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    scenes, design, runs = R.read(a.frozen / "panel/scenes.jsonl"), json.loads((a.frozen / "design.json").read_text()), Q.load(a.panel)
    if a.cmd == "jobs":
        for name, some in zip(("again", "mirror", "swap"), (*jobs(scenes, design, runs), swapped(scenes, design, runs))):
            (a.out / f"{name}.jobs").write_text("".join(json.dumps(j, sort_keys=True) + "\n" for j in some))
            print(name, len(some), R.sha256((a.out / f"{name}.jobs").read_bytes()).hexdigest())
        return
    # where the loss of the primary comparison sits (from the same rows, looked at after the result)
    looks, rows = {x["scene"]: x for f in a.scan for x in R.read(f)}, []
    kind = lambda s: Q.kind(looks[s["root_id"]]["at"], next(v for v in looks[s["root_id"]]["levels"] if v["h"] == five(s)))
    get = lambda some: [pair(runs, s, five(s)) for s in some]
    for b in R.BANDS:
        rows.append(line("five levels", get([s for s in scenes if R.band(s["heights"][0]) != b]), group=f"without the {b} band"))
    for sign_, text in ((-1, "assumed too low"), (1, "assumed too high")):
        for g, test in (("high band", lambda s: R.band(s["heights"][0]) == "high"), ("other bands", lambda s: R.band(s["heights"][0]) != "high")):
            some = [s for s in scenes if (five(s) - s["heights"][0]) * sign_ > 0 and test(s)]
            rows += [line("five levels", get(some), group=f"{g}, {text}")] if some else []
    for g, test in (("high band", lambda s: R.band(s["heights"][0]) == "high"), ("other bands", lambda s: R.band(s["heights"][0]) != "high")):
        for text, ok in (("sets with one in common", lambda k: k == Q.KINDS[2]), ("other sets", lambda k: k != Q.KINDS[2])):
            some = [s for s in scenes if looks and test(s) and ok(kind(s))]
            rows += [line("five levels", get(some), group=f"{g}, {text}")] if some else []
    early = order(scenes, design)
    for g, v in (("exact ran first", False), ("five levels ran first", True)):
        rows.append(line("five levels", get([s for s in scenes if early[s["root_id"]] == v]), group=g))
    write(a.out / "where_the_loss_sits.csv", rows)
    write(a.out / "per_centimetre.csv", [{"what": "net loss of five levels, every centimetre counts the same", **per_centimetre(scenes, runs)}])
    if a.again:
        new, out = Q.load(a.again), []
        Q.demand("again", new, jobs(scenes, design, runs)[0])
        some = differing(scenes, runs)
        for text, v in (("exact was better", 1), ("five was better", -1)):
            part = [s for s in some if Q.loss(*pair(runs, s, five(s))) == v]
            out.append(line("other seed", [pair(new, s, five(s), 1) for s in part], group=text))
        out.append(line("other seed", [pair(new, s, five(s), 1) for s in some], group="all that differed"))
        for text, ok in (("a common smallest set", lambda k: k == Q.KINDS[2]), ("other sets", lambda k: k != Q.KINDS[2])):
            part = [s for s in some if looks and Q.loss(*pair(runs, s, five(s))) == 1 and ok(kind(s))]
            out += [line("other seed", [pair(new, s, five(s), 1) for s in part], group=f"exact was better, {text}")] if part else []
        for name, k in (("exact", 0), ("five", 1)):
            d = [Q.loss(pair(runs, s, five(s))[k], pair(new, s, five(s), 1)[k]) for s in some]
            print("first seed against the other,", name, {"first better": d.count(1), "equal": d.count(0), "other better": d.count(-1)})
            out.append({**{k: "" for k in out[0]}, "what": f"{name}, first seed against the other", "group": "all that differed", "scenes": len(d), "exact_better": d.count(1), "equal": d.count(0), "assumed_better": d.count(-1)})
        write(a.out / "again.csv", out)
    if a.swap:
        new, out = Q.load(a.swap), []
        Q.demand("swap", new, swapped(scenes, design, runs))
        for g, v in (("five had run first, now exact", True), ("exact had run first, now five", False)):
            part = [s for s in differing(scenes, runs) if early[s["root_id"]] == v]
            for text, w in (("exact was better", 1), ("five was better", -1)):
                some = [s for s in part if Q.loss(*pair(runs, s, five(s))) == w]
                if some:
                    out.append({**line("order swapped, same seed", [pair(new, s, five(s)) for s in some], group=f"{g}; {text}"), "same_relocations_exact": sum(Q.number(pair(new, s, five(s))[0]) == Q.number(pair(runs, s, five(s))[0]) for s in some), "same_relocations_five": sum(Q.number(pair(new, s, five(s))[1]) == Q.number(pair(runs, s, five(s))[1]) for s in some)})
        write(a.out / "swap.csv", out)
    if a.mirror:
        new, some = Q.load(a.mirror), high(scenes)
        Q.demand("mirror", new, jobs(scenes, design, runs)[1])
        up = get(some)
        down = [(e, new[s["root_id"], s["heights"][0]][below(s["heights"][0]), 0]) for s, (e, _) in zip(some, up)]
        both = [Q.loss(*u) - Q.loss(*d) for u, d in zip(up, down)]
        table = [line("high band", up, group="assumed above the shelf (nearest level)"), line("high band", down, group="assumed as far below the shelf")]
        table.append({**{k: "" for k in table[0]}, "what": "high band", "group": "above minus below, same scene", "scenes": len(both), **{k: v for k, v in zip(("loss_points", "loss_low", "loss_high", "sign_test_p"), (lambda i: (round(100 * i["mean"], 1), round(100 * i["low"], 1), round(100 * i["high"], 1), i["p_sign_flip"]))(Q.interval(both)))}})
        write(a.out / "mirror.csv", table)
        print(Q.sided(Q.interval(both)), table[-1])


if __name__ == "__main__":
    main()
