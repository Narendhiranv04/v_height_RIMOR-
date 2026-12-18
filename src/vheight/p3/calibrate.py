"""P3-E1 placement calibration at the 21 sweep placements (host only; MuJoCo).

T0_ref: q_ref static validity with the P1 reference cylinder (checks.calibrate semantics).
T2: empty-shelf reach map with the reference cylinder (checks.calibrate semantics).
T0_scene: teacher.check_start on real scenes chosen at quantiles of the tallest-object height,
because the planner's virtual arm ceiling (floor + tallest object + 0.10 m) depends on it.

    python -m vheight.p3.calibrate --scenes S --roots DIR --out OUT.jsonl [--workers 4] [--n-scenes 9]
           [--resume EARLIER.jsonl ...]   (append; rows already present are not recomputed)
"""

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
from pathlib import Path
import time

from .inventory import PLACEMENTS


def placement_m(placement_cm):
    return (round(placement_cm[0] / 100, 6), round(placement_cm[1] / 100, 6))


def tallest(root):
    return max(obj["height"] for obj in root["objects"])


def pick_scenes(scenes, roots, n):
    """Scenes at n evenly spaced quantiles of the tallest-object height (min and max included)."""
    rows = []
    for scene in scenes:
        root = json.loads((Path(roots) / (scene["root_id"] + ".json")).read_text())
        rows.append((tallest(root), scene["scene_hash"], scene["root_id"]))
    rows.sort()
    picks = sorted({round(i * (len(rows) - 1) / (n - 1)) for i in range(n)})
    return [rows[i] for i in picks]


def reference_job(placement_cm):
    import numpy as np
    from ..checks import REFERENCE_OBJECT
    from ..scene_adapter import build_at

    start = time.monotonic()
    env = build_at([REFERENCE_OBJECT], {"ref": (0, 0)}, placement_m(placement_cm))
    hits = env._static_hits(env.q_ready)
    reach = env.reach_map()
    return {"test": "T0_T2_reference", "placement_cm": list(placement_cm),
            "static_hits": hits, "start": "INVALID_START" if hits else "VALID",
            "reachable_cells": int(np.count_nonzero(reach)), "grasp_counts": reach.tolist(),
            "min_grasps_per_cell": int(reach.min()), "total_grasps": int(reach.sum()),
            "arm_ceiling_pos": env.static_ck.m.geom("arm_ceiling").pos.tolist(),
            "reference": REFERENCE_OBJECT, "wall_s": time.monotonic() - start}


def scene_job(args):
    placement_cm, tall, scene_hash, root_path = args
    from ..p2.teacher import build_env, check_start

    start = time.monotonic()
    root = json.loads(Path(root_path).read_text())
    env = build_env(root, placement_m(placement_cm))
    result = check_start(root, env)
    return {"test": "T0_scene", "placement_cm": list(placement_cm), "scene_hash": scene_hash,
            "tallest_m": tall, "n_objects": len(root["objects"]), **result,
            "wall_s": time.monotonic() - start}


def done_keys(path):
    keys = set()
    for name in (path, Path(str(path) + ".tmp")):
        if Path(name).exists():
            for line in open(name):
                if line.endswith("\n"):
                    row = json.loads(line)
                    keys.add((row["test"], tuple(row["placement_cm"]), row.get("scene_hash")))
    return keys


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--scenes", required=True)
    ap.add_argument("--roots", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--n-scenes", type=int, default=9)
    ap.add_argument("--resume", type=Path, nargs="*", default=(),
                    help="earlier (partial) outputs whose rows are kept and not recomputed")
    args = ap.parse_args()
    scenes = [json.loads(line) for line in open(args.scenes)]
    picks = pick_scenes(scenes, args.roots, args.n_scenes)
    done = set().union(*(done_keys(p) for p in args.resume)) if args.resume else set()
    refs = [p for p in PLACEMENTS if ("T0_T2_reference", p, None) not in done]
    jobs = [(p, t, h, str(Path(args.roots) / (r + ".json"))) for p in PLACEMENTS for t, h, r in picks
            if ("T0_scene", p, h) not in done]
    with ProcessPoolExecutor(args.workers) as pool, args.out.open("a") as handle:
        futures = [pool.submit(reference_job, p) for p in refs]
        futures += [pool.submit(scene_job, j) for j in jobs]
        for future in as_completed(futures):
            handle.write(json.dumps(future.result(), sort_keys=True) + "\n")
            handle.flush()
    print(json.dumps({"reference": len(refs), "scene_checks": len(jobs), "kept": len(done)}))


if __name__ == "__main__":
    main()
