"""Tables of `rimor-hp-v3` from the raw rows. Pure: no MuJoCo.

    python -m vheight.hp.metrics3 main --scenes DIR --rows ROWS ... --methods M6 M6F M7 [--sources upstream random] --out DIR
    python -m vheight.hp.metrics3 factorial --scenes DIR --rows ROWS ... --out DIR

``main``: everything of ``metrics2`` with the short budgets, and the quality, profile and cost tables. ``factorial``:
the 2 x 2 study of the guidance (contact with objects predicted or not, at 0.55 m or at the true height) with its
interaction. Every interval is a bootstrap over scenes. An unsolved pair is UNKNOWN unless the row carries a proof.
The tables hold no scene id.
"""

import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import mean

import numpy as np

from .metrics import FULL, best, draws, per_scene, plans, sign_test, solved
from .metrics2 import (capped, compare, curve, difference_interval, groups, heights_table, load, order,
                       ratio_interval, spent, summary, write)

FINE = (*(k / 4 for k in range(4, 40)), *(k / 2 for k in range(20, 60)), *range(30, 94), 93.72)
BUDGETS = (5.0, 10.0, 15.0, 23.43, 46.86, 93.72)
CONTRASTS = (("M7", "M6F"), ("M7", "M6"), ("M6F", "M6"), ("M7", "M7R"), ("M7", "M7L"), ("M7", "M7E"), ("M7", "M7X"), ("M7X", "M6F"), ("M7X", "M6G"), ("M6G", "M6F"))
# guidance: {arm-object contact predicted?: {at the true height?: method}}
CELLS = {"A": "M3H", "B": "M4H", "C": "M3", "D": "M4"}
FACTORS = (("height, no contact (B - A)", "B", "A"), ("height, with contact (D - C)", "D", "C"),
           ("contact at 0.55 m (C - A)", "C", "A"), ("contact at the true height (D - B)", "D", "B"),
           ("both (D - A)", "D", "A"))


def primary(pairs, new="M7", old="M6F"):
    """The two formal tests share 5%: 97.5% intervals for each. One row."""
    chosen = [p for p in pairs if {new, old} <= set(p["runs"])]
    a, b = ([capped(p["runs"][m]) for p in chosen] for m in (new, old))
    gain = [solved(p["runs"][new], FULL) - solved(p["runs"][old], FULL) for p in chosen]
    (x, count), (y, _), (g, _) = per_scene(chosen, a), per_scene(chosen, b), per_scene(chosen, gain)
    pick = draws(len(x))
    wide = lambda v: tuple(map(float, np.percentile(v, (1.25, 98.75))))
    low, high = wide(x[pick].sum(1) / y[pick].sum(1))
    worst, best_ = wide(g[pick].sum(1) / count[pick].sum(1))
    ratio = mean(a) / mean(b)
    return {"new": new, "old": old, "pairs": len(chosen), "scenes": len(x), "mean_new_s": mean(a), "mean_old_s": mean(b),
            "ratio": ratio, "low97.5": low, "high97.5": high, "solved_new": sum(solved(p["runs"][new], FULL) for p in chosen),
            "solved_old": sum(solved(p["runs"][old], FULL) for p in chosen), "coverage_diff": mean(gain),
            "coverage_low97.5": worst, "coverage_high97.5": best_, "coverage_condition": worst > -.03,
            "faster": high < 1 and worst > -.03, "useful": high < 1 and worst > -.03 and ratio <= .8}


def quality(pairs, contrasts):
    """Where both methods solve: relocations and motion time, and time to the first and to the best plan."""
    rows = []
    for label, test in groups(pairs):
        for new, old in contrasts:
            both = [p for p in pairs if test(p) and all(solved(p["runs"][m], FULL) for m in (new, old))]
            if len({p["scene"] for p in both}) < 2:
                continue
            row = {"group": label, "new": new, "old": old, "pairs": len(both)}
            for name, value in (("moves", lambda r: best(r)["relocations"]), ("first_moves", lambda r: plans(r)[0]["relocations"]),
                                ("first_s", lambda r: plans(r)[0]["at"]), ("best_s", lambda r: best(r)["at"]),
                                ("motion_s", lambda r: best(r)["duration_s"])):
                a, b = ([value(p["runs"][m]) for p in both] for m in (new, old))
                low, high = ratio_interval(both, a, b) if sum(b) and sum(a) else (None, None)
                row.update({f"{name}_new": mean(a), f"{name}_old": mean(b), f"{name}_ratio": mean(a) / mean(b) if sum(b) else None,
                            f"{name}_low": low, f"{name}_high": high})
            moves = [best(p["runs"][new])["relocations"] - best(p["runs"][old])["relocations"] for p in both]
            row.update(fewer=sum(m < 0 for m in moves), more=sum(m > 0 for m in moves))
            rows.append(row)
    return rows


def decided(row, until=FULL):
    """Time to an answer: a verified plan, or a proof that the grammar has none. Capped like the time to a plan."""
    return min(row["cpu_s"], until) if row["stop_reason"] == "proved_none" else capped(row, until)


def answers(pairs, contrasts):
    rows = []
    for label, test in groups(pairs):
        chosen = [p for p in pairs if test(p)]
        for new, old in contrasts if chosen else ():
            a, b = ([decided(p["runs"][m]) for p in chosen] for m in (new, old))
            low, high = ratio_interval(chosen, a, b)
            rows.append({"group": label, "pairs": len(chosen), "new": new, "old": old, "mean_new_s": mean(a), "mean_old_s": mean(b),
                         "ratio": mean(a) / mean(b), "low95": low, "high95": high,
                         **{f"{k}_{m}": sum(p["runs"][x]["stop_reason"] == k for p in chosen) for k in ("proved_none", "proved_fewest")
                            for m, x in (("new", new), ("old", old))}})
    return rows


def profile(pairs, methods, factors=(1, 1.1, 1.25, 1.5, 2, 3, 4, 6, 10)):
    """Share of the pairs solved within a factor of the fastest method of that pair."""
    known, rows = [p for p in pairs if any(solved(p["runs"][m], FULL) for m in methods)], []
    fastest = [min(capped(p["runs"][m]) for m in methods) for p in known]
    for m in methods:
        for f in factors:
            rows.append({"method": m, "factor": f, "pairs": len(known), "share":
                         mean(solved(p["runs"][m], FULL) and capped(p["runs"][m]) <= f * t for p, t in zip(known, fastest))})
    return rows


def costs(pairs, methods):
    """Means per solve over the whole run, not only up to the first plan."""
    rows = []
    for m in methods:
        runs = [p["runs"][m] for p in pairs]
        total = {}
        for r in runs:
            for part in ("layer", "guidance_layer", "guidance", "stream", "work"):
                for k, v in r["counters"].get(part, {}).items():
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        total[f"{part}.{k}"] = total.get(f"{part}.{k}", 0) + v
            for k in ("steps_planned", "executions", "attempts", "guidance_cpu_s", "replay_cpu_s"):
                total[k] = total.get(k, 0) + r["counters"].get(k, 0)
        rows.append({"method": m, "pairs": len(runs), "cpu_s": mean(r["cpu_s"] for r in runs),
                     "process_cpu_s": mean(r["process_cpu_s"] for r in runs),
                     "peak_rss_mib": max(r["peak_rss_kib"] for r in runs) / 1024,
                     **{k: v / len(runs) for k, v in sorted(total.items())}})
    return rows


def endings(pairs, methods):
    return [{"method": m, "group": label, "solved": s, "stop_reason": reason, "pairs": n} for m in methods for label, test in groups(pairs)
            for (s, reason), n in sorted(Counter((solved(p["runs"][m], FULL), p["runs"][m]["stop_reason"]) for p in pairs if test(p)).items())]


def moved(pairs, contrasts, until=FULL):
    """Pairs that only one method solves, by the size of its plan, and whether some other source proves them solvable."""
    rows = []
    for new, old in contrasts:
        for a, b in ((new, old), (old, new)):
            only = [p for p in pairs if solved(p["runs"][a], until) and not solved(p["runs"][b], until)]
            for (stratum, k), n in sorted(Counter((p["stratum"], best(p["runs"][a], until)["relocations"]) for p in only).items()):
                rows.append({"solved_by": a, "missed_by": b, "stratum": stratum, "relocations": k, "pairs": n})
    return rows


def difficulty(pairs, methods):
    """By the fewest relocations any compared method found, and by the number of other objects. Added after the main
    results were seen: descriptive. The first grouping depends on what the methods found."""
    rows, known = [], lambda p: min((best(p["runs"][m])["relocations"] for m in methods if solved(p["runs"][m], FULL)), default=None)
    for name, key in (("fewest_known", known), ("other_objects", lambda p: p["runs"][methods[0]].get("n_objects"))):
        for value in sorted({key(p) for p in pairs} - {None}) + [None]:
            chosen = [p for p in pairs if key(p) == value]
            for m in methods if chosen else ():
                rows.append({"by": name, "value": "none" if value is None else value, "pairs": len(chosen), "scenes": len({p["scene"] for p in chosen}),
                             "method": m, "solved": sum(solved(p["runs"][m], FULL) for p in chosen), "capped_mean_s": mean(capped(p["runs"][m]) for p in chosen)})
    return rows


def factorial(pairs, checkpoints=BUDGETS, names=CELLS):
    """Effects on the solve rate, on mean capped time (s) and on "better plan", and the interaction
    (D - C) - (B - A): what the true height adds when contact is predicted, beyond what it adds without."""
    rows = []
    for label, test in groups(pairs):
        chosen = [p for p in pairs if test(p)]
        if len({p["scene"] for p in chosen}) < 2:
            continue
        run = lambda p, cell: p["runs"][names[cell]]
        measures = {f"solved_{c}": (lambda p, x, c=c: float(solved(run(p, x), c))) for c in checkpoints}
        measures["capped_s"] = lambda p, x: capped(run(p, x))
        for name, value in measures.items():
            cells = {x: [value(p, x) for p in chosen] for x in CELLS}
            effects = {title: [u - v for u, v in zip(cells[a], cells[b])] for title, a, b in FACTORS}
            effects["interaction (D - C) - (B - A)"] = [d - c - b + a for a, b, c, d in zip(*(cells[x] for x in "ABCD"))]
            for title, values in effects.items():
                total, _ = per_scene(chosen, values)
                low, high = difference_interval(chosen, values)
                rows.append({"group": label, "pairs": len(chosen), "scenes": len(total), "measure": name, "effect": title,
                             "value": mean(values), "low95": low, "high95": high,
                             "plus": sum(v > 0 for v in values), "minus": sum(v < 0 for v in values),
                             "sign_p": sign_test(int((total > 0).sum()), int((total < 0).sum())),
                             **{f"mean_{x}": mean(v) for x, v in cells.items()}})
        for title, a, b in FACTORS:
            values = [order(run(p, a), run(p, b)) for p in chosen]
            low, high = difference_interval(chosen, values)
            total, _ = per_scene(chosen, values)
            rows.append({"group": label, "pairs": len(chosen), "scenes": len(total), "measure": "better_plan", "effect": title,
                         "value": mean(values), "low95": low, "high95": high, "plus": values.count(1), "minus": values.count(-1),
                         "sign_p": sign_test(int((total > 0).sum()), int((total < 0).sum()))})
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("part", choices=("main", "factorial"))
    ap.add_argument("--scenes", type=Path, required=True)
    ap.add_argument("--rows", type=Path, nargs="+", required=True)
    ap.add_argument("--methods", nargs="+", default=["M6", "M6F", "M7"])
    ap.add_argument("--sources", nargs="+", help="only pairs of these scene sources; ``flow`` still counts all")
    ap.add_argument("--no-ways", action="store_true", help="factorial: with M3X and M4X, which know contact but no free moves")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    read = lambda p: [json.loads(line) for line in p.read_text().splitlines() if line.strip()]
    names = {**CELLS, "C": "M3X", "D": "M4X"} if args.no_ways else CELLS
    methods = args.methods if args.part == "main" else list(names.values())
    pairs, flow = load(read(args.scenes / "scenes.jsonl"), [r for p in args.rows for r in read(p)], methods)
    if args.sources:
        pairs = [p for p in pairs if p["stratum"] in args.sources]
    contrasts = [c for c in CONTRASTS if set(c) <= set(methods)]
    found = {"flow": [flow], "summary": summary(pairs, methods, BUDGETS), "heights": heights_table(pairs, methods),
             "budget_curve": curve(pairs, methods, FINE), "costs": costs(pairs, methods), "endings": endings(pairs, methods),
             "time_use": spent(pairs, methods)}
    if args.part == "main":
        found["primary"] = [primary(pairs, new, old) for new in ("M7", "M7X") for old in ("M6F", "M6G") if {new, old} <= set(methods)]
    if args.part == "main":
        found.update(comparisons=compare(pairs, methods, contrasts, BUDGETS), quality=quality(pairs, contrasts),
                     profile=profile(pairs, methods), difficulty=difficulty(pairs, methods), answers=answers(pairs, contrasts), only_one=moved(pairs, contrasts))
    else:
        found["factorial"] = factorial(pairs, names=names)
    args.out.mkdir(parents=True, exist_ok=True)
    for name, rows in found.items():
        if rows:
            write(args.out / f"{name}.csv", rows)


if __name__ == "__main__":
    main()
