"""Experiment C and the crossover confirmation: held-out plan choice without leakage (protocol §4C, §6).

Success array S: scenes × plan slots × heights × seed pairs. A choice made for held-out seed k sees only
the other seeds; ties go to the shorter plan, then the smaller plan hash. Both are fixed before any run.
"""

from collections import Counter, defaultdict

import numpy as np

from .config import CF
from .jobs import SHORT, crossovers
from .stats_core import bounded, clean, linear
from .stats_data import ENDPOINT
from .stats_motion import diversity

ABSENT = -1e6
CONTRASTS = (
    ("P2", "per-height choice minus one plan for all heights, held-out seed"),
    ("FIXED_MINUS_ORIGINAL", "one plan for all heights minus original, held-out seed"),
    ("ALTERNATIVE_MINUS_ORIGINAL", "best single alternative minus original, held-out seed"),
    ("P2_POOLED_TIES", "P2 with per-height ties broken by the training total over all heights"),
    ("P2_MATCHED", "height-specific information in the trials: plan chosen on two trials at the test height minus "
     "plans chosen on two trials at the other heights; NOT a test of plan ranking (PA27)"),
    ("IN_SAMPLE", "OPTIMISTIC in-sample gap: best plan per height minus best single plan, all seeds"))
PARTS = ("per_height", "fixed", "original", "alternative", "pooled_ties", "other_height")


def priority(plans):
    """Slot order for ties: fewer moves first, then plan hash."""
    return sorted(range(len(plans)), key=lambda i: (len(plans[i]["sequence"]), plans[i]["plan_hash"]))


def first_best(score, order):
    """Slot with the largest score; ``order`` (… × slots) lists slots by tie priority."""
    ranked = np.take_along_axis(score, order, -1)
    return np.take_along_axis(order, ranked.argmax(-1)[..., None], -1)[..., 0]


def choose(train, exist, order):
    """All choices from training trials only. ``train``: scenes × slots × heights × training seeds."""
    n, _, heights, _ = train.shape
    score = np.where(exist[:, :, None], train.sum(-1), ABSENT)       # scenes × slots × heights
    total = score.sum(-1)
    per_height = np.stack([first_best(score[:, :, h], order) for h in range(heights)], 1)
    pooled = np.stack([first_best(1000 * score[:, :, h] + total, order) for h in range(heights)], 1)
    fixed = first_best(total, order)
    others = total.copy()
    others[:, 0] = 2 * heights * ABSENT
    alternative = np.where(exist[:, 1:].any(1), first_best(others, order), 0)
    return {"per_height": per_height, "pooled_ties": pooled, "fixed": np.repeat(fixed[:, None], heights, 1),
            "alternative": np.repeat(alternative[:, None], heights, 1),
            "original": np.zeros((n, heights), int)}


def held_out(S, exist, order):
    """Mean held-out success of every rule: {part: scenes × heights}, averaged over the folds."""
    n, _, heights, seeds = S.shape
    rows, columns = np.arange(n)[:, None], np.arange(heights)[None]
    out = {part: np.zeros((n, heights)) for part in PARTS}
    for k in range(seeds):
        test = S[..., k]
        picks = choose(np.delete(S, k, -1), exist, order)
        for part, plan in picks.items():
            out[part] += test[rows, plan, columns] / seeds
        for h in range(heights):
            for other in range(heights):
                if other != h:
                    out["other_height"][:, h] += test[np.arange(n), picks["per_height"][:, other], h] / (
                        seeds * (heights - 1))
    return out


def scene_contrasts(S, exist, order):
    """scenes × CONTRASTS."""
    v = {k: x.mean(1) for k, x in held_out(S, exist, order).items()}
    rate = np.where(exist[:, :, None], S.mean(-1), -9)
    sample = rate.max(1).mean(1) - rate.mean(-1).max(1)
    return np.column_stack([v["per_height"] - v["fixed"], v["fixed"] - v["original"], v["alternative"] - v["original"],
                            v["pooled_ties"] - v["fixed"], v["per_height"] - v["other_height"], sample])


def crossing(S, exist, strict=False):
    """scenes × slots masks of A plans (good low, bad high) and B plans (the reverse)."""
    seeds = S.shape[-1]
    need, allow = (seeds, 0) if strict else (2, 1)
    low, high = S[:, :, 0].sum(-1), S[:, :, -1].sum(-1)
    return exist & (low >= need) & (high <= allow), exist & (low <= allow) & (high >= need)


def crossing_scenes(S, exist, strict=False):
    a, b = crossing(S, exist, strict)
    return a.any(1) & b.any(1)


def coverage(S, exist, need):
    """Per scene: a common plan, only height-specific plans, or some height without a plan."""
    passes = exist[:, :, None] & (S.sum(-1) >= need)
    common = passes.all(-1).any(1)
    each = passes.any(1).all(-1)
    return np.where(common, "common plan", np.where(each, "only height-specific plans", "a height without a plan"))


def permuted(S, rng):
    """Shuffle the height labels inside every scene × plan × seed pair (seed pairs stay blocks)."""
    order = rng.random(S.shape).argsort(2)
    return np.take_along_axis(S, order, 2)


def height_null(S, exist, seed, draws=2000):
    """Distribution of crossover counts if outcomes were exchangeable over height."""
    rng = np.random.default_rng([seed, 77])
    rate_gap = lambda X: (np.where(exist[:, :, None], X.mean(-1), -9).max(1).mean(1)
                          - np.where(exist[:, None], X.mean((-1, -2)).reshape(len(X), 1, -1), -9).max(-1)[:, 0])
    got = np.array([[crossing_scenes(X, exist).sum(), crossing_scenes(X, exist, True).sum(),
                     (coverage(X, exist, 2) == "only height-specific plans").sum(),
                     (coverage(X, exist, 3) == "only height-specific plans").sum(), 100 * rate_gap(X).mean()]
                    for X in (permuted(S, rng) for _ in range(draws))])
    seen = np.array([crossing_scenes(S, exist).sum(), crossing_scenes(S, exist, True).sum(),
                     (coverage(S, exist, 2) == "only height-specific plans").sum(),
                     (coverage(S, exist, 3) == "only height-specific plans").sum(), 100 * rate_gap(S).mean()])
    return seen, got


class Plans:
    """Cells of Experiment C for one tier."""

    def __init__(self, data, tier, boot_for, seed):
        c = data.cfg["experiment_C"]
        self.data, self.tier, self.name, self.seed = data, tier, SHORT[tier], seed
        self.scenes = data.scenes("C", tier)
        self.L = np.array([data.meta[s]["L"] for s in self.scenes])
        self.boot = boot_for(self.scenes)
        self.heights = [float(h) for h in c["heights_cm"]]
        self.pairs = [tuple(int(v) for v in p) for p in c["seed_pairs"]]
        self.budget, self.slots = c["budget"], int(c["max_plans"])
        self.plans = [data.banks[s]["plans"] for s in self.scenes]
        self.exist = np.array([[k < len(p) for k in range(self.slots)] for p in self.plans])
        self.order = np.array([priority(p) + list(range(len(p), self.slots)) for p in self.plans])
        self.S = {name: self.cells(name) for name in ENDPOINT}
        self.complete = not np.isinf(self.S["CF"][self.exist]).any()

    def cells(self, endpoint):
        spots = [(h, slot, self.budget, *pair, None) for slot in range(self.slots) for h in self.heights
                 for pair in self.pairs]
        flat = self.data.grid("C", self.tier, self.scenes, spots, ENDPOINT[endpoint])
        S = flat.reshape(len(self.scenes), self.slots, len(self.heights), len(self.pairs))
        S[~self.exist] = 0.
        return S

    def values(self, endpoint="CF", mask=None):
        """The CONTRASTS as `Values`, with exact per-scene bounds for unknown cells."""
        mask = np.ones(len(self.scenes), bool) if mask is None else mask
        exist, order = self.exist[mask], self.order[mask]
        if not self.complete:
            return [None] * len(CONTRASTS)
        cells = self.S[endpoint][mask]
        values = bounded(lambda S, i: scene_contrasts(S, exist[i], order[i]), cells)
        parts = held_out(np.nan_to_num(cells), exist, order)
        folds, trials = len(self.pairs), len(cells) * len(self.pairs) * len(self.heights)
        for value, (up, down) in zip(values, (("per_height", "fixed"), ("fixed", "original"),
                                              ("alternative", "original"), ("pooled_ties", "fixed"))):
            value.plus, value.minus = ((int(round(parts[p].sum() * folds)), trials) for p in (up, down))
        return values

    def contrasts(self, endpoint="CF"):
        return self.boot.table([({"tier": self.name, "endpoint": endpoint, "contrast": name, "meaning": meaning}, v)
                                for (name, meaning), v in zip(CONTRASTS, self.values(endpoint))])

    def held_out_rates(self, endpoint="CF"):
        """Held-out success of every choice rule at each height."""
        if not self.complete:
            return []
        def every(S, i):
            """scenes × (parts × (heights, mean)), so that unknown cells are bounded like every contrast."""
            v = held_out(S, self.exist[i], self.order[i])
            return np.column_stack([np.column_stack([v[part], v[part].mean(1)]) for part in PARTS])

        values, n = iter(bounded(every, self.S[endpoint])), len(self.scenes)
        items, folds = [], len(self.pairs)
        for part in PARTS:
            for height in [*self.heights, "mean"]:
                value = next(values)
                cells = n * folds * (len(self.heights) if height == "mean" else 1)
                value.plus = (clean(value.mid.sum() * cells / n), cells)
                items.append(({"tier": self.name, "endpoint": endpoint, "rule": part, "h_cm": height,
                               "unknown_filled_as_failure": int(np.isnan(self.S[endpoint]).sum())}, value))
        return self.boot.table(items)

    def slot_rule(self, endpoint="CF"):
        """One bank slot (edit category) for all scenes, chosen across scenes on training seeds only.

        The choice is repeated inside every bootstrap resample, so its uncertainty is included."""
        if not self.complete:
            return []
        S = np.nan_to_num(self.S[endpoint])
        usable = [k for k in range(1, self.slots) if self.exist[:, k].any()]
        point, draws, chosen = 0., 0., []
        for k in range(len(self.pairs)):
            # a scene without that slot keeps its original plan
            filled = np.where(self.exist[:, :, None], S[..., k], S[:, :1, :, k]).mean(-1)
            train = np.where(self.exist[:, :, None, None], np.delete(S, k, -1),
                             np.delete(S, k, -1)[:, :1]).mean((-1, -2))
            pick = usable[int(clean(self.boot.point @ train)[usable].argmax())]
            chosen.append(pick)
            point += float(self.boot.point @ (filled[:, pick] - filled[:, 0])) / len(self.pairs)
            score, test = clean(self.boot.draws(train))[:, usable], self.boot.draws(filled - filled[:, :1])[:, usable]
            draws = draws + test[np.arange(len(test)), score.argmax(1)] / len(self.pairs)
        lo, hi = clean(100 * np.percentile(draws, (2.5, 97.5)))
        names = [Counter(p[k]["category"] for p in self.plans if k < len(p)).most_common(1)[0][0] for k in chosen]
        return [{"tier": self.name, "endpoint": endpoint, "contrast": "BEST_SLOT_MINUS_ORIGINAL",
                 "meaning": "one bank slot for all scenes, chosen across scenes on training seeds, held-out seed",
                 "n_scenes": len(self.scenes), "estimate": clean(100 * point), "lo95": lo, "hi95": hi,
                 "slot_chosen_per_fold": "/".join(map(str, chosen)), "commonest_category": "/".join(names),
                 "unknown_filled_as_failure": int(np.isnan(self.S[endpoint]).sum())}]

    def slot_rates(self):
        items = []
        for endpoint, S in self.S.items():
            for slot in range(self.slots):
                have = self.exist[:, slot]
                if not have.all():
                    continue
                kinds = Counter(p[slot]["category"] for p in self.plans)
                for h, height in enumerate(self.heights):
                    items.append(({"tier": self.name, "endpoint": endpoint, "slot": slot, "categories": "; ".join(
                        f"{k}={v}" for k, v in kinds.most_common()), "h_cm": height}, linear((1., S[:, slot, h]))))
        return self.boot.table([i for i in items if i[1] is not None])

    def variation(self, endpoint="CF"):
        """How often two trials of one plan disagree: same height and other seed, against other height."""
        if not self.complete:
            return []
        S = self.S[endpoint]
        H, K = len(self.heights), len(self.pairs)

        def disagree(pairs):
            total = []
            for (h, k), (g, j) in pairs:
                a, b = S[:, :, h, k], S[:, :, g, j]
                total.append(np.where(np.isnan(a) | np.isnan(b), np.nan, a != b))
            cells = np.stack(total, -1)
            cells[~self.exist] = 0.
            size = self.exist.sum(1)[:, None, None] * cells.shape[-1]
            return cells * cells.shape[1] * cells.shape[-1] / size, cells
        sets = {"same height, other seed": [((h, k), (h, j)) for h in range(H) for k in range(K) for j in range(k)],
                "other height, same seed": [((h, k), (g, k)) for k in range(K) for h in range(H) for g in range(h)],
                "other height, other seed": [((h, k), (g, j)) for h in range(H) for g in range(h) for k in range(K)
                                             for j in range(K) if j != k]}
        scaled = {}
        items = []
        for label, pairs in sets.items():
            scaled[label], raw = disagree(pairs)
            value = linear((1., scaled[label]))
            value.plus = (int(np.nansum(raw)), int(self.exist.sum()) * len(pairs))
            items.append(({"tier": self.name, "endpoint": endpoint, "pairs_compared": label}, value))
        difference = linear((1., scaled["other height, other seed"]), (-1., scaled["same height, other seed"]))
        difference.plus = difference.minus = (None, None)
        items.append(({"tier": self.name, "endpoint": endpoint, "pairs_compared":
                       "excess of other height over same height (both with another seed)"}, difference))
        return self.boot.table(items)

    def common(self):
        """Scenes with one plan for all heights against scenes with only height-specific witnesses."""
        if not self.complete:
            return []
        rows = []
        for endpoint, S in self.S.items():
            for need in (2, 3):
                kinds = {fill: coverage(np.nan_to_num(S, nan=fill), self.exist, need) for fill in (0., 1.)}
                for label in ("common plan", "only height-specific plans", "a height without a plan"):
                    x = kinds[0.] == label
                    rows.append({"tier": self.name, "endpoint": endpoint, "rule": f"{need} of {len(self.pairs)}",
                                 "scenes_with": label, "k": int(x.sum()), "n": len(x),
                                 "weighted_pct": clean(100 * self.boot.point @ x),
                                 "k_if_unknown_were_witnesses": int((kinds[1.] == label).sum()),
                                 **{f"L{l}_k/n": f"{int(x[self.L == l].sum())}/{int((self.L == l).sum())}"
                                    for l in (1, 2, 3)}})
        return rows

    # ------------------------------------------------------------------ crossovers

    def found(self, endpoint="CF"):
        """The protocol's selection code, fed only with complete plans (no missing and no unknown cell)."""
        table = defaultdict(lambda: defaultdict(lambda: defaultdict(dict)))
        S = self.S[endpoint]
        for i, scene in enumerate(self.scenes):
            for slot, plan in enumerate(self.plans[i][:self.slots]):
                if not np.isnan(S[i, slot]).any():
                    for h, height in enumerate(self.heights):
                        for k, pair in enumerate(self.pairs):
                            table[scene][plan["plan_hash"]][height][pair] = bool(S[i, slot, h, k])
        return crossovers(table, {s: self.data.meta[s]["root_id"] for s in self.scenes}, self.data.cfg)

    def crossover_tables(self):
        """List of crossing scenes and the full plan × height × seed matrix, losing trials included."""
        if not self.complete:
            return [], []
        cases, matrix = [], []
        S = np.where(self.exist[:, :, None, None] & np.isnan(self.S["CF"]), np.nan, self.S["CF"])
        lost = (np.isnan(S).any((2, 3)) & self.exist)
        chosen = {f["scene_hash"]: f for f in self.found()}
        strict = crossing_scenes(np.nan_to_num(S), self.exist & ~lost, True)
        for i, scene in enumerate(self.scenes):
            if scene not in chosen:
                continue
            f, plans = chosen[scene], self.plans[i]
            role = {f["A"]: "A", f["B"]: "B"}
            case = {"tier": self.name, "case": self.data.label[scene], "L": int(self.L[i])}
            slot = {role[p["plan_hash"]]: k for k, p in enumerate(plans) if p["plan_hash"] in role}
            score = {r: [int(np.nansum(S[i, s, h])) for h in range(len(self.heights))] for r, s in slot.items()}
            cases.append({**case, "A_slot": slot["A"], "B_slot": slot["B"], "contrast_of_6": f["contrast"],
                          "selected_pair_strict": f["strict"], "scene_has_strict_pair": bool(strict[i]),
                          **{f"{r}_h{h:+g}": f"{score[r][k]}/{len(self.pairs)}" for r in "AB"
                             for k, h in enumerate(self.heights)},
                          "common_plan_2_of_3": coverage(np.nan_to_num(S[i:i + 1]), self.exist[i:i + 1], 2)[0] ==
                          "common plan", "plans_with_unknown_cells": int(lost[i].sum())})
            for k, plan in enumerate(plans):
                for h, height in enumerate(self.heights):
                    for j, pair in enumerate(self.pairs):
                        planned, row = self.data.get("C", self.tier, (scene, height, k, self.budget, *pair, None))
                        matrix.append({**case, "slot": k, "category": plan["category"], "moves": len(plan["sequence"]),
                                       "role": role.get(plan["plan_hash"], ""), "h_cm": height, "ik_seed": pair[0],
                                       "rrt_seed": pair[1], "outcome": row["outcome"] if row else "MISSING",
                                       "stage": row["stage"] if row else "MISSING",
                                       "contact_free": int(row["outcome"] == CF) if row else None})
        return cases, matrix

    def null(self, draws=2000):
        """Crossover counts against outcomes exchangeable over height within scene × plan × seed pair."""
        return null_rows(self.name, [self], self.seed, draws) if self.complete else []

    def seed_diversity(self):
        """Cells whose three seed pairs gave one and the same motion: they are not three trials."""
        rows = []
        for h in [*self.heights, "all"]:
            groups = [[self.data.get("C", self.tier, (scene, g, slot, self.budget, *pair, None))[1] for pair in self.pairs]
                      for i, scene in enumerate(self.scenes) for slot in range(self.slots) if self.exist[i, slot]
                      for g in self.heights if h in ("all", g)]
            rows += diversity({"tier": self.name, "experiment": "C", "budget": self.budget, "h_cm": h,
                               "seeds": " ".join(map(str, self.pairs))}, groups)
        return rows


def null_rows(label, parts, seed, draws=2000):
    """The table of `Plans.null` for one tier, or for several tiers together."""
    keep = np.concatenate([p.exist & ~np.isnan(p.S["CF"]).any((2, 3)) for p in parts])
    S = np.where(keep[:, :, None, None], np.nan_to_num(np.concatenate([p.S["CF"] for p in parts])), 0.)
    seen, got = height_null(S, keep, seed, draws)
    names = ("scenes with a crossover, primary rule", "scenes with a crossover, strict rule",
             "scenes with only height-specific plans, 2 of 3", "scenes with only height-specific plans, 3 of 3",
             "in-sample per-height gain, pp, unweighted")
    return [{"tier": label, "quantity": name, "n_scenes": len(S), "observed": clean(seen[k]),
             "null_mean": clean(got[:, k].mean()), "null_lo95": clean(np.percentile(got[:, k], 2.5)),
             "null_hi95": clean(np.percentile(got[:, k], 97.5)),
             "p_null_at_least_observed": float((1 + (got[:, k] >= seen[k] - 1e-9).sum()) / (draws + 1)),
             "draws": draws, "null": "height labels shuffled within scene x plan x seed pair"}
            for k, name in enumerate(names)]


# ---------------------------------------------------------------------------- confirmation


CONFIRM_RULES = ("reverses", "survives", "directionally_survives")
CONFIRM_SIGN = np.array([[1, 0, -1], [-1, 0, 1]])[..., None]       # role A, B × low, nominal, high


def survival(cells):
    """The three confirmation rules for cells of shape (…, role A/B, 3 heights, seeds): (…, 3) booleans.

    reverses (PA16): A succeeds more often low than high and B more often high than low.
    survives (strict, §4C): A passes every trial low and none high, B the reverse.
    directionally survives (§4C): A − B is larger low than high."""
    rate = np.asarray(cells, float).mean(-1)
    a_low, a_high, b_low, b_high = rate[..., 0, 0], rate[..., 0, -1], rate[..., 1, 0], rate[..., 1, -1]
    return np.stack([(a_low > a_high) & (b_high > b_low), (a_low == 1) & (a_high == 0) & (b_low == 0) & (b_high == 1),
                     (a_low - b_low) - (a_high - b_high) > 0], -1)


def needed(confirmed):
    """At least one third, minimum three; so fewer than three confirmed scenes cannot pass."""
    return max(3, int(np.ceil(confirmed / 3)))


def confirmation(data, tiers, seed, draws=2000):
    """The selected crossovers under ikB4 and fresh seeds, unknown cells bounded both ways.

    Returns the rows and one summary for all tiers together, which the verdict uses, then one per tier."""
    rule, rows, arrays = data.cfg["experiment_C"]["confirm"], [], []
    heights = [float(h) for h in data.cfg["experiment_C"]["heights_cm"]]
    pairs = [tuple(int(v) for v in p) for p in rule["seed_pairs"]]
    for tier in tiers:
        index = data.index.get(("CONFIRM", tier), {})
        for scene in data.scenes("CONFIRM", tier):
            slots = {role: next(s[2] for s in index if s[0] == scene and s[-1] == role) for role in "AB"}
            stack = np.stack([data.grid("CONFIRM", tier, [scene], [(h, slots[role], rule["budget"], *p, None, role)
                                                                   for h in heights for p in pairs], ENDPOINT["CF"])
                              .reshape(len(heights), len(pairs)) for role in "AB"])
            unplanned = np.isinf(stack).any()
            stack = np.where(np.isinf(stack), np.nan, stack)
            fill = {name: survival(np.where(np.isnan(stack), best, stack)) for name, best in (
                ("_at_worst", CONFIRM_SIGN < 0), ("", 0.), ("_at_best", CONFIRM_SIGN > 0))}
            arrays.append(np.nan_to_num(stack))
            rows.append({"tier": SHORT[tier], "case": data.label[scene], "L": data.meta[scene]["L"],
                         "A_slot": slots["A"], "B_slot": slots["B"],
                         **{f"{r}_h{h:+g}": f"{int(np.nansum(stack[i, k]))}/{len(pairs)}"
                            for i, r in enumerate("AB") for k, h in enumerate(heights)},
                         **{name + side: bool(fill[side][i]) for i, name in enumerate(CONFIRM_RULES) for side in fill},
                         "unknown_cells": int(np.isnan(stack).sum()), "manifest_complete": not unplanned})
    if not rows and not data.confirm_given:
        return [], []
    names = sorted({r["tier"] for r in rows})
    out = [confirmation_summary(rows, arrays, "+".join(names), rule["budget"], seed, draws)]
    for name in names if len(names) > 1 else ():
        mine = [i for i, r in enumerate(rows) if r["tier"] == name]
        out.append(confirmation_summary([rows[i] for i in mine], [arrays[i] for i in mine], name, rule["budget"],
                                        seed, draws))
    return rows, out


def confirmation_summary(rows, arrays, label, budget, seed, draws):
    n = len(rows)
    summary = {"tiers": label, "confirmed": n, "needed": needed(n), "budget": budget, "draws": draws,
               "null": "height labels shuffled within scene x plan x seed pair, unknown = no witness"}
    rng = np.random.default_rng([seed, 78])
    null = np.array([survival(permuted(np.stack(arrays), rng)).sum(0) if rows else np.zeros(3) for _ in range(draws)])
    for i, name in enumerate(CONFIRM_RULES):
        seen = sum(r[name] for r in rows)
        summary.update({name: seen, **{name + side: sum(r[name + side] for r in rows)
                                       for side in ("_at_worst", "_at_best")},
                        name + "_null_mean": float(null[:, i].mean()),
                        name + "_p_null_at_least_observed": float((1 + (null[:, i] >= seen).sum()) / (draws + 1))})
    return summary
