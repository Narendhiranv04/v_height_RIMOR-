"""Calibration of the motion layer and of the height region. No method runs here.

    python -m vheight.hp.calibrate ik --roots DIR --panel P --out ik.json
        batched IK against the source sampler at budgets 12/4 and 63/16
"""

import argparse
import json
from pathlib import Path
import time

from . import heights

BUDGETS = {"12/4": {"ik_seed": 7, "ik_random_seeds": 12, "ik_limit": 4, "ik_branches": 4},
           "63/16": {"ik_seed": 7, "ik_random_seeds": 63, "ik_limit": 16, "ik_branches": 16}}


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


def development_views(panel, roots, count):
    """Query views of the first ``count`` repair scenes of the earlier held-out tier, spread over
    decision lengths, in the frozen panel order."""
    from ..hv.bank import query_view
    rows = sorted((r for r in read_jsonl(panel) if r["tier"].startswith("A1") and r["L"] >= 1),
                  key=lambda r: (r["stratum_rank"], r["L"]))
    return [query_view(json.loads((Path(roots) / (r["root_id"] + ".json")).read_text())) for r in rows[:count]]


# ------------------------------------------------------------------------------------------ IK


def source_ik(env, grasps):
    """{budget: {grasp id: [q, ...]}} of the source sampler, from one trace of the larger budget.

    ``trace_starts`` and ``kept_starts`` are the tested mirrors of ``ik_candidates``.
    """
    from ..hv import geometry
    found = {key: {} for key in BUDGETS}
    for gid, grasp in grasps.items():
        rows = geometry.trace_starts(env, grasp["position"], grasp["R"], 63, 7)
        for key, budget in BUDGETS.items():
            kept, _ = geometry.kept_starts(rows, budget, env.q_ready)
            found[key][gid] = [rows[k]["q"] for k in kept]
    return found


def source_ik_cpu(env, grasps, budget):
    """CPU seconds of the source's own ``ik_candidates`` over all grasps."""
    from ..hv import geometry
    geometry.use_budget(env, budget)
    began = time.process_time()
    for grasp in grasps.values():
        env.ik_candidates(grasp["position"], grasp["R"], env.q_ready)
    return time.process_time() - began


def compare_ik(views, levels, randoms=(12, 30, 63, 126), objects=3):
    from .motion import Motion
    rows = []
    for scene, view in enumerate(views):
        for h in levels:
            layer = Motion(view, h)
            for name in [o["id"] for o in view["objects"]][:objects]:
                grasps = layer.grasps(name)
                source = source_ik(layer.env, grasps)
                row = {"scene": scene, "h": h, "object": name, "source": {}, "batched": {}}
                for key, found in source.items():
                    row["source"][key] = {g: len(q) for g, q in found.items() if q}
                for n in randoms:
                    layer.n_random = n
                    began = time.process_time()
                    ours = layer._solve(grasps)
                    row["batched"][n] = {"cpu_s": time.process_time() - began,
                                         "found": {g: len(q) for g, q in ours.items() if q}}
                if name == "t0":
                    row["source_cpu_s"] = {"12/4": source_ik_cpu(layer.env, grasps, BUDGETS["12/4"])}
                    if h == levels[scene % len(levels)]:
                        row["source_cpu_s"]["63/16"] = source_ik_cpu(layer.env, grasps, BUDGETS["63/16"])
                rows.append(row)
    return rows


def summarise_ik(rows):
    result = {"objects": len(rows), "pairs": 32 * len(rows)}
    for key in BUDGETS:
        cpu = [r["source_cpu_s"][key] for r in rows if key in r.get("source_cpu_s", {})]
        result["source " + key] = {"pairs": sum(len(r["source"][key]) for r in rows),
                                   "solutions": sum(sum(r["source"][key].values()) for r in rows),
                                   "cpu_s_per_object": sum(cpu) / len(cpu), "timed": len(cpu)}
    for n in rows[0]["batched"]:
        entry = {"cpu_s_per_object": sum(r["batched"][n]["cpu_s"] for r in rows) / len(rows),
                 "pairs": sum(len(r["batched"][n]["found"]) for r in rows),
                 "solutions": sum(sum(r["batched"][n]["found"].values()) for r in rows)}
        for key in BUDGETS:
            both = sum(len(set(r["source"][key]) & set(r["batched"][n]["found"])) for r in rows)
            entry[f"recall {key}"] = both / result["source " + key]["pairs"]
            entry[f"extra {key}"] = entry["pairs"] - both
        result[f"batched {n}"] = entry
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("part", choices=("ik",))
    ap.add_argument("--roots", required=True)
    ap.add_argument("--panel", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--scenes", type=int, default=6)
    ap.add_argument("--heights", type=float, nargs="+", default=[0.425, heights.NOMINAL, 0.675])
    args = ap.parse_args(argv)
    views = development_views(args.panel, args.roots, args.scenes)
    rows = compare_ik(views, args.heights)
    result = summarise_ik(rows)
    Path(args.out).write_text(json.dumps({"summary": result, "rows": rows}, indent=1))
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
