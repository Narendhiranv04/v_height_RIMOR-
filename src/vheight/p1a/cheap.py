"""Analysis of Experiment A of protocol `p1a-cheap-v1`. Pure. No scene ids in the output.

    python -m vheight.p1a.cheap order --new A_wide/rows.jsonl --old wide/rows.jsonl --out DIR

The analysis of Experiment B reads the decision of RIMOR's networks and is private. Its results are in the tables.
"""

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from ..hp.metrics import FULL, best, solved
from ..hp.metrics2 import capped

DRAWS, SEED = 10000, 20261227


def read(path):
    return [r for r in map(json.loads, Path(path).open()) if "solved" in r]


def interval(values, scenes, level=95):
    """Mean of ``values`` and its bootstrap interval over scenes."""
    values, scenes = np.asarray(values, float), np.asarray(scenes)
    names = {s: np.flatnonzero(scenes == s) for s in dict.fromkeys(scenes.tolist())}
    sums, counts = np.array([values[i].sum() for i in names.values()]), np.array([len(i) for i in names.values()])
    draw = np.random.default_rng(SEED).integers(0, len(sums), (DRAWS, len(sums)))
    means = sums[draw].sum(1) / counts[draw].sum(1)
    low, high = np.percentile(means, [(100 - level) / 2, 50 + level / 2])
    return round(float(values.mean()), 3), round(float(low), 3), round(float(high), 3)


def worked(r):
    c = r["candidates"]
    return bool(c and c[0].get("solved") and c[0].get("replayed", True))


def write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as handle:
        w = csv.DictWriter(handle, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(r)


def merged(new, old):
    """{pair: {method: row}} over all old pairs; R4f and R4k of a pair that was not run again are its old R4 row."""
    out = {}
    for r in old:
        if r["method"] in ("R4", "M7X"):
            out.setdefault((r["root_id"], r["h"]), {})[r["method"]] = r
    again = {}
    for r in new:
        again.setdefault((r["root_id"], r["h"]), {})[r["method"]] = r
    for key, runs in out.items():
        runs.update({"R4f": runs["R4"], "R4k": runs["R4"], "again": False})
        if len(again.get(key, ())) == 4:
            runs.update({**again[key], "again": True})
    return out, again


def order(new, old):
    pairs, again = merged(new, old)
    out = []
    groups = {"all": list(pairs), "run again": [k for k, p in pairs.items() if p["again"]]}
    for group, keys in groups.items():
        for m in ("R4f", "R4k", "R4"):
            if group == "all" and m == "R4k":
                continue                                          # differs from R4 also in pairs that were not run again
            P = [(k[0], pairs[k][m], pairs[k]["M7X"]) for k in keys]
            both = [(s, a, b) for s, a, b in P if solved(a, FULL) and solved(b, FULL)]
            diff = lambda f: interval([f(a) - f(b) for _, a, b in both], [s for s, *_ in both])
            moves, motion = diff(lambda r: best(r)["relocations"]), diff(lambda r: best(r)["duration_s"])
            time = [[capped(r) for r in rs] for rs in zip(*[(a, b) for _, a, b in P])]
            ratio = np.mean(time[0]) / np.mean(time[1])
            draw = np.random.default_rng(SEED).integers(0, len(P), (DRAWS, len(P)))
            A, B = map(np.array, time)
            low, high = np.percentile(A[draw].sum(1) / B[draw].sum(1), [2.5, 97.5])
            out.append({"pairs": group, "n": len(P), "method": m, "against": "M7X", "solved": sum(solved(a, FULL) for _, a, _ in P), "solved_M7X": sum(solved(b, FULL) for *_, b in P),
                        "both": len(both), "more_relocations": moves[0], "low": moves[1], "high": moves[2], "more_motion_s": motion[0], "motion_low": motion[1], "motion_high": motion[2],
                        "time_ratio": round(ratio, 3), "time_low": round(low, 3), "time_high": round(high, 3),
                        "first_works": sum(worked(a) for _, a, _ in P), "first_works_M7X": sum(worked(b) for *_, b in P)})
    controls = [p for p in again.values() if len(p) == 4 and p["R4"]["stratum"] == "control"]
    same = sum(p["R4f"]["sequence"] == p["R4"]["sequence"] for p in controls)
    old_rows = {(r["root_id"], r["h"], r["method"]): r for r in old}
    repeat = [(r["sequence"] == old_rows[r["root_id"], r["h"], r["method"]]["sequence"]) for r in new if (r["root_id"], r["h"], r["method"]) in old_rows]
    return out, {"controls": len(controls), "controls_same_plan": same, "repeated_runs": len(repeat), "repeated_same_plan": sum(repeat)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("order",))
    ap.add_argument("--new", required=True)
    ap.add_argument("--old", required=True)
    ap.add_argument("--track", default="wide")
    ap.add_argument("--out", type=Path, required=True)
    o = ap.parse_args(argv)
    rows, check = order(read(o.new), read(o.old))
    write(o.out / f"order_{o.track}.csv", rows)
    (o.out / f"order_{o.track}_checks.json").write_text(json.dumps(check, indent=1) + "\n")
    print(check)


if __name__ == "__main__":
    main()
