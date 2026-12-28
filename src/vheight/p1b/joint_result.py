"""Tables and planned tests of `p1b-joint-v1`.

    python -m vheight.p1b.joint_result --rows ROWS.jsonl ... --out DIR

``solved``: a plan was found, executed in simulation and replayed. ``time``: CPU seconds to the first plan, before its replay, the
whole budget if there is none. ``ratio_with_replay`` adds the replay. Only pairs that all methods finished. Intervals resample scenes.
"""

import argparse
import json
from pathlib import Path

import numpy as np

BUDGET = 93.72
MAIN, DOMAIN, PUBLISHED, OLDER, NOHEIGHT, SILENT, OLD = "JV8", "XV8", "RSC8", "M6G5", "JVN8", "JVS8", "M7X5"
METHODS = (OLDER, OLD, DOMAIN, PUBLISHED, NOHEIGHT, SILENT, MAIN)
# name, new, old, planned?
TESTS = (("J1 whole method", MAIN, OLD, True), ("J2 search, same domain", MAIN, DOMAIN, True), ("J3 published search", MAIN, PUBLISHED, True), ("J4 height in the search", SILENT, NOHEIGHT, True),
         ("domain alone", DOMAIN, OLD, False), ("against the older method", MAIN, OLDER, False), ("all that the height gives", MAIN, NOHEIGHT, False), ("grasps and postures told", MAIN, SILENT, False), ("published search against the old planner", PUBLISHED, OLD, False),
         ("control: search over arrangements against lazy orders", MAIN, "XL8", False), ("control: lazy orders against the old planner", "XL8", OLD, False), ("control: height with separate layers", "JVT8", NOHEIGHT, False))
ABLATION = (("up to five relocations only", "JV5"), ("the bound ignores the picks", "JW8"), ("no cells that have become empty", "J08"))      # exploratory, after the result
BANDS = ((.15, .30), (.30, .47), (.47, .63), (.63, .6801))


def value(row, what):
    if what == "solved":
        return float(bool(row["solved"]))
    if what == "solved_5":
        return float(bool(row["solved"]) and row["relocations"] <= 5)
    if what == "with_replay":
        return min(row["first_solution_cpu_s"] + row["counters"].get("replay_cpu_s", 0.0), BUDGET) if row["solved"] else BUDGET
    return min(row["first_solution_cpu_s"], BUDGET) if row["solved"] else BUDGET


def complete(rows, methods):
    pairs = {}
    for r in rows:
        if "solved" in r:
            pairs.setdefault((r["root_id"], r["h"]), {})[r["method"]] = r
    return {k: v for k, v in pairs.items() if all(m in v for m in methods)}


def compare(pairs, keys, new, old, level, draws=10000, seed=20261228):
    names = np.unique([k[0] for k in keys], return_inverse=True)[1]
    n, rng = names.max() + 1, np.random.default_rng(seed)
    weight = np.stack([np.bincount(rng.integers(0, n, n), minlength=n) for _ in range(draws)])[:, names]
    edges, get = [50 - level / 2, 50 + level / 2], lambda m, what: np.array([value(pairs[k][m], what) for k in keys])
    a, b, s, t = get(new, "solved"), get(old, "solved"), get(new, "time"), get(old, "time")
    points, ratio = 100 * (weight @ (a - b)) / weight.sum(1), (weight @ s) / (weight @ t)
    both = [k for k in keys if pairs[k][new]["solved"] and pairs[k][old]["solved"]]
    out = {"pairs": len(keys), "scenes": int(n), "level_pct": level, "won": int((a > b).sum()), "lost": int((a < b).sum()), "points": 100 * float((a - b).mean()),
           "points_low": float(np.percentile(points, edges[0])), "points_high": float(np.percentile(points, edges[1])), "time_ratio": float(s.mean() / t.mean()),
           "ratio_low": float(np.percentile(ratio, edges[0])), "ratio_high": float(np.percentile(ratio, edges[1]))}
    s, t = get(new, "with_replay"), get(old, "with_replay")
    replayed = (weight @ s) / (weight @ t)
    out |= {"ratio_with_replay": float(s.mean() / t.mean()), "ratio_with_replay_low": float(np.percentile(replayed, edges[0])), "ratio_with_replay_high": float(np.percentile(replayed, edges[1]))}
    out |= {"both_solve": len(both), "time_ratio_both": float(sum(value(pairs[k][new], "time") for k in both) / sum(value(pairs[k][old], "time") for k in both)) if both else None,
            "relocations_new_minus_old_both": float(np.mean([pairs[k][new]["relocations"] - pairs[k][old]["relocations"] for k in both])) if both else None}
    return {k: round(v, 3 if "ratio" in k else 2) if isinstance(v, float) else v for k, v in out.items()}


def tests(pairs, methods):
    out, planned = [], sum(p for *_, p in TESTS)
    for name, new, old, p in TESTS:
        if new in methods and old in methods:
            row = {"test": name, "new": new, "old": old, **compare(pairs, list(pairs), new, old, 100 - 5 / planned if p else 95)}
            row["passes"] = bool(row["points_low"] > 0 and row["ratio_high"] < 1) if p else None
            out.append(row)
    return out


def ablation(pairs, methods):
    """What the whole method loses without one of its parts."""
    if OLD not in methods or MAIN not in methods:
        return []
    out = [{"left_out": name, "new": MAIN, "old": m, **compare(pairs, list(pairs), MAIN, m, 95)} for name, m in ABLATION if m in methods]
    return out + ([{"left_out": "new search, five relocations, against the old planner", "new": "JV5", "old": OLD, **compare(pairs, list(pairs), "JV5", OLD, 95)}] if "JV5" in methods else [])


def groups(pairs):
    out = {"all": list(pairs)}
    for low, high in BANDS:
        out[f"height {low:.2f} to {high:.2f}"] = [k for k in pairs if low <= k[1] < high]
    for low, high in ((3, 8), (9, 10), (11, 12)):
        out[f"{low} to {high} other objects"] = [k for k, v in pairs.items() if low <= next(iter(v.values()))["n_objects"] <= high]
    return {k: v for k, v in out.items() if v}


def summary(pairs, methods):
    out = []
    for group, keys in groups(pairs).items():
        for m in methods:
            rows = [pairs[k][m] for k in keys]
            good = [r for r in rows if r["solved"]]
            guide = [(r["counters"].get("guidance") or {}).get("cpu_s", 0.0) for r in rows]
            replay = [r["counters"].get("replay_cpu_s", 0.0) for r in rows]
            out.append({"group": group, "method": m, "pairs": len(rows), "solved": len(good), "solved_pct": round(100 * len(good) / len(rows), 1), "within_5_relocations": sum(r["relocations"] <= 5 for r in good),
                        "capped_s": round(float(np.mean([value(r, "time") for r in rows])), 1), "search_s": round(float(np.mean(guide)), 1), "replay_s": round(float(np.mean(replay)), 1),
                        "motions_and_execution_s": round(float(np.mean([r["cpu_s"] for r in rows]) - np.mean(guide) - np.mean(replay)), 1), "proposed": round(float(np.mean([len(r.get("candidates") or []) for r in rows])), 1),
                        "relocations": round(float(np.mean([r["relocations"] for r in good])), 2) if good else None, "robot_s": round(float(np.mean([r["duration_s"] for r in good])), 1) if good else None,
                        "domain_exhausted": sum(r["stop_reason"] == "stream_empty" for r in rows), "crashed": sum(r["stop_reason"] == "EXCEPTION" for r in rows)})
    return out


def lengths(pairs, methods):
    """How many solved pairs with how many relocations, and how many used a cell that was occupied at the start."""
    return [{"method": m, **{f"K={k}": sum(bool(v[m]["solved"]) and v[m]["relocations"] == k for v in pairs.values()) for k in range(9)}} for m in methods]


def curve(pairs, methods, times=(5, 10, 15, 20, 30, 40, 50, 60, 70, 80, 93.72)):
    return [{"cpu_s": t, **{m: sum(bool(v[m]["solved"]) and v[m]["first_solution_cpu_s"] <= t for v in pairs.values()) for m in methods}} for t in times]


def main(argv=None):
    from .table import write
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rows", type=Path, nargs="+", required=True)
    ap.add_argument("--methods", nargs="+", default=list(METHODS))
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    pairs = complete((json.loads(line) for f in a.rows for line in f.open()), a.methods)
    a.out.mkdir(parents=True, exist_ok=True)
    for name, rows in (("tests", tests(pairs, a.methods)), ("summary", summary(pairs, a.methods)), ("lengths", lengths(pairs, a.methods)), ("curve", curve(pairs, a.methods)), ("ablation", ablation(pairs, a.methods))):
        if rows:
            write(a.out / f"{name}.csv", rows)
        for r in rows:
            print(*r.values())


if __name__ == "__main__":
    main()
