"""P2-A1 shared loaders (no MuJoCo). Paths come from arguments; nothing is hard-coded."""

from collections import defaultdict
import json
from pathlib import Path

T0, T1, T2, T3, T4, T5 = ("T0_start", "T1_empty_target", "T2_static_reach", "T3_direct",
                          "T4_teacher", "T5_candidate_matrix")
CLASSES = ("VERIFIED", "DOMAIN_EXHAUSTED", "UNKNOWN", "INVALID_START", "NOT_RUN")


def pose_key(pose):
    return tuple(round(float(v), 4) for v in pose)


def load_pilot(directory, light=True):
    """Rows by root id. light=True drops bulky fields not needed for counting."""
    rows = defaultdict(list)
    for path in sorted(Path(directory).glob("*_pose*_seed*.jsonl")):
        with path.open() as handle:
            for line in handle:
                row = json.loads(line)
                row["pose"] = pose_key(row["pose"])
                row["_shard"] = path.name
                if light:
                    for key in ("all_grasps", "contact_audit", "labels"):
                        if key in row and key != "labels":
                            row.pop(key)
                rows[row["root_id"]].append(row)
    return rows


def labels(manifest_path):
    manifest = json.loads(Path(manifest_path).read_text())
    out = {}
    for stratum, entries in manifest["pilot"].items():
        for index, entry in enumerate(entries):
            out[entry["root_id"]] = f"{'K' if stratum != 'NONE' else ''}{stratum}-{chr(97 + index)}"
    return out


def lengths(frozen):
    return {rid: {c["candidate"]: len(c["sequence"]) for c in root["candidates"]}
            for rid, root in frozen.items()}


def show(pose):
    return "(" + ", ".join(f"{round(v * 100):+d}" for v in pose) + ")"
