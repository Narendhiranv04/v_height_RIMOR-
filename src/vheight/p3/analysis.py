"""P3-E2 analysis of the RIMOR V3.4 placement sweep (pure Python, no MuJoCo, no NumPy).

Stage 1 (host, streams the large run log once):
    python -m vheight.p3.analysis slim --runs RUNS.jsonl --out slim.jsonl
Stage 2 (machine-readable tables, one JSON + one CSV per table):
    python -m vheight.p3.analysis tables --slim slim.jsonl --scenes scenes.jsonl --out TABLES
           [--ik-slim ik_slim.jsonl] [--boot 2000]
Stage 3 (report blocks rendered from the tables; the check reconciles the report with them):
    python -m vheight.p3.analysis render --tables TABLES [--out blocks.md]
    python -m vheight.p3.analysis check-report --tables TABLES --report REPORT.md

Conventions. VERIFIED = VERIFIED_CONTACT_FREE or VERIFIED_WITH_CONTACT. Every non-VERIFIED row of an
executed decision is a failure of RIMOR's sequence under this protocol, never a proof that the
task is infeasible; UNKNOWN is never infeasible. Tiers are never pooled in a success number.
"""

import argparse
from collections import Counter, defaultdict
import csv
import io
import json
from math import comb, sqrt
from operator import itemgetter
from pathlib import Path
import random
import re
import statistics

TIERS = (  # (key, label, training exposure)
    ("A0_SEALED_BENCH", "A0 sealed benchmark", "held-out (sealed V3.4 benchmark)"),
    ("A1_HELDOUT_EVAL", "A1 held-out TEST_SHORT+R11", "held-out"),
    ("B_V34_TRAIN_VAL", "B train/val", "SEEN in V3.4 training/selection"),
    ("C_BEYOND_KMAX", "C K4/K5", "outside RIMOR's K<=3 design; not in V3.4 training"),
    ("D_OTHER_UNSEEN", "D other", "unseen (unselected export roots)"),
    ("D_UNLABELLED", "D' unlabelled", "unseen; no verified class"),
)
TIER_LABEL = {k: label for k, label, _ in TIERS}
H_VALUES = (-12.5, -10.0, -7.5, -5.0, -2.5, 0.0, 2.5, 5.0, 7.5, 10.0, 12.5)
H_AXIS = tuple((0.0, h) for h in H_VALUES)
U_AXIS = tuple((u, 0.0) for u in H_VALUES)
NOMINAL = (0.0, 0.0)
PLACEMENTS = tuple(dict.fromkeys(H_AXIS + U_AXIS))  # 21 unique, h axis first
VERIFIED = ("VERIFIED_CONTACT_FREE", "VERIFIED_WITH_CONTACT")
CLASSES = ("VERIFIED_CONTACT_FREE", "VERIFIED_WITH_CONTACT", "X_FAIL", "Y_FAIL", "UNKNOWN",
           "INVALID_START", "ABSTAIN")
NOT_EXECUTED = ("ABSTAIN", "INVALID_START")
# Coarse groups of the runner's per-grasp rejection classes.
COARSE = {"grasp_pose_unreachable": "ik_reach", "hover_unreachable": "ik_reach",
          "chain_out_of_reach": "ik_reach", "ik_branch_jump": "ik_reach",
          "arm_ceiling": "ceiling", "object_collision": "collision", "other_static": "collision",
          "floor_board": "collision", "self_collision": "collision",
          "neighbour_overlap": "placement", "goal_occupied": "placement",
          "no_sideways_route": "route", "rrt_no_route": "route", "other": "other"}
COARSE_ORDER = ("ik_reach", "ceiling", "collision", "placement", "route", "other")

# ------------------------------------------------------------------------------- stage 1: slim


def pkey(placement):
    u, h = (round(float(v), 4) for v in placement)
    return (u + 0.0, h + 0.0)


def pname(placement):
    u, h = placement
    return f"u{u:+g}_h{h:+g}"


def failure_info(row):
    """(side, phase, step, reason, category) of a failed executed row, else None."""
    out = row["outcome"]
    if out not in ("X_FAIL", "Y_FAIL"):
        return None
    detail = row["x_fail"] if out == "X_FAIL" else row["y_fail"]
    reason = detail.get("reason") or ""
    phase = detail.get("phase") or ""
    side = "x" if out == "X_FAIL" else "y"
    step = detail.get("step") if side == "x" else "target"
    if side == "x" and phase == "connector":
        step = "connector"
    if reason == "no feasible side grasp":
        query = failing_query(row, side, step)
        blocked = Counter()
        for name, count in (query or {}).get("blocked", {}).items():
            blocked[COARSE.get(name, "other")] += count
        top = max(COARSE_ORDER, key=lambda c: (blocked[c], -COARSE_ORDER.index(c))) if blocked else "other"
        category = f"no_grasp:{top}"
    elif reason.startswith("GRASP_FAILED"):
        category = "grasp_lost"
    elif reason == "CONNECTOR_NO_PLAN":
        category = "connector_no_plan"
    elif "EXECUTION_NOT_VERIFIED" in reason:
        category = "execution_not_verified"
    else:
        category = "other"
    reason_kind = re.sub(r":.*", "", reason)
    return {"side": side, "phase": phase, "step": str(step), "reason": reason_kind,
            "category": category, "evidence": detail.get("evidence")}


def failing_query(row, side, step):
    for query in row.get("grasps") or []:
        if query["phase"] == side and str(query["step"]) == str(step) and not query.get("ok"):
            return query
    return None


def slim(row):
    """The fields every table needs (the full rimor_xy record stays on the host)."""
    decision = row.get("decision")
    length = None if decision == "ABSTAIN" else (0 if decision == "NOOP" else len(row.get("seq") or []))
    grasps = [{k: q.get(k) for k in ("phase", "step", "tried", "feasible", "blocked", "ok",
                                      "status", "azimuth")} for q in row.get("grasps") or []]
    return {"job_key": row["job_key"], "scene_hash": row["scene_hash"], "tier": row["tier"],
            "split": row.get("split"), "K": row.get("K"), "category": row.get("category"),
            "n_objects": row.get("n_objects"), "robust": row.get("robust"), "part": row.get("part"),
            "placement": list(pkey(row["placement_cm"])), "seed": row.get("seed"),
            "ik_seed": row.get("ik_seed"), "ik": row.get("ik") or {}, "variant": row.get("variant"),
            "ref_job_key": row.get("ref_job_key"), "ik_record": (row.get("xy") or {}).get("ik"),
            "decision": decision, "decision_source": row.get("decision_source"), "L": length,
            "outcome": row["outcome"], "unknown_reason": row.get("unknown_reason"),
            "x_bit": row.get("x_bit"), "y_bit": row.get("y_bit"), "v34_outcome": row.get("v34_outcome"),
            "failure": failure_info(row), "grasps": grasps,
            "max_penetration_mm": row.get("max_penetration_mm"), "cpu_s": row.get("cpu_s")}

# ------------------------------------------------------------------------------- statistics


def wilson(k, n, z=1.959963984540054):
    if n == 0:
        return (None, None)
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (max(0.0, centre - half), min(1.0, centre + half))


def mcnemar_exact(b, c):
    """Two-sided exact McNemar p (binomial on the discordant pairs, p = 0.5)."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def percentile(sorted_values, q):
    if not sorted_values:
        return None
    pos = (len(sorted_values) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(sorted_values) - 1)
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (pos - lo)


def cluster_bootstrap(vectors, reference=None, boot=2000, seed=0):
    """Scene-level bootstrap of per-scene 0/1 (or count) vectors that share the scene index.
    Returns {name: (lo, hi)} for the mean of each vector and, if `reference` names a vector,
    for each vector's difference to it. Each scene contributes all its values (cluster)."""
    names = list(vectors)
    n = len(vectors[names[0]]) if names else 0
    if n == 0:
        return {}, {}
    rng = random.Random(seed)
    means = {k: [] for k in names}
    diffs = {k: [] for k in names}
    population = range(n)
    for _ in range(boot):
        pick = itemgetter(*rng.choices(population, k=n))
        sums = {k: (sum(pick(v)) if n > 1 else pick(v)) for k, v in vectors.items()}
        for k in names:
            means[k].append(sums[k] / n)
            if reference is not None:
                diffs[k].append((sums[k] - sums[reference]) / n)
    ci = {k: (percentile(sorted(v), 0.025), percentile(sorted(v), 0.975)) for k, v in means.items()}
    dci = ({k: (percentile(sorted(v), 0.025), percentile(sorted(v), 0.975)) for k, v in diffs.items()}
           if reference is not None else {})
    return ci, dci


def fleiss_kappa(table):
    """Fleiss' kappa for subjects x categories count rows with the same number of raters."""
    rows = [r for r in table if sum(r) > 1]
    if not rows:
        return None
    m = sum(rows[0])
    n = len(rows)
    p_j = [sum(r[j] for r in rows) / (n * m) for j in range(len(rows[0]))]
    p_i = [(sum(x * x for x in r) - m) / (m * (m - 1)) for r in rows]
    p_bar, p_e = sum(p_i) / n, sum(p * p for p in p_j)
    return None if p_e == 1 else (p_bar - p_e) / (1 - p_e)


def r4(x):
    return None if x is None else round(x, 4)

# ------------------------------------------------------------------------------- table builders


def is_ver(outcome):
    return outcome in VERIFIED


def main_rows(rows):
    """Part A seed-0 rows, keyed (scene, placement); asserts one row per key."""
    out = {}
    for row in rows:
        if row["part"] == "A" and row["seed"] == 0:
            key = (row["scene_hash"], tuple(row["placement"]))
            if key in out:
                raise ValueError(f"Duplicate main row {key}")
            out[key] = row
    return out


def scene_table(main):
    """scene_hash -> {placement: row}."""
    scenes = defaultdict(dict)
    for (scene, placement), row in main.items():
        scenes[scene][placement] = row
    return scenes


def tier_scenes(scenes, tier):
    return sorted(s for s, by in scenes.items() if by[NOMINAL]["tier"] == tier)


def outcome_counts(scenes):
    out = []
    for tier, label, exposure in TIERS:
        members = tier_scenes(scenes, tier)
        for placement in PLACEMENTS:
            counts = Counter(scenes[s][placement]["outcome"] for s in members)
            n = len(members)
            row = {"tier": tier, "tier_label": label, "exposure": exposure, "u_cm": placement[0],
                   "h_cm": placement[1], "n_scenes": n}
            for cls in CLASSES:
                row[cls] = counts.get(cls, 0)
                row[f"{cls}_pct"] = r4(100 * counts.get(cls, 0) / n) if n else None
            out.append(row)
    return out


def success_curves(scenes, boot, seed):
    """Per tier, axis and placement: VERIFIED and contact-free rates, both denominators."""
    out = []
    for t_index, (tier, label, exposure) in enumerate(TIERS):
        members = tier_scenes(scenes, tier)
        executed = [s for s in members if scenes[s][NOMINAL]["outcome"] not in NOT_EXECUTED]
        for denom, pool in (("all_scenes", members), ("non_abstain", executed)):
            vec_v = {pname(p): [int(is_ver(scenes[s][p]["outcome"])) for s in pool] for p in PLACEMENTS}
            vec_c = {pname(p): [int(scenes[s][p]["outcome"] == "VERIFIED_CONTACT_FREE") for s in pool]
                     for p in PLACEMENTS}
            ci_v, d_v = cluster_bootstrap(vec_v, pname(NOMINAL), boot, seed + 2 * t_index)
            ci_c, d_c = cluster_bootstrap(vec_c, pname(NOMINAL), boot, seed + 2 * t_index + 1)
            n = len(pool)
            for axis, placements in (("h", H_AXIS), ("u", U_AXIS)):
                for p in placements:
                    k_v, k_c = sum(vec_v[pname(p)]), sum(vec_c[pname(p)])
                    row = {"tier": tier, "tier_label": label, "exposure": exposure,
                           "denominator": denom, "axis": axis, "u_cm": p[0], "h_cm": p[1], "n": n,
                           "verified": k_v, "verified_rate": r4(k_v / n) if n else None,
                           "contact_free": k_c, "contact_free_rate": r4(k_c / n) if n else None}
                    for name, k, ci, dci in (("verified", k_v, ci_v, d_v), ("contact_free", k_c, ci_c, d_c)):
                        lo, hi = wilson(k, n)
                        row[f"{name}_wilson_lo"], row[f"{name}_wilson_hi"] = r4(lo), r4(hi)
                        blo, bhi = ci.get(pname(p), (None, None))
                        row[f"{name}_boot_lo"], row[f"{name}_boot_hi"] = r4(blo), r4(bhi)
                        dlo, dhi = dci.get(pname(p), (None, None))
                        row[f"{name}_diff_boot_lo"], row[f"{name}_diff_boot_hi"] = r4(dlo), r4(dhi)
                    out.append(row)
    return out


def strata_curves(scenes, field):
    """Executed (non-ABSTAIN) VERIFIED rate per tier x stratum (K or decision length L) x placement."""
    out = []
    for tier, label, _ in TIERS:
        members = [s for s in tier_scenes(scenes, tier)
                   if scenes[s][NOMINAL]["outcome"] not in NOT_EXECUTED]
        groups = defaultdict(list)
        for s in members:
            groups[str(scenes[s][NOMINAL][field])].append(s)
        for stratum in sorted(groups):
            pool = groups[stratum]
            for axis, placements in (("h", H_AXIS), ("u", U_AXIS)):
                for p in placements:
                    k = sum(is_ver(scenes[s][p]["outcome"]) for s in pool)
                    c = sum(scenes[s][p]["outcome"] == "VERIFIED_CONTACT_FREE" for s in pool)
                    lo, hi = wilson(k, len(pool))
                    out.append({"tier": tier, "tier_label": label, field: stratum, "axis": axis,
                                "u_cm": p[0], "h_cm": p[1], "n": len(pool), "verified": k,
                                "verified_rate": r4(k / len(pool)), "wilson_lo": r4(lo),
                                "wilson_hi": r4(hi), "contact_free": c})
    return out


def paired_vs_nominal(scenes):
    """Executed scenes: VERIFIED at nominal vs at each placement (McNemar exact)."""
    out = []
    for tier, label, _ in TIERS:
        members = [s for s in tier_scenes(scenes, tier)
                   if scenes[s][NOMINAL]["outcome"] not in NOT_EXECUTED]
        for p in PLACEMENTS:
            if p == NOMINAL:
                continue
            pairs = Counter((is_ver(scenes[s][NOMINAL]["outcome"]), is_ver(scenes[s][p]["outcome"]))
                            for s in members)
            b, c = pairs[(True, False)], pairs[(False, True)]
            class_change = sum(scenes[s][NOMINAL]["outcome"] != scenes[s][p]["outcome"] for s in members)
            out.append({"tier": tier, "tier_label": label, "u_cm": p[0], "h_cm": p[1],
                        "n": len(members), "both_verified": pairs[(True, True)],
                        "success_to_fail": b, "fail_to_success": c, "both_fail": pairs[(False, False)],
                        "net_change": c - b, "mcnemar_p": float(f"{mcnemar_exact(b, c):.4g}"),
                        "outcome_class_changed": class_change})
    return out


def half_axis_monotone(seq):
    """seq[0] at nominal, then outward. Monotone = no success after a failure further out."""
    failed = False
    for ok in seq:
        if not ok and not failed:
            failed = True
        elif ok and failed:
            return False
    return True


def sensitivity(scenes):
    """Per scene: placements whose VERIFIED status differs from nominal; monotonicity per half-axis."""
    halves = {"h_neg": [(0.0, h) for h in (0.0, -2.5, -5.0, -7.5, -10.0, -12.5)],
              "h_pos": [(0.0, h) for h in (0.0, 2.5, 5.0, 7.5, 10.0, 12.5)],
              "u_neg": [(u, 0.0) for u in (0.0, -2.5, -5.0, -7.5, -10.0, -12.5)],
              "u_pos": [(u, 0.0) for u in (0.0, 2.5, 5.0, 7.5, 10.0, 12.5)]}
    summary, hist = [], []
    for tier, label, _ in TIERS:
        members = [s for s in tier_scenes(scenes, tier)
                   if scenes[s][NOMINAL]["outcome"] not in NOT_EXECUTED]
        changes, mono, h_changes, u_changes = Counter(), Counter(), 0, 0
        any_change = all_mono = 0
        for s in members:
            nominal = is_ver(scenes[s][NOMINAL]["outcome"])
            diff_h = sum(is_ver(scenes[s][p]["outcome"]) != nominal for p in H_AXIS if p != NOMINAL)
            diff_u = sum(is_ver(scenes[s][p]["outcome"]) != nominal for p in U_AXIS if p != NOMINAL)
            changes[diff_h + diff_u] += 1
            any_change += (diff_h + diff_u) > 0
            h_changes += diff_h > 0
            u_changes += diff_u > 0
            flags = {name: half_axis_monotone([is_ver(scenes[s][p]["outcome"]) for p in seq])
                     for name, seq in halves.items()}
            for name, ok in flags.items():
                mono[name] += ok
            all_mono += all(flags.values())
        n = len(members)
        summary.append({"tier": tier, "tier_label": label, "n": n,
                        "any_change": any_change, "any_change_rate": r4(any_change / n) if n else None,
                        "any_change_h_axis": h_changes, "any_change_u_axis": u_changes,
                        "mean_changed_placements": r4(sum(k * v for k, v in changes.items()) / n) if n else None,
                        **{f"monotone_{k}": v for k, v in sorted(mono.items())},
                        "monotone_all_half_axes": all_mono})
        for k in range(21):
            hist.append({"tier": tier, "tier_label": label, "changed_placements": k,
                         "scenes": changes.get(k, 0)})
    return summary, hist


def nominal_reference(scenes, scene_index):
    """A0 at (0, 0), seed 0, against the sealed V3.4 labels (V3.4 rule: Y failure first)."""
    rows, agree = [], Counter()
    for s in tier_scenes(scenes, "A0_SEALED_BENCH"):
        row = scenes[s][NOMINAL]
        sealed = (scene_index.get(s) or {}).get("sealed") or {}
        label = sealed.get("outcome")
        ours = ("ABSTAIN" if row["outcome"] == "ABSTAIN" else
                "NOOP" if row["decision"] == "NOOP" else row.get("v34_outcome"))
        agree[(row["decision"], label, ours)] += 1
    for (decision, label, ours), n in sorted(agree.items(), key=lambda kv: tuple(map(str, kv[0]))):
        rows.append({"decision": decision, "sealed_label": label, "ours_v34_rule": ours, "n": n,
                     "agree": label == ours})
    # NOOP rows carry no sealed verdict; report their executed outcome separately.
    noop = Counter(scenes[s][NOMINAL]["outcome"] for s in tier_scenes(scenes, "A0_SEALED_BENCH")
                   if scenes[s][NOMINAL]["decision"] == "NOOP")
    return rows, [{"decision": "NOOP", "outcome": k, "n": v} for k, v in sorted(noop.items())]


def failure_tables(scenes):
    """Failure category and phase per tier x placement (executed failures only)."""
    cats, phases = [], []
    for tier, label, _ in TIERS:
        members = tier_scenes(scenes, tier)
        for p in PLACEMENTS:
            fails = [scenes[s][p]["failure"] for s in members if scenes[s][p]["failure"]]
            for (side, cat), n in sorted(Counter((f["side"], f["category"]) for f in fails).items()):
                cats.append({"tier": tier, "tier_label": label, "u_cm": p[0], "h_cm": p[1],
                             "side": side, "category": cat, "n": n, "failures": len(fails)})
            for (side, step), n in sorted(Counter((f["side"], f["step"]) for f in fails).items()):
                phases.append({"tier": tier, "tier_label": label, "u_cm": p[0], "h_cm": p[1],
                               "side": side, "step": step, "n": n, "failures": len(fails)})
    return cats, phases


def failure_by_placement(scenes):
    """All tiers, Part A: failure category x placement (diagnostic, not a success number)."""
    out = []
    for p in PLACEMENTS:
        fails = [by[p]["failure"] for by in scenes.values() if by[p]["failure"]]
        counts = Counter(f"{f['side'].upper()}:{f['category']}" for f in fails)
        out.append({"u_cm": p[0], "h_cm": p[1], "failures": len(fails), **dict(sorted(counts.items()))})
    return out


def grasp_tables(scenes):
    """All tiers, Part A, executed queries: rejection classes and executed azimuths per placement."""
    feas, azim = [], []
    for p in PLACEMENTS:
        queries = [q for by in scenes.values() for q in by[p]["grasps"]]
        blocked = Counter()
        for q in queries:
            for name, n in (q.get("blocked") or {}).items():
                blocked[name] += n
        tried = sum(q.get("tried") or 0 for q in queries)
        none = sum(1 for q in queries if not q.get("feasible"))
        row = {"u_cm": p[0], "h_cm": p[1], "queries": len(queries), "grasps_tried": tried,
               "mean_tried_per_query": r4(tried / len(queries)) if queries else None,
               "queries_without_feasible_grasp": none,
               "no_feasible_rate": r4(none / len(queries)) if queries else None}
        for coarse in COARSE_ORDER:
            row[f"blocked_{coarse}"] = sum(n for name, n in blocked.items() if COARSE.get(name, "other") == coarse)
        row["blocked_total"] = sum(blocked.values())
        feas.append(row)
        az = Counter(q["azimuth"] for q in queries if q.get("ok") and q.get("azimuth") is not None)
        for a, n in sorted(az.items()):
            azim.append({"u_cm": p[0], "h_cm": p[1], "azimuth_deg": a, "executed_grasps": n})
    return feas, azim


def seed_robustness(rows, boot, seed):
    """Robustness subset: seeds 0 (Part A), 1 and 2 (Part B) per placement."""
    by = defaultdict(dict)
    for row in rows:
        if row["robust"] and row["part"] in ("A", "B") and row["ik_seed"] == 7:
            by[(row["scene_hash"], tuple(row["placement"]))][row["seed"]] = row
    scenes = sorted({s for s, _ in by})
    executed = [s for s in scenes if by[(s, NOMINAL)][0]["outcome"] not in NOT_EXECUTED]
    tier_of = {s: by[(s, NOMINAL)][0]["tier"] for s in scenes}
    out, by_tier = [], []
    vec = {}
    for p in PLACEMENTS:
        sets = [by[(s, p)] for s in executed]
        if any(sorted(x) != [0, 1, 2] for x in sets):
            raise ValueError(f"Robustness subset incomplete at {p}")
        ver = [[is_ver(x[k]["outcome"]) for k in (0, 1, 2)] for x in sets]
        cls = [[x[k]["outcome"] for k in (0, 1, 2)] for x in sets]
        n = len(sets)
        vec[pname(p)] = [sum(v) for v in ver]
        kappa = fleiss_kappa([[sum(v), 3 - sum(v)] for v in ver])
        row = {"u_cm": p[0], "h_cm": p[1], "n": n,
               "seed0_verified": sum(v[0] for v in ver), "seed1_verified": sum(v[1] for v in ver),
               "seed2_verified": sum(v[2] for v in ver),
               "any_seed_verified": sum(any(v) for v in ver),
               "majority_verified": sum(sum(v) >= 2 for v in ver),
               "all_seeds_verified": sum(all(v) for v in ver),
               "verified_agree_all3": sum(len(set(v)) == 1 for v in ver),
               "class_agree_all3": sum(len(set(c)) == 1 for c in cls),
               "seed0_equals_majority": sum(v[0] == (sum(v) >= 2) for v in ver),
               "fleiss_kappa_verified": r4(kappa)}
        row["verified_agree_rate"] = r4(row["verified_agree_all3"] / n)
        out.append(row)
        for tier, label, _ in TIERS:
            idx = [i for i, s in enumerate(executed) if tier_of[s] == tier]
            if idx:
                by_tier.append({"tier": tier, "tier_label": label, "u_cm": p[0], "h_cm": p[1],
                                "n": len(idx), "verified_agree_all3": sum(len(set(ver[i])) == 1 for i in idx),
                                "seed0_verified": sum(ver[i][0] for i in idx),
                                "majority_verified": sum(sum(ver[i]) >= 2 for i in idx)})
    # Pooled 3-seed rate with scene-cluster bootstrap (each scene contributes its 3 seeds).
    ci, dci = cluster_bootstrap(vec, pname(NOMINAL), boot, seed + 101)
    for row in out:
        name = pname((row["u_cm"], row["h_cm"]))
        n = row["n"]
        k = sum(vec[name])
        row["pooled3_verified_rate"] = r4(k / (3 * n))
        lo, hi = ci[name]
        row["pooled3_boot_lo"], row["pooled3_boot_hi"] = r4(lo / 3), r4(hi / 3)
        dlo, dhi = dci[name]
        row["pooled3_diff_boot_lo"], row["pooled3_diff_boot_hi"] = r4(dlo / 3), r4(dhi / 3)
        nominal = next(r for r in out if (r["u_cm"], r["h_cm"]) == NOMINAL)
        for tag in ("seed0", "majority", "any_seed"):
            row[f"{tag}_delta_vs_nominal"] = row[f"{tag}_verified"] - nominal[f"{tag}_verified"]
    tiers = Counter(tier_of[s] for s in executed)
    meta = {"scenes": len(scenes), "executed_scenes": len(executed),
            "executed_by_tier": dict(sorted(tiers.items()))}
    return out, by_tier, meta


def ik_pass(main, ik_rows):
    """IK robustness pass vs the main rows. Main-protocol numbers are never replaced."""
    ref = {row["job_key"]: row for row in main.values()}
    groups = defaultdict(Counter)
    repro = Counter()
    missing_ik = 0
    for row in ik_rows:
        base = ref[row["ref_job_key"]]
        if not row.get("ik_record"):
            missing_ik += 1
        if row["variant"] == "ik7_repro":
            repro[(base["outcome"] == row["outcome"])] += 1
            continue
        p = tuple(row["placement"])
        keys = [(row["part"], base["tier"]), (row["part"], "ALL")]
        if row["part"] == "IK_LOW" and base.get("robust"):
            keys.append(("IK_LOW_ROBUST", "ALL"))  # same scenes as IK_NOM: like-for-like reference
        for part, tier in keys:
            g = groups[(part, tier, p)]
            if row["variant"] == "ik11":
                g["default_verified"] += 1
                g["ik11_rerun"] += 1
                g["ik11_still_verified"] += is_ver(row["outcome"])
                g["verified_unstable"] += not is_ver(row["outcome"])
                g["ik11_unknown"] += row["outcome"] == "UNKNOWN"
            else:
                g["default_not_verified"] += 1
                g["ikB4_rerun"] += 1
                g["verified_ikB4_only"] += is_ver(row["outcome"])
                g["ikB4_unknown"] += row["outcome"] == "UNKNOWN"
                g[f"default_{base['outcome']}"] += 1
                if is_ver(row["outcome"]):
                    g[f"ikB4_flip_from_{base['outcome']}"] += 1
    out = []
    order = {t: i for i, (t, _, _) in enumerate(TIERS)}
    for (part, tier, p), g in sorted(groups.items(),
                                    key=lambda kv: (kv[0][0], order.get(kv[0][1], 99), kv[0][2])):
        n = g["default_verified"] + g["default_not_verified"]
        flip_lo, flip_hi = wilson(g["verified_ikB4_only"], g["ikB4_rerun"])
        uns_lo, uns_hi = wilson(g["verified_unstable"], g["ik11_rerun"])
        out.append({"group": part, "tier": tier, "tier_label": TIER_LABEL.get(tier, "all tiers"),
                    "u_cm": p[0], "h_cm": p[1], "executed": n,
                    "verified_default": g["default_verified"],
                    "verified_default_rate": r4(g["default_verified"] / n) if n else None,
                    "verified_ikB4_only": g["verified_ikB4_only"],
                    "ikB4_flip_rate": r4(g["verified_ikB4_only"] / g["ikB4_rerun"]) if g["ikB4_rerun"] else None,
                    "ikB4_flip_wilson_lo": r4(flip_lo), "ikB4_flip_wilson_hi": r4(flip_hi),
                    "verified_unstable": g["verified_unstable"],
                    "unstable_rate": r4(g["verified_unstable"] / g["ik11_rerun"]) if g["ik11_rerun"] else None,
                    "unstable_wilson_lo": r4(uns_lo), "unstable_wilson_hi": r4(uns_hi),
                    "verified_union": g["default_verified"] + g["verified_ikB4_only"],
                    "verified_stable": g["default_verified"] - g["verified_unstable"],
                    **{k: v for k, v in sorted(g.items()) if k.startswith(("ikB4_flip_from", "ikB4_unknown",
                                                                          "ik11_unknown", "default_X",
                                                                          "default_Y", "default_UNK"))}})
    meta = {"rows": len(ik_rows), "repro_same_outcome": repro[True], "repro_total": sum(repro.values()),
            "rows_without_ik_record": missing_ik}
    return out, meta


def runtime_tables(rows):
    """CPU-s per executed job (Part A and B, default IK) by placement, decision length and objects."""
    def stats(values):
        values = sorted(values)
        return {"jobs": len(values), "cpu_s_mean": r4(statistics.fmean(values)) if values else None,
                "cpu_s_median": r4(percentile(values, 0.5)), "cpu_s_p90": r4(percentile(values, 0.9)),
                "cpu_s_max": r4(values[-1]) if values else None, "cpu_h_total": r4(sum(values) / 3600)}
    executed = [r for r in rows if r["part"] in ("A", "B") and r["outcome"] not in NOT_EXECUTED]
    by_p, by_l, by_n, by_k = defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list)
    for r in executed:
        by_p[tuple(r["placement"])].append(r["cpu_s"] or 0)
        by_l[r["L"]].append(r["cpu_s"] or 0)
        by_n[r["n_objects"]].append(r["cpu_s"] or 0)
        by_k[str(r["K"])].append(r["cpu_s"] or 0)
    return ([{"u_cm": p[0], "h_cm": p[1], **stats(by_p[p])} for p in PLACEMENTS],
            [{"L": k, **stats(v)} for k, v in sorted(by_l.items())],
            [{"n_objects": k, **stats(v)} for k, v in sorted(by_n.items())],
            [{"K": k, **stats(v)} for k, v in sorted(by_k.items())])


def tier_overview(scenes):
    out = []
    for tier, label, exposure in TIERS:
        members = tier_scenes(scenes, tier)
        decisions = Counter(scenes[s][NOMINAL]["decision"] for s in members)
        lengths = Counter(scenes[s][NOMINAL]["L"] for s in members if scenes[s][NOMINAL]["L"] is not None)
        out.append({"tier": tier, "tier_label": label, "exposure": exposure, "scenes": len(members),
                    "abstain": decisions.get("ABSTAIN", 0), "noop": decisions.get("NOOP", 0),
                    "repair": decisions.get("REPAIR", 0),
                    **{f"L{k}": lengths.get(k, 0) for k in range(4)}})
    return out


def build_tables(rows, scene_index, ik_rows=None, boot=2000, seed=20261220):
    main = main_rows(rows)
    scenes = scene_table(main)
    for s, by in scenes.items():
        if set(by) != set(PLACEMENTS):
            raise ValueError(f"Scene {s[:12]} lacks placements")
    tables = {"tier_overview": tier_overview(scenes), "outcome_counts": outcome_counts(scenes),
              "success_curves": success_curves(scenes, boot, seed),
              "success_by_K": strata_curves(scenes, "K"), "success_by_L": strata_curves(scenes, "L"),
              "paired_vs_nominal": paired_vs_nominal(scenes)}
    tables["sensitivity"], tables["sensitivity_hist"] = sensitivity(scenes)
    tables["nominal_reference"], tables["nominal_noop"] = nominal_reference(scenes, scene_index)
    tables["failure_categories"], tables["failure_phases"] = failure_tables(scenes)
    tables["failure_by_placement"] = failure_by_placement(scenes)
    tables["grasp_feasibility"], tables["grasp_azimuth"] = grasp_tables(scenes)
    tables["seed_agreement"], tables["seed_agreement_by_tier"], seed_meta = seed_robustness(rows, boot, seed)
    (tables["runtime_by_placement"], tables["runtime_by_L"], tables["runtime_by_objects"],
     tables["runtime_by_K"]) = runtime_tables(rows)
    meta = {"rows": len(rows), "main_rows": len(main), "scenes": len(scenes),
            "parts": dict(Counter(r["part"] for r in rows)),
            "outcomes": dict(Counter(r["outcome"] for r in rows)),
            "unknown": sum(r["outcome"] == "UNKNOWN" for r in rows),
            "invalid_start": sum(r["outcome"] == "INVALID_START" for r in rows),
            "boot": boot, "boot_seed": seed, "seed_robustness": seed_meta}
    if ik_rows is not None:
        tables["ik_pass"], meta["ik_pass"] = ik_pass(main, ik_rows)
    tables["meta"] = [meta]
    return tables

# ------------------------------------------------------------------------------- I/O


def write_tables(tables, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in tables.items():
        (out / f"{name}.json").write_text(json.dumps(rows, indent=0, sort_keys=True) + "\n")
        if name == "meta":
            continue
        fields = list(dict.fromkeys(k for r in rows for k in r))
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for r in rows:
            writer.writerow({k: json.dumps(v) if isinstance(v, (dict, list)) else v for k, v in r.items()})
        (out / f"{name}.csv").write_text(buf.getvalue())


def read_tables(path):
    return {p.stem: json.loads(p.read_text()) for p in sorted(Path(path).glob("*.json"))}

# ------------------------------------------------------------------------------- rendering


def pct(k, n, digits=1):
    return "–" if not n else f"{100 * k / n:.{digits}f}%"


def ci(lo, hi):
    return "–" if lo is None else f"{100 * lo:.1f}–{100 * hi:.1f}"


def fmt_cm(x):
    return f"{x:+g}" if x else "0"


def md_table(header, rows):
    lines = ["| " + " | ".join(header) + " |",
             "|" + "|".join("---" if i == 0 else "---:" for i in range(len(header))) + "|"]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(lines)


def render(tables):
    """Report blocks (markdown), each reproducible from the tables alone."""
    blocks = {}
    meta = tables["meta"][0]
    blocks["provenance"] = "\n".join([
        f"- Rows analysed: {meta['rows']:,} (Part A {meta['parts'].get('A', 0):,}, "
        f"Part B {meta['parts'].get('B', 0):,}); Part A seed-0 rows: {meta['main_rows']:,} over "
        f"{meta['scenes']:,} scenes × 21 placements.",
        "- Outcome totals (all parts): " + ", ".join(f"{k} {v:,}" for k, v in sorted(meta["outcomes"].items()))
        + ".",
        f"- UNKNOWN rows: {meta['unknown']}; INVALID_START rows: {meta['invalid_start']}.",
        f"- Scene-cluster bootstrap: {meta['boot']} replicates, seed {meta['boot_seed']}."])
    blocks["tiers"] = md_table(
        ["Tier", "Training exposure", "Scenes", "ABSTAIN", "NOOP (L0)", "L1", "L2", "L3"],
        [[r["tier_label"], r["exposure"], r["scenes"], r["abstain"], r["L0"], r["L1"], r["L2"], r["L3"]]
         for r in tables["tier_overview"]])
    # Nominal reference.
    ref = tables["nominal_reference"]
    rep = [r for r in ref if r["decision"] == "REPAIR"]
    agree = sum(r["n"] for r in rep if r["agree"])
    total = sum(r["n"] for r in rep)
    abst = [r for r in ref if r["decision"] == "ABSTAIN"]
    lines = [md_table(["Decision", "Sealed V3.4 label", "Ours (V3.4 rule)", "Scenes", "Agree"],
                      [[r["decision"], r["sealed_label"], r["ours_v34_rule"], r["n"],
                        "yes" if r["agree"] else "**no**"] for r in ref]),
             "",
             f"- REPAIR: **{agree}/{total}** sealed labels reproduced at (0, 0), seed 0 "
             f"({pct(agree, total)}).",
             f"- ABSTAIN: {sum(r['n'] for r in abst if r['agree'])}/{sum(r['n'] for r in abst)} (not executed).",
             "- NOOP (no sealed verdict): " + ", ".join(f"{r['outcome']} {r['n']}"
                                                         for r in tables["nominal_noop"]) + "."]
    blocks["nominal_reference"] = "\n".join(lines)
    # Headline: per tier at nominal and the axis extremes (executed denominator).
    curves = tables["success_curves"]

    def cell(tier, denom, u, h, field="verified"):
        return next(r for r in curves if r["tier"] == tier and r["denominator"] == denom
                    and r["u_cm"] == u and r["h_cm"] == h and r["axis"] == ("u" if u else "h"))
    head = []
    for tier, label, exposure in TIERS:
        row = [label, exposure]
        for u, h in ((0.0, 0.0), (0.0, -12.5), (0.0, 12.5), (-12.5, 0.0), (12.5, 0.0)):
            c = cell(tier, "non_abstain", u, h)
            row.append(f"{c['verified']}/{c['n']} ({pct(c['verified'], c['n'])})")
        head.append(row)
    blocks["headline"] = md_table(["Tier", "Exposure", "(0, 0)", "h −12.5", "h +12.5", "u −12.5",
                                   "u +12.5"], head)
    # Success curves, one table per axis and denominator, per tier.
    for axis in ("h", "u"):
        for denom in ("non_abstain", "all_scenes"):
            rows = []
            for tier, label, _ in TIERS:
                for r in (r for r in curves if r["tier"] == tier and r["axis"] == axis
                          and r["denominator"] == denom):
                    pos = r["h_cm"] if axis == "h" else r["u_cm"]
                    rows.append([label, fmt_cm(pos), r["n"],
                                 f"{r['verified']} ({pct(r['verified'], r['n'])})",
                                 ci(r["verified_wilson_lo"], r["verified_wilson_hi"]),
                                 ci(r["verified_boot_lo"], r["verified_boot_hi"]),
                                 f"{r['contact_free']} ({pct(r['contact_free'], r['n'])})",
                                 ci(r["contact_free_wilson_lo"], r["contact_free_wilson_hi"]),
                                 ci(r["verified_diff_boot_lo"], r["verified_diff_boot_hi"])
                                 if pos else "ref"])
            blocks[f"curve_{axis}_{denom}"] = md_table(
                ["Tier", f"{axis} (cm)", "n", "VERIFIED", "Wilson 95%", "Bootstrap 95%",
                 "Contact-free", "CF Wilson 95%", "Δ vs (0,0) boot 95% (pp)"], rows)
    # Paired comparison.
    rows = []
    for r in tables["paired_vs_nominal"]:
        if r["tier"] in ("A0_SEALED_BENCH", "A1_HELDOUT_EVAL", "B_V34_TRAIN_VAL", "C_BEYOND_KMAX"):
            rows.append([r["tier_label"], f"({fmt_cm(r['u_cm'])}, {fmt_cm(r['h_cm'])})", r["n"],
                         r["success_to_fail"], r["fail_to_success"], f"{r['net_change']:+d}",
                         f"{r['mcnemar_p']:.3g}", r["outcome_class_changed"]])
    blocks["paired"] = md_table(["Tier", "(u, h) cm", "n exec.", "VER→fail", "fail→VER", "Net",
                                 "McNemar p", "Class changed"], rows)
    rows = []
    for r in tables["sensitivity"]:
        rows.append([r["tier_label"], r["n"], f"{r['any_change']} ({pct(r['any_change'], r['n'])})",
                     r["any_change_h_axis"], r["any_change_u_axis"], r["mean_changed_placements"],
                     f"{r['monotone_h_neg']}/{r['monotone_h_pos']}/{r['monotone_u_neg']}/{r['monotone_u_pos']}",
                     f"{r['monotone_all_half_axes']} ({pct(r['monotone_all_half_axes'], r['n'])})"])
    blocks["sensitivity"] = md_table(
        ["Tier", "n exec.", "Any change vs (0,0)", "… on h axis", "… on u axis",
         "Mean changed placements (of 20)", "Monotone h−/h+/u−/u+", "Monotone on all 4"], rows)
    # Strata (held-out tiers only in the report; full tables in files).
    for field in ("K", "L"):
        rows = []
        for r in tables[f"success_by_{field}"]:
            if r["tier"] in ("A0_SEALED_BENCH", "A1_HELDOUT_EVAL") and (
                    (r["axis"] == "h" and r["h_cm"] in (-12.5, -7.5, 0.0, 7.5, 12.5))
                    or (r["axis"] == "u" and r["u_cm"] in (-12.5, 12.5))):
                rows.append([r["tier_label"], r[field], f"({fmt_cm(r['u_cm'])}, {fmt_cm(r['h_cm'])})",
                             r["n"], f"{r['verified']} ({pct(r['verified'], r['n'])})",
                             ci(r["wilson_lo"], r["wilson_hi"])])
        blocks[f"strata_{field}"] = md_table(["Tier", field, "(u, h) cm", "n exec.", "VERIFIED",
                                              "Wilson 95%"], rows)
    # Failures.
    fp = tables["failure_by_placement"]
    keys = sorted({k for r in fp for k in r if k[:2] in ("X:", "Y:")},
                  key=lambda k: (k[0], -sum(r.get(k, 0) for r in fp)))
    blocks["failures"] = md_table(["(u, h) cm", "Failures"] + keys,
                                  [[f"({fmt_cm(r['u_cm'])}, {fmt_cm(r['h_cm'])})", r["failures"]]
                                   + [r.get(k, 0) for k in keys] for r in fp])
    phase = Counter()
    for r in tables["failure_phases"]:
        phase[(r["side"], r["step"])] += r["n"]
    blocks["failure_steps"] = md_table(["Side", "Failing step", "Failures (all tiers, all placements)"],
                                       [[s, st, n] for (s, st), n in sorted(phase.items())])
    gf = tables["grasp_feasibility"]
    blocks["grasps"] = md_table(
        ["(u, h) cm", "Queries", "Mean grasps tried", "No feasible grasp"]
        + [f"Rejected: {c}" for c in COARSE_ORDER],
        [[f"({fmt_cm(r['u_cm'])}, {fmt_cm(r['h_cm'])})", r["queries"], r["mean_tried_per_query"],
          f"{r['queries_without_feasible_grasp']} ({pct(r['queries_without_feasible_grasp'], r['queries'])})"]
         + [pct(r[f"blocked_{c}"], r["blocked_total"]) for c in COARSE_ORDER] for r in gf])
    az = defaultdict(Counter)
    for r in tables["grasp_azimuth"]:
        az[(r["u_cm"], r["h_cm"])][r["azimuth_deg"]] += r["executed_grasps"]
    angles = sorted({a for c in az.values() for a in c})
    blocks["azimuth"] = md_table(["(u, h) cm", "Executed grasps"] + [f"{a:g}°" for a in angles],
                                 [[f"({fmt_cm(u)}, {fmt_cm(h)})", sum(az[(u, h)].values())]
                                  + [pct(az[(u, h)][a], sum(az[(u, h)].values()), 0) for a in angles]
                                  for u, h in PLACEMENTS])
    # Seeds.
    sm = meta["seed_robustness"]
    rows = [[f"({fmt_cm(r['u_cm'])}, {fmt_cm(r['h_cm'])})", r["n"], r["seed0_verified"], r["seed1_verified"],
             r["seed2_verified"], f"{r['verified_agree_all3']} ({pct(r['verified_agree_all3'], r['n'])})",
             r["class_agree_all3"], r["fleiss_kappa_verified"], r["seed0_equals_majority"],
             f"{r['seed0_delta_vs_nominal']:+d} / {r['majority_delta_vs_nominal']:+d}",
             f"{100 * r['pooled3_verified_rate']:.1f}% ({ci(r['pooled3_boot_lo'], r['pooled3_boot_hi'])})"]
            for r in tables["seed_agreement"]]
    blocks["seeds"] = (f"Robustness subset: {sm['scenes']} scenes, {sm['executed_scenes']} executed "
                       f"({', '.join(f'{TIER_LABEL[k]} {v}' for k, v in sm['executed_by_tier'].items())}).\n\n"
                       + md_table(["(u, h) cm", "n", "VER s0", "VER s1", "VER s2", "VER agree (3 seeds)",
                                   "Class agree", "Fleiss κ", "s0 = majority", "Δ vs (0,0): s0 / majority",
                                   "3-seed pooled (cluster boot 95%)"], rows))
    # Runtime.
    rt = tables["runtime_by_placement"]
    blocks["runtime"] = md_table(["(u, h) cm", "Executed jobs", "Mean CPU-s", "Median", "p90", "Max", "CPU-h"],
                                 [[f"({fmt_cm(r['u_cm'])}, {fmt_cm(r['h_cm'])})", r["jobs"], r["cpu_s_mean"],
                                   r["cpu_s_median"], r["cpu_s_p90"], r["cpu_s_max"], r["cpu_h_total"]]
                                  for r in rt])
    blocks["runtime_L"] = md_table(["L", "Executed jobs", "Mean CPU-s", "Median", "p90", "Max"],
                                   [[r["L"], r["jobs"], r["cpu_s_mean"], r["cpu_s_median"], r["cpu_s_p90"],
                                     r["cpu_s_max"]] for r in tables["runtime_by_L"]])
    blocks["runtime_objects"] = md_table(
        ["Objects", "Executed jobs", "Mean CPU-s", "Median", "p90", "Max"],
        [[r["n_objects"], r["jobs"], r["cpu_s_mean"], r["cpu_s_median"], r["cpu_s_p90"], r["cpu_s_max"]]
         for r in tables["runtime_by_objects"]])
    blocks["runtime_K"] = md_table(
        ["K", "Executed jobs", "Mean CPU-s", "Median", "p90", "Max"],
        [[r["K"], r["jobs"], r["cpu_s_mean"], r["cpu_s_median"], r["cpu_s_p90"], r["cpu_s_max"]]
         for r in tables["runtime_by_K"]])
    if "ik_pass" in tables:
        im = meta["ik_pass"]
        rows = []
        for r in tables["ik_pass"]:
            rows.append([r["group"], r["tier_label"], f"({fmt_cm(r['u_cm'])}, {fmt_cm(r['h_cm'])})",
                         r["executed"], f"{r['verified_default']} ({pct(r['verified_default'], r['executed'])})",
                         f"{r['verified_ikB4_only']}/{r['executed'] - r['verified_default']} "
                         f"({ci(r['ikB4_flip_wilson_lo'], r['ikB4_flip_wilson_hi'])})",
                         f"{r['verified_unstable']}/{r['verified_default']} "
                         f"({ci(r['unstable_wilson_lo'], r['unstable_wilson_hi'])})",
                         r["verified_union"], r["verified_stable"]])
        blocks["ik_pass"] = (f"- IK-pass rows: {im['rows']:,}; reproduction controls with the default "
                             f"sampler: {im['repro_same_outcome']}/{im['repro_total']} same outcome; rows "
                             f"without a recorded IK parameter set: {im['rows_without_ik_record']}.\n\n"
                             + md_table(["Group", "Tier", "(u, h) cm", "n exec.", "VERIFIED (default)",
                                         "VERIFIED (4× IK only) / default-not-VER (Wilson 95%)",
                                         "VERIFIED-unstable under IK seed 11 / default VER (Wilson 95%)",
                                         "Default ∪ 4× (upper)", "Default and stable under seed 11"], rows))
    return blocks


BLOCK = re.compile(r"<!-- BEGIN:(\w+) -->\n(.*?)<!-- END:\1 -->", re.S)


def check_report(report_text, blocks):
    """Every generated block in the report must equal its re-rendered value; returns problems."""
    found = dict(BLOCK.findall(report_text))
    problems = [f"block {k} differs from the tables" for k, v in found.items()
                if k in blocks and v.strip() != blocks[k].strip()]
    problems += [f"block {k} unknown" for k in found if k not in blocks]
    return problems, sorted(found)


def fill_report(report_text, blocks):
    return BLOCK.sub(lambda m: f"<!-- BEGIN:{m.group(1)} -->\n{blocks[m.group(1)]}\n<!-- END:{m.group(1)} -->"
                     if m.group(1) in blocks else m.group(0), report_text)

# ------------------------------------------------------------------------------- CLI


def read_jsonl(path):
    with open(path) as handle:
        return [json.loads(line) for line in handle if line.strip()]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("slim")
    a.add_argument("--runs", required=True)
    a.add_argument("--out", required=True)
    a = sp.add_parser("tables")
    a.add_argument("--slim", required=True)
    a.add_argument("--scenes", required=True)
    a.add_argument("--out", required=True)
    a.add_argument("--ik-slim")
    a.add_argument("--boot", type=int, default=2000)
    a = sp.add_parser("render")
    a.add_argument("--tables", required=True)
    a.add_argument("--out")
    a = sp.add_parser("check-report")
    a.add_argument("--tables", required=True)
    a.add_argument("--report", required=True)
    a.add_argument("--fill", action="store_true", help="rewrite the generated blocks in place")
    args = ap.parse_args(argv)
    if args.cmd == "slim":
        n = 0
        with open(args.runs) as src, open(args.out + ".tmp", "w") as dst:
            for line in src:
                dst.write(json.dumps(slim(json.loads(line)), sort_keys=True) + "\n")
                n += 1
        Path(args.out + ".tmp").replace(args.out)
        print(json.dumps({"rows": n}))
        return 0
    if args.cmd == "tables":
        index = {s["scene_hash"]: s for s in read_jsonl(args.scenes)}
        ik_rows = read_jsonl(args.ik_slim) if args.ik_slim else None
        tables = build_tables(read_jsonl(args.slim), index, ik_rows, args.boot)
        write_tables(tables, args.out)
        print(json.dumps(tables["meta"][0], indent=1))
        return 0
    blocks = render(read_tables(args.tables))
    if args.cmd == "render":
        text = "\n\n".join(f"<!-- BEGIN:{k} -->\n{v}\n<!-- END:{k} -->" for k, v in blocks.items())
        if args.out:
            Path(args.out).write_text(text + "\n")
        else:
            print(text)
        return 0
    report = Path(args.report).read_text()
    if args.fill:
        report = fill_report(report, blocks)
        Path(args.report).write_text(report)
    problems, found = check_report(report, blocks)
    print(json.dumps({"blocks_checked": len(found), "problems": problems}, indent=1))
    return 1 if problems or not found else 0


if __name__ == "__main__":
    raise SystemExit(main())
