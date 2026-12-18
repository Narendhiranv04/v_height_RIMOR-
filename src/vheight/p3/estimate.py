"""P3-E1 measured runtime estimate for Parts A and B from smoke rows and the real decisions.

Per placement class (nominal / off-nominal) and decision length L, CPU-s per job is fitted as
a + b * n_objects by least squares on the smoke rows (ABSTAIN and INVALID_START rows give the
T0-only cost). The fit is applied to every scene's exact decision length and object count.

    python -m vheight.p3.estimate --scenes S --decisions D --runs RUNS [--invalid-start CAL]
           [--workers 18] [--margin 2]
"""

import argparse
from collections import defaultdict
import json

from .inventory import PLACEMENTS
from .sweep import NOMINAL_CM, SEEDS


def length(decision):
    return "ABSTAIN" if decision["decision"] == "ABSTAIN" else len(decision["seq"])


def fit(points):
    """Least-squares a + b*n over (n, y); falls back to the mean when n does not vary."""
    n = len(points)
    if n == 0:
        return None
    mx = sum(x for x, _ in points) / n
    my = sum(y for _, y in points) / n
    sxx = sum((x - mx) ** 2 for x, _ in points)
    if sxx == 0:
        return (my, 0.0)
    b = sum((x - mx) * (y - my) for x, y in points) / sxx
    b = max(b, 0.0)  # cost never falls with more objects; keeps extrapolation conservative
    return (my - b * mx, b)


def placement_class(placement):
    return "nominal" if tuple(placement) == NOMINAL_CM else "off"


def cost_model(rows):
    groups = defaultdict(list)
    for row in rows:
        if row["outcome"] in ("ABSTAIN", "INVALID_START"):
            key = ("T0_ONLY", "any")
        else:
            key = (len(row["seq"]), placement_class(row["placement_cm"]))
        groups[key].append((row["n_objects"], row["cpu_s"]))
    model = {key: fit(points) for key, points in groups.items()}
    model["_n"] = {f"{k[0]}|{k[1]}": len(v) for k, v in groups.items()}
    return model


def job_cpu(model, L, n_objects, placement, invalid):
    if L == "ABSTAIN" or tuple(placement) in invalid:
        key = ("T0_ONLY", "any")
    else:
        key = (L, placement_class(placement))
        if key not in model:  # nearest length with data, same placement class
            key = min((k for k in model if k[1] == key[1] and isinstance(k[0], int)),
                      key=lambda k: (abs(k[0] - L), -k[0]))
    a, b = model[key]
    return max(a + b * n_objects, 0.0)


def estimate(scenes, decisions, rows, invalid=(), workers=18, margin=2.0):
    model = cost_model(rows)
    invalid = {tuple(p) for p in invalid}
    parts = {}
    for part, seeds in SEEDS.items():
        cpu, jobs, executed = 0.0, 0, 0
        for scene in scenes:
            if part == "B" and not scene["robust"]:
                continue
            L = length(decisions[scene["scene_hash"]])
            for placement in PLACEMENTS:
                cpu += len(seeds) * job_cpu(model, L, scene["n_objects"], placement, invalid)
                jobs += len(seeds)
                executed += len(seeds) * (L != "ABSTAIN" and tuple(placement) not in invalid)
        parts[part] = {"jobs": jobs, "executed": executed, "cpu_h": cpu / 3600}
    parts["A+B"] = {k: parts["A"][k] + parts["B"][k] for k in ("jobs", "executed", "cpu_h")}
    ratio = sum(r["wall_s"] for r in rows) / max(sum(r["cpu_s"] for r in rows), 1e-9)
    for part in parts.values():
        part["wall_h_central"] = part["cpu_h"] * ratio / workers
        part["wall_h_margin"] = part["wall_h_central"] * margin
        part["cpu_h_margin"] = part["cpu_h"] * margin
    return {"workers": workers, "margin": margin, "wall_per_cpu": ratio,
            "model": {f"{k[0]}|{k[1]}": v for k, v in model.items() if k != "_n"},
            "n_rows": model["_n"], "parts": parts}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--scenes", required=True)
    ap.add_argument("--decisions", required=True)
    ap.add_argument("--runs", required=True)
    ap.add_argument("--invalid-start", help="JSON list of [u, h] cm placements with invalid q_ref")
    ap.add_argument("--exclude-parity", action="store_true",
                    help="drop rows whose placement is outside the 21 sweep placements")
    ap.add_argument("--workers", type=int, default=18)
    ap.add_argument("--margin", type=float, default=2.0)
    args = ap.parse_args()
    scenes = [json.loads(line) for line in open(args.scenes)]
    decisions = {d["scene_hash"]: d for d in map(json.loads, open(args.decisions))}
    rows = [json.loads(line) for line in open(args.runs)]
    rows = [r for r in rows if "cpu_s" in r]  # parent-killed ADMIN_WALL rows have no CPU record
    if args.exclude_parity:
        rows = [r for r in rows if tuple(r["placement_cm"]) in set(PLACEMENTS)]
    invalid = json.load(open(args.invalid_start)) if args.invalid_start else ()
    print(json.dumps(estimate(scenes, decisions, rows, invalid, args.workers, args.margin), indent=1))


if __name__ == "__main__":
    main()
