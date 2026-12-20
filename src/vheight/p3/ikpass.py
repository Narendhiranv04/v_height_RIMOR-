"""P3-E2 IK robustness pass: job list built from the main sweep rows (pre-declared, task log 2026-12-19).

Selection (Part A, seed 0, not ABSTAIN / INVALID_START):
  * IK_LOW: u = 0, h in {-7.5, -10, -12.5} cm;
  * IK_NOM: the nominal (0, 0) rows of the robustness-subset scenes (reference for the low heights).
Variant per row: not VERIFIED -> ``ikB4`` (P3-K1 4x budget: 63 random IK seeds, 16 kept solutions,
16 branches, seed 7 stream); VERIFIED -> ``ik11`` (IK seed 11, default budget).
``--repro N`` adds N default-sampler (seed 7) re-runs of selected rows as a reproduction control of
the current code against the main sweep's code. Main-protocol rows are never replaced.

    python -m vheight.p3.ikpass --runs RUNS --out jobs.json [--repro 24] [--estimate]
"""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

LOW_H = (-7.5, -10.0, -12.5)
VERIFIED = ("VERIFIED_CONTACT_FREE", "VERIFIED_WITH_CONTACT")
NOT_RUN = ("ABSTAIN", "INVALID_START")
IKB4 = {"ik_random_seeds": 63, "ik_limit": 16, "ik_branches": 16}
VARIANTS = {"ikB4": (7, IKB4), "ik11": (11, {}), "ik7_repro": (7, {})}
# Cost multipliers relative to the main row's CPU time (P3-K1 §4: ikB4 ~2.8x on failing cells).
COST = {"ikB4": 2.8, "ik11": 1.0, "ik7_repro": 1.0}


def group_of(row):
    """IK_LOW, IK_NOM or None for a main-sweep row."""
    if row.get("part") != "A" or row.get("seed") != 0 or row["outcome"] in NOT_RUN:
        return None
    u, h = row["placement_cm"]
    if u == 0 and h in LOW_H:
        return "IK_LOW"
    if u == 0 and h == 0 and row.get("robust"):
        return "IK_NOM"
    return None


def job_for(row, group, variant):
    ik_seed, budget = VARIANTS[variant]
    return {"scene_hash": row["scene_hash"], "placement_cm": list(row["placement_cm"]),
            "seed": row["seed"], "part": group, "variant": variant, "ik_seed": ik_seed,
            "ik": dict(budget), "ref_job_key": row["job_key"], "ref_outcome": row["outcome"],
            "ref_cpu_s": row.get("cpu_s")}


def build(rows, repro=0):
    """Jobs in a deterministic order: repro controls, then IK_LOW, then IK_NOM (by reference key)."""
    selected = sorted(((group_of(r), r) for r in rows if group_of(r)),
                      key=lambda gr: (gr[0] != "IK_LOW", gr[1]["job_key"]))
    jobs = [job_for(r, g, "ik11" if r["outcome"] in VERIFIED else "ikB4") for g, r in selected]
    # Reproduction control (run first, so a code drift is seen early): the first `repro`
    # selected rows in hash order, default sampler.
    ranked = sorted(selected, key=lambda gr: sha256(gr[1]["job_key"].encode()).hexdigest())
    return [job_for(r, g, "ik7_repro") for g, r in ranked[:repro]] + jobs


def summary(jobs):
    count = Counter((j["part"], j["variant"]) for j in jobs)
    cpu = sum((j["ref_cpu_s"] or 0) * COST[j["variant"]] for j in jobs) / 3600
    return {"jobs": len(jobs), "by_group_variant": {f"{g}/{v}": n for (g, v), n in sorted(count.items())},
            "by_placement": dict(Counter(f"{j['part']}@h={j['placement_cm'][1]:+g}" for j in jobs)),
            "estimate_cpu_h": round(cpu, 2), "cost_multipliers": COST}


def stream_rows(path, keep=("job_key", "scene_hash", "placement_cm", "seed", "part", "outcome",
                            "robust", "cpu_s")):
    with open(path) as handle:
        for line in handle:
            row = json.loads(line)
            yield {k: row.get(k) for k in keep}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--runs", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--repro", type=int, default=0)
    args = ap.parse_args(argv)
    jobs = build(stream_rows(args.runs), args.repro)
    Path(args.out).write_text(json.dumps(jobs, sort_keys=True) + "\n")
    print(json.dumps(summary(jobs), indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
