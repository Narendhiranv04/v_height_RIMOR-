"""Experiment D (equal compute) and Experiment E (continuity) tables (protocol §4D, §4E, PA5, PA7)."""

from collections import Counter

import numpy as np

from .config import CF, VERIFIED
from .jobs import SHORT
from .stats_core import by_length, clean, linear, paired_counts
from .stats_data import R_POLICIES, first_witness, within
from .stats_motion import mean

S1, S2, R1, R2, R3 = "S1_switch", "S2_switch_strong", "R1_seeds", "R2_strong", "R3_strong_order"
GRID = 60


class Policies:
    """Cells of Experiment D for one tier. ``strongest`` is fixed by the lock for the sealed tier."""

    def __init__(self, data, tier, boot_for, strongest=None):
        d = data.cfg["experiment_D"]
        self.data, self.tier, self.name = data, tier, SHORT[tier]
        self.scenes = data.scenes("D", tier)
        self.L = np.array([data.meta[s]["L"] for s in self.scenes])
        self.boot = boot_for(self.scenes)
        self.heights, self.policies = [float(h) for h in d["heights_cm"]], d["policies"]
        self.multiples = [int(m) for m in d["budget_multiples"]]
        self.top = max(self.multiples)
        self.cache = {}
        self.ranking = self.rank()
        self.strongest = strongest or (self.ranking[0]["policy"] if self.ranking else None)

    def cells(self, policy, heights=None, multiple=None, endpoint="CF"):
        multiple, heights = multiple or self.top, tuple(self.heights if heights is None else heights)
        name = policy, heights, multiple, endpoint
        if name not in self.cache:
            self.cache[name] = self.data.grid("D", self.tier, self.scenes, [(h, policy) for h in heights],
                                              within(multiple, endpoint))
        return self.cache[name]

    def difference(self, a, b, heights=None, multiple=None, endpoint="CF"):
        return linear((1., self.cells(a, heights, multiple, endpoint)), (-1., self.cells(b, heights, multiple, endpoint)))

    def rank(self):
        """Strongest retry schedule: CF at the top budget, weighted, mean over heights; ties R3, R2, R1."""
        rows = []
        for policy in R_POLICIES:
            value = linear((1., self.cells(policy)))
            if value is None:
                return []
            point = [clean(100 * self.boot.point @ v) for v in (value.mid, value.low, value.high)]
            rows.append({"tier": self.name, "policy": policy, "success_pct": point[0], "bound_lo": point[1],
                         "bound_hi": point[2], "k": value.plus[0], "n": value.plus[1]})
        rows.sort(key=lambda r: -r["success_pct"])      # stable: R3, R2, R1 on ties
        rows[0]["strongest"] = True
        rows[0]["choice_depends_on_unknown_cells"] = any(r["bound_hi"] > rows[0]["bound_lo"] for r in rows[1:]) and any(
            r["bound_lo"] != r["bound_hi"] for r in rows)
        return rows

    def success(self):
        items = []
        for endpoint in ("CF", "VERIFIED"):
            for policy in self.policies:
                for m in self.multiples:
                    for heights in [[h] for h in self.heights] + [self.heights]:
                        cells = self.cells(policy, heights, m, endpoint)
                        items.append(({"tier": self.name, "endpoint": endpoint, "policy": policy, "budget_x_B": m,
                                       "h_cm": heights[0] if len(heights) == 1 else "mean",
                                       **by_length(cells, self.L)}, linear((1., cells))))
        return self.boot.table(items)

    def comparisons(self):
        """(name, positive policy, negative policy): the primary contrast and the PA7 companions."""
        pairs = [("P3", S1, R3), ("S1_R1", S1, R1), ("S2_R2", S2, R2)]
        if self.strongest:
            pairs.append(("S1_STRONGEST_R", S1, self.strongest))
        return pairs + [("S2_R3", S2, R3), ("S2_S1", S2, S1)]

    def contrasts(self):
        items = []
        for endpoint in ("CF", "VERIFIED"):
            for name, a, b in self.comparisons():
                for m in self.multiples:
                    for heights in [[h] for h in self.heights] + [self.heights]:
                        counts = paired_counts(self.cells(a, heights, m, endpoint), self.cells(b, heights, m, endpoint))
                        counts["both_fail"] = counts.pop("neither")
                        items.append(({"tier": self.name, "endpoint": endpoint, "contrast": name, "minuend": a,
                                       "subtrahend": b, "budget_x_B": m,
                                       "h_cm": heights[0] if len(heights) == 1 else "mean", **counts},
                                      self.difference(a, b, heights, m, endpoint)))
        return self.boot.table(items)

    def rows_of(self, policy, h):
        return [self.data.get("D", self.tier, (s, h, policy))[1] for s in self.scenes]

    def curve(self):
        """Weighted CF success against CPU, a step function of the end of the first witnessed attempt."""
        rows = []
        limit = max((r["limit_cpu_s"] for p in self.policies for h in self.heights for r in self.rows_of(p, h)
                     if r and "attempts" in r), default=None)
        if limit is None:
            return rows
        for policy in self.policies:
            per_height = {}
            for h in self.heights:
                end = np.array([self.end(r) for r in self.rows_of(policy, h)])
                per_height[h] = end
            for t in np.linspace(0, limit, GRID + 1):
                hits = {h: end <= t for h, end in per_height.items()}
                for h in [*self.heights, "mean"]:
                    x = np.mean([hits[g] for g in self.heights], 0) if h == "mean" else hits[h].astype(float)
                    rows.append({"tier": self.name, "policy": policy, "h_cm": h, "cpu_s": clean(t),
                                 "success_pct": clean(100 * self.boot.point @ x),
                                 "k": int(sum(hits[g].sum() for g in self.heights)) if h == "mean" else int(hits[h].sum()),
                                 "n": len(self.scenes) * (len(self.heights) if h == "mean" else 1),
                                 "unknown_or_missing": int(np.isnan(self.cells(policy, None if h == "mean" else [h])).sum())})
        return rows

    @staticmethod
    def end(row, accepted=(CF,)):
        end = first_witness(row["attempts"], accepted) if row and "attempts" in row else None
        return np.inf if end is None else end

    def effort(self):
        """Time to the first witness (censored at the limit), attempts, wall time, planner calls, truncations."""
        rows = []
        for policy in self.policies:
            for h in self.heights:
                got = [r for r in self.rows_of(policy, h) if r and "attempts" in r]
                if not got:
                    continue
                limit = got[0]["limit_cpu_s"]
                end = np.array([self.end(r) for r in got])
                hit = end[end <= limit]
                every = [a for r in got for a in r["attempts"]]
                rows.append({"tier": self.name, "policy": policy, "h_cm": h, "queries": len(got),
                             "scenes": len(self.scenes), "witness_k": len(hit),
                             "median_cpu_s_to_witness_if_found": float(np.median(hit)) if len(hit) else None,
                             "mean_cpu_s_to_witness_censored_at_limit": float(np.minimum(end, limit).mean()),
                             "attempts": len(every), "attempts_completed": sum(
                                 a["outcome"] != "TRUNCATED_BUDGET" for a in every),
                             "truncated": sum(a["outcome"] == "TRUNCATED_BUDGET" for a in every),
                             "crashed": sum(a["outcome"] == "UNKNOWN" for a in every),
                             "planner_queries": sum(a["queries"] for a in every),
                             "grasp_plans": sum(a["grasp_plans"] for a in every),
                             "cpu_s_sum": sum(r["used_cpu_s"] for r in got),
                             "wall_s_sum": sum(r["used_wall_s"] for r in got),
                             "stops": "; ".join(f"{k}={v}" for k, v in sorted(Counter(r["stop"] for r in got).items()))})
        return rows

    def decomposition(self):
        """Where S1's extra successes come from. S1's schedule ignores height."""
        rows, S = [], self.scenes
        ends = {}
        for h in self.heights:
            for scene, row in zip(S, self.rows_of(S1, h)):
                won = next((a for a in (row or {}).get("attempts", ()) if a["outcome"] == CF), None)
                ends[scene, h] = won if won and won["cpu_end_s"] <= self.top * row["base_cpu_s"] else None
        for name, _, other in self.comparisons():
            if name not in ("P3", "S1_R1", "S1_STRONGEST_R"):
                continue
            a, b = np.nan_to_num(self.cells(S1)), np.nan_to_num(self.cells(other), nan=1.)
            if np.isinf(a).any() or np.isinf(b).any():
                continue
            gain, loss = (a > 0) & (b == 0), (np.nan_to_num(self.cells(S1), nan=1.) == 0) & (
                np.nan_to_num(self.cells(other)) > 0)
            for j, h in enumerate(self.heights):
                winners = Counter(ends[s, h]["slot"] for i, s in enumerate(S) if gain[i, j])
                rows.append({"tier": self.name, "contrast": name, "against": other, "event":
                             f"extra success at h={h:+g}", "k": int(gain[:, j].sum()), "n": len(S),
                             "opposite_event_k": int(loss[:, j].sum()),
                             "with_another_plan": sum(v for k, v in winners.items() if k),
                             "winning_slots": "; ".join(f"slot {k}={v}" for k, v in sorted(winners.items()))})
            number = gain.sum(1)
            for k in range(1, len(self.heights) + 1):
                rows.append({"tier": self.name, "contrast": name, "against": other,
                             "event": f"scene gains at exactly {k} of {len(self.heights)} heights",
                             "k": int((number == k).sum()), "n": len(S)})
        pairs = [(0, len(self.heights) - 1)]
        for i, j in pairs:
            both = [(ends[s, self.heights[i]], ends[s, self.heights[j]]) for s in S]
            both = [(a["slot"], b["slot"]) for a, b in both if a and b]
            rows.append({"tier": self.name, "contrast": "S1 winners", "event":
                         f"same winning plan at {self.heights[i]:+g} and {self.heights[j]:+g} cm",
                         "k": sum(a == b for a, b in both), "n": len(both)})
        return rows

    def interaction(self):
        """Is S1's advantage larger where the baseline is weak? Difference of the paired gains."""
        items = []
        for name, a, b in self.comparisons()[:4]:
            for other in self.heights[1:]:
                low = self.heights[0]
                value = linear((1., self.cells(a, [low])), (-1., self.cells(b, [low])),
                               (-1., self.cells(a, [other])), (1., self.cells(b, [other])))
                items.append(({"tier": self.name, "contrast": name, "quantity":
                               f"gain at {low:+g} minus gain at {other:+g} cm"}, value))
        return self.boot.table(items)

    def uncharged(self):
        """Work that no policy pays for: the shared imports and the plan bank."""
        rows = [r for p in self.policies for h in self.heights for r in self.rows_of(p, h) if r and "attempts" in r]
        if not rows:
            return []
        once = sorted({r["import_cpu_s"] for r in rows if r["import_cpu_s"] is not None})
        base = rows[0]["base_cpu_s"]
        line = lambda item, seconds, per, source: {"tier": self.name, "item": item, "cpu_s": seconds, "per": per,
                                                   "pct_of_B": None if seconds is None else 100 * seconds / base,
                                                   "source": source}
        return [line("imports shared by all jobs", mean(once), "runner launch", f"rows, {len(once)} launches"),
                line("plan bank: construction and validation", BANK_CPU_S, "scene",
                     "measured once by the independent review HV-5, not from these rows")]


BANK_CPU_S = .0028


def overlap(data):
    """D attempts that repeat an A or C trial must give its outcome and motions (PA30).

    Returns the table and the private list of mismatches. Attempts cut by the timer or crashed are left out."""
    count, bad = {}, []
    for tier in data.tiers():
        for job in data.jobs.get(("D", tier), ()):
            row = data.rows.get(job["key"])
            for a in (row or {}).get("attempts", ()):
                if a["trial_key"] is None or a["outcome"] in ("TRUNCATED_BUDGET", "UNKNOWN"):
                    continue
                here = count.setdefault((SHORT[tier], data.policy_of[job["key"]]), Counter())
                twin = data.rows.get(a["trial_key"])
                if twin is None or twin["outcome"] == "UNKNOWN" or a["trial_key"] in data.conflicts:
                    here["no_trial_with_these_settings" if twin is None else "trial_row_unknown"] += 1
                    continue
                same = all(a[k] == twin[k] for k in ("outcome", "x_bit", "y_bit"))
                known = a["witness"] is not None and twin["witness"] is not None
                motion = known and a["witness"] == twin["witness"]
                here.update(compared=1, outcome_agrees=same, witnesses_agree=motion, witnesses_not_recorded=not known)
                if not same or known and not motion:
                    bad.append({"exp": "D", "tier": SHORT[tier], "problem": "differs_from_trial_row",
                                "case": data.label[job["scene_hash"]], "key": f"{job['key']} attempt {a['attempt']}"})
    fields = ("compared", "outcome_agrees", "witnesses_agree", "witnesses_not_recorded", "no_trial_with_these_settings",
              "trial_row_unknown")
    table = []
    for (tier, policy), c in sorted(count.items()):
        ok = c["outcome_agrees"] == c["compared"] == c["witnesses_agree"] + c["witnesses_not_recorded"]
        table.append({"tier": tier, "policy": policy, **{k: int(c[k]) for k in fields},
                      "outcome_mismatch": int(c["compared"] - c["outcome_agrees"]),
                      "witness_mismatch": int(c["compared"] - c["witnesses_agree"] - c["witnesses_not_recorded"]),
                      "status": "NOTHING_TO_COMPARE" if not c["compared"] else "OK" if ok else "CHECK"})
    return table, bad

# ---------------------------------------------------------------------------- Experiment E


def continuity(data, tiers):
    """Agreement of the continuous replay with the reset protocol: raw counts, by role and height."""
    rows, stages, detail = [], Counter(), []
    for tier in tiers:
        jobs = data.jobs.get(("E", tier), ())
        got = [(j, data.rows.get(j["key"])) for j in jobs]
        for job, row in got:
            if row and "reset_outcome" in row:
                detail.append({"tier": SHORT[tier], "case": data.label[job["scene_hash"]], "role": job["role"] or "smoke",
                               "slot": job["slot"], "h_cm": float(job["h_cm"]), "reset": row["reset_outcome"],
                               "continuous": row["outcome"], "agree": row["agree"],
                               "mismatch_stage": row["mismatch_stage"] or "", "reset_y": row["reset_y"],
                               "all_branches_y": row["all_branches_y"], "continuous_y": row["continuous_y"],
                               "at_ready_before_continuous_y": row["at_ready"],
                               "same_target_grasp": row["same_target_grasp"], "drift_xy_mm": row["drift_xy_mm"],
                               "drift_z_mm": row["drift_z_mm"], "drift_deg": row["drift_deg"],
                               "arm_error_rad": row["arm_error_rad"]})
        roles = sorted({j["role"] or "smoke" for j in jobs}) + ["all"]
        for role in roles if jobs else ():
            for h in [*sorted({float(j["h_cm"]) for j in jobs}), "all"]:
                part = [(j, r) for j, r in got if role in ("all", j["role"] or "smoke") and h in ("all", float(j["h_cm"]))]
                ok = [r for _, r in part if r and "reset_outcome" in r]
                reached = [r for r in ok if r["continuous_y"] is not None and r["reset_y"] is not None]
                compared = [r for r in ok if r["agree_y_all_branches"] is not None]
                grasps = [r["same_target_grasp"] for r in ok if r["same_target_grasp"] is not None]
                rows.append({"tier": SHORT[tier], "role": role, "h_cm": h, "runs": len(part),
                             "scenes": len({j["scene_hash"] for j, _ in part}), "missing_or_unknown": len(part) - len(ok),
                             "agree_CF_outcome_k": sum(r["agree"] for r in ok), "agree_VERIFIED_k": sum(
                                 r["agree_verified"] for r in ok), "agree_n": len(ok),
                             "target_reached_n": len(reached),
                             "agree_Y_with_reset_k": sum(r["continuous_y"] == r["reset_y"] for r in reached),
                             "agree_Y_with_all_branches_k": sum(r["agree_y_all_branches"] for r in compared),
                             "all_branches_n": len(compared),
                             "reset_ok_continuous_not": sum(r["reset_outcome"] in VERIFIED and r["outcome"] not in VERIFIED
                                                            for r in ok),
                             "continuous_ok_reset_not": sum(r["outcome"] in VERIFIED and r["reset_outcome"] not in VERIFIED
                                                            for r in ok),
                             "same_target_grasp_k": sum(grasps), "same_target_grasp_n": len(grasps),
                             "max_drift_xy_mm": max((r["drift_xy_mm"] for r in ok), default=None),
                             "max_drift_z_mm": max((r["drift_z_mm"] for r in ok), default=None),
                             "max_arm_error_rad": max((r["arm_error_rad"] for r in ok), default=None)})
        stages.update((SHORT[tier], j["role"] or "smoke", r["mismatch_stage"]) for j, r in got
                      if r and r.get("mismatch_stage"))
    return rows, [{"tier": t, "role": role, "mismatch_stage": s, "k": k} for (t, role, s), k in sorted(stages.items())], detail
