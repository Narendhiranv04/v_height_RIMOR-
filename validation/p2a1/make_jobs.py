"""Build the P2-A1 job list from analysis.json (deterministic selections; see analyze.py).

python3 validation/p2a1/make_jobs.py analysis.json jobs.json
"""

import json
import sys

NEW_SEEDS = (3, 4, 5, 6, 7)
BUDGET_X = 20000          # supplementary: 4x the frozen RRT_ITERS (5000), seed 0, check 3 cells only


def main(src, dst):
    a = json.load(open(src))
    jobs = []
    for i, e in enumerate(a["selection_check2"]):
        for side in ("verified_at", "failing_at"):
            jobs.append({"job_id": f"c2-{i}-{side}", "check": 2, "kind": "seq", "root_id": e["root_id"],
                         "label": e["label"], "pose": e[side], "sequence": e["sequence"], "seed": 0,
                         "candidate": e["candidate"], "side": side})
    cells = a["selection_check2"] + a["selection_check3_extra"]
    for i, e in enumerate(cells):
        for s in NEW_SEEDS:
            jobs.append({"job_id": f"c3-{i}-s{s}", "check": 3, "kind": "seq", "root_id": e["root_id"],
                         "label": e["label"], "pose": e["failing_at"], "sequence": e["sequence"], "seed": s,
                         "candidate": e["candidate"]})
        jobs.append({"job_id": f"c3b-{i}", "check": "3b", "kind": "seq", "root_id": e["root_id"],
                     "label": e["label"], "pose": e["failing_at"], "sequence": e["sequence"], "seed": 0,
                     "candidate": e["candidate"], "rrt_iters": BUDGET_X})
    for i, d in enumerate(a["selection_check5"]):
        for s in (0, 1, 2):
            jobs.append({"job_id": f"c5-{i}-s{s}", "check": 5, "kind": "d1", "root_id": d["root_id"],
                         "label": d["label"], "pose": d["pose"], "object": d["object"], "source": d["source"],
                         "dest": d["dest"], "seed": s})
    for i, r in enumerate(a["selection_check6"]):
        jobs.append({"job_id": f"c6-{i}", "check": 6, "kind": "xy", "root_id": r["root_id"], "label": r["label"],
                     "pose": r["pose"], "sequence": r["sequence"], "seed": r["seed"]})
    json.dump(jobs, open(dst, "w"), indent=1)
    print(len(jobs), "jobs")


if __name__ == "__main__":
    main(*sys.argv[1:])
