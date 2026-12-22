"""Experiment A (motion search) and Experiment F (modified checks) tables (protocol §4A, PA2, PA3, PA23)."""

from collections import Counter
from functools import lru_cache

import numpy as np

from .config import CF
from .jobs import SHORT
from .stats_core import by_length, clean, linear, paired_counts, ratio
from .stats_data import ENDPOINT, NOT_SEPARATED, bit

LOW, HIGH = -12.5, 12.5
BUDGETS = ("default", "ikB4")
ROUTE = ("gap before", "gap left", "gap removed", "gap removed minus half the gap", "paired gain at -12.5 cm",
         "paired change at +12.5 cm")


def route(old_low, old_high, new_low, new_high):
    """{quantity: Values} for one change of search or check, paired by scene (PA3, PA17)."""
    return dict(zip(ROUTE, (
        linear((1., old_high), (-1., old_low)), linear((1., new_high), (-1., new_low)),
        linear((1., old_high), (-1., old_low), (-1., new_high), (1., new_low)),
        linear((.5, old_high), (-.5, old_low), (-1., new_high), (1., new_low)),
        linear((1., new_low), (-1., old_low)), linear((1., new_high), (-1., old_high)))))


OUTCOMES = (("CF", "all", "CF"), ("VERIFIED", "all", "VERIFIED"), ("X", "REPAIR", bit("x_bit")),
            ("Y", "REPAIR", bit("y_bit")))


def nominal_rows(items, lengths, scenes, boot_for):
    """Weighted and per-length rows of [(head, REPAIR only?, cells at h, cells at 0)]: h minus nominal, paired."""
    groups = {}
    for head, repair, new, old in items:
        for stratum in ("weighted", *sorted(set(lengths.tolist()))):
            mask = np.ones(len(scenes), bool) if stratum == "weighted" else lengths == stratum
            if repair:
                mask = mask & (lengths > 0)
            value = linear((1., new[mask]), (-1., old[mask])) if mask.any() else None
            if value is not None:
                name = stratum if stratum == "weighted" else f"L{stratum}"
                groups.setdefault(tuple(np.flatnonzero(mask)), []).append(
                    ({**head, "stratum": name, **paired_counts(new[mask], old[mask])}, value))
    return [row for index, group in groups.items() for row in boot_for([scenes[i] for i in index]).table(group)]


class Motion:
    """Cells of Experiment A for one tier. Coordinates: (h, slot 0, budget, IK seed, RRT seed, no change)."""

    def __init__(self, data, tier, boot_for):
        a = data.cfg["experiment_A"]
        self.data, self.tier, self.name, self.boot_for = data, tier, SHORT[tier], boot_for
        self.scenes = data.scenes("A", tier)
        self.L = np.array([data.meta[s]["L"] for s in self.scenes])
        self.boot = boot_for(self.scenes)
        self.repair = self.L > 0
        self.boot_repair = boot_for([s for s, r in zip(self.scenes, self.repair) if r]) if self.repair.any() else None
        self.heights = [float(h) for h in a["heights_cm"]]
        self.cross = [(int(s), int(r)) for s in a["cross"]["ik_seed"] for r in a["cross"]["rrt_seed"]]
        self.extra = [(int(s), int(r)) for s in a["rrt_extra"]["ik_seed"] for r in a["rrt_extra"]["rrt_seed"]]
        self.extra_heights = [float(h) for h in a["rrt_extra"]["heights_cm"]]
        self.cache = {}

    def seeds(self, h):
        return self.cross + (self.extra if h in self.extra_heights else [])

    def cells(self, value, h, budget, pairs):
        """scenes × seed pairs for an endpoint name or a row function."""
        spots = [(h, 0, budget, *pair, None) for pair in pairs]
        name = (value, h, budget, tuple(pairs))     # the function itself, never its printed address
        if name not in self.cache:
            self.cache[name] = self.data.grid("A", self.tier, self.scenes, spots, ENDPOINT.get(value, value))
        return self.cache[name]

    def gap(self, endpoint, budget, pairs, h=HIGH):
        """rate(+h) − rate(−h), mean over the seed pairs."""
        return linear((1., self.cells(endpoint, h, budget, pairs)), (-1., self.cells(endpoint, -h, budget, pairs)))

    # ------------------------------------------------------------------ tables

    def rates(self):
        items = []
        for endpoint in ENDPOINT:
            for budget in BUDGETS:
                for h in self.heights:
                    for pairs in [[p] for p in self.seeds(h)] + [self.cross]:
                        cells = self.cells(endpoint, h, budget, pairs)
                        extra = {"tier": self.name, "endpoint": endpoint, "h_cm": h, "budget": budget,
                                 "ik_seed": pairs[0][0] if len(pairs) == 1 else "mean " + "/".join(
                                     str(p[0]) for p in pairs), "rrt_seed": pairs[0][1]}
                        items.append(({**extra, **by_length(cells, self.L)}, linear((1., cells))))
        return self.boot.table(items)

    def pairs(self):
        """Paired gains and losses: ikB4 against default, and between seeds."""
        items = []

        def add(endpoint, h, label, new, old):
            items.append(({"tier": self.name, "endpoint": endpoint, "h_cm": h, "comparison": label,
                           **paired_counts(new, old)}, linear((1., new), (-1., old))))
        for endpoint in ENDPOINT:
            for h in self.heights:
                for pair in self.seeds(h):
                    add(endpoint, h, f"ikB4 − default, seeds {pair}", self.cells(endpoint, h, "ikB4", [pair]),
                        self.cells(endpoint, h, "default", [pair]))
                add(endpoint, h, "ikB4 − default, mean of the cross seeds",
                    self.cells(endpoint, h, "ikB4", self.cross), self.cells(endpoint, h, "default", self.cross))
                base = self.cross[0]
                for budget in BUDGETS:
                    for pair in self.seeds(h)[1:]:
                        add(endpoint, h, f"seeds {pair} − {base}, {budget}", self.cells(endpoint, h, budget, [pair]),
                            self.cells(endpoint, h, budget, [base]))
        return self.boot.table([i for i in items if i[1] is not None])

    def instability(self):
        """Scenes whose outcome is not the same for every seed of a set."""
        items = []
        sets = [("IK seeds, RRT seed fixed", self.cross, self.heights),
                ("RRT seeds, IK seed fixed", [self.cross[0], *self.extra], self.extra_heights)]
        for endpoint in ENDPOINT:
            for label, pairs, heights in sets:
                for budget in BUDGETS:
                    for h in heights:
                        cells = self.cells(endpoint, h, budget, pairs)
                        if np.isinf(cells).any():
                            continue
                        differs = (np.nanmax(np.nan_to_num(cells, nan=-1), 1) == 1) & (
                            np.nanmin(np.nan_to_num(cells, nan=2), 1) == 0)
                        flag = np.where(differs, 1., np.where(np.isnan(cells).any(1), np.nan, 0.))
                        items.append(({"tier": self.name, "endpoint": endpoint, "set": label,
                                       "seeds": " ".join(map(str, pairs)), "budget": budget, "h_cm": h,
                                       **by_length(flag[:, None], self.L)}, linear((1., flag[:, None]))))
        return self.boot.table(items)

    def bits(self):
        """REPAIR scenes: X (relocations + connector), Y (target after a reset) and their combination."""
        items = []
        if self.boot_repair is None:
            return []
        for budget in BUDGETS:
            for h in self.heights:
                for pair in self.seeds(h):
                    x, y = (self.cells(bit(b), h, budget, [pair])[self.repair, 0] for b in ("x_bit", "y_bit"))
                    if np.isinf(x).any() or np.isinf(y).any():
                        continue
                    known = ~(np.isnan(x) | np.isnan(y))
                    unknown = np.where(known, 0., np.nan)
                    parts = {"X passes": x, "Y passes": y, "both pass": x * y + unknown,
                             "X only": x * (1 - y) + unknown, "Y only": (1 - x) * y + unknown,
                             "neither": (1 - x) * (1 - y) + unknown}
                    for label, cells in parts.items():
                        items.append(({"tier": self.name, "population": "REPAIR", "h_cm": h, "budget": budget,
                                       "ik_seed": pair[0], "rrt_seed": pair[1], "event": label,
                                       **by_length(cells[:, None], self.L[self.repair])},
                                      linear((1., cells[:, None]))))
        return self.boot_repair.table(items)

    def gaps(self):
        """Higher minus lower at every |h|, per setting, for the endpoint and for the X and Y bits."""
        items, repair = [], []
        for h in [h for h in self.heights if h > 0]:
            for budget in BUDGETS:
                for pairs in [[p] for p in self.seeds(h)] + [self.cross]:
                    label = str(pairs[0]) if len(pairs) == 1 else "mean " + " ".join(map(str, pairs))
                    for name, value in (("CF", "CF"), ("VERIFIED", "VERIFIED")):
                        high, low = (self.cells(value, s * h, budget, pairs) for s in (1, -1))
                        items.append(({"tier": self.name, "population": "all", "outcome": name, "abs_h_cm": h,
                                       "budget": budget, "seeds": label, **renamed(paired_counts(high, low))},
                                      linear((1., high), (-1., low))))
                    for name in ("x_bit", "y_bit"):
                        high, low = (self.cells(bit(name), s * h, budget, pairs)[self.repair] for s in (1, -1))
                        repair.append(({"tier": self.name, "population": "REPAIR", "outcome": name[0].upper(),
                                        "abs_h_cm": h, "budget": budget, "seeds": label,
                                        **renamed(paired_counts(high, low))}, linear((1., high), (-1., low))))
        keep = [i for i in items if i[1] is not None]
        more = self.boot_repair.table([i for i in repair if i[1] is not None]) if self.boot_repair else []
        return self.boot.table(keep) + more

    def against_nominal(self):
        """Every height minus height 0 (PA23). A low and a high loss of equal size cancel in the ±h gap."""
        items = []
        for h in [h for h in self.heights if h]:
            for budget in BUDGETS:
                for pairs in [[p] for p in self.cross] + [self.cross]:
                    seeds = str(pairs[0]) if len(pairs) == 1 else "mean " + " ".join(map(str, pairs))
                    for name, population, value in OUTCOMES:
                        head = {"tier": self.name, "outcome": name, "population": population, "h_cm": h,
                                "against_h_cm": 0., "budget": budget, "seeds": seeds}
                        items.append((head, population == "REPAIR", self.cells(value, h, budget, pairs),
                                      self.cells(value, 0., budget, pairs)))
        return nominal_rows(items, self.L, self.scenes, self.boot_for)

    def nominal(self, endpoint, budget, h):
        return linear((1., self.cells(endpoint, h, budget, self.cross)),
                      (-1., self.cells(endpoint, 0., budget, self.cross)))

    def primary(self, endpoint="CF"):
        """Route 1 of the search verdict: ikB4 against default, mean over the cross seeds. "gap left" is P1."""
        cells = [self.cells(endpoint, h, b, self.cross) for b in BUDGETS for h in (LOW, HIGH)]
        return route(*cells)

    def union(self):
        """Best of the first k attempts against cumulative CPU, in one fixed order (a union, not a rate)."""
        rows = []
        for h in self.heights:
            order = [(b, p) for b in BUDGETS for p in self.seeds(h)]
            cells = np.column_stack([self.cells("CF", h, b, [p]) for b, p in order])
            cpu = np.column_stack([self.cells(cpu_of, h, b, [p]) for b, p in order])
            if np.isinf(cells).any():
                continue
            hit, cost = np.nan_to_num(cells), np.nan_to_num(cpu)
            best, before = np.maximum.accumulate(hit, 1), np.zeros(len(hit))
            stop_cost = np.zeros(len(hit))
            for k, (budget, pair) in enumerate(order):
                stop_cost += cost[:, k] * (before == 0)
                before = best[:, k]
                rows.append({"tier": self.name, "h_cm": h, "quantity": "UNION over attempts, not a trial rate",
                             "attempts": k + 1, "added": f"{budget} {pair}", "union_k": int(best[:, k].sum()),
                             "n": len(best), "union_pct": clean(100 * self.boot.point @ best[:, k]),
                             "mean_cumulative_cpu_s": clean(self.boot.point @ cost[:, :k + 1].sum(1)),
                             "mean_cpu_if_stopped_at_first_witness_s": clean(self.boot.point @ stop_cost),
                             "unknown_cells": int(np.isnan(cells[:, :k + 1]).sum()),
                             "cpu_missing": int(np.isnan(cpu[:, :k + 1]).sum())})
        return rows

    def each_row(self):
        for h in self.heights:
            for budget in BUDGETS:
                for pair in self.seeds(h):
                    for scene, length in zip(self.scenes, self.L):
                        planned, row = self.data.get("A", self.tier, (scene, h, 0, budget, *pair, None))
                        if planned:
                            yield (h, budget, pair), scene, length, row

    def failures(self):
        """Failure stage × class. P3 rows cannot be split into 'list exhausted' and 'RRT cap reached'."""
        count, total = Counter(), Counter()
        for (h, budget, pair), _, _, row in self.each_row():
            total[h, budget, pair] += 1
            if row is None:
                count[h, budget, pair, "MISSING", "MISSING", ""] += 1
            elif row["outcome"] != CF:
                source = "P3 row" if row["reused"] else "new row"
                count[h, budget, pair, row["stage"], row["class"] or row["stage"], source] += 1
        return [{"tier": self.name, "h_cm": h, "budget": b, "ik_seed": p[0], "rrt_seed": p[1], "stage": stage,
                 "class": kind, "source": source, "k": k, "n": total[h, b, p]}
                for (h, b, p, stage, kind, source), k in sorted(count.items(), key=str)]

    def stage_pairs(self):
        """What the same scene, seed and budget did at −|h| and at +|h|."""
        rows = []
        stage = {}
        for (h, budget, pair), scene, length, row in self.each_row():
            stage[scene, h, budget, pair] = "MISSING" if row is None else row["stage"]
        for h in [h for h in self.heights if h > 0]:
            for budget in BUDGETS:
                for pair in self.seeds(h):
                    count = Counter((stage[s, -h, budget, pair], stage[s, h, budget, pair]) for s in self.scenes
                                    if (s, h, budget, pair) in stage and (s, -h, budget, pair) in stage)
                    rows += [{"tier": self.name, "abs_h_cm": h, "budget": budget, "ik_seed": pair[0],
                              "rrt_seed": pair[1], "stage_at_lower": a, "stage_at_higher": b, "k": k,
                              "n": sum(count.values())} for (a, b), k in sorted(count.items())]
        return rows

    def first_action(self):
        """The first action starts from the same scene and arm pose at every height."""
        rows = []
        for h in self.heights:
            for budget in BUDGETS:
                for pair in self.seeds(h):
                    got = [self.data.get("A", self.tier, (s, h, 0, budget, *pair, None))[1] for s in self.scenes]
                    first = [r["first"] for r in got if r and r.get("first")]
                    counted = [f["counts"] for f in first if f["counts"]]
                    if not first:
                        continue
                    blocked = Counter()
                    for f in first:
                        blocked.update(f["blocked"])
                    rows.append({"tier": self.name, "h_cm": h, "budget": budget, "ik_seed": pair[0],
                                 "rrt_seed": pair[1], "queries": len(first), "of_scenes": len(self.scenes),
                                 "planned_k": sum(f["planned"] for f in first), "passed_k": sum(f["ok"] for f in first),
                                 "grasps_tried": sum(f["tried"] for f in first),
                                 "grasps_rejected": sum(blocked.values()),
                                 "rejected_by_reason": "; ".join(f"{k}={v}" for k, v in blocked.most_common()),
                                 **timing([r["queries"][0] for r in got if r and r.get("first") and r["queries"]]),
                                 "queries_with_counters": len(counted),
                                 **{k: sum(c[k] for c in counted) for k in (counted[0] if counted else ())}})
        return rows

    def settings(self):
        for h in self.heights:
            for budget in BUDGETS:
                for pair in self.seeds(h):
                    yield h, budget, pair, {"tier": self.name, "h_cm": h, "budget": budget, "ik_seed": pair[0],
                                            "rrt_seed": pair[1]}

    def row(self, scene, h, budget, pair):
        return self.data.get("A", self.tier, (scene, h, 0, budget, *pair, None))[1]

    def action_cost(self):
        """Planning cost of the same action by height and by its own result, and paired with nominal.

        The first action starts from the same state at every height, and so does the target after a reset.
        Moves 2 and 3 exist only where the moves before them passed: their rates are selected."""
        rows = []
        for h, budget, pair, head in self.settings():
            here = {s: actions(self.row(s, h, budget, pair)) for s in self.scenes}
            zero = {s: actions(self.row(s, 0., budget, pair)) for s in self.scenes}
            for action in ACTIONS:
                for result in ("plan found", "no plan"):
                    want = result == "plan found"
                    got = [q[action] for q in here.values() if action in q and bool(q[action]["planned"]) == want]
                    if not got:
                        continue
                    both = [(here[s][action], zero[s][action]) for s in self.scenes if action in here[s] and
                            action in zero[s] and bool(here[s][action]["planned"]) == want ==
                            bool(zero[s][action]["planned"])]
                    both = [(a["cpu_s"], b["cpu_s"]) for a, b in both if None not in (a["cpu_s"], b["cpu_s"])]
                    change = [a - b for a, b in both]
                    rows.append({**head, "action": action, "result": result, "queries": len(got), **timing(got),
                                 "grasp_plans_mean": float(np.mean([q["grasp_plans"] for q in got])),
                                 "paired_with_nominal_same_result_n": len(both),
                                 "cpu_s_here_paired_mean": mean([a for a, _ in both]),
                                 "cpu_s_nominal_paired_mean": mean([b for _, b in both]),
                                 "cpu_s_change_mean": mean(change),
                                 "cpu_s_change_median": float(np.median(change)) if change else None})
        return rows

    def stage_cost(self):
        """Planner queries, CPU and wall time by stage. "rest" is execution, checks, resets and set-up."""
        rows = []
        for h, budget, pair, head in self.settings():
            got = [r for s in self.scenes if (r := self.row(s, h, budget, pair)) and r["queries"]]
            timed = [r for r in got if r["cpu_s"] is not None and all(q["cpu_s"] is not None for q in r["queries"])]
            total = {k: sum(r[k] or 0. for r in timed) for k in ("cpu_s", "wall_s")}
            for stage in (*ACTIONS[1:], "rest"):
                every = [q for r in got for q in r["queries"] if q["action"] == stage]
                part = [q for r in timed for q in r["queries"] if q["action"] == stage]
                spent = {k: sum(q[k] for q in part) if stage != "rest" else total[k] - sum(
                    q[k] for r in timed for q in r["queries"]) for k in total}
                if not every and stage != "rest":
                    continue
                rows.append({**head, "stage": stage, "trials": len(got), "trials_with_timing": len(timed),
                             "attempts": len(every) if stage != "rest" else None,
                             "attempts_planned": sum(bool(q["planned"]) for q in every) if stage != "rest" else None,
                             "grasp_plans": sum(q["grasp_plans"] for q in every) if stage != "rest" else None,
                             "cpu_s_sum": clean(spent["cpu_s"]) if timed else None,
                             "wall_s_sum": clean(spent["wall_s"]) if timed else None,
                             "share_of_cpu_pct": clean(100 * spent["cpu_s"] / total["cpu_s"]) if total["cpu_s"] else None})
        return rows

    def truncation(self):
        """How often a search limit was reached. Every scene counts; a row without counters is unknown."""
        events = {"an RRT call reached its iteration cap": capped, "failed, and an RRT cap was reached":
                  failed_as("RRT_CAP_REACHED"), "failed with every candidate exhausted": failed_as("CANDIDATES_EXHAUSTED"),
                  "failed in execution or the connector": failed_as("EXECUTION", "CONNECTOR")}
        items = []
        for h, budget, pair, head in self.settings():
            for label, value in events.items():
                cells = self.cells(value, h, budget, [pair])
                items.append(({**head, "event": label, **by_length(cells, self.L)}, linear((1., cells))))
        return self.boot.table([i for i in items if i[1] is not None])

    def seed_diversity(self):
        """How often the two IK seeds give one and the same motion, so that they are not two trials."""
        rows = []
        for h in self.heights:
            for budget in BUDGETS:
                pairs = [[self.row(s, h, budget, p) for p in self.cross] for s in self.scenes]
                rows += diversity({"tier": self.name, "experiment": "A", "budget": budget, "h_cm": h,
                                   "seeds": " ".join(map(str, self.cross))}, pairs)
        return rows

    def cost(self):
        rows = []
        for h in self.heights:
            for budget in BUDGETS:
                for pair in self.seeds(h):
                    got = [self.data.get("A", self.tier, (s, h, 0, budget, *pair, None))[1] for s in self.scenes]
                    for source, reused in (("new row", False), ("P3 row", True)):
                        cpu = [r["cpu_s"] for r in got if r and r["reused"] == reused and r["cpu_s"] is not None]
                        if cpu:
                            rows.append({"tier": self.name, "h_cm": h, "budget": budget, "ik_seed": pair[0],
                                         "rrt_seed": pair[1], "source": source, "n": len(cpu),
                                         "cpu_s_sum": sum(cpu), "cpu_s_mean": float(np.mean(cpu)),
                                         "cpu_s_median": float(np.median(cpu))})
        return rows


def renamed(counts):
    return {"higher_only": counts["gained"], "lower_only": counts["lost"], **{
        k: counts[k] for k in ("both", "neither", "pairs_unknown")}}


def cpu_of(row):
    return row["cpu_s"]


ACTIONS = ("first action", "move 1", "move 2", "move 3", "target", "unknown")


def actions(row):
    """{action: query} of a row; the first query is listed twice, under its own name and as "first action"."""
    queries = (row or {}).get("queries") or []
    return {**{q["action"]: q for q in queries}, **({"first action": queries[0]} if queries else {})}


def mean(values):
    return float(np.mean(values)) if len(values) else None


def timing(queries):
    """CPU and wall time of planner queries; rows from before the per-query clock have none."""
    timed = [q for q in queries if q["cpu_s"] is not None]
    return {"queries_with_timing": len(timed), "cpu_s_sum": sum(q["cpu_s"] for q in timed) if timed else None,
            "cpu_s_mean": mean([q["cpu_s"] for q in timed]), "wall_s_mean": mean([q["wall_s"] for q in timed]),
            "cpu_s_median": float(np.median([q["cpu_s"] for q in timed])) if timed else None}


def capped(row):
    return None if row["outcome"] == "UNKNOWN" or not row["queries"] else any(q["capped"] for q in row["queries"])


@lru_cache(maxsize=None)
def failed_as(*kinds):
    """A failure of one of these classes; unknown where the row could not tell the classes apart."""
    def value(row):
        return None if row["outcome"] == "UNKNOWN" or row["class"] == NOT_SEPARATED else row["class"] in kinds
    return value


def diversity(head, groups):
    """Cells whose trials gave identical motions, from lists of rows (one list per cell)."""
    known = [g for g in groups if all(r and r["outcome"] != "UNKNOWN" and r.get("witness") is not None for r in g)]
    rows = []
    for label, part in (("all cells", known), ("cells where every trial is contact-free", [
            g for g in known if all(r["outcome"] == CF for r in g)])):
        distinct = [len({r["witness"] for r in g}) for g in part]
        rows.append({**head, "cells": label, "n": len(part), "of_cells": len(groups),
                     "identical_witnesses_k": sum(d == 1 for d in distinct),
                     "identical_witnesses_pct": clean(100 * np.mean([d == 1 for d in distinct])) if part else None,
                     "mean_distinct_witness_sets": mean(distinct),
                     "same_grasps_chosen_k": sum(len({r["chosen"] for r in g}) == 1 for g in part),
                     "same_outcome_k": sum(len({r["outcome"] for r in g}) == 1 for g in part)})
    return rows

# ---------------------------------------------------------------------------- Experiment F


class Modified:
    """Labelled modified checks, always paired with the unmodified ikB4 row at the same seeds. Never pooled."""

    def __init__(self, data, tier, boot_for):
        f = data.cfg["experiment_F"]
        self.data, self.tier, self.name = data, tier, SHORT[tier]
        self.mods, self.budget, self.pair = f["modified"], f["budget"], tuple(int(v) for v in f["seed_pair"])
        self.heights = [float(h) for h in f["heights_cm"]]
        self.extra = [float(h) for h in f["extra_heights_cm_B_roots"]]
        self.boot_for, self.scenes = boot_for, data.scenes("F", tier)
        self.L = np.array([data.meta[s]["L"] for s in self.scenes])
        self.boot = boot_for(self.scenes)

    def cells(self, h, mod, endpoint="CF", scenes=None, budget=None):
        scenes = self.scenes if scenes is None else scenes
        exp = "A" if mod is None else "F"
        return self.data.grid(exp, self.tier, scenes, [(h, 0, budget or self.budget, *self.pair, mod)],
                              ENDPOINT.get(endpoint, endpoint))

    def against_nominal(self):
        """Every height minus height 0 under the same check: a relaxed shelf against relaxed nominal (PA23)."""
        sub = [s for s in self.scenes if self.data.meta[s].get("sub_B")]
        rows = []
        for heights, scenes, label in ((self.heights, self.scenes, "all scenes of the experiment"),
                                       (self.extra, sub, "Experiment B roots only")):
            items = []
            for h in [h for h in heights if h] if scenes else ():
                for mod in (None, *self.mods):
                    for name, population, value in OUTCOMES:
                        head = {"tier": self.name, "outcome": name, "population": population, "scenes": label, "h_cm": h,
                                "against_h_cm": 0., "modified_check": mod or "none (ikB4)", "seeds": str(self.pair)}
                        items.append((head, population == "REPAIR", self.cells(h, mod, value, scenes),
                                      self.cells(0., mod, value, scenes)))
            rows += nominal_rows(items, np.array([self.data.meta[s]["L"] for s in scenes]), scenes, self.boot_for)
        return rows

    def nominal(self, endpoint, mod, h):
        return linear((1., self.cells(h, mod, endpoint)), (-1., self.cells(0., mod, endpoint)))

    def primary(self, endpoint="CF", start="default", mod="all_branches"):
        """Route 2 of the search verdict: ikB4 + all_branches against default, one seed pair (PA17).

        ``start="ikB4"`` gives the step beyond ikB4, which is reported separately."""
        return route(*(self.cells(h, None, endpoint, budget=start) for h in (LOW, HIGH)),
                     *(self.cells(h, mod, endpoint) for h in (LOW, HIGH)))

    def changes(self):
        """Paired change of each modified check at each height."""
        rows = []
        sub = [s for s in self.scenes if self.data.meta[s].get("sub_B")]
        plan = [(self.heights, self.scenes, self.boot, "all scenes of the experiment")]
        if sub:
            plan.append((self.extra, sub, self.boot_for(sub), "Experiment B roots only"))
        for heights, scenes, boot, label in plan:
            items = []
            for endpoint in ENDPOINT:
                for h in heights:
                    base = self.cells(h, None, endpoint, scenes)
                    for mod in self.mods:
                        new = self.cells(h, mod, endpoint, scenes)
                        value = linear((1., new), (-1., base))
                        if value is not None:
                            items.append(({"tier": self.name, "endpoint": endpoint, "modified_check": mod, "h_cm": h,
                                           "population": label, **paired_counts(new, base)}, value))
            rows += boot.table(items)
        return rows

    def gaps(self, endpoint="CF", boot=None, mask=None):
        """Gap at ±12.5 cm under each check, the part removed, and the PA3 more-than-half rule."""
        boot = boot or self.boot
        mask = np.ones(len(self.scenes), bool) if mask is None else mask
        low, high = (self.cells(h, None, endpoint)[mask] for h in (LOW, HIGH))
        rows = boot.table([({"tier": self.name, "endpoint": endpoint, "modified_check": "none (ikB4)",
                             "quantity": "gap"}, linear((1., high), (-1., low)))])
        base = linear((1., high), (-1., low))
        for mod in self.mods:
            new_low, new_high = (self.cells(h, mod, endpoint)[mask] for h in (LOW, HIGH))
            head = {"tier": self.name, "endpoint": endpoint, "modified_check": mod}
            left = linear((1., new_high), (-1., new_low))
            parts = route(low, high, new_low, new_high)
            removed = parts["gap removed"]
            rows += boot.table([({**head, "quantity": "gap"}, left), *(({**head, "quantity": q}, parts[q])
                                                                       for q in ROUTE[2:])])
            if base is None or removed is None:
                continue
            rows.append(ratio(boot, base, removed, {**head, "quantity": "share of the gap removed"}))
        return rows
