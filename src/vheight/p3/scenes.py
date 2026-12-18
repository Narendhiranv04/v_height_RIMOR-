"""P3-E1 scene index: one row per compatible scene, with tier, stratum and robustness-subset flag.

The index is built from the P3-I1 manifest (git-ignored) and is the only scene list the sweep reads.
It also stages the root JSON files (verified against the manifest SHA-256) into a run directory.

    python -m vheight.p3.scenes index --manifest M --out DIR [--stage-roots]
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil

from .inventory import jsonl, primary_split, robust_subset, tier

# Sweep order (P3 design): sealed → held-out → train/val → K4/K5 → other unseen → unlabelled.
TIER_ORDER = ("A0_SEALED_BENCH", "A1_HELDOUT_EVAL", "B_V34_TRAIN_VAL", "C_BEYOND_KMAX",
              "D_OTHER_UNSEEN", "D_UNLABELLED")


def file_sha(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def scene_row(row, robust):
    decision = row["rimor_v34_decision"]
    source = next((s for s in row["sources"] if decision and s["root_id"] == decision["root_id"]),
                  row["sources"][0])
    return {
        "scene_hash": row["scene_hash"], "root_id": source["root_id"],
        "root_sha256": source["sha256"], "tier": tier(row),
        "tier_rank": TIER_ORDER.index(tier(row)), "split": primary_split(row),
        "K": None if row["K"] is None else str(row["K"]),
        "category": (row["category"] or ["NA"])[0], "n_objects": row["n_objects"],
        "robust": robust, "sealed": decision,
    }


def build_index(manifest_rows):
    rows = [r for r in manifest_rows if r["compatible"] and tier(r) in TIER_ORDER]
    robust = {r["scene_hash"] for r in robust_subset(rows)}
    index = [scene_row(r, r["scene_hash"] in robust) for r in rows]
    index.sort(key=lambda s: (s["tier_rank"], s["scene_hash"]))
    return index, {r["scene_hash"]: r["sources"] for r in rows}


def stage_roots(index, sources, out):
    """Copy each scene's root JSON to out/roots/<root_id>.json after a SHA-256 check."""
    target = out / "roots"
    target.mkdir(parents=True, exist_ok=True)
    for scene in index:
        src = next(s for s in sources[scene["scene_hash"]] if s["root_id"] == scene["root_id"])
        dest = target / (scene["root_id"] + ".json")
        if not dest.exists() or file_sha(dest) != scene["root_sha256"]:
            if file_sha(src["path"]) != scene["root_sha256"]:
                raise ValueError("Root SHA-256 differs from manifest")
            shutil.copyfile(src["path"], dest)
    return len(index)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("index")
    a.add_argument("--manifest", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--stage-roots", action="store_true")
    args = ap.parse_args()
    index, sources = build_index(jsonl(args.manifest))
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "scenes.jsonl").open("w") as handle:
        for scene in index:
            handle.write(json.dumps(scene, sort_keys=True) + "\n")
    staged = stage_roots(index, sources, args.out) if args.stage_roots else 0
    print(json.dumps({"scenes": len(index), "robust": sum(s["robust"] for s in index),
                      "staged": staged, "sha256": file_sha(args.out / "scenes.jsonl")}))


if __name__ == "__main__":
    main()
