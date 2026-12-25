"""Calibration of the motion layer and of the height region. No method runs here.

    python -m vheight.hp.calibrate ik --roots DIR --panel P --out ik.json
        batched IK against the source sampler at budgets 12/4 and 63/16
    python -m vheight.hp.calibrate region --roots DIR --panel P --direction up --out up.jsonl
        reference pose and isolated target, from 0.55 m outwards until two heights in a row give nothing
    python -m vheight.hp.calibrate table --rows up.jsonl down.jsonl --out region.csv
"""

import argparse
import csv
import json
from pathlib import Path
import random
import statistics
import time

from . import heights, mounts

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


# -------------------------------------------------------------------------------- height region

STEP, FINE = 0.025, 0.005
# Target radius and height: median, smallest and largest the generator can draw.
SIZES = {"typical": (0.018, 0.137), "smallest": (0.016, 0.12), "largest": (0.020, 0.16)}
TALLEST = 0.168          # median height of the tallest object in the earlier scenes: sets the arm ceiling
N_PAIRS = 60


def pairs(count=N_PAIRS, seed=20261224):
    """Start and goal cells the generator can draw (start rows 1-5, columns 1-4; goal rows 1-5)."""
    every = [((r, c), (a, b)) for r in range(1, 6) for c in range(1, 5)
             for a in range(1, 6) for b in range(6) if (a, b) != (r, c)]
    return random.Random(seed).sample(every, count)


def lone_view(size, cell, goal):
    radius, height = SIZES[size]
    return {"ids": {"root_id": "isolated"}, "goal": list(goal), "initial_cells": {"t0": list(cell)},
            "objects": [{"id": "t0", "shape": "cylinder", "size": radius, "height": height, "color": "green"}]}


def picks(layer, count=True, name="t0"):
    """Grasps with a solution, with approach and lift, and whether one is reached from ``q_ref``.

    ``count=False`` stops at the first complete pick and leaves the counts out.
    """
    from ..scene_adapter import S
    from .motion import Failure
    env, reached, ready = layer.env, [], False
    env._focus(name)
    grasps, solved, q0 = layer.grasps(name), layer.solutions(name), env.q_now()
    for gid, branches in solved.items():
        grasp, good = grasps[gid], False
        at, axis = grasp["position"], grasp["approach"]
        env._check_width = grasp["open_width"]
        try:
            for q in branches:
                try:
                    back = layer._chain("approach", q, at, [at - axis * S.PRE_DIST], grasp)
                    layer._chain("lift", q, at, [at + [0, 0, S.CARRY_LIFT]], grasp)
                    good = True
                    if ready:
                        break
                    layer._free(q0, back[-1], 0)
                    ready = True
                    break
                except Failure:
                    continue
        finally:
            env._check_width = None
        if good:
            reached.append(grasp["azimuth_deg"])
        if ready and not count:
            return {"pick": True}
    return {"ik_grasps": sum(map(bool, solved.values())), "grasps": len(reached),
            "azimuths": len(set(reached)), "pick": ready}


def structure(h):
    """What the shelf means physically at elevation h (metres), for the present mount."""
    dz = h - heights.NOMINAL
    if mounts.current() == mounts.FLOOR:
        return {"board_underside_m": round(h - 0.03, 4), "cabinet_below_floor_m": 0.0,
                "front_step_top_m": 0.08, "front_step_gap_m": 0.0}
    return {"board_underside_m": round(h - 0.03, 4), "cabinet_below_floor_m": round(max(0.0, -dz), 4),
            "front_step_top_m": round(0.08 + dz, 4), "front_step_gap_m": round(max(0.0, dz), 4)}


def measure(h, views, sizes, with_pairs=True, relaxed=False):
    """One row per height: reference pose, structure, and the isolated target for every size."""
    from ..hv.geometry import virtual_ceiling_of
    from .motion import Motion
    began, row = time.process_time(), {"h": h, "structure": structure(h), "sizes": {}}
    with virtual_ceiling_of(TALLEST):
        empty = Motion(lone_view("typical", (5, 0), (5, 1)), h, ceiling_relaxed=relaxed, allow_untested=True)
    row["q_ref_static_hits"] = empty.start["static_hits"]
    starts = [Motion(v, h, ceiling_relaxed=relaxed, allow_untested=True).start for v in views]
    row["scenes_valid"], row["scenes"] = sum(s["outcome"] == "VERIFIED" for s in starts), len(starts)
    wanted = pairs()
    for size in sizes:
        cells, done = {}, {}
        for r in range(6):
            for c in range(6):
                goal = (5, 5) if (r, c) != (5, 5) else (5, 4)
                with virtual_ceiling_of(TALLEST):
                    layer = Motion(lone_view(size, (r, c), goal), h, ceiling_relaxed=relaxed, free_iters=1000,
                                   allow_untested=True)
                cells[f"{r},{c}"] = picks(layer, count=size == "typical")
                if size == "typical" and with_pairs:
                    for k, (start, end) in enumerate(wanted):
                        if start == (r, c):
                            plan, _ = layer.plan("t0", end)
                            done[k] = plan is not None
        row["sizes"][size] = {"cells": cells, "pairs": [done.get(k) for k in range(len(wanted))]
                              if done else None}
    row.update(cpu_s=time.process_time() - began, mount=mounts.current(), ceiling_relaxed=relaxed)
    return row


def works(row):
    return not row["q_ref_static_hits"] and any(
        c["pick"] for size in row["sizes"].values() for c in size["cells"].values())


def outward(direction, limit):
    """0.55 m, then 25 mm steps up or down to ``limit``."""
    sign, k = (1 if direction == "up" else -1), 0
    while sign * (round(heights.NOMINAL + sign * k * STEP, 4) - limit) <= 1e-9:
        yield round(heights.NOMINAL + sign * k * STEP, 4)
        k += 1


def sweep(levels, views, out, stop_early, all_sizes_every=4, relaxed=False):
    nothing = 0
    with Path(out).open("a") as handle:
        for k, h in enumerate(levels):
            row = measure(h, views, list(SIZES) if k % all_sizes_every == 0 else ["typical"], relaxed=relaxed)
            handle.write(json.dumps(row) + "\n")
            handle.flush()
            print(json.dumps(flat(row)), flush=True)
            nothing = 0 if works(row) else nothing + 1
            if stop_early and nothing == 2:
                break


def flat(row):
    """Table row without any identifier."""
    out = {"h_m": row["h"], **row["structure"], "q_ref_hits": "+".join(row["q_ref_static_hits"]) or "none",
           "dev_scenes_valid": f"{row['scenes_valid']}/{row['scenes']}"}
    for size in SIZES:
        cells = row["sizes"].get(size, {}).get("cells")
        values = list(cells.values()) if cells else []
        out[f"{size}_cells"] = sum(c["pick"] for c in values) if cells else ""
        if size == "typical" and cells:
            out["typical_median_azimuths"] = statistics.median(c["azimuths"] for c in values)
            for r in range(6):
                out[f"typical_row{r}"] = sum(cells[f"{r},{c}"]["pick"] for c in range(6))
            done = row["sizes"][size]["pairs"]
            out["pairs_solved"] = f"{sum(map(bool, done))}/{len(done)}" if done else ""
    return out


def write_table(paths, out):
    rows = {row["h"]: flat(row) for path in paths for row in read_jsonl(path)}
    rows = [rows[h] for h in sorted(rows)]
    with Path(out).open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("part", choices=("ik", "region", "table"))
    ap.add_argument("--roots")
    ap.add_argument("--panel")
    ap.add_argument("--rows", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--scenes", type=int, default=6)
    ap.add_argument("--heights", type=float, nargs="+")
    ap.add_argument("--direction", choices=("up", "down"))
    ap.add_argument("--mount", choices=mounts.MOUNTS, default=mounts.LEGACY)
    ap.add_argument("--ceiling-relaxed", action="store_true")
    args = ap.parse_args(argv)
    if args.part == "table":
        write_table(args.rows, args.out)
        return
    mounts.select(args.mount)
    views = development_views(args.panel, args.roots, args.scenes)
    if args.part == "region":
        limit = heights.PLAUSIBLE[args.direction == "up"] if args.direction else None
        sweep(args.heights or outward(args.direction, limit), views, args.out, not args.heights,
              relaxed=args.ceiling_relaxed)
        return
    rows = compare_ik(views, args.heights or [0.425, heights.NOMINAL, 0.675])
    result = summarise_ik(rows)
    Path(args.out).write_text(json.dumps({"summary": result, "rows": rows}, indent=1))
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
