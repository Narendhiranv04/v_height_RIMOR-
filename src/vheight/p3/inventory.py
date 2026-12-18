"""P3-I1: inventory of existing 3D RIMOR scenes (read-only; local, git-ignored outputs).

All locations come from a local sources file (JSON, never committed):

  {"registry": ".../registry.jsonl",                  # R10 split registry (all partitions)
   "train_snapshot": ".../data3d.jsonl",              # snapshot the V3.4 checkpoints were trained on
   "v34_index": ".../PRIVATE_INDEX.jsonl",            # V3.4 BENCH_SHORT cohort index (root sha, cell flags)
   "v34_results": ".../results_3d.jsonl",             # sealed V3.4 3D decisions + outcomes
   "root_locator": ".../root_paths.json",             # root_id -> path (any copy; sha verified when known)
   "root_dirs": [...],                                # extra directories of <root_id>.json
   "extra_sets": [{"dataset": ..., "split": ..., "glob": ..., "k_field": ...}],
   "r11_index": ".../fresh.json"}

Usage: python -m vheight.p3.inventory build --sources S --out DIR
       python -m vheight.p3.inventory recount --out DIR        # recompute report tables from the manifest
       python -m vheight.p3.inventory costs --out DIR --p2-runs RUNS   # 21-placement cost model
"""

import argparse
from collections import Counter, defaultdict
import glob
from hashlib import sha256
import json
import math
import os
from pathlib import Path

from ..source import PROTOCOL, SOURCE_FILES

CONFIG_HASH = "8d521b1f6d23db23"
SHELF66 = {"rows": 6, "cols": 6, "pitch": 0.075, "x0": 0.42, "table_z": 0.55, "clear_height": 0.6,
           "side_walls": False, "scene": "confined", "tilts": [90.0], "grasp_at": "middle,top",
           "arm_ceiling": True, "no_overpass": True, "ceiling_margin": 0.1,
           "azimuths": [22.5 * i for i in range(16)]}
RIMOR_K_MAX = 3
EVAL_SPLITS = ("TEST_SHORT_3D", "BENCH_SHORT_3D", "BENCH_COMP_3D", "POOL_TEST_UNUSED", "DEV_EXPOSED")


def file_sha(path):
    h = sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def jsonl(path):
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def _h(obj):
    return sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def scene_hash(rec):
    """Content hash of the scene definition: objects, cells, target, goal and shelf protocol."""
    ids = rec.get("ids", {})
    return _h({
        "objects": sorted([o["id"], o["shape"], o["size"], o["height"]] for o in rec["objects"]),
        "cells": {k: list(v) for k, v in rec["initial_cells"].items()}, "target": "t0",
        "goal": list(rec["goal"]), "geometry": rec.get("geometry"),
        "robot_protocol": ids.get("robot_protocol"), "config_hash": ids.get("config_hash"),
        "source_files": rec.get("source_files")})


def layout_hash(rec):
    """Object-id-free content hash (catches renumbered copies)."""
    cells = rec["initial_cells"]
    return _h({"objects": sorted([list(cells[o["id"]]), o["shape"], o["size"], o["height"], o["id"] == "t0"]
                                 for o in rec["objects"]), "goal": list(rec["goal"]),
               "geometry": rec.get("geometry")})


def cell_key(rec):
    """Cell-level layout: occupied cells, target cell and goal; ignores shapes and dimensions."""
    cells = rec["initial_cells"]
    return _h({"occ": sorted(list(v) for k, v in cells.items() if k != "t0"),
               "t": list(cells["t0"]), "goal": list(rec["goal"])})


def compatibility(rec):
    reasons = []
    ids = rec.get("ids", {})
    if rec.get("source_files") != SOURCE_FILES:
        reasons.append("SOURCE_FILES_MISMATCH")
    if ids.get("robot_protocol") != PROTOCOL:
        reasons.append("ROBOT_PROTOCOL_MISMATCH")
    if ids.get("config_hash") != CONFIG_HASH:
        reasons.append("CONFIG_HASH_MISMATCH")
    geo = rec.get("geometry") or {}
    bad = [k for k, v in SHELF66.items() if geo.get(k) != v]
    if bad:
        reasons.append("SHELF66_GEOMETRY_MISMATCH:" + ",".join(sorted(bad)))
    cells = rec.get("initial_cells", {})
    names = [o["id"] for o in rec.get("objects", [])]
    if "t0" not in names or set(names) != set(cells):
        reasons.append("OBJECT_CELL_MISMATCH")
    occupied = [tuple(v) for v in cells.values()]
    if len(set(occupied)) != len(occupied) or any(not (0 <= r < 6 and 0 <= c < 6) for r, c in occupied):
        reasons.append("CELLS_INVALID")
    goal = tuple(rec.get("goal") or (-1, -1))
    if not (0 <= goal[0] < 6 and 0 <= goal[1] < 6):
        reasons.append("GOAL_INVALID")
    return reasons


def normk(value):
    if value is None:
        return None
    text = str(value).upper().lstrip("K")
    return "NONE" if text in ("NONE", "") else text


def k_in_scope(k):
    return k is not None and (k == "NONE" or (k.isdigit() and int(k) <= RIMOR_K_MAX))


def memberships(src):
    """Yield (dataset, split, root_id, K, label_source, category, extra) from every listed source."""
    for r in jsonl(src["registry"]):
        if r["domain"] != "3d":
            continue
        k = r["L_ref"] if r["L_ref"] is not None else r["K_legacy"]
        for track, rid in r["aliases"] or [[r["canonical_track"], r["canonical_root_id"]]]:
            yield {"dataset": "R10_REGISTRY", "split": r["partition"], "root_id": rid, "K": normk(k),
                   "label_source": "registry L_ref" if r["L_ref"] is not None else "registry K_legacy",
                   "track": track, "registry_scene_id": r["scene_id"], "exposure": r["exposure"]}
    for r in jsonl(src["train_snapshot"]):
        yield {"dataset": "V34_TRAIN_SNAPSHOT", "split": "V34SNAP_" + r["split"].upper(), "root_id": r["root_id"],
               "K": normk(r["K_legacy"]), "label_source": "snapshot K_legacy", "track": r["source"],
               "root_sha256": r["root_sha256"]}
    for r in jsonl(src["v34_index"]):
        if r["domain"] == "3d":
            yield {"dataset": "V34_BENCH_INDEX", "split": "BENCH_SHORT_3D", "root_id": r["root_id"],
                   "K": normk(r["K"]), "label_source": "V3.4 cohort raw class", "track": r.get("kind"),
                   "root_sha256": r["root_sha256"], "cell_fp_historical": r.get("cell_fp_historical")}
    for spec in src.get("extra_sets", []):
        chosen = None
        if spec.get("selected_json"):
            sel = json.load(open(spec["selected_json"]))["selected"]
            chosen = {rid for ids in sel.values() for rid in ids}
        for path in sorted(glob.glob(spec["glob"])):
            rid = Path(path).stem
            split = spec["split"] if chosen is None else spec["split"] + ("_SELECTED" if rid in chosen else "_UNSELECTED")
            yield {"dataset": spec["dataset"], "split": split, "root_id": rid, "K": None,
                   "label_source": spec.get("k_field", "root verified_K"), "track": spec["dataset"],
                   "path_hint": path}
    if src.get("r11_index"):
        for rid, v in json.load(open(src["r11_index"])).items():
            yield {"dataset": "R11_FRESH", "split": f"R11_{v['track']}_{v['split']}", "root_id": rid,
                   "K": normk(v.get("L_ref") or v.get("stratum")), "label_source": "R11 stratum/L_ref",
                   "track": v["track"]}


def locate(src):
    paths = defaultdict(set)
    for rid, p in json.load(open(src["root_locator"])).items():
        paths[rid].add(p)
    for d in src.get("root_dirs", []):
        for p in glob.glob(os.path.join(d, "*.json")):
            paths[Path(p).stem].add(p)
    return paths


def root_k(rec):
    """Label stored in the root itself; long (k45) roots carry a witness length, an upper bound."""
    k45 = rec.get("k45")
    if isinstance(k45, dict):
        order = (k45.get("witness") or {}).get("order") if isinstance(k45.get("witness"), dict) else None
        return str(len(order)) if order else None
    return normk(rec.get("verified_K"))


def category(rec):
    c = rec.get("construction") if isinstance(rec.get("construction"), dict) else {}
    kind = c.get("kind") or c.get("method") or ("k45" if "k45" in rec else "unknown")
    mech = (rec.get("spec") or {}).get("mechanism") if isinstance(rec.get("spec"), dict) else None
    return str(kind), str(mech)


def build(src, out):
    out.mkdir(parents=True, exist_ok=True)
    located = locate(src)
    results = {r["root_id"]: r for r in jsonl(src["v34_results"])}
    results_sha = file_sha(src["v34_results"])
    members = list(memberships(src))
    known_sha = defaultdict(set)
    for m in members:
        if m.get("root_sha256"):
            known_sha[m["root_id"]].add(m["root_sha256"])
    resolved, cache = {}, {}
    for rid in sorted({m["root_id"] for m in members}):
        cands = sorted(located.get(rid, ()))
        hint = [m["path_hint"] for m in members if m["root_id"] == rid and m.get("path_hint")]
        cands = sorted(set(cands) | set(hint))
        good, shas = None, {}
        for p in cands:
            if not os.path.isfile(p):
                continue
            s = file_sha(p)
            shas[p] = s
            if good is None and (not known_sha[rid] or s in known_sha[rid]):
                good = p
        resolved[rid] = {"path": good, "copies": shas,
                         "sha_conflict": len(set(shas.values())) > 1,
                         "known_sha_unmatched": bool(known_sha[rid]) and good is None and bool(shas)}
        if good:
            cache[rid] = json.load(open(good))
    scenes = {}
    for m in members:
        rid = m["root_id"]
        rec = cache.get(rid)
        key = scene_hash(rec) if rec else "unresolved:" + (m.get("registry_scene_id") or rid)
        row = scenes.setdefault(key, {"scene_hash": key, "root_ids": set(), "members": [], "rec_root": rid})
        row["root_ids"].add(rid)
        row["members"].append({k: v for k, v in m.items() if k != "path_hint"})
    rows = []
    for key, row in sorted(scenes.items()):
        rids = sorted(row["root_ids"])
        recs = {r: cache[r] for r in rids if r in cache}
        rec = recs[rids[0]] if recs else None
        if rec is None and recs:
            rec = next(iter(recs.values()))
        splits = sorted({(m["dataset"], m["split"]) for m in row["members"]})
        labels = sorted({(m["K"], m["label_source"]) for m in row["members"] if m["K"] is not None})
        own = sorted({root_k(rr) for rr in recs.values() if root_k(rr) is not None})
        if not labels:
            labels = [(k, "root verified_K / k45 witness length") for k in own]
        kset = sorted({k for k, _ in labels})
        decision = [dict(root_id=r, decision=results[r]["decision"], seq=results[r]["seq"],
                         outcome=results[r]["outcome"]) for r in rids if r in results]
        reasons = compatibility(rec) if rec else ["ROOT_JSON_NOT_FOUND"]
        k = kset[0] if len(kset) == 1 else None
        rows.append({
            "scene_hash": key, "layout_hash": layout_hash(rec) if rec else None,
            "cell_key": cell_key(rec) if rec else None,
            "root_ids": rids,
            "sources": [{"root_id": r, "path": resolved[r]["path"], "sha256": file_sha(resolved[r]["path"])}
                        for r in rids if resolved.get(r, {}).get("path")],
            "copy_sha_conflict": any(resolved.get(r, {}).get("sha_conflict") for r in rids),
            "known_sha_unmatched": any(resolved.get(r, {}).get("known_sha_unmatched") for r in rids),
            "memberships": sorted({json.dumps({"dataset": d, "split": s}) for d, s in splits}),
            "splits": sorted({s for _, s in splits}),
            "category": list(category(rec)) if rec else None,
            "K": k, "K_conflict": len(kset) > 1, "K_labels": [list(x) for x in labels],
            "root_label": own,
            "n_objects": len(rec["objects"]) if rec else None,
            "compatible": not reasons, "incompatible_reasons": reasons,
            "k_in_rimor_scope": k_in_scope(k),
            "rimor_v34_decision": decision[0] if decision else None,
            "rimor_v34_decisions_sha256": results_sha if decision else None,
            "cell_fp_historical": any(m.get("cell_fp_historical") for m in row["members"]),
        })
    flag_leakage(rows)
    with open(out / "scene_manifest.jsonl", "w") as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True) + "\n")
    meta = {"sources": {k: (file_sha(v) if isinstance(v, str) and os.path.isfile(v) else None)
                        for k, v in src.items() if isinstance(v, str)},
            "n_rows": len(rows), "n_membership_rows": len(members)}
    (out / "manifest_meta.json").write_text(json.dumps(meta, indent=1, sort_keys=True))
    return rows


def _seen(row):
    return any(s in ("V34SNAP_TRAIN", "V34SNAP_VAL") for s in row["splits"])


def flag_leakage(rows):
    """Exact / renumbered / cell-level overlap of each scene with what V3.4 trained or selected on."""
    trained = [r for r in rows if _seen(r)]
    lay = {r["layout_hash"] for r in trained if r["layout_hash"]}
    cel = {r["cell_key"] for r in trained if r["cell_key"]}
    for r in rows:
        r["in_v34_train_or_val"] = _seen(r)
        r["eval_split"] = any(s in EVAL_SPLITS or s.startswith("R11_") or s == "V34SNAP_TEST" for s in r["splits"])
        r["leak_exact_eval_in_v34_train"] = r["eval_split"] and r["in_v34_train_or_val"]
        r["leak_layout_in_v34_train"] = (not r["in_v34_train_or_val"]) and r["layout_hash"] in lay
        r["leak_cell_in_v34_train"] = (not r["in_v34_train_or_val"]) and r["cell_key"] in cel
        r["multi_split"] = len(r["splits"]) > 1


def tier(row):
    """Evaluation tier of a scene (first match wins)."""
    if not row["compatible"]:
        return "X_INCOMPATIBLE"
    if row["rimor_v34_decision"]:
        return "A0_SEALED_BENCH"
    if not row["k_in_rimor_scope"]:
        return "C_BEYOND_KMAX" if row["K"] not in (None,) else "D_UNLABELLED"
    if row["in_v34_train_or_val"]:
        return "B_V34_TRAIN_VAL"
    if row["eval_split"]:
        return "A1_HELDOUT_EVAL"
    return "D_OTHER_UNSEEN"


def recount(rows):
    """Counts used by the report; recomputed from the manifest only."""
    t = {}
    t["n_unique_scenes"] = len(rows)
    t["tier"] = Counter(tier(r) for r in rows)
    t["tier_K"] = Counter((tier(r), str(r["K"])) for r in rows)
    t["tier_nobj"] = Counter((tier(r), r["n_objects"]) for r in rows)
    t["by_split_K"] = Counter()
    t["by_split_category_K"] = Counter()
    for r in rows:
        for s in r["splits"]:
            t["by_split_K"][(s, str(r["K"]))] += 1
            t["by_split_category_K"][(s, (r["category"] or ["NA"])[0], str(r["K"]))] += 1
    t["compatible"] = Counter(r["compatible"] for r in rows)
    t["reasons"] = Counter(x.split(":")[0] for r in rows for x in r["incompatible_reasons"])
    t["decision"] = Counter((r["rimor_v34_decision"] or {}).get("decision", "MISSING") for r in rows if r["compatible"])
    t["compatible_by_K"] = Counter(str(r["K"]) for r in rows if r["compatible"])
    t["compatible_in_scope"] = sum(r["compatible"] and r["k_in_rimor_scope"] for r in rows)
    t["K_conflict"] = sum(r["K_conflict"] for r in rows)
    t["multi_split"] = Counter(tuple(r["splits"]) for r in rows if r["multi_split"])
    t["leak"] = Counter((s, r["leak_layout_in_v34_train"], r["leak_cell_in_v34_train"])
                        for r in rows for s in r["splits"] if not r["in_v34_train_or_val"])
    t["exact_eval_scene_also_in_v34_train"] = sum(r["leak_exact_eval_in_v34_train"] for r in rows)
    t["sealed_roots"] = sum(1 for r in rows if r["rimor_v34_decision"])
    t["copy_sha_conflict"] = sum(r["copy_sha_conflict"] for r in rows)
    t["known_sha_unmatched"] = sum(r["known_sha_unmatched"] for r in rows)
    t["multi_root_scenes"] = sum(len(r["root_ids"]) > 1 for r in rows)
    return t


OFFSETS_CM = [-12.5 + 2.5 * i for i in range(11)]
PLACEMENTS = sorted({(0.0, h) for h in OFFSETS_CM} | {(u, 0.0) for u in OFFSETS_CM})   # (u, h) cm; 21 unique
SCENE_SETS = {"S0_sealed": ("A0_SEALED_BENCH",),
              "S2_all_in_scope": ("A0_SEALED_BENCH", "A1_HELDOUT_EVAL", "B_V34_TRAIN_VAL", "D_OTHER_UNSEEN"),
              "S3_all_compatible": ("A0_SEALED_BENCH", "A1_HELDOUT_EVAL", "B_V34_TRAIN_VAL", "D_OTHER_UNSEEN",
                                    "C_BEYOND_KMAX", "D_UNLABELLED")}
PRIMARY = ("BENCH_SHORT_3D", "TEST_SHORT_3D", "R11_FRESH_SHORT_TEST", "R11_FRESH_SHORT_AUDIT", "R11_FRESH_LONG_TEST",
           "R11_FRESH_LONG_AUDIT", "BENCH_COMP_3D", "DEV_EXPOSED", "POOL_TEST_UNUSED", "TRAIN", "VAL",
           "R12_LONG_TRAIN", "R12_LONG_VAL")
KB_PER_ROW = 22.0          # P2-E2: 1.41 MB log + 4.5 MB witnesses over 270 rows


def primary_split(row):
    return next((s for s in PRIMARY if s in row["splits"]), sorted(row["splits"])[0])


def stratum(row):
    return primary_split(row), str(row["K"]), (row["category"] or ["NA"])[0]


def robust_subset(rows, frac=0.10, min_n=3, salt="p3-robust-v1:"):
    """Deterministic stratified subset: ceil(frac * n) per (primary split, K, category), at least min(min_n, n)."""
    groups = defaultdict(list)
    for r in rows:
        groups[stratum(r)].append(r)
    chosen = []
    for key in sorted(groups):
        g = sorted(groups[key], key=lambda r: sha256((salt + r["scene_hash"]).encode()).hexdigest())
        n = min(len(g), max(min_n, math.ceil(frac * len(g) - 1e-9)))
        chosen.extend(g[:n])
    return chosen


def cpu_by_length(p2_runs):
    """(nominal mean, off-nominal mean, off-nominal p90) CPU-s per X/Y job by decision length (P2-E2 rows)."""
    nom, off = defaultdict(list), defaultdict(list)
    for r in jsonl(p2_runs):
        (nom if tuple(r["pose"]) == (0.0, 0.0) else off)[len(r["sequence"])].append(r["cpu_s"])
    return {k: (sum(nom[k]) / len(nom[k]), sum(v) / len(v), sorted(v)[int(0.9 * (len(v) - 1))])
            for k, v in off.items()}


def fail_cost_share(p2_runs):
    """Share of off-nominal CPU spent in non-VERIFIED rows (rerun share under a union-over-IK-seeds rule)."""
    rows = [r for r in jsonl(p2_runs) if tuple(r["pose"]) != (0.0, 0.0)]
    return sum(r["cpu_s"] for r in rows if r["outcome"] != "VERIFIED") / sum(r["cpu_s"] for r in rows)


def decision_mix(rows):
    """P(decision length | K) from the sealed decisions; ABSTAIN is length None (not executed)."""
    mix = defaultdict(Counter)
    for r in rows:
        d = r["rimor_v34_decision"]
        if d:
            mix[r["K"]][None if d["decision"] == "ABSTAIN" else len(d["seq"] or [])] += 1
    return {k: {L: n / sum(c.values()) for L, n in c.items()} for k, c in mix.items()}


def length_dist(row, mix):
    d = row["rimor_v34_decision"]
    if d:
        return {None if d["decision"] == "ABSTAIN" else len(d["seq"] or []): 1.0}
    return mix.get(row["K"]) or {3: 1.0}        # K4/K5/unlabelled: worst case, a 3-move repair


def job_cost(dist, cpu, placement, variant):
    """Expected CPU-s of one (scene, placement, seed) job."""
    far = max(abs(placement[0]), abs(placement[1])) > 10.0
    col = 0 if placement == (0.0, 0.0) else 2 if (variant == "pessimistic" and far) else 1
    return sum(p * cpu[L][col] for L, p in dist.items() if L is not None)


def sweep(rows, cpu, mix, seeds, variant):
    jobs = len(rows) * len(PLACEMENTS) * seeds
    executed = sum(sum(p for L, p in length_dist(r, mix).items() if L is not None) for r in rows)
    cpu_s = sum(job_cost(length_dist(r, mix), cpu, pl, variant) for r in rows for pl in PLACEMENTS) * seeds
    return jobs, executed * len(PLACEMENTS) * seeds, cpu_s / 3600


def costs(rows, p2_runs, workers=(18, 12), ik_seeds=(3, 5), frac=0.10, min_n=3):
    cpu, mix, share = cpu_by_length(p2_runs), decision_mix(rows), fail_cost_share(p2_runs)
    table = []
    for sname, tiers in SCENE_SETS.items():
        sel = [r for r in rows if tier(r) in tiers]
        sub = robust_subset(sel, frac, min_n)
        for variant in ("central", "pessimistic"):
            a = sweep(sel, cpu, mix, 1, variant)
            b = sweep(sub, cpu, mix, 2, variant)
            for part, (jobs, executed, cpu_h), n in (("A", a, len(sel)), ("B", b, len(sub)),
                                                     ("A+B", tuple(x + y for x, y in zip(a, b)), len(sel))):
                table.append({
                    "scenes": sname, "part": part, "variant": variant, "n_scenes": n,
                    "inference_needed": sum(1 for r in sel if not r["rimor_v34_decision"]),
                    "jobs": jobs, "executed_jobs_expected": round(executed), "cpu_h": round(cpu_h, 1),
                    **{f"wall_h_{w}w": round(cpu_h / w, 1) for w in workers},
                    **{f"cpu_h_ik{k}_expected": round(cpu_h * (1 + (k - 1) * share), 1) for k in ik_seeds},
                    **{f"cpu_h_ik{k}_upper": round(cpu_h * k, 1) for k in ik_seeds},
                    "storage_gb": round(executed * KB_PER_ROW / 1e6, 2)})
    strata = Counter(stratum(r) for r in rows if tier(r) in SCENE_SETS["S3_all_compatible"])
    return {"placements_cm": PLACEMENTS, "cpu_by_length": cpu, "decision_mix": mix,
            "fail_cost_share": share, "n_strata_S3": len(strata), "table": table}


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("build"); a.add_argument("--sources", required=True); a.add_argument("--out", required=True)
    a = sp.add_parser("recount"); a.add_argument("--out", required=True)
    a = sp.add_parser("costs"); a.add_argument("--out", required=True); a.add_argument("--p2-runs", required=True)
    args = ap.parse_args()
    out = Path(args.out)
    if args.cmd == "build":
        build(json.load(open(args.sources)), out)
    rows = jsonl(out / "scene_manifest.jsonl")
    if args.cmd == "costs":
        print(json.dumps(costs(rows, args.p2_runs), indent=1, default=str))
        return
    for k, v in recount(rows).items():
        if isinstance(v, Counter):
            print(k)
            for kk, vv in sorted(v.items(), key=str):
                print("  ", kk, vv)
        else:
            print(k, v)


if __name__ == "__main__":
    main()
