"""Tables of `p1b-final-v1`. Times are **all-in**: CPU seconds from the start of the query until a plan is verified, its replay included.

    python -m vheight.p1b.final_result --scenes FROZEN/crowded/scenes.jsonl --rows ROWS.jsonl ... --out DIR

A run is a list of verified plans with the time of each. ``best(row, t)`` is the fewest relocations verified by time t, None if there is
no plan. Everything below follows from it. No plan by time t counts as the whole time t. Intervals resample scenes, not pairs or seeds.
The plan that counts for a run (``plan_at``) is one plan: its relocations, robot time and sequence belong together. A plan verified
after t is no result, also if it is the last one of the run and its trace the only one that was stored (corrected 2026-12-30).
The *old endpoint* (plan found before 93.72 s, its replay not charged) is kept next to it for the comparison with earlier studies.
"""

import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np

BUDGET, TIMES, LIMITS, DRAWS, SEED = 93.72, (5, 10, 20, 40, 93.72), (3, 5, 8), 10000, 20261229
BANDS = (("low", .15, .30), ("reference", .30, .47), ("nominal", .47, .63), ("high", .63, .6801))
DENSITIES = (("9-10", 9, 10), ("11-12", 11, 12))


# ------------------------------------------------------------------------------------ one run


def plan_at(row, t=BUDGET):
    """The plan that the run has by time t: verified by then, fewest relocations, then shortest motion, then first. None without one."""
    return min((i for i in row["incumbents"] if i["confirmed_cpu_s"] <= t), key=lambda i: (i["relocations"], i.get("duration_s", 0.), i["confirmed_cpu_s"]), default=None)


def best(row, t=BUDGET):
    plan = plan_at(row, t)
    return None if plan is None else plan["relocations"]


def robot_s(row, t=BUDGET):
    plan = plan_at(row, t)
    return None if plan is None else plan["duration_s"]


def stored_trace(row, t=BUDGET):
    """Is the stored trace that of the plan that counts? "none", "in time", or "late plan stored" (the trace of the timely one is lost)."""
    plan = plan_at(row, t)
    return "none" if plan is None else "in time" if plan is row["incumbents"][-1] else "late plan stored"


def first(row, t=BUDGET):
    return min([i["confirmed_cpu_s"] for i in row["incumbents"]] + [t])


def old_time(row):
    """Endpoint of the earlier studies: the first plan was *found*, whenever its replay ended."""
    return min([i["cpu_s"] for i in row["incumbents"]] + [BUDGET])


def old_solved(row):
    return any(i["cpu_s"] <= BUDGET for i in row["incumbents"])


def within(row, k, t=BUDGET):
    found = best(row, t)
    return float(found is not None and found <= k)


def later(plan, by):
    return {**plan, "confirmed_cpu_s": by + plan["confirmed_cpu_s"], "cpu_s": by + plan.get("cpu_s", plan["confirmed_cpu_s"])}


def composed(row, plans, cpu_s):
    """A policy made of several runs. What was not measured for it (memory, wall time, counters) is left out, not copied from one part."""
    return {**{k: row[k] for k in ("root_id", "h", "n_objects", "seed", "method") if k in row}, "incumbents": plans, "solved": bool(plans), "cpu_s": cpu_s,
            "composed": True, "stop_reason": "composed", "counters": {}, "candidates": []}


def repeated(rows, t=BUDGET):
    """The runs of ``rows`` (other seeds) one after another until ``t`` is used up, as one run. Each pays its own start."""
    out, spent, low = [], 0.0, None
    for r in rows:
        for i in r["incumbents"]:
            if low is None or i["relocations"] < low:
                low = i["relocations"]
                out.append(later(i, spent))
        spent += r["cpu_s"]
        if spent >= t:
            break
    return {**composed(rows[0], out, spent), "enough": spent >= t}


def split(first_row, second_row, share=.5, t=BUDGET):
    """The first ``share`` of the budget for one method, the rest for the other one, if the first has no plan by then."""
    if best(first_row, share * t) is not None:
        return composed(first_row, [i for i in first_row["incumbents"] if i["confirmed_cpu_s"] <= share * t], min(first_row["cpu_s"], share * t))
    spent = min(first_row["cpu_s"], share * t)
    return composed(second_row, [later(i, spent) for i in second_row["incumbents"]], min(spent + second_row["cpu_s"], t))


def then(first_row, second_row, t=BUDGET):
    """The first method until it ends, the second one in the time that is left. The better plan counts."""
    out, low = list(first_row["incumbents"]), min([i["relocations"] for i in first_row["incumbents"]], default=None)
    for i in second_row["incumbents"]:
        if low is None or i["relocations"] < low:
            low = i["relocations"]
            out.append(later(i, first_row["cpu_s"]))
    return composed(first_row, out, min(first_row["cpu_s"] + second_row["cpu_s"], t))


# --------------------------------------------------------------------------------- comparisons


class Sample:
    """Pairs with rows of all ``methods`` of one seed, and resampling weights by scene."""

    def __init__(self, pairs, keys, draws=DRAWS, seed=SEED):
        self.pairs, self.keys = pairs, list(keys)
        names = np.unique([k[0] for k in self.keys], return_inverse=True)[1]
        self.scenes, rng = int(names.max()) + 1, np.random.default_rng(seed)
        self.weight = np.stack([np.bincount(rng.integers(0, self.scenes, self.scenes), minlength=self.scenes) for _ in range(draws)])[:, names]

    def values(self, method, what):
        return np.array([what(self.pairs[k][method]) for k in self.keys], float)

    def points(self, a, b, level=95):
        d = 100 * (np.asarray(a, float) - b)
        x = self.weight @ d / self.weight.sum(1)
        return [round(float(v), 2) for v in (d.mean(), *np.percentile(x, [50 - level / 2, 50 + level / 2]))]

    def ratio(self, a, b, level=95):
        x = (self.weight @ a) / (self.weight @ b)
        return [round(float(v), 3) for v in (np.mean(a) / np.mean(b), *np.percentile(x, [50 - level / 2, 50 + level / 2]))]


def equal_effort(sample, new, old, level=95):
    """Better minus worse when both may use only as many motion checks as the thriftier of the two used in the whole run."""
    def upto(row, n):
        found = [i["relocations"] for i in row["incumbents"] if i["checks"] <= n and i["confirmed_cpu_s"] <= BUDGET]
        return min(found) if found else 99
    p, q = [], []
    for k in sample.keys:
        a, b = sample.pairs[k][new], sample.pairs[k][old]
        n = min(r["counters"]["work"]["transfers_tested"] for r in (a, b))
        p.append(upto(a, n)), q.append(upto(b, n))
    p, q = np.array(p), np.array(q)
    out = {"new": new, "old": old, "pairs": len(p), "level_pct": level, "better": int((p < q).sum()), "worse": int((p > q).sum())}
    return out | dict(zip(("better_minus_worse", "better_low", "better_high"), sample.points(p < q, p > q, level)))


def compare(sample, new, old, level=95):
    get = sample.values
    a, b = get(new, lambda r: best(r) is not None), get(old, lambda r: best(r) is not None)
    x, y = [[best(sample.pairs[k][m]) for k in sample.keys] for m in (new, old)]
    worst = 99
    p, q = np.array([worst if v is None else v for v in x]), np.array([worst if v is None else v for v in y])
    both = (a > 0) & (b > 0)
    row = {"new": new, "old": old, "pairs": len(sample.keys), "scenes": sample.scenes, "level_pct": level, "solved_new": int(a.sum()), "solved_old": int(b.sum()),
           "won": int((a > b).sum()), "lost": int((a < b).sum())}
    row |= dict(zip(("points", "points_low", "points_high"), sample.points(a, b, level)))
    row |= dict(zip(("time_ratio", "ratio_low", "ratio_high"), sample.ratio(get(new, first), get(old, first), level)))
    a5, b5 = get(new, old_solved), get(old, old_solved)
    row |= dict(zip(("old_endpoint_points", "old_endpoint_low", "old_endpoint_high"), sample.points(a5, b5, level)))
    row |= dict(zip(("old_endpoint_ratio", "old_endpoint_ratio_low", "old_endpoint_ratio_high"), sample.ratio(get(new, old_time), get(old, old_time), level)))
    row |= {"both": int(both.sum()), "shorter": int((p < q)[both].sum()), "equal": int((p == q)[both].sum()), "longer": int((p > q)[both].sum())}
    row |= dict(zip(("better_minus_worse", "better_low", "better_high"), sample.points(p < q, p > q, level)))     # no plan is the worst plan
    for k in LIMITS[:2]:
        row |= dict(zip((f"within_{k}_points", f"within_{k}_low", f"within_{k}_high"), sample.points(get(new, lambda r: within(r, k)), get(old, lambda r: within(r, k)), level)))
    row |= {"relocations_new_minus_old_both": None, "robot_s_new_minus_old_both": None}
    if both.any():
        t, u = [np.array([robot_s(sample.pairs[k][m]) for k in sample.keys if best(sample.pairs[k][new]) is not None and best(sample.pairs[k][old]) is not None]) for m in (new, old)]
        row |= {"relocations_new_minus_old_both": round(float((p - q)[both].mean()), 3), "robot_s_new_minus_old_both": round(float((t - u).mean()), 1)}
    return row


def describe(rows, method, group):
    """One line of plain numbers. ``rows``: one per pair."""
    n, out = len(rows), {"group": group, "method": method, "pairs": len(rows)}
    for t in TIMES:
        out[f"solved_{t:g}s"] = sum(best(r, t) is not None for r in rows)
    for k in LIMITS:
        out[f"within_{k}"] = int(sum(within(r, k) for r in rows))
    good = [r for r in rows if best(r) is not None]
    c = lambda r, *k: _dig(r["counters"], k)
    measured = not any(r.get("composed") for r in rows)
    out |= {"old_endpoint_solved": sum(map(old_solved, rows)), "first_plan_s": np.mean([first(r) for r in rows]), "cpu_s": np.mean([r["cpu_s"] for r in rows]),
            "wall_s": np.mean([r.get("wall_s") or np.nan for r in rows]), "peak_rss_mb": max((r.get("peak_rss_kib") or 0) for r in rows) / 1024,
            "search_s": np.mean([c(r, "guidance", "cpu_s") for r in rows]), "replay_s": np.mean([c(r, "replay_cpu_s") for r in rows]),
            "relocations": np.mean([best(r) for r in good]) if good else None, "robot_s": np.mean([robot_s(r) for r in good]) if good else None,
            "proposed": np.mean([len(r["candidates"]) for r in rows]), "refused": np.mean([sum(not e.get("solved") for e in r["candidates"]) for r in rows]),
            "motion_checks": np.mean([c(r, "work", "transfers_tested") for r in rows]), "arm_chains": np.mean([c(r, "work", "chains") for r in rows]), "free_moves": np.mean([c(r, "layer", "free_moves") for r in rows]),
            "ended_without_plan": sum(r["stop_reason"] == "stream_empty" for r in rows), "budget_without_plan": sum(r["stop_reason"] not in ("stream_empty", "EXCEPTION", "INVALID_START") and best(r) is None for r in rows),
            "late_plan_stored": sum(stored_trace(r) == "late plan stored" for r in rows), "only_a_late_plan": sum(bool(r["incumbents"]) and best(r) is None for r in rows),
            "crashed": sum(r["stop_reason"] == "EXCEPTION" for r in rows), "invalid_start": sum(r["stop_reason"] == "INVALID_START" for r in rows)}
    assert n
    if not measured:                                       # a composed policy has no such measurement of its own
        out |= {k: None for k in ("wall_s", "peak_rss_mb", "search_s", "replay_s", "proposed", "refused", "motion_checks", "arm_chains", "free_moves", "ended_without_plan", "budget_without_plan", "late_plan_stored", "crashed", "invalid_start")}
    return {k: round(float(v), 2) if isinstance(v, (float, np.floating)) else v for k, v in out.items()}


def _dig(d, keys):
    for k in keys:
        d = (d or {}).get(k, 0)
    return d or 0


# --------------------------------------------------------------------------------------- input


def lines(path):
    with Path(path).open() as handle:
        yield from handle


def load(files):
    """{(root, h): {name: row}}. The name is the method, with the seed behind it if it is not 0."""
    pairs = {}
    for f in files:
        for line in lines(f):
            r = json.loads(line)
            if "solved" in r:
                for k, v in (("method", r.get("what")), ("incumbents", []), ("candidates", []), ("counters", {}), ("cpu_s", r.get("process_cpu_s") or 0.)):
                    r.setdefault(k, v)                     # a crash has none of them: it counts as no plan
                name = r["method"] + (f"/{r['seed']}" if r["seed"] else "")
                if name in pairs.setdefault((r["root_id"], r["h"]), {}):
                    raise ValueError(f"Two rows of {name} for one pair")
                pairs[r["root_id"], r["h"]][name] = r
    return pairs


def groups(pairs, keys):
    n = lambda k: next(iter(pairs[k].values()))["n_objects"]
    out = {"all": list(keys)}
    out |= {f"{d} others": [k for k in keys if a <= n(k) <= b] for d, a, b in DENSITIES}
    out |= {f"{name} shelf": [k for k in keys if lo <= k[1] < hi] for name, lo, hi in BANDS}
    out |= {f"{name} shelf, {d} others": [k for k in keys if lo <= k[1] < hi and a <= n(k) <= b] for name, lo, hi in BANDS for d, a, b in DENSITIES}
    return {g: v for g, v in out.items() if v}


def main(argv=None):
    from .table import write
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rows", type=Path, nargs="+", required=True)
    ap.add_argument("--compare", nargs="+", default=[], metavar="NEW:OLD", help="on the pairs that both have")
    ap.add_argument("--effort", nargs="*", default=[], metavar="NEW:OLD", help="at an equal number of motion checks")
    ap.add_argument("--level", type=float, default=95)
    ap.add_argument("--describe", nargs="*", default=[], help="methods, on the pairs that all of them have")
    ap.add_argument("--repeat", nargs="*", default=[], metavar="NAME=METHOD:SEEDS", help="JV8 with seeds 0 to SEEDS-1 one after another")
    ap.add_argument("--split", nargs="*", default=[], metavar="NAME=FIRST:SECOND", help="half of the budget each")
    ap.add_argument("--then", nargs="*", default=[], metavar="NAME=FIRST:SECOND", help="the second one when the first has ended")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--tag", default="")
    a = ap.parse_args(argv)
    pairs = load(a.rows)
    for text in a.repeat:
        name, (method, n) = text.split("=")[0], text.split("=")[1].split(":")
        for v in pairs.values():
            rows = [v.get(method + (f"/{s}" if s else "")) for s in range(int(n))]
            if all(rows):
                v[name] = repeated(rows)
    for texts, way in ((a.split, split), (a.then, then)):
        for text in texts:
            name, (one, two) = text.split("=")[0], text.split("=")[1].split(":")
            for v in pairs.values():
                if one in v and two in v:
                    v[name] = way(v[one], v[two])
    a.out.mkdir(parents=True, exist_ok=True)
    out = []
    for text in a.compare:
        new, old = text.split(":")
        keys = [k for k, v in pairs.items() if new in v and old in v]
        for g, some in groups(pairs, keys).items():
            out.append({"group": g, **compare(Sample(pairs, some), new, old, a.level)})
    effort = []
    for text in a.effort:
        new, old = text.split(":")
        effort.append(equal_effort(Sample(pairs, [k for k, v in pairs.items() if new in v and old in v]), new, old, a.level))
        print("equal effort", effort[-1])
    keys = [k for k, v in pairs.items() if all(m in v for m in a.describe)]
    lines = [describe([pairs[k][m] for k in some], m, g) for g, some in groups(pairs, keys).items() for m in a.describe] if a.describe else []
    curve = [{"t_s": t, "method": m, "pairs": len(keys), **{f"within_{k}": int(sum(within(pairs[x][m], k, t) for x in keys)) for k in LIMITS},
              "relocations_9_if_none": round(float(np.mean([9 if best(pairs[x][m], t) is None else best(pairs[x][m], t) for x in keys])), 3)}
             for m in a.describe for t in (*range(4, 93, 2), BUDGET)]
    lengths = [{"method": m, "none": sum(best(pairs[k][m]) is None for k in keys), **{f"K={n}": Counter(best(pairs[k][m]) for k in keys)[n] for n in range(9)}} for m in a.describe]
    for name, rows in (("compare", out), ("summary", lines), ("curve", curve), ("lengths", lengths), ("effort", effort)):
        if rows:
            write(a.out / f"{name}{a.tag}.csv", rows)
    for r in out:
        if r["group"] == "all":
            print({k: v for k, v in r.items() if v is not None})
    for r in lines:
        if r["group"] == "all":
            print(r)


if __name__ == "__main__":
    main()
