"""Tables of ``p1b-guidance-v1``. Written before any row was read. No names of scenes in the output.

    python -m vheight.p1b.guidance_result --rows ROWS.jsonl ... [--easy ROWS.jsonl ...] [--looks ATLAS.jsonl ...] --out DIR

``--looks``: ``atlas frozen --nominal``, the smallest sets of objects that have to leave, at the two heights of a scene and at 0.55 m.
"""

import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np

from . import link
from .atlas import MOST
from .final_result import BANDS, BUDGET, Sample, best, compare, describe, groups, load, plan_at, stored_trace

ARMS = ("JDT8", "JDN8", "JXT8", "JXN8")
CONTRASTS = (("JDT8", "JDN8"), ("JXT8", "JXN8"), ("JDT8", "JXT8"), ("JDN8", "JXN8"))
TIMES, USEFUL, MARGIN, NONE = (10, 20, 40, 60, BUDGET), 5., -2.5, 99
number = lambda row, t=BUDGET: NONE if best(row, t) is None else best(row, t)


def own(look):
    """Which of the looks has IK starts that no planner used: seed +5."""
    return look.get("seeds", [0, 5]).index(5)


def scores(sample, new, old, t=BUDGET):
    """Per pair: 1 if ``new`` has the better plan by ``t``, -1 if ``old`` has it, 0 for a tie. No plan is the worst plan."""
    a, b = (sample.values(m, lambda r: number(r, t)) for m in (new, old))
    return np.sign(b - a)


def verdict(line):
    """The rule of the protocol for the primary contrast."""
    if line["better_minus_worse"] >= USEFUL and line["better_low"] > 0 and line["points_low"] > MARGIN:
        return "the height matters for the decisions"
    return "not usefully" if line["better_high"] < USEFUL else "undecided"


def interaction(sample, t=BUDGET):
    """How much more the search of JD8 gains from the true height than that of JXC8, in points: for better plans, and for solved pairs."""
    d = scores(sample, "JDT8", "JDN8", t) - scores(sample, "JXT8", "JXN8", t)
    s = [sample.values(m, lambda r: best(r, t) is not None) for m in ARMS]
    out = {"by_s": t, "pairs": len(d), "scenes": sample.scenes}
    out |= dict(zip(("better_minus_worse", "low", "high"), sample.points(d, 0 * d)))
    return out | dict(zip(("solved", "solved_low", "solved_high"), sample.points(s[0] - s[1], s[2] - s[3])))


def over_time(sample):
    out = []
    for new, old in CONTRASTS[:2]:
        for t in TIMES:
            s, a, b = scores(sample, new, old, t), *(sample.values(m, lambda r: best(r, t) is not None) for m in (new, old))
            out.append({"new": new, "old": old, "by_s": t, "solved_new": int(a.sum()), "solved_old": int(b.sum()), "only_new": int((a > b).sum()), "only_old": int((a < b).sum()), "better": int((s > 0).sum()), "tie": int((s == 0).sum()), "worse": int((s < 0).sum()),
                        **dict(zip(("better_minus_worse", "low", "high"), sample.points(s, 0 * s)))})
    return out


def curve(sample, step=2):
    """Share of pairs with a verified plan by each second, for the figure."""
    out = []
    for m in ARMS:
        at = sample.values(m, lambda r: min((i["confirmed_cpu_s"] for i in r["incumbents"]), default=np.inf))
        out += [{"method": m, "cpu_s": t, "solved_pct": round(100 * float((at <= t).mean()), 2)} for t in (*range(0, 93, step), BUDGET)]
    return out


def lengths(sample):
    """How many pairs have a best plan of each number of relocations."""
    out = []
    for m in ARMS:
        n = Counter(number(sample.pairs[k][m]) for k in sample.keys)
        out.append({"method": m, **{str(k): n[k] for k in range(9)}, "no plan": n[NONE]})
    return out


def sets_and_relocations(looks, pairs, method=None):
    """M1: change of the smallest set and of the fewest relocations between the two heights of a scene. ``method`` None: best of all arms."""
    found, left = [], Counter()
    for x in looks:
        a, b = (v[own(x)] for v in x["looks"])
        rows = [pairs.get((x["scene"], h)) for h in x["at"]]
        if None in rows:
            left["not run"] += 1
            continue
        k = [min(number(r[m]) for m in ([method] if method else ARMS)) for r in rows]
        if a["needed"] is None or b["needed"] is None:
            left["no set"] += 1
        elif NONE in k:
            left["no plan"] += 1
        else:
            found.append((min(b["needed"], MOST + 1) - min(a["needed"], MOST + 1), k[1] - k[0], bool(set(a["sets"]) & set(b["sets"]))))
    return {"method": method or "best of all arms", **link.summary(found), "left_out": " ".join(f"{k}:{n}" for k, n in left.items())}


def misled(looks, pairs, new="JDT8", old="JDN8", draws=10000, seed=0, away=False):
    """M2: does the true height help more where no smallest set at 0.55 m is one at the true height? A pair without a set at one of the
    two heights belongs to the misled ones if the other has a set, and is left out if none has. ``away``: only pairs outside 0.47-0.63 m.
    ``within``: the same difference inside each band of heights and density, because both the sets and the benefit may just grow with the
    distance from 0.55 m or with the number of objects. Cells are weighted by n1 n0 / (n1 + n0); a cell with one group has no say."""
    rows, left = [], 0
    for x in looks:
        for h, v in zip(x["at"], x["looks"]):
            if away and .47 <= h < .63:
                continue
            r, true, usual = pairs.get((x["scene"], h)), v[own(x)], x["nominal"][own(x)]
            if r is None or true["needed"] is None and usual["needed"] is None:
                left += 1
                continue
            cell = next(i for i, (_, lo, hi) in enumerate(BANDS) if lo <= h < hi) * 2 + (r[new]["n_objects"] > 10)
            rows.append((x["scene"], not set(true["sets"]) & set(usual["sets"]), int(np.sign(number(r[old]) - number(r[new]))), cell))
    names = np.unique([r[0] for r in rows], return_inverse=True)[1]
    bad, s, cell = np.array([r[1] for r in rows]), np.array([r[2] for r in rows], float), np.array([r[3] for r in rows])
    rng = np.random.default_rng(seed)
    w = np.stack([np.bincount(rng.integers(0, names.max() + 1, names.max() + 1), minlength=names.max() + 1) for _ in range(draws)])[:, names].astype(float)
    one = np.ones((1, len(s)))

    def gap(w, m=True):
        n1, n0 = (w * (bad & m)).sum(1), (w * (~bad & m)).sum(1)
        with np.errstate(all="ignore"):
            return 100 * ((w * s * (bad & m)).sum(1) / n1 - (w * s * (~bad & m)).sum(1) / n0), np.where((n1 > 0) & (n0 > 0), n1 * n0 / np.maximum(n1 + n0, 1), 0)

    def within(w):
        parts = [gap(w, cell == c) for c in sorted(set(cell))]
        total = sum(k for _, k in parts)
        return sum(np.where(k > 0, np.nan_to_num(g), 0) * k for g, k in parts) / np.where(total > 0, total, np.nan)

    part = lambda m: {"pairs": int(m.sum()), "better": int((s[m] > 0).sum()), "worse": int((s[m] < 0).sum())}
    out = {"new": new, "old": old, "heights": "outside 0.47-0.63 m" if away else "all", **{f"other_sets_{k}": v for k, v in part(bad).items()}, **{f"common_set_{k}": v for k, v in part(~bad).items()}, "left_out": left}
    for name, f in (("difference", lambda w: gap(w)[0]), ("within", within)):
        low, high = np.nanpercentile(f(w), [2.5, 97.5]) if bad.any() and not bad.all() else (np.nan, np.nan)
        out |= {k: None if np.isnan(v) else round(float(v), 1) for k, v in ((name, f(one)[0]), (name + "_low", low), (name + "_high", high))}
    return out


def directions(looks, pairs, new="JDT8", old="JDN8", draws=10000, seed=0):
    """Thought of AFTER the results of ``p1b-guidance-v1`` were seen. Is 0.55 m too careful (its smallest set is larger than the one at h),
    too bold (smaller), or as large, with a common set or with other objects? ``refused``: proposals that the executor refused, median.
    Last line: too careful minus too bold, averaged over band x density like in ``misled``."""
    size = lambda v: MOST + 1 if v["needed"] is None else min(v["needed"], MOST + 1)
    rows = []
    for x in looks:
        for h, v in zip(x["at"], x["looks"]):
            r, true, usual = pairs.get((x["scene"], h)), v[own(x)], x["nominal"][own(x)]
            if r is None or new not in r or old not in r or true["needed"] is None and usual["needed"] is None:
                continue
            d = size(true) - size(usual)
            kind = "too careful" if d < 0 else "too bold" if d > 0 else "same size, common set" if set(true["sets"]) & set(usual["sets"]) else "same size, other objects"
            refused = [sum(not c.get("solved") for c in r[m].get("candidates") or []) for m in (new, old)]
            cell = next(i for i, (_, lo, hi) in enumerate(BANDS) if lo <= h < hi) * 2 + (r[new]["n_objects"] > 10)
            rows.append((x["scene"], kind, int(np.sign(number(r[old]) - number(r[new]))), *refused, cell))
    out = []
    for kind in ("too careful", "too bold", "same size, other objects", "same size, common set"):
        p = [r for r in rows if r[1] == kind]
        for part, q in (("all", p), ("first one better", [r for r in p if r[2] > 0])):
            out.append({"new": new, "old": old, "picture_at_0.55": kind, "part": part, "pairs": len(q), "better": sum(r[2] > 0 for r in q), "worse": sum(r[2] < 0 for r in q),
                        "refused_new_median": float(np.median([r[3] for r in q])) if q else "", "refused_old_median": float(np.median([r[4] for r in q])) if q else "", "pairs_with_refusal_old": sum(r[4] > 0 for r in q)})
    names = np.unique([r[0] for r in rows], return_inverse=True)[1]
    s, cell = np.array([r[2] for r in rows], float), np.array([r[5] for r in rows])
    a, b = (np.array([r[1] == k for r in rows]) for k in ("too careful", "too bold"))
    rng = np.random.default_rng(seed)
    w = np.stack([np.bincount(rng.integers(0, names.max() + 1, names.max() + 1), minlength=names.max() + 1) for _ in range(draws)])[:, names].astype(float)

    def within(w):
        top = low = 0.
        for c in set(cell):
            na, nb = (w * (a & (cell == c))).sum(1), (w * (b & (cell == c))).sum(1)
            k = np.where((na > 0) & (nb > 0), na * nb / np.maximum(na + nb, 1), 0)
            top = top + k * ((w * s * (a & (cell == c))).sum(1) / np.maximum(na, 1) - (w * s * (b & (cell == c))).sum(1) / np.maximum(nb, 1))
            low = low + k
        return 100 * top / np.where(low > 0, low, np.nan)

    lo, hi = np.nanpercentile(within(w), [2.5, 97.5])
    print(new, old, "too careful minus too bold, inside band x density:", round(float(within(np.ones((1, len(s))))[0]), 1), round(float(lo), 1), round(float(hi), 1))
    return out


def main(argv=None):
    from .table import write
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rows", nargs="+", required=True)
    ap.add_argument("--easy", nargs="*", default=[])
    ap.add_argument("--looks", nargs="*", default=[])
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    pairs = load(a.rows)
    keys = [k for k, p in pairs.items() if set(ARMS) <= set(p)]
    print("pairs", len(pairs), "complete", len(keys))
    sample = Sample(pairs, keys)
    tests = [{"group": "all", **compare(sample, *c)} for c in CONTRASTS]
    tests[0]["verdict"] = verdict(tests[0])
    for t in tests:
        print({k: t[k] for k in ("new", "old", "pairs", "scenes", "solved_new", "solved_old", "won", "lost", "points", "points_low", "points_high", "time_ratio", "ratio_low", "ratio_high", "both", "shorter", "longer", "better_minus_worse", "better_low", "better_high")}, t.get("verdict", ""))
    write(a.out / "tests.csv", [{"verdict": "", **t} for t in tests])
    both = [interaction(sample, t) for t in TIMES]
    print(both[-1])
    write(a.out / "difference_of_differences.csv", both)
    write(a.out / "over_time.csv", over_time(sample))
    write(a.out / "curve.csv", curve(sample))
    write(a.out / "relocations.csv", lengths(sample))
    split = groups(pairs, keys)
    write(a.out / "summary.csv", [describe([pairs[k][m] for k in v], m, g) for g, v in split.items() for m in ARMS])
    write(a.out / "by_group.csv", [{"group": g, **compare(Sample(pairs, v), *c)} for g, v in split.items() if g != "all" for c in CONTRASTS[:2]])
    rows = [pairs[k][m] for k in keys for m in ARMS]
    print("traces", Counter(stored_trace(r) for r in rows), "| stop", Counter(r["stop_reason"] for r in rows), "| replays that failed", sum(r["counters"].get("replay_rejected", 0) for r in rows), "| CPU h", round(sum(r["cpu_s"] for r in rows) / 3600, 2))
    if a.easy:
        more = load(a.easy)
        k2 = [k for k, p in more.items() if set(ARMS) <= set(p)]
        write(a.out / "easy.csv", [describe([more[k][m] for k in k2], m, "easy") for m in ARMS])
        write(a.out / "easy_tests.csv", [{"group": "easy", **compare(Sample(more, k2), *c)} for c in CONTRASTS[:2]])
    if a.looks:
        looks = [json.loads(line) for f in a.looks for line in open(f)]
        m1 = [sets_and_relocations(looks, {k: pairs[k] for k in keys}, m) for m in (None, *ARMS)]
        m2 = [misled(looks, {k: pairs[k] for k in keys}, *c, away=away) for away in (False, True) for c in CONTRASTS[:3]]     # JDT8 against JXT8: both know the height
        for line in (m1[0], *m2):
            print(line)
        write(a.out / "sets_and_relocations.csv", m1)
        write(a.out / "misled.csv", m2)
        write(a.out / "directions.csv", [line for c in CONTRASTS[:2] for line in directions(looks, pairs, *c)])


if __name__ == "__main__":
    main()
