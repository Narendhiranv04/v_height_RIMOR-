"""Reference-cylinder reach map with identities: cell x azimuth x grasp level x height.

Same query as the P3 calibration (``XArm7TableEnv.reach_map``): one reference cylinder, ``q_ready``
start, object checks off, default fingers in the static check. A grasp counts if some IK branch has
a clear grasp configuration, a clear straight approach and a free move from ``q_ready`` to hover.

The map does NOT test carrying, placing, retreating, any other object, a payload or an execution.
Its virtual ceiling is the reference cylinder's (0.15 m + 0.10 m), not that of a real scene.

    python -m vheight.hv.refmap run --out DIR [--workers 4]
    python -m vheight.hv.refmap report --runs DIR/refmap.jsonl --out DIR [--calibration FILE]
"""

import argparse
from collections import Counter
import json
from pathlib import Path
import time

from .geometry import SLAB, job_key, modified, rounded

HEIGHTS_CM = (-12.5, -10.0, -7.5, -5.0, -2.5, 0.0, 2.5, 5.0, 7.5, 10.0, 12.5)
P3_TOTALS = {-12.5: 404, -10.0: 435, 0.0: 607, 10.0: 442, 12.5: 404}
BUDGETS = {"default": {"ik_seed": 7, "ik_random_seeds": 12, "ik_limit": 4, "ik_branches": 4},
           "ikB4": {"ik_seed": 7, "ik_random_seeds": 63, "ik_limit": 16, "ik_branches": 16}}
CHECKS = ("primary", "ceiling_relaxed")
N_CELLS, N_GRASP_IDS = 36, 32


def trace_approach(env, grasp, q_grasp, log):
    """The two stages of ``_plan_approach`` after a kept IK solution."""
    from .geometry import _adapter, chain_controls, trace_chain, trace_free_move
    S = _adapter().S
    origin, hover = grasp["position"], grasp["position"] - grasp["approach"] * S.PRE_DIST
    back, chain = trace_chain(env, q_grasp, origin, [hover], grasp["R"])
    if not chain["ok"]:
        chain["controls"] = chain_controls(env, q_grasp, origin, [hover], grasp["R"])
        return {"first_fail": ["approach", chain["kind"]], "approach": chain}
    _, move = trace_free_move(env, env.q_ready, back[-1], 0, log)
    return {"first_fail": None if move["ok"] else ["free_move", move["kind"]], "approach": chain, "free_move": move}


def slab_free(rows):
    """The same IK starts judged without the slab: contacts with ``arm_ceiling`` are dropped."""
    result = []
    for row in rows:
        row = dict(row)
        if row["converged"]:
            row["names"] = [n for n in row["names"] if n != SLAB]
            row["contacts"] = [c for c in row["contacts"] if c[0] != SLAB]
        result.append(row)
    return result


def trace_cell_grasp(envs, grasp, log):
    """One grasp under both checks and both budgets. IK is shared: it never sees the structure."""
    from .geometry import (compact_starts, converged_solutions, ik_control, kept_starts, mechanism, trace_starts)
    env = envs["primary"]
    rows = trace_starts(env, grasp["position"], grasp["R"], BUDGETS["ikB4"]["ik_random_seeds"], 7, grasp["open_width"])
    record = {"grasp_id": grasp["id"], "azimuth": grasp["azimuth_deg"], "level": grasp["grasp_level"],
              "starts": compact_starts(rows), "solutions": converged_solutions(env, rows), "checks": {}}
    if not any(r["converged"] for r in rows):
        record["ik_control"] = ik_control(env, grasp["position"], grasp["R"], rows)
    traced = {}
    for check in CHECKS:
        judged = rows if check == "primary" else slab_free(rows)
        orders = {key: kept_starts(judged, b, env.q_ready) for key, b in BUDGETS.items()}
        branches = {}

        def trace(k):
            if k not in branches:
                before = traced.get(k)
                # A direct free move under the stricter check is the same direct move without the slab.
                if before and before["first_fail"] is None and before["free_move"]["direct"]:
                    branches[k] = {**before, "same_as_primary": True}
                else:
                    branches[k] = trace_approach(envs[check], grasp, rows[k]["q"], log)
            return branches[k]

        for k in orders["default"][0]:                       # all default branches, no early stop
            trace(k)
        for k in orders["ikB4"][0]:                          # further branches only until one works
            if any(b["first_fail"] is None for b in (branches[j] for j in orders["ikB4"][0] if j in branches)):
                break
            trace(k)
        verdicts = {}
        for key, (order, used) in orders.items():
            seen = [k for k in order if k in branches]
            verdicts[key] = {"reachable": any(branches[k]["first_fail"] is None for k in seen), "kept": order,
                             "starts_used": used, "mechanism": mechanism(judged, seen, branches, BUDGETS[key], used)}
        record["checks"][check] = {"branches": {str(k): v for k, v in branches.items()}, "verdicts": verdicts}
        if check == "primary":
            traced = branches
    return record


def run(job, root=None, ctx=None):
    """Handler of ``refmap`` jobs: one height and one shelf row, both checks and budgets."""
    from ..checks import REFERENCE_OBJECT
    from ..p3.calibrate import placement_m
    from ..scene_adapter import S, build_at
    from .geometry import _native, check_pinned, record_rrt, slab_geometry
    import numpy as np

    check_pinned()
    pose, envs = placement_m((0.0, job["h_cm"])), {}
    for check in CHECKS:
        with modified(None if check == "primary" else check):
            envs[check] = build_at([REFERENCE_OBJECT], {"ref": (0, 0)}, pose)
        envs[check].object_check = False
    env = envs["primary"]
    reference, cells, log = dict(env.objects[0]), [], []
    with record_rrt(log):
        for column in range(env.cols):
            cell = (job["row"], column)
            reference["pos"] = np.array([*env.cell_xy(cell), env.table_z + reference["height"] / 2])
            grasps = S.grasp_poses(reference, env.table_z)
            cells.append({"cell": list(cell), "grasps": [trace_cell_grasp(envs, g, log) for g in grasps]})
    output = {"outcome": "MAPPED", "cells": cells, "slab": {k: slab_geometry(e) for k, e in envs.items()},
              "table_z": rounded(env.table_z)}
    return json.loads(json.dumps(output, default=_native, allow_nan=False))


def jobs(heights=HEIGHTS_CM):
    result = []
    for h in sorted(heights, key=lambda v: (v not in P3_TOTALS, v)):     # reconciliation heights first
        for row in range(6):
            job = {"kind": "refmap", "exp": "B", "scene_hash": None, "h_cm": h, "row": row, "budgets": BUDGETS}
            result.append({**job, "key": job_key(job)})
    return result


# ------------------------------------------------------------------------------------- analysis


def reach_sets(rows):
    """{(check, budget): {h: {(row, col, azimuth, level): mechanism class}}} for the full domain."""
    table = {}
    for row in rows:
        for cell in row["cells"]:
            for grasp in cell["grasps"]:
                key = (*cell["cell"], grasp["azimuth"], grasp["level"])
                for check, judged in grasp["checks"].items():
                    for budget, verdict in judged["verdicts"].items():
                        table.setdefault((check, budget), {}).setdefault(row["h_cm"], {})[key] = (
                            "reachable" if verdict["reachable"] else verdict["mechanism"]["class"])
    return table


def reachable(by_key):
    return {key for key, value in by_key.items() if value == "reachable"}


def jaccard(a, b):
    return len(a & b) / len(a | b) if a | b else 1.0


def overlap(by_height):
    """Kept, lost and gained identities against nominal, and the -h versus +h agreement."""
    sets = {h: reachable(v) for h, v in by_height.items()}
    nominal = sets[0.0]
    against = {h: {"total": len(s), "kept": len(s & nominal), "lost": len(nominal - s), "gained": len(s - nominal),
                   "jaccard_nominal": round(jaccard(s, nominal), 4)} for h, s in sorted(sets.items())}
    mirror = {h: {"both": len(sets[-h] & sets[h]), "low_only": len(sets[-h] - sets[h]),
                  "high_only": len(sets[h] - sets[-h]), "jaccard": round(jaccard(sets[-h], sets[h]), 4)}
              for h in sorted(sets) if h > 0 and -h in sets}
    return {"against_nominal": against, "low_vs_high": mirror}


AXES = {"row": 0, "col": 1, "azimuth": 2, "level": 3}


def breakdown(by_height, axis):
    """Totals, losses and gains against nominal per value of one axis."""
    index, nominal = AXES[axis], reachable(by_height[0.0])
    result = {}
    for h, values in sorted(by_height.items()):
        now = reachable(values)
        count = {name: Counter(k[index] for k in keys)
                 for name, keys in (("total", now), ("lost", nominal - now), ("gained", now - nominal))}
        result[h] = {str(v): {name: count[name][v] for name in count} for v in sorted({k[index] for k in values})}
    return result


def lost_mechanisms(by_height):
    """What stops, at each height, the grasps that were reachable at nominal."""
    nominal = reachable(by_height[0.0])
    return {h: dict(Counter(v[k] for k in nominal if v[k] != "reachable").most_common())
            for h, v in sorted(by_height.items())}


def slab_attribution(rows, table, budget):
    """Per height: nominal grasps lost under the primary check, split by the slab-relaxed verdict.

    ``slab`` = reachable once only the slab is removed. ``not_slab`` = still lost against the primary
    nominal set. ``net`` compares each check with its own nominal total.
    """
    primary, relaxed = table["primary", budget], table["ceiling_relaxed", budget]
    nominal = reachable(primary[0.0])
    result = {}
    for h in sorted(primary):
        lost = nominal - reachable(primary[h])
        back = lost & reachable(relaxed[h])
        result[h] = {"lost": len(lost), "slab": len(back), "not_slab": len(lost - back),
                     "primary_total": len(reachable(primary[h])), "relaxed_total": len(reachable(relaxed[h])),
                     "relaxed_loses_primary": len(reachable(primary[h]) - reachable(relaxed[h])),
                     "not_slab_mechanisms": dict(Counter(relaxed[h][k] for k in lost - back).most_common())}
    return result


def structure_parts(rows, budget="default"):
    """For unreachable grasps whose IK converged but was not clear: which parts every solution hits."""
    result = {}
    for row in rows:
        for cell in row["cells"]:
            for grasp in cell["grasps"]:
                found = grasp["checks"]["primary"]["verdicts"][budget]["mechanism"]
                if found["class"] == "ik_converged_structure_hit":
                    entry = result.setdefault(row["h_cm"], Counter())
                    entry["grasps"] += 1
                    entry["with_slab_only_solution"] += found["slab_only_solution"]
                    entry["every_solution_touches_slab"] += all(SLAB in p.split("+") for p in found["parts"])
    return {h: dict(v) for h, v in sorted(result.items())}


def lost_contacts(rows, table, budget="default"):
    """Nominal grasps lost at each height because no solution is clear: what their solutions touch.

    ``touch``: grasps with at least one distinct solution touching a part. ``slab_links``: robot
    links touching the slab, one count per grasp. ``slab_depth_mm``: over grasps with a slab-only
    solution, the smallest slab penetration among those solutions (how far the arm is into it).
    """
    import numpy as np
    nominal, result = reachable(table["primary", budget][0.0]), {}
    for row in rows:
        entry = result.setdefault(row["h_cm"], {"grasps": 0, "touch": Counter(), "slab_links": Counter(), "depth": []})
        for cell in row["cells"]:
            for grasp in cell["grasps"]:
                key = (*cell["cell"], grasp["azimuth"], grasp["level"])
                if key not in nominal or table["primary", budget][row["h_cm"]][key] != "ik_converged_structure_hit":
                    continue
                used = grasp["checks"]["primary"]["verdicts"][budget]["starts_used"]
                solutions = [s for s in grasp["solutions"] if min(s["starts"]) < used]
                entry["grasps"] += 1
                entry["touch"].update({c[0] for s in solutions for c in s["contacts"]})
                entry["slab_links"].update({c[1] for s in solutions for c in s["contacts"] if c[0] == SLAB})
                depth = [-s["clearance_mm"]["slab"] for s in solutions if {c[0] for c in s["contacts"]} == {SLAB}]
                entry["depth"] += [min(depth)] if depth else []
    return {h: {"grasps": e["grasps"], "touch": dict(e["touch"].most_common()),
                "slab_links": dict(e["slab_links"].most_common()),
                "slab_depth_mm": {"n": len(e["depth"]), **{f"q{q}": round(float(np.percentile(e["depth"], q)), 1)
                                                           for q in (0, 25, 50, 75, 100) if e["depth"]}}}
            for h, e in sorted(result.items())}


def chain_control_counts(rows, budget="default"):
    """Failed approach chains of kept branches: does another continuation complete the segment?"""
    result = {}
    for row in rows:
        entry = result.setdefault(row["h_cm"], Counter())
        for cell in row["cells"]:
            for grasp in cell["grasps"]:
                judged = grasp["checks"]["primary"]
                for k in judged["verdicts"][budget]["kept"]:
                    chain = judged["branches"].get(str(k), {}).get("approach")
                    if chain and not chain["ok"]:
                        parts = "+".join(sorted({c[0] for c in chain.get("contacts", [])}))
                        entry[f"failed:{chain['kind']}" + (f":{parts}" if parts else "")] += 1
                        entry["failed"] += 1
                        entry["completed_by_a_control"] += "completes" in chain["controls"].values()
    return {h: dict(v) for h, v in sorted(result.items())}


def preshape_flips(rows):
    """Converged solutions whose static verdict changes when the fingers take the commanded pre-shape."""
    result = {}
    for row in rows:
        entry = result.setdefault(row["h_cm"], Counter())
        for cell in row["cells"]:
            for grasp in cell["grasps"]:
                for solution in grasp["solutions"]:
                    before, after = bool(solution["contacts"]), solution["preshape_hit"]
                    entry["solutions"] += 1
                    entry["hit_to_clear"] += before and not after
                    entry["clear_to_hit"] += after and not before
    return {h: dict(v) for h, v in sorted(result.items())}


def reconcile(rows, calibration=None):
    """Totals against the published P3 numbers and, if given, per-cell counts of the P3 log."""
    by_height = reach_sets(rows)["primary", "default"]
    totals = {h: len(reachable(v)) for h, v in sorted(by_height.items())}
    result = {"totals": totals, "published": P3_TOTALS,
              "published_equal": all(totals.get(h) == n for h, n in P3_TOTALS.items())}
    if calibration:
        stored = {r["placement_cm"][1]: r["grasp_counts"] for r in map(json.loads, open(calibration))
                  if r["test"] == "T0_T2_reference" and r["placement_cm"][0] == 0}
        counts = {h: [[sum(1 for k in reachable(v) if k[:2] == (r, c)) for c in range(6)] for r in range(6)]
                  for h, v in by_height.items()}
        result["cells_equal"] = {h: counts[h] == stored[h] for h in sorted(counts)}
    return result


def report(rows, calibration=None):
    heights = Counter(r["h_cm"] for r in rows)
    if set(heights) != set(HEIGHTS_CM) or set(heights.values()) != {6}:
        raise ValueError("Incomplete reference map")
    table = reach_sets(rows)
    if any(len(v) != N_CELLS * N_GRASP_IDS for by in table.values() for v in by.values()):
        raise ValueError("Grasp domain is not 36 x 32")
    label = {key: "/".join(key) for key in table}
    return {"reconcile": reconcile(rows, calibration),
            "overlap": {label[k]: overlap(v) for k, v in table.items()},
            "breakdown": {label[k]: {axis: breakdown(v, axis) for axis in AXES} for k, v in table.items()},
            "lost_mechanisms": {label[k]: lost_mechanisms(v) for k, v in table.items()},
            "slab_attribution": {b: slab_attribution(rows, table, b) for b in BUDGETS},
            "lost_contacts": {b: lost_contacts(rows, table, b) for b in BUDGETS},
            "structure_parts": {b: structure_parts(rows, b) for b in BUDGETS},
            "chain_controls": {b: chain_control_counts(rows, b) for b in BUDGETS},
            "preshape_flips": preshape_flips(rows),
            "cpu_h": round(sum(r["cpu_s"] for r in rows) / 3600, 3)}


def write_identities(table, path):
    """One line per check, budget and grasp identity, with its class at every height."""
    import csv
    with open(path, "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["check", "budget", "row", "col", "azimuth", "level", *(f"h={h:+g}" for h in HEIGHTS_CM)])
        for (check, budget), by_height in sorted(table.items()):
            for key in sorted(by_height[0.0]):
                writer.writerow([check, budget, *key, *(by_height[h][key] for h in HEIGHTS_CM)])


def main(argv=None):
    from .geometry import run_list
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    launch = commands.add_parser("run")
    launch.add_argument("--out", type=Path, required=True)
    launch.add_argument("--workers", type=int, default=4)
    launch.add_argument("--heights", type=float, nargs="+", default=list(HEIGHTS_CM))
    show = commands.add_parser("report")
    show.add_argument("--runs", type=Path, required=True)
    show.add_argument("--out", type=Path, required=True)
    show.add_argument("--calibration", type=Path)
    args = parser.parse_args(argv)
    if args.command == "run":
        began, todo = time.monotonic(), jobs(args.heights)
        left = run_list(todo, lambda job: None, args.out, args.workers)
        print(json.dumps({"jobs": len(todo), "not_run": left, "wall_s": round(time.monotonic() - began, 1)}))
        return 0
    rows = [json.loads(line) for line in args.runs.open()]
    result = report(rows, args.calibration)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "refmap_report.json").write_text(json.dumps(result, indent=1, sort_keys=True) + "\n")
    write_identities(reach_sets(rows), args.out / "refmap_identities.csv")
    print(json.dumps(result["reconcile"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
