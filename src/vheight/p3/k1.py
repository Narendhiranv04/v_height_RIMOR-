"""P3-K1 IK-seed falsification: instance selection and the frozen job plan. No MuJoCo.

Instances come from the P2 pilot exactly as P2-A1 defined them: for every frozen gate (c)
pair, a candidate VERIFIED at the good pose under all three RRT seeds and absent from V at
the bad pose (so UNKNOWN under all three seeds there). Each instance contributes a failing
cell (root, bad pose, candidate) and a matched control cell (root, good pose, candidate).
"""

from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path

from ..ik import DEFAULT
from .. import ik as ikmod
from ..p2.gate import gate_statistics
from ..p2.protocol import canonical
from ..p2.run import MANIFEST_SHA

RRT_SEED = 0
# Named IK sampler configurations. "ik7" is the pinned source behaviour (reproduction check).
CONFIGS = {
    "ik7": dict(DEFAULT),
    "ik11": {**DEFAULT, "ik_seed": 11},
    "ik23": {**DEFAULT, "ik_seed": 23},
    "ik101": {**DEFAULT, "ik_seed": 101},
    "ik1009": {**DEFAULT, "ik_seed": 1009},
    # 4x IK budget: 4x the 17 seeds (seed 7 stream, so a superset of the default seeds),
    # 4x the kept solutions and 4x the branches tried per grasp.
    "ikB4": {"ik_seed": 7, "ik_random_seeds": 63, "ik_limit": 16, "ik_branches": 16},
}
ALT_SEEDS = ("ik11", "ik23", "ik101", "ik1009")
RIMOR_CONFIGS = ("ik11", "ik23")
EXPECTED = {"examples": 439, "c_pairs": 113, "c_roots": 9, "rimor_rows": 270}


def pose_key(pose):
    return tuple(round(float(v), 4) for v in pose)


def ptype(p, q):
    lateral, height = p[0] != q[0], p[1] != q[1]
    return "diagonal" if lateral and height else "lateral" if lateral else "height"


def labels(manifest):
    return {entry["root_id"]: f"{'K' if stratum != 'NONE' else ''}{stratum}-{chr(97 + index)}"
            for stratum, entries in manifest["pilot"].items() for index, entry in enumerate(entries)}


def lengths(frozen):
    return {rid: {c["candidate"]: len(c["sequence"]) for c in root["candidates"]}
            for rid, root in frozen.items()}


def load_pilot(directory, keep=("T1_empty_target", "T4_teacher", "T5_candidate_matrix")):
    rows = defaultdict(list)
    for path in sorted(Path(directory).glob("*_pose*_seed*.jsonl")):
        with path.open() as handle:
            for line in handle:
                row = json.loads(line)
                if row["test"] not in keep:
                    continue
                row["pose"] = pose_key(row["pose"])
                for bulky in ("contact_audit", "labels") if row["test"] != "T4_teacher" else ():
                    row.pop(bulky, None)
                rows[row["root_id"]].append(row)
    return rows


def examples(rows, frozen, label):
    """P2-A1 analyze.py selection, reproduced (all-seed-stable (c) instances)."""
    base = gate_statistics(rows, lengths(frozen))
    found = []
    for rid, stats in base["roots"].items():
        seen, single = set(), stats["single_seed"]
        for item in stats["criteria"]["c"]:
            p, q = (pose_key(x) for x in item["poses"])
            if frozenset((p, q)) in seen:
                continue
            seen.add(frozenset((p, q)))
            for good, bad in ((p, q), (q, p)):
                for c in sorted(stats["v"][good] - stats["v"][bad]):
                    if all(c in single[good][s] for s in (0, 1, 2)):
                        found.append({"root_id": rid, "label": label[rid], "candidate": c,
                                      "verified_at": list(good), "failing_at": list(bad),
                                      "pair_type": ptype(good, bad)})
    found.sort(key=lambda e: (e["root_id"], e["verified_at"], e["failing_at"], e["candidate"]))
    return base, found


def cells(found, frozen):
    """Unique failing and control cells, each with the instances that reference it."""
    sequences = {rid: {c["candidate"]: c["sequence"] for c in root["candidates"]}
                 for rid, root in frozen.items()}
    out = {}
    for index, e in enumerate(found):
        for side, pose in (("failing", e["failing_at"]), ("control", e["verified_at"])):
            key = (side, e["root_id"], tuple(pose), e["candidate"])
            cell = out.setdefault(key, {
                "side": side, "root_id": e["root_id"], "label": e["label"], "pose": list(pose),
                "candidate": e["candidate"], "sequence": sequences[e["root_id"]][e["candidate"]],
                "K": len(sequences[e["root_id"]][e["candidate"]]), "instances": []})
            cell["instances"].append(index)
    return sorted(out.values(), key=lambda c: (c["side"], c["root_id"], c["pose"], c["candidate"]))


def cell_id(cell):
    return sha256(canonical([cell["side"], cell["root_id"], cell["pose"], cell["candidate"]])
                  .encode()).hexdigest()[:16]


def rimor_failures(runs_path):
    rows = [json.loads(line) for line in Path(runs_path).read_text().splitlines() if line.strip()]
    if len(rows) != EXPECTED["rimor_rows"]:
        raise ValueError("Unexpected T6 row count")
    return rows, [r for r in rows if r["outcome"] != "VERIFIED"]


def order_key(job):
    return sha256(("p3k1:" + job["job_id"]).encode()).hexdigest()


def plan(pilot, manifest_path, rimor_runs):
    if sha256(Path(manifest_path).read_bytes()).hexdigest() != MANIFEST_SHA:
        raise ValueError("Not the frozen P2 manifest")
    manifest = json.loads(Path(manifest_path).read_text())
    frozen = json.loads((Path(pilot) / "candidates.json").read_text())
    label = labels(manifest)
    rows = load_pilot(pilot)
    base, found = examples(rows, frozen, label)
    c_pairs = sum(len({frozenset(map(pose_key, i["poses"])) for i in r["criteria"]["c"]})
                  for r in base["roots"].values())
    observed = {"examples": len(found), "c_pairs": c_pairs, "c_roots": base["root_counts"]["c"]}
    if any(observed[k] != EXPECTED[k] for k in observed):
        raise ValueError(f"Selection does not reproduce P2-A1: {observed}")
    selected = cells(found, frozen)
    recorded = {(r["root_id"], r["pose"], r["seed"], r["candidate"]): r
                for rid in rows for r in rows[rid] if r["test"] == "T5_candidate_matrix"}
    for cell in selected:
        cell["cell_id"] = cell_id(cell)
        cell["recorded"] = {str(seed): {k: recorded[cell["root_id"], tuple(cell["pose"]), seed,
                                                     cell["candidate"]].get(k)
                                        for k in ("outcome", "failed_step", "witnesses", "reason")}
                            for seed in (0, 1, 2)}
        want = "VERIFIED" if cell["side"] == "control" else "UNKNOWN"
        if any(cell["recorded"][s]["outcome"] != want for s in "012"):
            raise ValueError("Selected cell is not stable under the recorded RRT seeds")
    _, failures = rimor_failures(rimor_runs)
    jobs = []
    for name in ("ik7", *ALT_SEEDS):
        for cell in selected:
            jobs.append({"job_id": f"T5:{cell['cell_id']}:{name}", "kind": "T5", "config": name,
                         "ik": CONFIGS[name], "cell_id": cell["cell_id"], "rrt_seed": RRT_SEED})
    for name in RIMOR_CONFIGS:
        for row in failures:
            rid = f"T6:{row['root_id'][-12:]}:{row['pose'][0]:+.2f}:{row['pose'][1]:+.2f}:{row['seed']}"
            jobs.append({"job_id": f"{rid}:{name}", "kind": "T6", "config": name, "ik": CONFIGS[name],
                         "root_id": row["root_id"], "pose": row["pose"], "rrt_seed": row["seed"],
                         "recorded": {k: row[k] for k in ("xy_status", "outcome")}})
    tiers = [sorted(jobs, key=order_key)]
    budget = [{"job_id": f"T5:{c['cell_id']}:ikB4", "kind": "T5", "config": "ikB4",
               "ik": CONFIGS["ikB4"], "cell_id": c["cell_id"], "rrt_seed": RRT_SEED}
              for c in selected]
    tiers.append(sorted(budget, key=lambda j: (0 if j["job_id"].split(":")[1] in
                                                {c["cell_id"] for c in selected if c["side"] == "failing"}
                                                else 1, order_key(j))))
    for job in tiers[0] + tiers[1]:
        ikmod.validate(job["ik"])
    return {"observed": observed, "examples": found, "cells": selected,
            "jobs": tiers[0] + tiers[1], "tier_sizes": [len(t) for t in tiers],
            "configs": CONFIGS, "rrt_seed": RRT_SEED}


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--rimor-runs", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = plan(args.pilot, args.manifest, args.rimor_runs)
    result["inputs"] = {"candidates_sha256": sha256((args.pilot / "candidates.json").read_bytes()).hexdigest(),
                        "manifest_sha256": sha256(args.manifest.read_bytes()).hexdigest(),
                        "rimor_runs_sha256": sha256(args.rimor_runs.read_bytes()).hexdigest()}
    args.out.write_text(canonical(result) + "\n")
    sides = defaultdict(int)
    for cell in result["cells"]:
        sides[cell["side"]] += 1
    print(json.dumps({**result["observed"], "cells": dict(sides), "tiers": result["tier_sizes"],
                      "sha256": sha256(args.out.read_bytes()).hexdigest()}))


if __name__ == "__main__":
    main()
