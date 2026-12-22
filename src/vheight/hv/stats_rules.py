"""How often each verdict of §6 is reached in simulated studies with a known truth. Synthetic, never evidence.

    python -m vheight.hv.stats_rules --config C --out DIR [--reps 400] [--resamples 1000] [--seed 1]

Outcomes are independent draws from stated logistic models; the choices, contrasts, confirmation rules,
bootstrap and verdict table are the analysis code itself. A, C, D and F are drawn independently.
"""

import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np

from .config import load
from .stats_core import Boot, linear
from .stats_data import markdown, write_table
from .stats_motion import route
from .stats_plans import crossing, needed, scene_contrasts, survival
from .stats_verdict import CLOSES, COMMON, MOST, ROUTES, SIGNAL, SLAB, SUPPORTED, SWITCHING, BENEFIT, judge

A1, A0 = "A1_HELDOUT_EVAL", "A0_SEALED_BENCH"
BASE = {"gap": 20.,             # default-budget gap in pp
        "closed": 0.,           # share of that gap closed by ikB4 (and by ikB4 + all_branches)
        "how": "lower",         # the gap closes because the lower shelf improves ("lower") or the higher worsens
        "lift": 0.,             # logit gain of ikB4 at both heights; if set, "closed" is not used
        "slab": 0.,             # share of the ikB4 gap closed by ceiling_relaxed
        "interaction": 0.,      # sd of the plan × height effect, logit
        "plan_sd": 1.2,         # sd of the plan effect, logit
        "original": 0.,         # advantage of the original plan over the other bank plans, logit
        "strong": .7}           # effect of ikB4 on a plan-bank or policy trial, logit
SHORT_NAMES = {MOST: "most", CLOSES: "closes", COMMON: "common plan", SIGNAL: "signal", BENEFIT: "benefit",
               SWITCHING: "switching", "Unresolved": "unresolved", SLAB: "slab (PA3)"}


def sig(x):
    return 1 / (1 + np.exp(-x))


def shift_for(target, normal):
    """Logit shift whose mean success over the sampled scenes is ``target``."""
    low, high = -20., 20.
    for _ in range(50):
        middle = (low + high) / 2
        low, high = (middle, high) if sig(normal + middle).mean() < target else (low, middle)
    return low


class Truth:
    def __init__(self, cfg, change):
        self.p = p = {**BASE, **change}
        self.cfg = cfg
        normal = np.random.default_rng(0).normal(0, 5 ** .5, 200000)       # scene sd 2, scene × height sd 1
        top, gap, left = .65, p["gap"] / 100, p["gap"] / 100 * (1 - p["closed"])
        low, high = (top - left, top) if p["how"] == "lower" else (top - gap, top - gap + left)
        self.default = [shift_for(x, normal) for x in (top - gap, top)]
        self.strong = [shift_for(x, normal) for x in (low, high)]
        if p["lift"]:
            self.strong = [x + p["lift"] for x in self.default]
            low, high = (float(sig(normal + x).mean()) for x in self.strong)
            left = high - low
        self.relaxed = [shift_for(low + p["slab"] * left, normal), self.strong[1]]

    def motion(self, rng, n):
        """Route 1, route 2 and slab contrasts of n scenes."""
        scene = rng.normal(0, 2, n)[:, None] + rng.normal(0, 1, (n, 2))
        draw = lambda shift, h, seeds: (rng.random((n, seeds)) < sig(scene[:, [h]] + shift[h])) * 1.
        default, strong = ([draw(s, h, 2) for h in (0, 1)] for s in (self.default, self.strong))
        out = {}
        for (_, _, *names), new in zip(ROUTES, (strong, [draw(self.strong, h, 1) for h in (0, 1)])):
            old = default if new is strong else [x[:, :1] for x in default]
            parts = list(route(*old, *new).values())
            out.update(zip((names[0], names[4], names[1], names[2], names[3]), parts))
        relaxed = [draw(self.relaxed, h, 1) for h in (0, 1)]
        parts = list(route(*(x[:, :1] for x in strong), *relaxed).values())
        out.update(F_GAP_none=parts[0], F_REMOVED_ceiling_relaxed=parts[2], F_MARGIN_ceiling_relaxed=parts[3],
                   F_GAIN_ceiling_relaxed=parts[4])
        return out

    def bank(self, rng, n, slots=6):
        """Logits of n scenes × slots × 3 heights."""
        p = self.p
        plan = rng.normal(0, p["plan_sd"], (n, slots, 1)) + p["original"] * (np.arange(slots) == 0)[None, :, None]
        return rng.normal(.8, 1.2, (n, 1, 1)) + plan + np.array([-1., 0., -.3]) + rng.normal(
            0, 1, (n, slots, 3)) * p["interaction"]

    def policies(self, rng, logit):
        """Success within 4 × B of R1, R2, R3 and S1 (scenes × heights), from cost draws near the pilot's medians."""
        n, slots, heights = logit.shape
        limit, tries = 4 * self.cfg["experiment_D"]["base_cpu_s"], 14
        first = rng.random((n, heights)) < sig(logit[:, 0])
        cost = lambda ok, strong: rng.lognormal(np.log(20.), .4, ok.shape) * np.where(ok, 1, 1.5) * (2.2 if strong else 1)
        spent = cost(first, False)
        out = {}
        for name, strong, plans, most in (("R1", 0, [0] * 7, 7), ("R2", 1, [0] * 7, 7), ("R3", 1, [0] * tries, tries),
                                          ("S1", 0, [k % slots for k in range(1, tries + 1)], tries)):
            done, used = first & (spent <= limit), spent.copy()
            for k in plans[:most]:
                ok = rng.random((n, heights)) < sig(logit[:, k] + self.p["strong"] * strong)
                used = used + cost(ok, strong)
                done |= ok & (used <= limit)
            out[name] = done * 1.
        return out


def confirm(truth, rng, logits, S, exist):
    """Up to 12 crossover scenes in random order over both tiers, retested with two trials under ikB4."""
    a, b = crossing(S, exist)
    stacks = []
    for i in rng.permutation(np.flatnonzero(a.any(1) & b.any(1)))[:12]:
        swing = S[i, :, 0].sum(-1) - S[i, :, -1].sum(-1)
        pick = [max(np.flatnonzero(m[i]), key=lambda k: sign * swing[k]) for m, sign in ((a, 1), (b, -1))]
        stacks.append(rng.random((2, 3, 2)) < sig(logits[i, pick] + truth.p["strong"])[..., None])
    hits = survival(np.array(stacks) * 1.).sum(0) if stacks else np.zeros(3, int)
    n = len(stacks)
    return {"confirmed": n, "needed": needed(n), "tiers": "A1+A0", "reverses": int(hits[0]), "strict": int(hits[1]),
            "directional": int(hits[2]), "reverses_at_worst": hits[0], "reverses_at_best": hits[0]}


def one(truth, rng, boots):
    """Facts of one simulated study in the form `judge` reads."""
    sizes = {t: b.n for t, b in boots.items()}
    values = {"A1": truth.motion(rng, sizes["all"]), "A0": {}}
    logits = {t: truth.bank(rng, sizes[t]) for t in ("A1", "A0")}
    exist = {t: np.ones((sizes[t], 6), bool) for t in logits}
    S = {t: (rng.random((*x.shape, 3)) < sig(x)[..., None]) * 1. for t, x in logits.items()}
    order = np.tile(np.arange(6), (sizes["A1"], 1))
    contrasts = scene_contrasts(S["A1"], exist["A1"], order)
    bank = {name: linear((1., contrasts[:, [k]])) for k, name in ((0, "P2"), (1, "FIXED_MINUS_ORIGINAL"), (
        3, "P2_POOLED_TIES"), (4, "P2_MATCHED"))}
    runs = {t: truth.policies(rng, x) for t, x in logits.items()}
    best = max(("R3", "R2", "R1"), key=lambda p: boots["A1"].point @ runs["A1"][p].mean(1))
    bank.update(P3=linear((1., runs["A1"]["S1"]), (-1., runs["A1"]["R3"])),
                S1_STRONGEST_R=linear((1., runs["A1"]["S1"]), (-1., runs["A1"][best])))
    rows = boots["all"].table([({"name": k}, v) for k, v in values["A1"].items()])
    rows += boots["A1"].table([({"name": k}, v) for k, v in bank.items()])
    sealed = boots["A0"].table([({"name": "S1_STRONGEST_R"}, linear((1., runs["A0"]["S1"]), (-1., runs["A0"][best])))])
    q = sig(logits["A1"])
    return {"A1": {r["name"]: r for r in rows}, "A0": {r["name"]: r for r in sealed},
            "confirm": confirm(truth, rng, np.concatenate([*logits.values()]), np.concatenate([*S.values()]),
                               np.concatenate([*exist.values()])),
            "gain": 100 * float((q.max(1).mean(1) - q.mean(2).max(1)).mean())}


def scenario(cfg, label, change, reps, boots, seed, sesoi):
    truth, rng = Truth(cfg, change), np.random.default_rng([seed, *label.encode()])
    count, more, sums = Counter(), Counter(), Counter()
    for _ in range(reps):
        facts = one(truth, rng, boots)
        conditions, verdicts = judge(facts, sesoi)
        state = {v["verdict"]: v["state"] for v in verdicts}
        held = {k for k, v in state.items() if v == SUPPORTED}
        count.update(held | ({"Unresolved"} if state["Unresolved"] == "APPLIES" else set()))
        more.update(k + " 98" for k in (v["verdict"] for v in verdicts if v["state_98"] == SUPPORTED))
        for part in ("route 1", "route 2"):
            more[part] += all(c["state"] == "PASS" for c in conditions if c["verdict"] == MOST and c["route"] == part)
        more.update(c["condition"] for c in conditions if c["state"] == "PASS" and c["verdict"] in (COMMON, SIGNAL, BENEFIT)
                    and "(" not in c["condition"])
        more["reversal rule"] += any(c["state"] == "PASS" for c in conditions if "reverse again" in c["condition"])
        for a, b in ((MOST, SLAB), (COMMON, SIGNAL), (COMMON, SWITCHING), (SIGNAL, SWITCHING)):
            more[f"both: {SHORT_NAMES[a]} + {SHORT_NAMES[b]}"] += {a, b} <= held
        for k in ("confirmed", "reverses", "strict", "directional"):
            sums[k] += int(facts["confirm"][k])
        sums["gain"] += facts["gain"]
        for k in ("P2", "P2_POOLED_TIES", "P2_MATCHED", "P1_default", "P1", "P3", "S1_STRONGEST_R"):
            sums[k] += facts["A1"][k]["estimate"]
    head = {"scenario": label, "reps": reps}
    return ({**head, **{short: count[name] / reps for name, short in SHORT_NAMES.items()}},
            {**head, **{k: more[k] / reps for k in sorted(more)}},
            {**head, "oracle_gain_pp": sums.pop("gain") / reps, **{"mean " + k: v / reps for k, v in sums.items()}})


def scenarios():
    out = [(f"interaction {x:g}", {"interaction": x}) for x in (0, .5, 1, 2, 3)]
    out += [(f"interaction {x:g}, original plan strong", {"interaction": x, "original": 1.5}) for x in (0, 1, 3)]
    out += [("no plan effect, no interaction", {"plan_sd": 0.})]
    out += [(f"gap {g:g} pp, search closes {100 * c:g}%", {"gap": g, "closed": c})
            for g in (20., 10.) for c in (0, .25, .5, .75, 1.)]
    out += [("no gap", {"gap": 0.})]
    out += [(f"gap 20 pp, {100 * c:g}% closed by a worse higher shelf", {"closed": c, "how": "higher"}) for c in (.75, 1.)]
    out += [(f"gap 20 pp, search helps both shelves by {x:g} logit", {"lift": x}) for x in (.7, 1.5)]
    out += [(f"gap 20 pp, slab closes {100 * c:g}%", {"slab": c}) for c in (.25, .5, .75, 1.)]
    out += [("gap 20 pp, search closes 75%, slab the rest", {"closed": .75, "slab": 1.}),
            ("gap 20 pp, search closes 50%, slab the rest", {"closed": .5, "slab": 1.})]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--config", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    for name, value in (("reps", 400), ("resamples", 1000), ("seed", 1)):
        ap.add_argument("--" + name, type=int, default=value)
    args = ap.parse_args(argv)
    cfg = load(args.config)
    boots = {}
    for name, tier, least in (("all", A1, 0), ("A1", A1, 1), ("A0", A0, 1)):
        panel, weights = ({int(k): v for k, v in cfg[part][tier].items() if int(k) >= least}
                          for part in ("panel", "source_tier_executed"))
        boots[name] = Boot(np.repeat(list(panel), list(panel.values())), weights, args.seed, len(boots), args.resamples)
    tables = ([], [], [])
    for label, change in scenarios():
        for table, row in zip(tables, scenario(cfg, label, change, args.reps, boots, args.seed,
                                               float(cfg["statistics"]["sesoi_pp"]))):
            table.append(row)
        print(json.dumps(tables[0][-1]), flush=True)
    for name, rows in zip(("verdict_probabilities", "conditions", "means"), tables):
        write_table(args.out, name, [{k: round(v, 3) if isinstance(v, float) else v for k, v in r.items()} for r in rows])
    print(markdown(tables[2]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
