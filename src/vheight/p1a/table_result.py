"""Tables and planned tests of `p1a-table-v1`. Only aggregates, nothing about the inside of RIMOR.

    python -m vheight.p1a.table_result --rows ROWS.jsonl ... --out DIR [--second]

``--second``: the arms of `p1a-table-v2` (names end in 2), beside those of the first version on the same pairs.

``first`` = the first proposed sequence works. A second, longer path search for the same sequence counts as the same try.
Only pairs that all arms finished are used. Intervals resample scenes.
"""

import argparse
import csv
import json
from pathlib import Path

import numpy as np

ARMS = ("TA", "TB", "TN", "TD", "TG", "TM", "M7X")
NOMINAL = (0.47, 0.63)
TESTS = (("T1", "TB", "TA", "all"), ("T2", "TB", "TN", "outside"), ("T3", "TB", "TD", "all"), ("T4", "TB", "M7X", "all"), ("beside T3", "TM", "TG", "all"), ("control of T2", "TB", "TN", "nominal"),
         ("destinations, table scores", "TG", "TD", "all"), ("destinations, both scores", "TM", "TB", "all"), ("no network and online geometry", "TG", "M7X", "all"))
SECOND = ("TA2", "TB2", "TN2", "TD2", "TA", "TB", "TN", "TD")
SECOND_TESTS = tuple((n, a + "2", b + "2", g) for n, a, b, g in TESTS[:3]) + (("control of T2", "TB2", "TN2", "nominal"),) + tuple((f"repairs, {a}", a + "2", a, "all") for a in SECOND[4:])
BUDGET = 40.0


def first(row):
    """Does the first sequence work?"""
    tries = row.get("candidates") or []
    same = [c for c in tries[:2] if c["sequence"] == tries[0]["sequence"]]
    return any(c.get("solved") for c in same)


def parts(row):
    """CPU seconds of one query, apart. ``planning`` is IK, motions and execution of what was proposed."""
    c = row["counters"]
    g = c.get("guidance") or {}
    networks, table = g.get("learned_cpu_s", 0.0), g.get("table_cpu_s", 0.0)
    search = max(g.get("cpu_s", 0.0) - networks - table, 0.0)
    replay = c.get("replay_cpu_s", 0.0)
    return {"networks": networks, "table": table, "search": search, "replay": replay, "planning": max(row["cpu_s"] - networks - table - search - replay, 0.0)}


def complete(rows, needed=ARMS):
    """{(scene, height): {arm: row}} of the pairs that every arm finished. The last run of a query counts."""
    pairs = {}
    for r in rows:
        if "solved" in r:
            pairs.setdefault((r["root_id"], r["h"]), {})[r["method"]] = r
    return {k: v for k, v in pairs.items() if all(a in v for a in needed)}


def groups(pairs):
    band = lambda k: "nominal" if NOMINAL[0] <= k[1] <= NOMINAL[1] else "outside"
    out = {"all": list(pairs), "outside": [k for k in pairs if band(k) == "outside"], "nominal": [k for k in pairs if band(k) == "nominal"]}
    for low, high in ((.15, .30), (.30, .47), (.47, .63), (.63, .68)):
        out[f"height {low:.2f} to {high:.2f}"] = [k for k in pairs if low <= k[1] < high or k[1] == high == .68]
    for s in sorted({next(iter(v.values()))["stratum"] for v in pairs.values()}):
        out[f"layout {s}"] = [k for k, v in pairs.items() if next(iter(v.values()))["stratum"] == s]
    return {k: v for k, v in out.items() if v}


def values(pairs, keys, arm):
    rows = [pairs[k][arm] for k in keys]
    return {"first": np.array([float(first(r)) for r in rows]), "solved": np.array([float(bool(r["solved"])) for r in rows]),
            "time": np.array([min(r["first_solution_cpu_s"], BUDGET) if r["solved"] else BUDGET for r in rows])}


def difference(pairs, keys, one, two, what, level, draws=10000, seed=20261228):
    """(points or seconds, low, high) of ``one`` - ``two``."""
    scale = 1 if what == "time" else 100
    d = scale * (values(pairs, keys, one)[what] - values(pairs, keys, two)[what])
    names = np.unique([k[0] for k in keys], return_inverse=True)[1]
    n, rng = names.max() + 1, np.random.default_rng(seed)
    weight = np.stack([np.bincount(rng.integers(0, n, n), minlength=n) for _ in range(draws)])[:, names]
    q = np.percentile((weight @ d) / weight.sum(1), [50 - level / 2, 50 + level / 2])
    return float(d.mean()), float(q[0]), float(q[1])


def tests(pairs, contrasts=TESTS):
    out, g = [], groups(pairs)
    for name, one, two, group in contrasts:
        keys = g.get(group)
        if keys:
            planned = name in ("T1", "T2", "T3", "T4")
            row = {"test": name, "arms": f"{one} - {two}", "group": group, "pairs": len(keys), "scenes": len({k[0] for k in keys}), "level_pct": 98.75 if planned else 95}
            for what in ("first", "solved", "time"):
                mean, low, high = difference(pairs, keys, one, two, what, row["level_pct"])
                row |= {what: round(mean, 1), what + "_low": round(low, 1), what + "_high": round(high, 1)}
            row["passes"] = (row["first_low"] > 0 if name != "T4" else None) if planned else None
            out.append(row)
    return out


def arms(pairs, names=ARMS):
    out = []
    for group, keys in groups(pairs).items():
        for arm in names:
            v, p = values(pairs, keys, arm), [parts(pairs[k][arm]) for k in keys]
            long_ = [len(c["sequence"]) for k in keys for c in (pairs[k][arm].get("candidates") or [])[:1]]
            out.append({"group": group, "arm": arm, "pairs": len(keys), "first_pct": round(100 * v["first"].mean(), 1), "solved_pct": round(100 * v["solved"].mean(), 1), "capped_s": round(v["time"].mean(), 1),
                        **{n + "_s": round(float(np.mean([x[n] for x in p])), 2) for n in p[0]}, "first_sequence_longer_than_3_pct": round(100 * float(np.mean([n > 3 for n in long_])), 1) if long_ else None,
                        "solved_with_more_than_3": sum(bool(pairs[k][arm]["solved"]) and pairs[k][arm]["relocations"] > 3 for k in keys)})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rows", type=Path, nargs="+", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--second", action="store_true")
    a = ap.parse_args(argv)
    names = SECOND if a.second else ARMS
    pairs = complete((json.loads(line) for f in a.rows for line in f.open()), names)
    a.out.mkdir(parents=True, exist_ok=True)
    for name, rows in (("tests", tests(pairs, SECOND_TESTS if a.second else TESTS)), ("arms", arms(pairs, names))):
        with (a.out / f"{name}.csv").open("w", newline="") as handle:
            w = csv.DictWriter(handle, list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        for r in rows:
            print(*r.values())


if __name__ == "__main__":
    main()
