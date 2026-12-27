"""Tables of `rimor-hp-v4` from the raw rows. Pure: no MuJoCo. The tables hold no scene id.

    python -m vheight.hp.metrics4 search --scenes DIR --rows ROWS ... --methods M6G M6V M7S ... --out DIR
    python -m vheight.hp.metrics4 relocations --scenes DIR --rows K3_ROWS --rows5 K5_ROWS --methods M6G M7S --out DIR
    python -m vheight.hp.metrics4 factorial --scenes DIR --rows ROWS ... [--excess FILE] --out DIR

``search``       everything of ``metrics3`` plus the primary test, the exact limit on lost scenes, where the time goes
``relocations``  the same pairs with at most three and at most five relocations
``factorial``    M3H, M4H, M3X, M4X = A, B, C, D; ``--excess``: by whether the smallest blocking sets at 0.55 m are
                 also right at the true height (from ``mechanism excess``, computed without any solve)

A pair without a plan is UNKNOWN and counts the full budget. Every interval is a bootstrap over scenes.
"""

import argparse
import json
from math import comb
from pathlib import Path
from statistics import mean

import numpy as np

from . import metrics3
from .metrics import FULL, best, draws, per_scene, plans, solved
from .metrics2 import LOW, capped, compare, curve, difference_interval, heights_table, load, ratio_interval, spent, summary, write
from .metrics3 import BUDGETS, FINE, costs, endings, factorial, moved, primary, profile, quality

NEW, OLD = "M7S", "M6G"
CONTRASTS = (("M7S", "M6G"), ("M7S", "M6V"), ("M7X", "M6G"), ("M7X", "M7S"), ("M7P", "M7S"), ("M7P", "M6G"), ("M6V", "M6G"), ("M7O", "M7X"), ("M7T", "M7S"),
             # rimor-hr-v1
             ("R4", "M7X"), ("R4", "R0"), ("R2t", "R0"), ("R2t", "M7X"), ("R4", "R2t"), ("R1t", "R0"), ("R2t", "R1t"), ("R3l", "M7X"), ("R0h", "R0"),
             ("R0b", "R0"), ("R0s", "R0b"), ("R0h", "R0b"), ("R4h", "R4"), ("R4", "R3l"), ("R4u", "R4n"), ("R4n", "R0"), ("R4u", "R0"))
CELLS = {"A": "M3H", "B": "M4H", "C": "M3X", "D": "M4X"}


def most_lost(bad, n, level=.0125):
    """Exact one-sided upper limit (Clopper-Pearson) on the share of scenes with a loss, given ``bad`` of ``n``."""
    if bad >= n:
        return 1.0
    low, high = 0.0, 1.0
    for _ in range(60):
        p = (low + high) / 2
        tail = sum(comb(n, k) * p ** k * (1 - p) ** (n - k) for k in range(bad + 1))
        low, high = (p, high) if tail > level else (low, p)
    return high


def test_of(pairs, new, old):
    """The frozen comparison, with what the bootstrap cannot say when hardly any pair differs in outcome."""
    row = primary(pairs, new, old)
    chosen = [p for p in pairs if {new, old} <= set(p["runs"])]
    gain = [solved(p["runs"][new], FULL) - solved(p["runs"][old], FULL) for p in chosen]
    total, count = per_scene(chosen, gain)
    a, b = ([capped(p["runs"][m]) for p in chosen] for m in (new, old))
    (x, _), (y, _) = per_scene(chosen, a), per_scene(chosen, b)
    both = [k for k, p in enumerate(chosen) if solved(p["runs"][new], FULL) and solved(p["runs"][old], FULL)]
    order = np.sort(y - x)[::-1]
    logs = np.log(x / y)
    return {**row, "only_new": gain.count(1), "only_old": gain.count(-1), "scenes_with_loss": int((total < 0).sum()),
            "scenes_lost_at_most97.5": most_lost(int((total < 0).sum()), len(total)), "saving_s": mean(b) - mean(a),
            "scenes_faster": int((x < y).sum()), "scenes_slower": int((x > y).sum()), "pairs_faster": sum(u < v for u, v in zip(a, b)),
            "pairs_slower": sum(u > v for u, v in zip(a, b)), "median_scene_ratio": float(np.exp(np.median(logs))),
            "geometric_scene_ratio": float(np.exp(logs.mean())), "both_solved": len(both),
            "ratio_both_solved": sum(a[k] for k in both) / sum(b[k] for k in both),
            "saving_from_top3_scenes": float(order[:3].sum() / order.sum()) if order.sum() > 0 else None}


def firsts(pairs, methods):
    """The first candidate alone, as if nothing could be tried afterwards: does it give a verified plan? Then what the
    whole query needed. A query that ends without any candidate counts as a failure."""
    tried = lambda r: sum(c["start_cpu_s"] < (r.get("first_solution_cpu_s") or np.inf) for c in r.get("candidates") or [])
    rows = []
    for m in methods:
        x = [p["runs"][m] for p in pairs]
        ok = [bool(first_works(r)) for r in x]
        low, high = difference_interval(pairs, [float(v) for v in ok])
        done = [r for r in x if solved(r, FULL)]
        guide = lambda r: (r.get("counters") or {}).get("guidance") or {}
        rows.append({"method": m, "pairs": len(pairs), "first_works": sum(ok), "share": mean(ok), "low95": low, "high95": high, "solved": len(done),
                     "candidates_per_query": mean(map(tried, x)), "relocations_first_plan": mean(plans(r)[0]["relocations"] for r in done) if done else None,
                     "networks_cpu_s": mean(guide(r).get("learned_cpu_s", 0.) for r in x)})
    return rows


def firsts_against(pairs, contrasts):
    out = []
    for new, old in contrasts:
        a, b = ([first_works(p["runs"][m]) for p in pairs] for m in (new, old))
        d = [x - y for x, y in zip(a, b)]
        low, high = difference_interval(pairs, d)
        out.append({"new": new, "old": old, "difference": mean(d), "low95": low, "high95": high, "only_new": d.count(1.), "only_old": d.count(-1.)})
    return out


def first_works(r):
    return float(bool(r.get("candidates") and r["candidates"][0].get("solved") and r["candidates"][0].get("replayed", True)))


def named(pairs, level=100 * (1 - .05 / 3)):
    """The three primary comparisons of ``rimor-hr-v1``, each with a ``level`` % interval over scenes."""
    tail, rows = (100 - level) / 2, []
    ends = lambda x: [float(v) for v in np.percentile(x, (tail, 100 - tail))]
    for label, new, old, value in (("coverage", "R4", "R0", lambda r: float(solved(r, FULL))), ("first candidate", "R0h", "R0b", first_works)):
        if {new, old} <= set(pairs[0]["runs"]):
            d = [value(p["runs"][new]) - value(p["runs"][old]) for p in pairs]
            total, count = per_scene(pairs, d)
            pick = draws(len(total))
            low, high = ends(total[pick].sum(1) / count[pick].sum(1))
            rows.append({"test": label, "new": new, "old": old, "kind": "difference", "value": mean(d), "low": low, "high": high, "level": level})
    if {"R4", "M7X"} <= set(pairs[0]["runs"]):
        a, b = (per_scene(pairs, [capped(p["runs"][m]) for p in pairs])[0] for m in ("R4", "M7X"))
        pick = draws(len(a))
        low, high = ends(a[pick].sum(1) / b[pick].sum(1))
        rows.append({"test": "time", "new": "R4", "old": "M7X", "kind": "ratio", "value": a.sum() / b.sum(), "low": low, "high": high, "level": level})
    return rows


def splits(pairs, new, old):
    """The time ratio in parts of the sample. Descriptive."""
    count = lambda p: next(iter(p["runs"].values())).get("n_objects")
    parts = [("all", lambda p: True), *((f"source:{s}", lambda p, s=s: p["stratum"] == s) for s in sorted({p["stratum"] for p in pairs})),
             *((f"class:{c}", lambda p, c=c: str(p["class"]) == c) for c in sorted({str(p["class"]) for p in pairs if p["stratum"] == "upstream"})),
             ("below 0.47 m", lambda p: p["h"] < LOW), ("0.47 m and above", lambda p: p["h"] >= LOW)]
    k = lambda p: min((best(p["runs"][m])["relocations"] for m in (new, old) if solved(p["runs"][m], FULL)), default=None)
    parts += [(f"fewest found: {v}", lambda p, v=v: k(p) == v) for v in sorted({k(p) for p in pairs} - {None})] + [("no plan found", lambda p: k(p) is None)]
    rows = []
    for label, test in parts:
        chosen = [p for p in pairs if test(p)]
        if not chosen:
            continue
        a, b = ([capped(p["runs"][m]) for p in chosen] for m in (new, old))
        low, high = ratio_interval(chosen, a, b)
        rows.append({"part": label, "new": new, "old": old, "pairs": len(chosen), "scenes": len({p["scene"] for p in chosen}), "mean_new_s": mean(a),
                     "mean_old_s": mean(b), "saving_s": mean(b) - mean(a), "ratio": mean(a) / mean(b), "low95": low, "high95": high,
                     "solved_new": sum(solved(p["runs"][new], FULL) for p in chosen), "solved_old": sum(solved(p["runs"][old], FULL) for p in chosen)})
    return rows


def by_scene(pairs, new, old):
    """One row per scene without its name, largest saving first: how evenly is the gain spread?"""
    a, b = ([capped(p["runs"][m]) for p in pairs] for m in (new, old))
    (x, n), (y, _) = per_scene(pairs, a), per_scene(pairs, b)
    return [{"new": new, "old": old, "rank": k + 1, "pairs": int(n[i]), "mean_new_s": x[i] / n[i], "mean_old_s": y[i] / n[i], "saving_s": (y[i] - x[i]) / n[i]}
            for k, i in enumerate(np.argsort((x - y) / n))]


def relocations(three, five, methods):
    """What a fourth and fifth relocation add, on the same scenes and heights. "Sufficient": there is a verified plan.
    "Necessary" needs a lower bound: ``proved_none`` of the run with three."""
    key = lambda p: (p["scene"], p["h"])
    more, rows = {key(p): p for p in five}, []
    joint = [(p, more[key(p)]) for p in three if key(p) in more]
    for label, test in [("all", lambda p: True), *((f"source:{s}", lambda p, s=s: p["stratum"] == s) for s in sorted({p["stratum"] for p in three})),
                        ("class NONE", lambda p: p["class"] == "NONE")]:
        chosen = [j for j in joint if test(j[0])]
        for m in methods if chosen else ():
            a, b = ([j[i]["runs"][m] for j in chosen] for i in (0, 1))
            s3, s5 = [solved(r, FULL) for r in a], [solved(r, FULL) for r in b]
            pairs = [j[0] for j in chosen]
            low, high = difference_interval(pairs, [y - x for x, y in zip(s3, s5)])
            beyond = [best(r)["relocations"] > 3 for r, y in zip(b, s5) if y]
            rows.append({"group": label, "method": m, "pairs": len(chosen), "scenes": len({p["scene"] for p in pairs}), "solved_3": sum(s3), "solved_5": sum(s5),
                         "gain": mean(y - x for x, y in zip(s3, s5)), "low95": low, "high95": high, "only_with_3": sum(x and not y for x, y in zip(s3, s5)),
                         "only_with_5": sum(y and not x for x, y in zip(s3, s5)), "best_plan_4_or_5": sum(beyond),
                         "more_than_3_proved_necessary": sum(r["stop_reason"] == "proved_none" and y for r, y in zip(a, s5)),
                         "capped_3_s": mean(map(capped, a)), "capped_5_s": mean(map(capped, b)),
                         "time_to_answer_3_s": mean(map(metrics3.decided, a))})
    return rows


def effects(pairs, names=CELLS):
    """Mean capped time of the four cells and the two savings that the protocol names, with intervals."""
    rows = []
    for label, test in [("all", lambda p: True), *((f"source:{s}", lambda p, s=s: p["stratum"] == s) for s in sorted({p["stratum"] for p in pairs})),
                        ("0.15 to 0.31 m", lambda p: p["h"] < .31), ("0.31 to 0.47 m", lambda p: p["h"] >= .31)]:
        chosen = [p for p in pairs if test(p)]
        if len({p["scene"] for p in chosen}) < 2:
            continue
        t = {x: [capped(p["runs"][m]) for p in chosen] for x, m in names.items()}
        s = {x: [solved(p["runs"][m], FULL) for p in chosen] for x, m in names.items()}
        for title, value in (("contact at the true height: D - B", lambda v: [d - b for d, b in zip(v["D"], v["B"])]),
                             ("height with contact: D - C", lambda v: [d - c for d, c in zip(v["D"], v["C"])]),
                             ("interaction: (B - D) - (A - C)", lambda v: [b - d - a + c for a, b, c, d in zip(*(v[x] for x in "ABCD"))])):
            for what, v in (("capped s", t), ("solved", s)):
                x = value(v)
                low, high = difference_interval(chosen, x)
                rows.append({"group": label, "effect": title, "measure": what, "pairs": len(chosen), "scenes": len({p["scene"] for p in chosen}),
                             "value": mean(x), "low95": low, "high95": high, "plus": sum(e > 0 for e in x), "minus": sum(e < 0 for e in x),
                             **{f"{k}_mean": mean(v[k]) for k in "ABCD"}})
        low, high = ratio_interval(chosen, t["D"], t["B"])
        rows.append({"group": label, "effect": "ratio D / B", "measure": "capped s", "pairs": len(chosen), "scenes": len({p["scene"] for p in chosen}),
                     "value": mean(t["D"]) / mean(t["B"]), "low95": low, "high95": high})
    return rows


def kind_of(e):
    if e["excess"] is None:
        return "no set found"
    if not e["nominal_sets_that_free_the_target"]:
        return "wrong: frees the target no more"
    return "right" if not e["excess"] else "too large" if e["excess"] > 0 else "other"


def moderated(pairs, excess, names=CELLS):
    """Extra time and extra relocations of guidance at 0.55 m (C - D), by whether its smallest sets hold at the true height."""
    by, rows = {(e["scene"], e["h"]): e for e in excess}, []
    known = [p for p in pairs if (p["scene"], p["h"]) in by]
    groups = {k: [p for p in known if kind_of(by[p["scene"], p["h"]]) == k] for k in ("right", "too large", "wrong: frees the target no more", "other", "no set found")}
    groups["any change"] = groups["too large"] + groups["wrong: frees the target no more"]
    for label, chosen in groups.items():
        if not chosen:
            continue
        run = lambda p, x: p["runs"][names[x]]
        late = [capped(run(p, "C")) - capped(run(p, "D")) for p in chosen]
        low, high = difference_interval(chosen, late)
        both = [p for p in chosen if solved(run(p, "C"), FULL) and solved(run(p, "D"), FULL)]
        extra = [plans(run(p, "C"))[0]["relocations"] - plans(run(p, "D"))[0]["relocations"] for p in both]
        lo, hi = difference_interval(both, extra)
        rows.append({"sets_of_0.55_m": label, "pairs": len(chosen), "scenes": len({p["scene"] for p in chosen}), "C_minus_D_s": mean(late), "low95": low, "high95": high,
                     "C_s": mean(capped(run(p, "C")) for p in chosen), "D_s": mean(capped(run(p, "D")) for p in chosen), "both_solved": len(both),
                     "extra_moves_first_plan": mean(extra) if extra else None, "moves_low95": lo, "moves_high95": hi,
                     "more_moves": sum(e > 0 for e in extra), "fewer_moves": sum(e < 0 for e in extra),
                     "solved_C": sum(solved(run(p, "C"), FULL) for p in chosen), "solved_D": sum(solved(run(p, "D"), FULL) for p in chosen)})
    a, b = groups["any change"], groups["right"]
    if len({p["scene"] for p in a}) > 1 and len({p["scene"] for p in b}) > 1:
        names_ = sorted({p["scene"] for p in a + b})
        where = {n: k for k, n in enumerate(names_)}
        total = np.zeros((2, 2, len(names_)))
        for g, chosen in enumerate((a, b)):
            for p in chosen:
                total[g, :, where[p["scene"]]] += capped(p["runs"][names["C"]]) - capped(p["runs"][names["D"]]), 1
        pick = draws(len(names_))
        value = lambda v: v[0, 0].sum(-1) / np.maximum(v[0, 1].sum(-1), 1) - v[1, 0].sum(-1) / np.maximum(v[1, 1].sum(-1), 1)
        low, high = np.percentile(value(total[:, :, pick]), (2.5, 97.5))
        rows.append({"sets_of_0.55_m": "difference: any change - right", "pairs": len(a) + len(b), "scenes": len(names_), "C_minus_D_s": float(value(total)), "low95": low, "high95": high})
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("part", choices=("search", "relocations", "factorial"))
    ap.add_argument("--scenes", type=Path, required=True)
    ap.add_argument("--rows", type=Path, nargs="+", required=True)
    ap.add_argument("--rows5", type=Path, nargs="+")
    ap.add_argument("--methods", nargs="+", default=[OLD, NEW])
    ap.add_argument("--excess", type=Path, nargs="+")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    read = lambda paths: [json.loads(line) for p in paths for line in Path(p).read_text().splitlines() if line.strip()]
    scenes = read([args.scenes / "scenes.jsonl"])
    methods = list(CELLS.values()) if args.part == "factorial" else args.methods
    pairs, flow = load(scenes, read(args.rows), methods)
    contrasts = [c for c in CONTRASTS if set(c) <= set(methods)]
    if args.part == "relocations":
        five, more = load(scenes, read(args.rows5), methods)
        found = {"flow": [{"moves": 3, **flow}, {"moves": 5, **more}], "relocations": relocations(pairs, five, methods)}
    else:
        found = {"flow": [flow], "summary": summary(pairs, methods, BUDGETS), "heights": heights_table(pairs, methods), "budget_curve": curve(pairs, methods, FINE),
                 "costs": costs(pairs, methods), "endings": endings(pairs, methods), "time_use": spent(pairs, methods)}
    if args.part == "search":
        found.update(tests=[test_of(pairs, *c) for c in contrasts], splits=[r for c in contrasts for r in splits(pairs, *c)],
                     comparisons=compare(pairs, methods, contrasts, BUDGETS), quality=quality(pairs, contrasts), profile=profile(pairs, methods),
                     first_candidate=firsts(pairs, methods), first_candidate_tests=firsts_against(pairs, contrasts), named=named(pairs),
                     only_one=moved(pairs, contrasts), scenes=[r for c in contrasts for r in by_scene(pairs, *c)])
    if args.part == "factorial":
        found.update(effects=effects(pairs), factorial=factorial(pairs, names=CELLS))
        if args.excess:
            found["by_change"] = moderated(pairs, read(args.excess))
    args.out.mkdir(parents=True, exist_ok=True)
    for name, rows in found.items():
        if rows:
            write(args.out / f"{name}.csv", rows)


if __name__ == "__main__":
    main()
