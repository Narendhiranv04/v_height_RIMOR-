"""Compare P2-A1 independent executions with the recorded rows.

python3 validation/p2a1/summarize.py analysis.json results.jsonl PILOT_DIR D1_DIR RIMOR_RUNS > summary.json
"""

from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import T5, load_pilot, pose_key, show  # noqa: E402

IK_LIKE = ("GRASP_POSE_OUT_OF_REACH", "OUT_OF_REACH", "IK_BRANCH_JUMP", "STRUCTURE_HIT", "OBJECT_HIT",
           "CARRY_OVERLAP", "GOAL_OCCUPIED")


def reason_classes(step):
    """Coarse reason classes using the harness's own reason table (imported lazily)."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
    from vheight.p2.diag_isolation import reason_class
    return Counter(reason_class(t) for t in (step.get("raw_grasp_reasons") or step.get("grasp_reasons") or {}).values())


def main(analysis, results, pilot, d1, rimor):
    a = json.load(open(analysis))
    res = {r["job_id"]: r for r in map(json.loads, open(results))}
    rows = load_pilot(pilot)
    index = {(r["root_id"], r["pose"], r["seed"], r["test"], r["candidate"]): r for v in rows.values() for r in v}
    out = {}

    # check 2
    c2 = []
    for i, e in enumerate(a["selection_check2"]):
        for side in ("verified_at", "failing_at"):
            r = res[f"c2-{i}-{side}"]["result"]
            rec = e["recorded"][f"{side}|0"]
            c2.append({"label": e["label"], "pair_type": e["pair_type"], "side": side, "pose": show(e[side]),
                       "candidate": e["candidate"][:8], "K": len(e["sequence"]),
                       "recorded": rec["outcome"], "observed": r["outcome"],
                       "outcome_match": rec["outcome"] == r["outcome"],
                       "witness_match": rec["witnesses"] == r["witnesses"],
                       "failed_step_match": rec["failed_step"] == r.get("failed_step"),
                       "n_witness": len(r["witnesses"])})
    out["check2"] = c2

    # check 3
    cells = a["selection_check2"] + a["selection_check3_extra"]
    c3 = []
    for i, e in enumerate(cells):
        seeds = {s: res[f"c3-{i}-s{s}"]["result"]["outcome"] for s in range(3, 8)}
        budget = res[f"c3b-{i}"]["result"]
        rec0 = index[e["root_id"], tuple(e["failing_at"]), 0, T5, e["candidate"]]
        step = rec0["steps"][-1] if rec0.get("steps") else {}
        cls = reason_classes(step)
        # failing step per new seed
        fsteps = {s: res[f"c3-{i}-s{s}"]["result"].get("failed_step") for s in range(3, 8)}
        c3.append({"label": e["label"], "pair_type": e["pair_type"], "q": show(e["failing_at"]),
                   "p": show(e["verified_at"]), "candidate": e["candidate"][:8], "K": len(e["sequence"]),
                   "seed0_failed_step": rec0.get("failed_step"), "seed0_reason": (rec0.get("reason") or "")[:60],
                   "seed0_reason_classes": dict(cls),
                   "new_seed_outcomes": seeds, "new_seed_failed_steps": fsteps,
                   "flipped": sum(v == "VERIFIED" for v in seeds.values()),
                   "budget4x_seed0": budget["outcome"], "budget4x_failed_step": budget.get("failed_step")})
    out["check3"] = c3
    out["check3_flips_runs"] = sum(c["flipped"] for c in c3)
    out["check3_flips_cells"] = sum(c["flipped"] > 0 for c in c3)
    out["check3_budget_flips"] = sum(c["budget4x_seed0"] == "VERIFIED" for c in c3)

    # check 5
    c5 = []
    for i, d in enumerate(a["selection_check5"]):
        for s in (0, 1, 2):
            r = res[f"c5-{i}-s{s}"]["result"]
            rec = next(x for x in d["recorded"] if x["seed"] == s)
            c5.append({"label": d["label"], "pose": show(d["pose"]), "verdict": d["verdict"], "seed": s,
                       "ceiling_lowered": d["ceiling_lowered_in_isolation"],
                       "recorded": rec["outcome"], "observed": r["outcome"],
                       "outcome_match": rec["outcome"] == r["outcome"],
                       "witness_match": rec["witnesses"] == r["witnesses"]})
    out["check5"] = c5

    # check 6
    rim = {(r["root_id"], tuple(r["pose"]), r["seed"]): r for r in map(json.loads, open(rimor))}
    c6 = []
    for i, sel in enumerate(a["selection_check6"]):
        r = res[f"c6-{i}"]["result"]
        rec = rim[sel["root_id"], tuple(sel["pose"]), sel["seed"]]
        recw = rec["x"]["witnesses"] + rec["y"]["witnesses"]
        c6.append({"label": sel["label"], "pose": show(sel["pose"]), "seed": sel["seed"],
                   "recorded": rec["xy_status"], "observed": r["xy_status"],
                   "status_match": rec["xy_status"] == r["xy_status"],
                   "witness_match": recw == r["witnesses"], "n_witness": len(recw)})
    out["check6"] = c6
    out["walls"] = {"max_s": max(r["wall_s"] for r in res.values()), "n_jobs": len(res),
                    "admin_wall": sum(r["result"].get("reason") == "ADMIN_WALL" for r in res.values())}
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:])
