"""Independent recount of protocol `rimor-height-v1` from raw rows (task HV-6). Plain Python and NumPy.

    python -m vheight.hv.validate run --config C --panel P --bank B --out OUT.csv --rows RUNS.jsonl ...
           [--manifests M.jsonl ...] [--freeze FREEZE.json] [--confirm CONFIRM.jsonl] [--a1-scenes MANIFEST.jsonl]

`run` was written from the protocol text and the job/row layout alone. It imports nothing from the
analysis code (`stats*`, `figures`) and must stay that way. Output: one flat CSV of named quantities.
Public-safe: scenes appear only as tier, length and panel rank.

Conventions where the protocol leaves a choice
- A cell without a decided row (missing, UNKNOWN, conflicting reruns) counts as "no witness" in the
  estimate. `bound_lo` and `bound_hi` give the estimate if such cells are filled in the worst and best way.
- "Above 0" means that the lower interval end is above 1e-9; "below 5 pp" that the upper end is below 0.05.
- Values are fractions, not percentage points.
"""

import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

import numpy as np

from .config import load, read_jsonl

CF, VWC = "VERIFIED_CONTACT_FREE", "VERIFIED_WITH_CONTACT"
ENDPOINTS = {"CF": (CF,), "VERIFIED": (CF, VWC)}
A1, A0 = "A1_HELDOUT_EVAL", "A0_SEALED_BENCH"
SHORT = {A1: "A1", A0: "A0"}
PREFIX = "rimor-height-v1|"
LOW, MID, HIGH = -12.5, 0.0, 12.5
TRIO = (LOW, MID, HIGH)
R_POLICIES = ("R3_strong_order", "R2_strong", "R1_seeds")      # also the tie order
S1, S2 = "S1_switch", "S2_switch_strong"
MARGIN, EPS = 0.05, 1e-9
MAX_FILL = 10       # unknown cells per scene that are bounded by trying every filling
COLUMNS = ("tier", "endpoint", "subset", "resample", "name", "numerator", "denominator", "estimate",
           "lo95", "hi95", "lo98", "hi98", "bound_lo", "bound_hi", "unknown_cells", "note")


def digest(text):
    return sha256(text.encode()).hexdigest()


def plan_id(sequence):
    plain = [[str(obj), [int(cell[0]), int(cell[1])]] for obj, cell in sequence]
    return digest(json.dumps(plain, sort_keys=True, separators=(",", ":")))


def tidy(x):
    return round(float(x), 12) + 0.0

# ---------------------------------------------------------------------------- rows


def ik_tuple(ik):
    return tuple(int(ik[k]) for k in ("ik_seed", "ik_random_seeds", "ik_limit", "ik_branches"))


def identity(job):
    """What a job is, whichever experiment logged it."""
    if job["kind"] == "trial":
        return ("trial", job["scene_hash"], float(job["h_cm"]), job["plan_hash"], ik_tuple(job["ik"]),
                int(job["rrt_seed"]), job.get("grasp_order"), job.get("modified"))
    if job["kind"] == "policy":
        return "policy", job["scene_hash"], float(job["h_cm"]), job["policy"]
    return job["kind"], job["key"]


def result_of(row):
    """Everything that must agree between two decided rows of one trial."""
    xy = row.get("xy") or {}
    found = [w for part in ("x", "y") for w in (xy.get(part) or {}).get("witnesses") or ()]
    return row["outcome"], row.get("x_bit"), row.get("y_bit"), tuple(map(str, found))


def inconsistent(row):
    """A trial whose outcome does not follow from its own bits (X before Y)."""
    if row["kind"] != "trial" or row["outcome"] in ("UNKNOWN", "INVALID_START", "ABSTAIN"):
        return False
    x, y = row.get("x_bit"), row.get("y_bit")
    expected = ("X_FAIL",) if x == 0 else ("Y_FAIL",) if y == 0 else ENDPOINTS["VERIFIED"]
    return row["outcome"] not in expected or plan_id(row["sequence"]) != row["plan_hash"]


def resolve(rows):
    """{identity: row or None} and counts. A decided row replaces UNKNOWN; conflicts become None."""
    groups, notes = defaultdict(list), Counter()
    for row in rows:
        if row.get("reused_from"):
            notes["stored_rows_ignored"] += 1       # PA25
        else:
            groups[identity(row)].append(row)
    cells = {}
    for key, group in groups.items():
        decided = [r for r in group if r["outcome"] != "UNKNOWN"]
        notes["repeated_rows"] += len(group) - 1
        notes["unknown_replaced"] += bool(decided) * (len(group) - len(decided))
        notes["unknown_final"] += not decided
        notes["outcome_bit_mismatch"] += sum(map(inconsistent, group))
        if len(decided) > 1 and (key[0] != "trial" or len({result_of(r) for r in decided}) > 1):
            notes["decided_conflicts"] += 1
            decided = []
        cells[key] = decided[0] if decided else None
    return cells, notes


def policy_success(row, multiple, accepted):
    """Recounted from the attempts: the first witness finished within multiple x B CPU seconds."""
    ends = [a["cpu_end_s"] for a in row["attempts"] if a["outcome"] in accepted]
    return int(bool(ends) and min(ends) <= multiple * row["base_cpu_s"])

# ---------------------------------------------------------------------------- design


def design(cfg, panel, bank):
    """{(experiment, tier): set of trial and policy identities}, rebuilt from panel, bank and config."""
    out = defaultdict(set)
    a, c, d, f = (cfg["experiment_" + x] for x in "ACDF")

    def ik(budget, seed):
        return ik_tuple({"ik_seed": seed, **cfg["ik_budgets"][budget]})

    for item in panel:
        scene, tier = item["scene_hash"], item["tier"]
        plans = [p["plan_hash"] for p in bank[scene]["plans"]] if scene in bank else []
        first = plans[0] if plans else plan_id([])
        for part, heights in ((a["cross"], a["heights_cm"]), (a["rrt_extra"], a["rrt_extra"]["heights_cm"])):
            for h, b, s, r in product(heights, part["budget"], part["ik_seed"], part["rrt_seed"]):
                out["A", tier].add(("trial", scene, float(h), first, ik(b, s), r, None, None))
        checks = [(h, m) for h in f["heights_cm"] for m in f["modified"]]
        if item["sub_B"]:
            checks += [(h, m) for h in f["extra_heights_cm_B_roots"] for m in f["modified"]
                       if "ceiling_relaxed" in m]
        for h, m in checks:
            out["F", tier].add(("trial", scene, float(h), first, ik(f["budget"], f["seed_pair"][0]),
                                f["seed_pair"][1], None, m))
        if plans:
            for plan, h, (s, r) in product(plans, c["heights_cm"], c["seed_pairs"]):
                out["C", tier].add(("trial", scene, float(h), plan, ik(c["budget"], s), r, None, None))
            for h, policy in product(d["heights_cm"], d["policies"]):
                out["D", tier].add(("policy", scene, float(h), policy))
    return out


class Study:
    """Panel, bank and resolved rows, with one accessor per kind of cell (1, 0 or None)."""

    def __init__(self, cfg, panel, bank, rows):
        self.cfg, self.bank = cfg, {b["scene_hash"]: b for b in bank}
        self.panel = {p["scene_hash"]: p for p in panel}
        self.cells, self.notes = resolve(rows)
        self.plans = {}
        for scene in self.panel:
            plans = sorted(self.bank[scene]["plans"], key=lambda p: p["slot"]) if scene in self.bank else []
            self.plans[scene] = [(p["plan_hash"], len(p["sequence"])) for p in plans] or [(plan_id([]), 0)]

    def trial(self, scene, h, budget, ik_seed, rrt, endpoint, plan=None, modified=None):
        ik = ik_tuple({"ik_seed": ik_seed, **self.cfg["ik_budgets"][budget]})
        row = self.cells.get(("trial", scene, float(h), plan or self.plans[scene][0][0], ik, rrt, None,
                              modified))
        return None if row is None else int(row["outcome"] in ENDPOINTS[endpoint])

    def policy(self, scene, h, name, multiple, endpoint):
        row = self.cells.get(("policy", scene, float(h), name))
        return None if row is None else policy_success(row, multiple, ENDPOINTS[endpoint])

    def tiers(self):
        return sorted({p["tier"] for p in self.panel.values()}, key=lambda t: (t != A1, t != A0, t))

# ---------------------------------------------------------------------------- per-scene values


def linear(terms):
    """terms = [(coefficient, cell)]. Returns (value, lowest, highest, unknown cells, cells)."""
    value = sum(c * (x or 0) for c, x in terms)
    gaps = [c for c, x in terms if x is None]
    return (value, value + sum(c for c in gaps if c < 0), value + sum(c for c in gaps if c > 0),
            len(gaps), len(terms))


def mean_of(cells, scale=1.0):
    cells = list(cells)
    return [(scale / len(cells), x) for x in cells]


def minus(terms):
    return [(-c, x) for c, x in terms]


def bounded(function, cells, wide=(-1.0, 1.0)):
    """Several numbers computed from the cells at once: {name: (value, lowest, highest, unknown, cells)}."""
    gaps = [i for i, x in enumerate(cells) if x is None]
    value = function([x or 0 for x in cells])
    low, high = dict(value), dict(value)
    if len(gaps) > MAX_FILL:
        low, high = ({k: w for k in value} for w in wide)
    elif gaps:
        for fill in product((0, 1), repeat=len(gaps)):
            trial = list(cells)
            for i, x in zip(gaps, fill):
                trial[i] = x
            for name, x in function(trial).items():
                low[name], high[name] = min(low[name], x), max(high[name], x)
    return {k: (value[k], low[k], high[k], len(gaps), len(cells)) for k in value}

# ---------------------------------------------------------------------------- Experiment C


def choices(s, train, plans):
    """Plans chosen on two training seeds. s[p][h][seed] in {0, 1}; plans = [(hash, length)]."""
    n_h, index = len(s[0]), range(len(plans))
    at = [[sum(s[p][h][k] for k in train) for h in range(n_h)] for p in index]
    total = [sum(at[p]) for p in index]

    def best(*scores):
        return min(index, key=lambda p: (*(-score[p] for score in scores), plans[p][1], plans[p][0]))

    here = [[at[p][h] for p in index] for h in range(n_h)]
    return {"fixed": best(total), "per_height": [best(here[h]) for h in range(n_h)],
            "pooled": [best(here[h], total) for h in range(n_h)]}


def held_out(s, plans):
    """Three-fold held-out-seed comparisons of one scene, averaged over folds and heights."""
    n_h, folds, sums = len(s[0]), range(len(s[0][0])), Counter()
    for test in folds:
        pick = choices(s, [k for k in folds if k != test], plans)
        for h in range(n_h):
            per, pooled = s[pick["per_height"][h]][h][test], s[pick["pooled"][h]][h][test]
            fixed, original = s[pick["fixed"]][h][test], s[0][h][test]
            others = [j for j in range(n_h) if j != h]
            foreign = sum(s[pick["per_height"][j]][h][test] for j in others) / len(others)
            foreign_pooled = sum(s[pick["pooled"][j]][h][test] for j in others) / len(others)
            sums.update({"C.score.per_height": per, "C.score.pooled": pooled, "C.score.fixed": fixed,
                         "C.score.original": original, "P2": per - fixed, "P2_pooled": pooled - fixed,
                         "P2_matched": per - foreign, "P2_matched_pooled_ties": pooled - foreign_pooled,
                         "fixed_minus_original": fixed - original})
    return {k: v / (len(folds) * n_h) for k, v in sums.items()}


def coverage(s, need):
    """Best plan per height against the best single plan, in sample, and the common-plan counts."""
    n_h, n_k = len(s[0]), len(s[0][0])
    wins = [[sum(cell) for cell in plan] for plan in s]
    best_each = sum(max(w[h] for w in wins) for h in range(n_h)) / (n_h * n_k)
    best_one = max(sum(w) for w in wins) / (n_h * n_k)
    every = all(any(w[h] >= need for w in wins) for h in range(n_h))
    common = any(all(x >= need for x in w) for w in wins)
    return best_each - best_one, int(common), int(every and not common)


def plan_measures(study, scene, endpoint):
    """All Experiment C numbers of one REPAIR scene."""
    c, plans = study.cfg["experiment_C"], study.plans[scene]
    heights, pairs = c["heights_cm"], c["seed_pairs"]
    cells = [study.trial(scene, h, c["budget"], s, r, endpoint, plan=p) for p, _ in plans
             for h in heights for s, r in pairs]

    def compute(flat):
        it = iter(flat)
        s = [[[next(it) for _ in pairs] for _ in heights] for _ in plans]
        out = held_out(s, plans)
        gap, out["C.common_plan.2of3"], out["C.no_common_plan.2of3"] = coverage(s, 2)
        _, out["C.common_plan.3of3"], out["C.no_common_plan.3of3"] = coverage(s, 3)
        out["C.in_sample_gap"] = gap
        for i, h in enumerate(heights):
            out[f"C.rate.original.h{h:+g}"] = sum(s[0][i]) / len(pairs)
            out[f"C.rate.bank.h{h:+g}"] = sum(map(sum, (p[i] for p in s))) / (len(pairs) * len(plans))
        return out
    return bounded(compute, cells)

# ---------------------------------------------------------------------------- all contrasts


def measures(study, tier, endpoint, strongest):
    """{name: {scene: (value, low, high, unknown, cells)}} for one tier and endpoint."""
    out, cfg = defaultdict(dict), study.cfg
    a, d, f = cfg["experiment_A"], cfg["experiment_D"], cfg["experiment_F"]
    crossed = [(s, r) for s in a["cross"]["ik_seed"] for r in a["cross"]["rrt_seed"]]
    extra = [(s, r) for s in a["rrt_extra"]["ik_seed"] for r in a["rrt_extra"]["rrt_seed"]]

    for scene, item in study.panel.items():
        if item["tier"] != tier:
            continue

        def put(name, terms):
            out[name][scene] = linear(terms)

        def base(budget, h, seeds=crossed, scale=1.0):
            return mean_of([study.trial(scene, h, budget, s, r, endpoint) for s, r in seeds], scale)

        def check(name, h, scale=1.0):
            return mean_of([study.trial(scene, h, f["budget"], *f["seed_pair"], endpoint, modified=name)], scale)

        one = [tuple(f["seed_pair"])]
        for budget in ("default", "ikB4"):
            for h in a["heights_cm"]:
                put(f"A.rate.{budget}.mean.h{h:+g}", base(budget, h))
                for s, r in crossed + (extra if h in TRIO else []):
                    put(f"A.rate.{budget}.ik{s}rrt{r}.h{h:+g}", base(budget, h, [(s, r)]))
            for h in (5.0, 7.5, 12.5):
                put(f"A.gap.{budget}.mean.{h:g}", base(budget, h) + base(budget, -h, scale=-1))
            for h in a["heights_cm"]:
                if h != MID:
                    put(f"A.vs_nominal.{budget}.mean.h{h:+g}", base(budget, h) + base(budget, MID, scale=-1))
            for s, r in crossed + extra:
                put(f"A.gap.{budget}.ik{s}rrt{r}.12.5",
                    base(budget, HIGH, [(s, r)]) + base(budget, LOW, [(s, r)], -1))
        put("P1", base("ikB4", HIGH) + base("ikB4", LOW, scale=-1))
        put("P1_default", base("default", HIGH) + base("default", LOW, scale=-1))
        put("P1_reduction", base("default", HIGH) + base("default", LOW, scale=-1)
            + base("ikB4", HIGH, scale=-1) + base("ikB4", LOW))
        for h in a["heights_cm"]:
            put(f"A.gain.ikB4_minus_default.h{h:+g}", base("ikB4", h) + base("default", h, scale=-1))

        for name in f["modified"]:
            put(f"F.gap.{name}", check(name, HIGH) + check(name, LOW, -1))
            for h in TRIO:
                put(f"F.rate.{name}.h{h:+g}", check(name, h))
                if h != MID:
                    put(f"F.vs_nominal.{name}.h{h:+g}", check(name, h) + check(name, MID, -1))
            for budget in ("ikB4", "default"):
                put(f"F.reduction.{name}.vs_{budget}", base(budget, HIGH, one) + base(budget, LOW, one, -1)
                    + check(name, HIGH, -1) + check(name, LOW))
                for h in TRIO:
                    put(f"F.gain.{name}.vs_{budget}.h{h:+g}", check(name, h) + base(budget, h, one, -1))
            if item["sub_B"] and "ceiling_relaxed" in name:
                for h in f["extra_heights_cm_B_roots"]:
                    put(f"F.subB.gain.{name}.vs_ikB4.h{h:+g}", check(name, h) + base("ikB4", h, one, -1))

        if len(study.plans[scene]) > 1 or scene in study.bank:
            for name, value in plan_measures(study, scene, endpoint).items():
                out[name][scene] = value

            def mean_policy(name, multiple, heights=TRIO, scale=1.0):
                return mean_of([study.policy(scene, h, name, multiple, endpoint) for h in heights], scale)

            versus = [("S1-R3", S1, "R3_strong_order"), ("S1-R2", S1, "R2_strong"), ("S1-R1", S1, "R1_seeds"),
                      ("S2-R2", S2, "R2_strong")]
            if strongest:
                versus.append(("S1-strongestR", S1, strongest))
            for m in d["budget_multiples"]:
                for name in d["policies"]:
                    put(f"D.rate.{name}.x{m}.mean", mean_policy(name, m))
                    for h in TRIO:
                        put(f"D.rate.{name}.x{m}.h{h:+g}", mean_policy(name, m, (h,)))
                for label, s, r in versus:
                    put(f"D.{label}.x{m}.mean", mean_policy(s, m) + mean_policy(r, m, scale=-1))
                    for h in TRIO:
                        put(f"D.{label}.x{m}.h{h:+g}", mean_policy(s, m, (h,)) + mean_policy(r, m, (h,), -1))
            put("P3", mean_policy(S1, 4) + mean_policy("R3_strong_order", 4, scale=-1))
    return {name: scenes for name, scenes in out.items()
            if any(unknown < cells for *_, unknown, cells in scenes.values())}      # else NOT_RUN

# ---------------------------------------------------------------------------- weights and bootstrap


class Sample:
    """Stratum weights and one fixed set of resamples for a list of scenes.

    Every quantity uses the same resamples, so all plans, heights and seeds of a scene stay together."""

    def __init__(self, items, weights, resamples, seed, cluster=False):
        self.scenes = [i["scene_hash"] for i in items]
        lengths = np.array([i["L"] for i in items])
        strata = sorted(set(lengths.tolist()))
        share = {l: weights[l] / sum(weights[k] for k in strata) for l in strata}
        rng = np.random.default_rng(seed)
        n = len(items)
        self.point = np.array([share[l] / (lengths == l).sum() for l in lengths.tolist()])
        counts = np.zeros((resamples, n))
        if cluster:
            names = sorted({str(i["cell_key"]) for i in items})
            drawn = rng.multinomial(len(names), [1 / len(names)] * len(names), size=resamples)
            column = {name: j for j, name in enumerate(names)}
            counts = drawn[:, [column[str(i["cell_key"])] for i in items]].astype(float)
        else:
            for l in strata:
                where = np.flatnonzero(lengths == l)
                counts[:, where] = rng.multinomial(len(where), [1 / len(where)] * len(where), size=resamples)
        for l in strata:                       # stratum mean of the drawn scenes, times its share
            where = np.flatnonzero(lengths == l)
            size = counts[:, where].sum(1, keepdims=True)
            with np.errstate(invalid="ignore", divide="ignore"):
                counts[:, where] = counts[:, where] / size * share[l]
        self.boot = counts[np.isfinite(counts).all(1)]     # a cluster draw may miss a whole stratum

    def draws(self, values):
        return self.boot @ np.array(values, float)

    def summary(self, scenes):
        """Estimate, intervals and bounds of {scene: (value, low, high, unknown, cells)}."""
        rows = [scenes[s] for s in self.scenes]
        value, low, high, unknown, _ = (np.array(column, float) for column in zip(*rows))
        q = np.percentile(self.draws(value), [2.5, 97.5, 100 * .05 / 6, 100 - 100 * .05 / 6])
        return {"numerator": tidy(value.sum()), "denominator": len(rows), "estimate": tidy(self.point @ value),
                "lo95": tidy(q[0]), "hi95": tidy(q[1]), "lo98": tidy(q[2]), "hi98": tidy(q[3]),
                "bound_lo": tidy(self.point @ low), "bound_hi": tidy(self.point @ high),
                "unknown_cells": int(unknown.sum())}

    def ratio(self, top, bottom):
        """Interval of top / bottom. A resample whose bottom is not positive counts as infinite."""
        a, b = (self.draws([x[s][0] for s in self.scenes]) for x in (top, bottom))
        r = np.sort(np.where(b > EPS, a / np.where(b > EPS, b, 1), np.inf))
        ends = [r[min(len(r) - 1, int(round(q * (len(r) - 1))))] for q in (.025, .975, .05 / 6, 1 - .05 / 6)]
        a, b = (self.point @ np.array([x[s][0] for s in self.scenes]) for x in (top, bottom))
        return {"numerator": tidy(a), "denominator": tidy(b), "estimate": tidy(a / b) if b > EPS else "",
                **dict(zip(("lo95", "hi95", "lo98", "hi98"), map(tidy, ends)))}


def tier_weights(study, tier):
    """Executed source frequencies; tiers outside the config (pilot) fall back to their own counts."""
    given = study.cfg["source_tier_executed"].get(tier)
    if given:
        return {int(k): v for k, v in given.items()}
    return Counter(p["L"] for p in study.panel.values() if p["tier"] == tier)

RATIOS = {"route1.share_left": ("P1", "P1_default"),
          "route2.share_left": ("F.gap.all_branches", "A.gap.default.ik7rrt0.12.5"),
          "slab.share_removed": ("F.reduction.ceiling_relaxed.vs_ikB4", "A.gap.ikB4.ik7rrt0.12.5"),
          "both.share_removed": ("F.reduction.all_branches+ceiling_relaxed.vs_ikB4", "A.gap.ikB4.ik7rrt0.12.5")}


def summarise(study, values, tier, subset=None, cluster=False):
    """Rows of all measures of a tier, for all scenes or for a subset of scenes."""
    boot, weights = study.cfg["statistics"]["bootstrap"], tier_weights(study, tier)
    groups, out = {}, {}

    def sample(scenes):
        key = tuple(s for s in study.panel if s in scenes and (subset is None or s in subset))
        if key and key not in groups:
            groups[key] = Sample([study.panel[s] for s in key], weights, boot["resamples"], boot["seed"], cluster)
        return groups.get(key)

    for name, scenes in values.items():
        if (group := sample(scenes)) is not None:
            out[name] = group.summary(scenes)
    for name, (top, bottom) in RATIOS.items():
        if top in out and bottom in out:
            out[name] = sample(values[top]).ratio(values[top], values[bottom])
    return out

# ---------------------------------------------------------------------------- paired counts


def paired(study, tier, endpoint):
    """Counts of scenes: only the first passes, only the second, both, neither, undecided."""
    out, scenes = {}, [s for s, p in study.panel.items() if p["tier"] == tier]
    a, d, f = (study.cfg["experiment_" + x] for x in "ADF")

    def count(name, pairs):
        c = Counter("undecided" if None in p else ("neither", "only_second", "only_first", "both")[2 * p[0] + p[1]]
                    for p in pairs)
        if c["undecided"] < len(pairs):
            out.update({f"{name}.{k}": (c[k], len(pairs)) for k in
                        ("only_first", "only_second", "both", "neither", "undecided")})

    crossed = [(s, 0) for s in a["cross"]["ik_seed"]]
    extra = [(s, r) for s in a["rrt_extra"]["ik_seed"] for r in a["rrt_extra"]["rrt_seed"]]
    for budget in ("default", "ikB4"):
        for h1, h2 in ((HIGH, LOW), (7.5, -7.5), (5.0, -5.0), (LOW, MID), (HIGH, MID)):
            for s, r in crossed + (extra if h1 in TRIO else []):
                count(f"paired.A.{budget}.ik{s}rrt{r}.h{h1:+g}_vs_h{h2:+g}",
                      [(study.trial(x, h1, budget, s, r, endpoint), study.trial(x, h2, budget, s, r, endpoint))
                       for x in scenes])
    for h in a["heights_cm"]:
        for s, r in crossed + (extra if h in TRIO else []):
            count(f"paired.A.ikB4_vs_default.ik{s}rrt{r}.h{h:+g}",
                  [tuple(study.trial(x, h, b, s, r, endpoint) for b in ("ikB4", "default")) for x in scenes])
    for name, h, budget in product(f["modified"], TRIO, ("ikB4", "default")):
        count(f"paired.F.{name}_vs_{budget}.h{h:+g}",
              [(study.trial(x, h, "ikB4", 7, 0, endpoint, modified=name),
                study.trial(x, h, budget, 7, 0, endpoint)) for x in scenes])
    repair = [s for s in scenes if s in study.bank]
    for (one, two), h, m in product(((S1, "R3_strong_order"), (S1, "R2_strong"), (S1, "R1_seeds"),
                                     (S2, "R2_strong")), TRIO, d["budget_multiples"]):
        count(f"paired.D.{one}_vs_{two}.x{m}.h{h:+g}",
              [(study.policy(x, h, one, m, endpoint), study.policy(x, h, two, m, endpoint)) for x in repair])
    return out

# ---------------------------------------------------------------------------- crossovers


def crossover_of(study, scene, endpoint="CF"):
    """The crossing pair with the largest total contrast, or None. A plan with an open cell cannot qualify."""
    c = study.cfg["experiment_C"]
    wins = {}
    for plan, _ in study.plans[scene]:
        cells = [[study.trial(scene, h, c["budget"], s, r, endpoint, plan=plan) for s, r in c["seed_pairs"]]
                 for h in c["heights_cm"]]
        if not any(None in cell for cell in cells):
            wins[plan] = sum(cells[0]), sum(cells[-1])
    root, best = study.panel[scene]["root_id"], None
    for a, b in product(wins, repeat=2):
        (a_low, a_high), (b_low, b_high) = wins[a], wins[b]
        if a_low >= 2 and a_high <= 1 and b_low <= 1 and b_high >= 2:
            contrast = a_low - a_high + b_high - b_low
            rank = (-contrast, digest(f"{PREFIX}crossover|{root}|{a}|{b}"))
            best = min(best or (rank, a, b), (rank, a, b))
    if best is None:
        return None
    return {"scene": scene, "A": best[1], "B": best[2], "contrast": -best[0][0]}


def crossover_scenes(study, endpoint="CF"):
    """Every crossover scene of all tiers, in panel hash order (the selection order)."""
    found = [x for s in study.bank if s in study.panel and (x := crossover_of(study, s, endpoint))]
    return sorted(found, key=lambda x: digest(PREFIX + study.panel[x["scene"]]["root_id"]))


def confirm_ids(study, chosen):
    c = study.cfg["experiment_C"]["confirm"]
    return {("trial", x["scene"], float(h), x[p], ik_tuple({"ik_seed": s, **study.cfg["ik_budgets"][c["budget"]]}),
             r, None, None) for x in chosen for p in "AB" for h in TRIO for s, r in c["seed_pairs"]}


def confirmation(study, x):
    """Reversal (PA16), strict survival and directional survival of one chosen scene; None = open cell."""
    c = study.cfg["experiment_C"]["confirm"]
    n, wins = len(c["seed_pairs"]), {}
    for p, h in product("AB", (LOW, HIGH)):
        cells = [study.trial(x["scene"], h, c["budget"], s, r, "CF", plan=x[p]) for s, r in c["seed_pairs"]]
        wins[p, h] = None if None in cells else sum(cells)
    if None in wins.values():
        return None
    a_low, a_high, b_low, b_high = (wins[k] for k in (("A", LOW), ("A", HIGH), ("B", LOW), ("B", HIGH)))
    return {"reverses": a_low > a_high and b_high > b_low,
            "strict": (a_low, a_high, b_low, b_high) == (n, 0, 0, n),
            "directional": (a_low - b_low) - (a_high - b_high) > 0}

# ---------------------------------------------------------------------------- verdicts


def every(conditions):
    """False if one fails, None (pending) if one is open, else True."""
    values = list(conditions)
    return False if False in values else None if None in values else True


def either(conditions):
    values = list(conditions)
    return True if True in values else None if None in values else False


def verdicts(a1, a0, reversals, level):
    """Section 6 with PA14-PA20 and PA27. ``a1``/``a0``: summaries; level is "95" or "98"."""
    lo, hi = "lo" + level, "hi" + level

    def above(name, table=a1):
        return table[name][lo] > EPS if name in table else None

    def below(name):
        return a1[name][hi] < MARGIN - EPS if name in a1 else None

    def estimate(name, test, table=a1):
        return test(table[name]["estimate"]) if name in table else None

    def half(part, whole, sign):
        """sign +1: part > half of whole; -1: part < half of whole."""
        if part not in a1 or whole not in a1:
            return None
        return sign * (a1[part]["estimate"] - a1[whole]["estimate"] / 2) > EPS

    routes = {
        "route1": ("P1_default", "P1_reduction", "P1", "A.gain.ikB4_minus_default.h-12.5"),
        "route2": ("A.gap.default.ik7rrt0.12.5", "F.reduction.all_branches.vs_default", "F.gap.all_branches",
                   "F.gain.all_branches.vs_default.h-12.5")}
    v = {}
    for route, (gap, reduction, left, gain) in routes.items():
        v[f"{route}.default_gap_above_0"] = above(gap)
        v[f"{route}.reduction_above_0"] = above(reduction)
        v[f"{route}.less_than_half_left"] = half(left, gap, -1)
        v[f"{route}.gain_low_above_0"] = above(gain)
        v[f"{route}.explains_most"] = every(v[f"{route}.{c}"] for c in (
            "default_gap_above_0", "reduction_above_0", "less_than_half_left", "gain_low_above_0"))
        v[f"{route}.left_below_5pp"] = below(left)
        v[f"{route}.closes"] = every((v[f"{route}.explains_most"], v[f"{route}.left_below_5pp"]))
    v["VERDICT.search_explains_most"] = either(v[r + ".explains_most"] for r in routes)
    v["VERDICT.search_closes_gap"] = either(v[r + ".closes"] for r in routes)
    v["common.fixed_minus_original_above_0"] = above("fixed_minus_original")
    v["common.pooled_below_5pp"] = below("P2_pooled")
    v["VERDICT.better_common_plan_suffices"] = every((v["common.fixed_minus_original_above_0"],
                                                      v["common.pooled_below_5pp"]))
    v["signal.matched_above_0"] = above("P2_matched")
    v["signal.reversals_enough"] = reversals
    v["VERDICT.ranking_depends_on_height"] = every((v["signal.matched_above_0"], reversals))
    v["benefit.pooled_above_0"] = above("P2_pooled")
    v["benefit.pooled_at_least_5pp"] = estimate("P2_pooled", lambda x: x >= MARGIN - EPS)
    v["VERDICT.height_aware_selection"] = every((v["VERDICT.ranking_depends_on_height"], v["benefit.pooled_above_0"],
                                                 v["benefit.pooled_at_least_5pp"]))
    v["switching.P3_above_0"] = above("P3")
    v["switching.S1_above_strongest_R"] = above("D.S1-strongestR.x4.mean")
    v["switching.same_direction_A0"] = estimate("D.S1-strongestR.x4.mean", lambda x: x > EPS, a0)
    v["VERDICT.switching_has_value"] = every(v["switching." + c] for c in (
        "P3_above_0", "S1_above_strongest_R", "same_direction_A0"))
    v["slab.gap_positive"] = estimate("A.gap.ikB4.ik7rrt0.12.5", lambda x: x > EPS)
    v["slab.removes_over_half"] = half("F.reduction.ceiling_relaxed.vs_ikB4", "A.gap.ikB4.ik7rrt0.12.5", 1)
    v["slab.reduction_above_0"] = above("F.reduction.ceiling_relaxed.vs_ikB4")
    v["slab.gain_low_above_0"] = above("F.gain.ceiling_relaxed.vs_ikB4.h-12.5")
    v["RULE.slab_mainly_planner_rule"] = every(v["slab." + c] for c in (
        "gap_positive", "removes_over_half", "reduction_above_0", "gain_low_above_0"))
    named = [v[k] for k in v if k.startswith("VERDICT.")]
    v["VERDICT.unresolved"] = {True: False, False: True, None: None}[either(named)]
    v["WORDING.interaction_not_confirmed"] = None if reversals is None else every(
        (v["signal.matched_above_0"], not reversals))
    return v

# ---------------------------------------------------------------------------- reconciliation


def reconcile(cfg, study, rows, manifests, freeze):
    """[(name, numerator, denominator, note)] for manifests, rows and provenance."""
    out, planned = [], defaultdict(set)
    frozen = (freeze or {}).get("files", {})
    expected = design(cfg, list(study.panel.values()), study.bank)
    logged = Counter(r["key"] for r in rows)
    for path, jobs in manifests.items():
        name = Path(path).name
        label = "manifest." + name.removesuffix(".jsonl")
        keys = {j["key"] for j in jobs}
        ids = {identity(j) for j in jobs}
        kinds = {(j["exp"], j.get("tier")) for j in jobs}
        out += [(label + ".jobs", len(jobs), len(keys), "jobs / distinct keys"),
                (label + ".with_row", len(keys & logged.keys()), len(keys), ""),
                (label + ".missing", len(keys - logged.keys()), len(keys), "")]
        if name in frozen:
            same = sha256(Path(path).read_bytes()).hexdigest() == frozen[name]["sha256"]
            out.append((label + ".matches_freeze", int(same and len(jobs) == frozen[name]["lines"]), 1, ""))
        if len(kinds) == 1 and (kind := next(iter(kinds))) in expected:
            out.append((label + ".differs_from_design", len(ids ^ expected[kind]), len(expected[kind]), ""))
        for job in jobs:
            planned[job["key"]].add(name)
    if manifests:
        out += [("manifest.all.unique_keys", len(planned), sum(len(v) for v in planned.values()),
                 "distinct keys / keys counted per manifest"),
                ("rows.not_in_a_manifest", sum(k not in planned for k in logged), len(logged), "")]
    pins = (freeze or {}).get("provenance", {})
    for field in ("code_sha256", "config_sha256", "evaluator_sha256", "teacher_files_sha256"):
        if field in pins:
            out.append((f"rows.{field}_differs", sum((r.get("provenance") or {}).get(field) != pins[field]
                                                     for r in rows), len(rows), ""))
    if freeze:
        policies = [r for r in rows if r["kind"] == "policy"]
        out.append(("rows.policy_base_cpu_differs", sum(r["base_cpu_s"] != freeze["base_cpu_s"] for r in policies),
                    len(policies), ""))
    names = ("repeated_rows", "unknown_replaced", "unknown_final", "decided_conflicts", "stored_rows_ignored",
             "outcome_bit_mismatch")
    out += [("rows." + k, study.notes[k], len(rows), "") for k in names]
    stored = [(r["cf_within"], {str(m): bool(policy_success(r, m, ENDPOINTS["CF"])) for m in r["multiples"]})
              for r in rows if r["kind"] == "policy" and r["outcome"] != "UNKNOWN"]
    out.append(("rows.policy_success_recount_differs", sum(a != b for a, b in stored), len(stored), ""))
    for tier in study.tiers():
        for exp in "ACDF":
            ids = expected[exp, tier]
            found = sum(study.cells.get(i) is not None for i in ids)
            out.append((f"cells.{SHORT.get(tier, tier)}.{exp}.decided", found, len(ids), ""))
    return out

# ---------------------------------------------------------------------------- run


def flag(value):
    return "PENDING" if value is None else int(value)


def recount(cfg, panel, bank, rows, manifests=None, freeze=None, confirm=None, a1_cells=None):
    """All output rows as dictionaries."""
    study, out = Study(cfg, panel, bank, rows), []

    def emit(name, tier="", endpoint="", subset="all", resample="scene", **fields):
        out.append({**dict.fromkeys(COLUMNS, ""), "name": name, "tier": tier, "endpoint": endpoint,
                    "subset": subset, "resample": resample, **fields})

    for name, top, bottom, note in reconcile(cfg, study, rows, manifests or {}, freeze):
        emit(name, resample="", numerator=top, denominator=bottom, note=note)

    # The comparator schedule is fixed on A1 (or on the only tier of a pilot).
    lead = A1 if A1 in study.tiers() else study.tiers()[0]
    first = summarise(study, {k: v for k, v in measures(study, lead, "CF", None).items()
                              if k.startswith("D.rate.") and k.endswith(".x4.mean")}, lead)
    known = [r for r in R_POLICIES if f"D.rate.{r}.x4.mean" in first]
    strongest = max(known, key=lambda r: (round(first[f"D.rate.{r}.x4.mean"]["estimate"], 9),
                                          -R_POLICIES.index(r))) if known else None
    emit("strongest_R", SHORT.get(lead, lead), "CF", resample="", note=strongest or "NOT_RUN")

    main = {}
    for tier in study.tiers():
        short, items = SHORT.get(tier, tier), [p for p in study.panel.values() if p["tier"] == tier]
        clean = {p["scene_hash"] for p in items if not p["leak_cell_in_v34_train"]}
        subsets = [("all", None, False), ("all", None, True), ("cell_clean", clean, False)]
        if tier == A0 and a1_cells is not None:
            apart = {p["scene_hash"] for p in items if p["cell_key"] not in a1_cells}
            subsets.append(("no_A1_layout", apart, False))
        for endpoint in ENDPOINTS:
            values = measures(study, tier, endpoint, strongest)
            for subset, scenes, cluster in subsets:
                table = summarise(study, values, tier, scenes, cluster)
                if (endpoint, subset, cluster) == ("CF", "all", False):
                    main[tier] = table
                for name, fields in table.items():
                    emit(name, short, endpoint, subset, "cluster" if cluster else "scene", **fields)
            for name in [n for n in values if n.startswith(("A.rate", "F.rate"))]:
                for length in sorted({p["L"] for p in items}):
                    cells = [values[name][p["scene_hash"]] for p in items if p["L"] == length]
                    emit(f"{name}.L{length}", short, endpoint, resample="", numerator=tidy(sum(c[0] for c in cells)),
                         denominator=len(cells), estimate=tidy(sum(c[0] for c in cells) / len(cells)))
            for name, (top, bottom) in paired(study, tier, endpoint).items():
                emit(name, short, endpoint, resample="", numerator=top, denominator=bottom)

    # Crossovers of both tiers together, their order, and the confirmation.
    found = crossover_scenes(study)
    chosen = found[:cfg["experiment_C"]["confirm"]["max_scenes"]]
    for tier in study.tiers():
        own = [x for x in found if study.panel[x["scene"]]["tier"] == tier]
        total = sum(s in study.bank for s, p in study.panel.items() if p["tier"] == tier)
        emit("crossover.scenes", SHORT.get(tier, tier), "CF", resample="", numerator=len(own), denominator=total)
        emit("crossover.scenes_strict", SHORT.get(tier, tier), "CF", resample="",
             numerator=sum(x["contrast"] == 6 for x in own), denominator=total)
    checks = {x["scene"]: confirmation(study, x) for x in chosen}
    for number, x in enumerate(found, 1):
        item = study.panel[x["scene"]]
        slots = {p: i for i, (p, _) in enumerate(study.plans[x["scene"]])}
        check = checks.get(x["scene"])
        emit(f"crossover.order.{number:03d}", SHORT.get(item["tier"], item["tier"]), "CF", resample="",
             numerator=x["contrast"], denominator=6,
             note=f"L{item['L']} rank {item['stratum_rank']} slots {slots[x['A']]}>{slots[x['B']]} "
                  f"{'chosen' if number <= len(chosen) else 'not chosen'}"
                  + (" " + " ".join(f"{k}={int(v)}" for k, v in check.items()) if check else ""))
    enough = None
    if confirm is not None:
        ids = {identity(j) for j in confirm if j["kind"] == "trial"}
        emit("confirm.manifest_differs", resample="", numerator=len(ids ^ confirm_ids(study, chosen)),
             denominator=len(ids))
        done = any(i in study.cells for i in ids)
        for scope in ["both"] + study.tiers():
            own = [checks[x["scene"]] for x in chosen if scope in ("both", study.panel[x["scene"]]["tier"])]
            for kind in ("reverses", "strict", "directional"):
                emit(f"confirm.{kind}", SHORT.get(scope, scope), "CF", resample="",
                     numerator=sum(bool(c and c[kind]) for c in own), denominator=len(own),
                     unknown_cells=sum(c is None for c in own))
        count = sum(bool(c and c["reverses"]) for c in checks.values())
        if done or not ids:
            enough = count >= 3 and 3 * count >= len(chosen)
    for level in ("95", "98"):
        for name, value in verdicts(main.get(lead, {}), main.get(A0, {}), enough, level).items():
            emit(name, SHORT.get(lead, lead), "CF", resample="", estimate=flag(value), note=f"level {level}")
    return out


def write_csv(path, rows, columns=COLUMNS):
    with open(path, "w", newline="") as handle:
        writer = csv.DictWriter(handle, columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    run = ap.add_subparsers(dest="cmd", required=True).add_parser("run")
    for name in ("config", "panel", "bank", "out"):
        run.add_argument("--" + name, required=True)
    run.add_argument("--rows", nargs="+", required=True, help="runs.jsonl files, reruns and confirmation included")
    run.add_argument("--manifests", nargs="+", default=[])
    run.add_argument("--freeze")
    run.add_argument("--confirm", help="confirmation manifest; without it the signal verdict stays pending")
    run.add_argument("--a1-scenes", help="scene manifest with tier and cell_key, for the PA6 subset of A0")
    run.add_argument("--tier", choices=("A1", "A0"), help="use only the panel scenes of one tier")
    args = ap.parse_args(argv)
    panel, bank = read_jsonl(args.panel), read_jsonl(args.bank)
    if args.tier:
        panel = [p for p in panel if SHORT.get(p["tier"]) == args.tier]
    scenes = {p["scene_hash"] for p in panel}
    rows = [r for path in args.rows for r in read_jsonl(path) if r["scene_hash"] in scenes]
    cells = {m["cell_key"] for m in read_jsonl(args.a1_scenes) if m["tier"] == A1} if args.a1_scenes else None
    result = recount(load(args.config), panel, [b for b in bank if b["scene_hash"] in scenes], rows,
                     {path: read_jsonl(path) for path in args.manifests},
                     json.loads(Path(args.freeze).read_text()) if args.freeze else None,
                     read_jsonl(args.confirm) if args.confirm else None, cells)
    write_csv(args.out, result)
    print(f"{len(result)} quantities, {len(rows)} rows")


if __name__ == "__main__":
    main()
