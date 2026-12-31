"""Tables of ``p1b-resolution-v1``. Written before any row of its scenes was read. No names of scenes in the output.

    python -m vheight.p1b.resolution_result --frozen DIR --panel ROWS ... [--offset ROWS ...] [--scan FILE ...] [--triple ROWS --triple-chosen FILE] ... --out DIR

A *loss* is counted from the side of the exact height: +1 if the search at the true height has the better plan at the deadline, -1 if the
one at the assumed height has it, 0 for a tie. A verified plan beats none, then fewer relocations. A crash is no plan.
"""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

import numpy as np

from . import paired, resolution as R
from .final_result import BUDGET, first, lines, plan_at, robot_s

TIMES, NONE, MARGIN, SOLVED_MARGIN, LEVEL = (10, 20, 40, 60, BUDGET), 99, 5., 2.5, .95
KINDS = ("too careful", "too bold", "same size, common set", "same size, other objects")
number = lambda row, t=BUDGET: NONE if (p := plan_at(row, t)) is None else p["relocations"]
loss = lambda exact, other, t=BUDGET: int(np.sign(number(other, t) - number(exact, t)))
rounded = lambda v, k=1: None if v is None or not np.isfinite(v) else round(float(v), k)


def load(files):
    """{(scene, h): {(assumed height, seed): row}}"""
    out = defaultdict(dict)
    for f in files:
        for line in lines(f):
            r = json.loads(line)
            for k, v in (("incumbents", []), ("candidates", []), ("counters", {}), ("cpu_s", r.get("process_cpu_s") or 0.)):
                if r.get(k) is None:
                    r[k] = v
            key = float(r["search_h"]), r["seed"]
            if key in out[r["root_id"], r["h"]]:
                raise ValueError("Two rows for one run")
            out[r["root_id"], r["h"]][key] = r
    return dict(out)


def audit(runs):
    """What must hold in every run: the heights that were asked for were used, nothing was shared, the budget and the method are the same."""
    rows, bad = [r for p in runs.values() for r in p.values()], Counter()
    for r in rows:
        x = r.get("layers")
        if x is None:
            bad["no record of the layers (crash)"] += 1
        else:
            bad["wrong height"] += x["search_h"] != r["search_h"] or x["executor_h"] != r["h"]
            bad["something shared"] += bool(x["shared"])
            bad["same IK starts in search and executor"] += x["ik_seeds"][1] != x["ik_seeds"][0] + 500
        bad["other budget or method"] += r["budget_s"] != BUDGET or r["what"] != f"JDH{R.MOVES}"
        bad["replay rejected"] += r["counters"].get("replay_rejected", 0)
        bad["crash"] += r["stop_reason"] in ("EXCEPTION", "WORKER_EXIT", "ADMIN_WALL")
        bad["verified after the deadline"] += any(i["confirmed_cpu_s"] > BUDGET for i in r["incumbents"])
        bad["only a late plan"] += bool(r["incumbents"]) and plan_at(r) is None
    return {"runs": len(rows), **dict(bad)}


INVALID = ("wrong height", "something shared", "same IK starts in search and executor", "other budget or method")


def demand(name, runs, jobs=None):
    """The audit comes before any number. A run that is not what the protocol says ends the analysis: it has to be done again with the same
    code, not left out. So does a missing run, unless the frozen order was cut by the budget (then without ``jobs``)."""
    found = {"stage": name, **audit(runs)}
    if any(found.get(k) for k in INVALID):
        raise SystemExit(f"{name}: invalid runs {found}")
    if jobs is not None:
        missing = [j for j in jobs if (float(j["search_h"]), j["seed"]) not in runs.get((j["root_id"], j["h"]), {})]
        if missing:
            raise SystemExit(f"{name}: {len(missing)} runs of the list are missing")
    return found


# ------------------------------------------------------------------------------------- comparisons


def refused(row):
    """Different proposals that the executor did not carry out."""
    return len({json.dumps(c["sequence"]) for c in row["candidates"] if not c.get("solved")})


def limits(b, c, n):
    """Loss in points with two-sided 95% limits, and the upper one-sided one of the rule, by two methods."""
    lo, hi = paired.score(b, c, n, 1 - (1 - LEVEL) / 2)
    return {"points": rounded(100 * (b - c) / n, 2), "low": rounded(100 * lo, 2), "high": rounded(100 * hi, 2), "upper_one_sided": rounded(100 * paired.score(b, c, n, LEVEL)[1], 2),
            "upper_conservative": rounded(100 * paired.conservative(b, c, n, LEVEL)[1], 2), "lower_one_sided": rounded(100 * paired.score(b, c, n, LEVEL)[0], 2)}


def compare(pairs, t=BUDGET):
    """``pairs``: [(row at the exact height, row at the assumed one)], one per scene."""
    n, d = len(pairs), [loss(a, b, t) for a, b in pairs]
    x, y = (np.array([number(p[k], t) for p in pairs]) for k in (0, 1))
    both = (x < NONE) & (y < NONE)
    out = {"scenes": n, "exact_better": d.count(1), "equal": d.count(0), "assumed_better": d.count(-1)}
    out |= {f"loss_{k}": v for k, v in limits(d.count(1), d.count(-1), n).items()}
    one, two = int(((x < NONE) & (y == NONE)).sum()), int(((x == NONE) & (y < NONE)).sum())
    out |= {"solved_exact": int((x < NONE).sum()), "solved_assumed": int((y < NONE).sum()), "only_exact": one, "only_assumed": two}
    out |= {f"solved_loss_{k}": v for k, v in limits(one, two, n).items()}
    more = (y - x)[both]
    out |= {"both_solved": int(both.sum()), "assumed_longer": int((more > 0).sum()), "assumed_shorter": int((more < 0).sum()), "mean_extra_relocations": rounded(more.mean(), 3) if len(more) else None,
            "severe_two_more_or_none": int((more >= 2).sum()) + one, "severe_other_way": int((more <= -2).sum()) + two}
    e, f = (np.array([min(first(p[k]), t) for p in pairs]) for k in (0, 1))
    r = [f[w].sum() / e[w].sum() for w in np.random.default_rng(0).integers(0, n, (4000, n))]
    out |= {"first_plan_time_ratio": rounded(f.sum() / e.sum(), 3), "ratio_low": rounded(np.percentile(r, 2.5), 3), "ratio_high": rounded(np.percentile(r, 97.5), 3)}
    return out


def verdict(line, fixed=None):
    """The rule of the protocol for five levels against the exact height. ``fixed``: the line of 0.55 m. If even that shows no loss, these
    scenes could not show one, and "good enough" would mean nothing."""
    if line["loss_upper_one_sided"] < MARGIN and line["solved_loss_upper_one_sided"] < SOLVED_MARGIN:
        return "good enough within the margins" if fixed is None or fixed["loss_lower_one_sided"] > 0 else "undecided: the fixed height loses nothing either"
    if line["loss_lower_one_sided"] > MARGIN or line["solved_loss_lower_one_sided"] > SOLVED_MARGIN:
        return "too coarse"
    return "undecided" + (", a loss is shown but not its size" if line["loss_lower_one_sided"] > 0 else "")


def conditions(runs, scenes, design, name, everyone=False):
    """[(exact row, row of the condition, scene record)]"""
    out = []
    for s in scenes:
        h = s["heights"][0]
        p = runs.get((s["root_id"], h), {})
        a = R.assumed(h)[name]
        if (everyone or design[s["root_id"]]["rank"] < R.SECONDARY) and (h, 0) in p and (a, 0) in p:
            out.append((p[h, 0], p[a, 0], s))
    return out


def describe(rows, name, group="all"):
    n = len(rows)
    good = [r for r in rows if plan_at(r) is not None]
    return {"group": group, "condition": name, "scenes": n, **{f"solved_{t:g}s": sum(plan_at(r, t) is not None for r in rows) for t in TIMES}, "first_plan_capped_s": rounded(np.mean([first(r) for r in rows]), 2),
            "whole_run_cpu_s": rounded(np.mean([r["cpu_s"] for r in rows]), 2), "relocations_if_solved": rounded(np.mean([number(r) for r in good]), 3) if good else None,
            "robot_s_if_solved": rounded(np.mean([robot_s(r) for r in good]), 1) if good else None, "refused_proposals_mean": rounded(np.mean([refused(r) for r in rows]), 2),
            "refused_proposals_median": float(np.median([refused(r) for r in rows])), "runs_with_a_refusal": sum(refused(r) > 0 for r in rows), "peak_mib": max((r.get("peak_rss_kib") or 0) for r in rows) // 1024,
            **{f"K={k}": sum(number(r) == k for r in rows) for k in range(9)}, "no plan": sum(number(r) == NONE for r in rows)}


# ------------------------------------------------------------------------------------------- sets


def size(look):
    return None if look["needed"] is None else min(look["needed"], 7)


def kind(true, assumed):
    """How the smallest sets of objects that have to leave differ, from sampled motions only. None if one height has no set at all."""
    a, b = size(true), size(assumed)
    if a is None or b is None:
        return None
    return KINDS[0] if b > a else KINDS[1] if b < a else KINDS[2] if set(true["sets"]) & set(assumed["sets"]) or a == 7 else KINDS[3]


def gaps(scans):
    """Without any planner: how often two heights at a given distance have no smallest set in common."""
    found = defaultdict(list)
    for x in scans:
        for i, v in enumerate(x["levels"]):
            for w in x["levels"][i + 1:]:
                if (k := kind(v, w)) is not None:
                    found[round(100 * (w["h"] - v["h"]), 2)].append((x["scene"], k))
            if (k := kind(x["at"], v)) is not None and abs(v["h"] - x["h"]) <= .06625 + 1e-9 and v["h"] == R.nearest(x["h"], 5):
                found["real height to the nearest of five"].append((x["scene"], k))
    out = []
    for d, v in sorted(found.items(), key=str):
        names, rng = sorted({s for s, _ in v}), np.random.default_rng(0)
        other = np.array([[sum(k != KINDS[2] for s, k in v if s == n), sum(s == n for s, _ in v)] for n in names])
        w = rng.integers(0, len(names), (4000, len(names)))
        q = other[w, 0].sum(1) / other[w, 1].sum(1)
        out.append({"distance_cm": d, "scenes": len(names), "comparisons": len(v), "no_common_set_pct": rounded(100 * other[:, 0].sum() / other[:, 1].sum()), "low": rounded(100 * np.percentile(q, 2.5)), "high": rounded(100 * np.percentile(q, 97.5)),
                    **{f"upper_height_is_{k}" if k in KINDS[:2] else k: sum(q == k for _, q in v) for k in KINDS}})
    return out


# ------------------------------------------------------------------------------------ both errors


def gathered(runs, chosen):
    """[{careful, bold: [(exact row, wrong row) per seed], case}], only complete ones. The exact row has the same real height and seed."""
    out = []
    for c in chosen:
        x = {"case": c}
        for way in ("careful", "bold"):
            h, a = c[way]
            p = runs.get((c["scene"], h), {})
            x[way] = [(p[h, s], p[a, s]) for s in sorted({s for _, s in p}) if (h, s) in p and (a, s) in p]
        if len(x["careful"]) == len(x["bold"]) == (2 if c["case"] == "triple" else 1):
            out.append(x)
    return out


mean_loss = lambda x, way, t=BUDGET: float(np.mean([loss(e, r, t) for e, r in x[way]]))


def interval(v, draws=10000):
    """Mean over scenes, percentile limits, and the two-sided chance of so large a mean if the sign of every scene were a coin (20,000
    random signs). A rule on ``v`` asks for both, because the percentile limits are too narrow with a handful of scenes that differ."""
    v, rng = np.asarray(v, float), np.random.default_rng(0)
    b = v[rng.integers(0, len(v), (draws, len(v)))].mean(1)
    flips = np.abs((rng.choice([-1, 1], (20000, len(v))) * v).mean(1)) >= abs(v.mean()) - 1e-12
    return {"mean": rounded(v.mean(), 3), "low": rounded(np.percentile(b, 2.5), 3), "high": rounded(np.percentile(b, 97.5), 3), "p_sign_flip": rounded((flips.sum() + 1) / 20001, 4)}


def sided(line):
    return "more often" if line["low"] > 0 and line["p_sign_flip"] < .05 else "less often" if line["high"] < 0 and line["p_sign_flip"] < .05 else "undecided"


def least(x, way):
    """Smallest set at the assumed height, by the look. Above 6 only "more than 6" is known."""
    return min(x["case"]["needed"][str(x["case"][way][1])], 7)


def differences(some):
    """Too careful minus too bold, scene by scene."""
    per = lambda f: [np.mean([f(e, r) for e, r in x["careful"]]) - np.mean([f(e, r) for e, r in x["bold"]]) for x in some]
    lines = [("D: net loss at the deadline", per(loss))]
    lines += [(f"net loss at {t:g} s", [mean_loss(x, "careful", t) - mean_loss(x, "bold", t) for x in some]) for t in TIMES[:-1]]
    lines += [("no plan (more than the exact run)", per(lambda e, r: float(number(r) == NONE) - float(number(e) == NONE))), ("A: longer plan, both solved", per(lambda e, r: float(number(e) < number(r) < NONE))),
              ("B: different refused proposals (more than the exact run)", per(lambda e, r: refused(r) - refused(e))), ("capped time of the first plan, s (more than the exact run)", per(lambda e, r: first(r) - first(e))),
              ("C: net loss at 20 s minus at the deadline, bold minus careful", [(mean_loss(x, "bold", 20) - mean_loss(x, "bold")) - (mean_loss(x, "careful", 20) - mean_loss(x, "careful")) for x in some])]
    if some and some[0]["case"]["case"] == "triple":                          # same real height: the two wrong runs can be compared directly
        lines.insert(1, ("careful run against bold run: +1 if the bold one has the better plan", [np.mean([loss(b, c) for (_, b), (_, c) in zip(x["bold"], x["careful"])]) for x in some]))
    return [{"careful_minus_bold": name, "scenes": len(v), **(z := interval(v)), "verdict": sided(z) if name.startswith("D") else ""} for name, v in lines]


def one_by_one(some):
    out = []
    for way in ("careful", "bold"):
        for t in TIMES:
            pairs = [q for x in some for q in x[way]]
            out.append({"error": way, "by_s": t, "scenes": len(some), "runs": len(pairs), **{f"loss_{k}": v for k, v in interval([mean_loss(x, way, t) for x in some]).items()}, "scenes_lost_with_every_seed": sum(all(loss(e, r, t) > 0 for e, r in x[way]) for x in some),
                        "exact_better": sum(loss(e, r, t) > 0 for e, r in pairs), "exact_worse": sum(loss(e, r, t) < 0 for e, r in pairs), "longer_plans": sum(number(e, t) < number(r, t) < NONE for e, r in pairs),
                        "no_plan": sum(number(r, t) == NONE for _, r in pairs), "no_plan_exact": sum(number(e, t) == NONE for e, _ in pairs), "refused_median": float(np.median([refused(r) for _, r in pairs])), "refused_median_exact": float(np.median([refused(e) for e, _ in pairs]))})
    return out


def forced(some):
    """How much of the loss is there by construction. A plan found at the assumed height moves at least as many objects as its smallest set
    there (THEORY, proposition 16), as far as the look with its own IK starts knows this set."""
    out = []
    for way in ("careful", "bold"):
        q = [(e, r, least(x, way)) for x in some for e, r in x[way]]
        is_forced = [number(e) < k for e, _, k in q]
        free = [loss(e, r) for (e, r, _), f in zip(q, is_forced) if not f]
        out.append({"error": way, "runs": len(q), "plan_shorter_than_the_set_assumed": sum(number(r) < k for _, r, k in q), "loss_forced": sum(is_forced), "lost": sum(loss(e, r) > 0 for e, r, _ in q),
                    "lost_and_forced": sum(loss(e, r) > 0 and f for (e, r, _), f in zip(q, is_forced)), "not_forced_runs": len(free), "not_forced_lost": sum(v > 0 for v in free), "not_forced_won": sum(v < 0 for v in free)})
    return out


def noise(some):
    """The same condition with two seeds, first against second: what sampling alone does."""
    out = []
    for name, way, k in (("exact", "careful", 0), ("too careful", "careful", 1), ("too bold", "bold", 1)):
        d = [loss(x[way][0][k], x[way][1][k]) for x in some if len(x[way]) == 2]
        out.append({"condition": name, "scenes": len(d), "seed_0_better": d.count(1), "equal": d.count(0), "seed_1_better": d.count(-1)})
    return out


# ------------------------------------------------------------------------------------------- main


def main(argv=None):
    from .table import write
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--frozen", type=Path, required=True)
    ap.add_argument("--panel", nargs="+", required=True)
    for name in ("offset", "scan", "offset-scan", "triple", "triple-chosen", "crossed", "crossed-chosen"):
        ap.add_argument("--" + name, nargs="*", default=[])
    ap.add_argument("--cut", action="store_true", help="the budget ended the panel early: analyse the scenes that are complete")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    scenes, design = R.read(a.frozen / "panel/scenes.jsonl"), json.loads((a.frozen / "design.json").read_text())
    runs, scans = load(a.panel), [x for f in a.scan for x in R.read(f)]
    checks = [demand("panel", runs, None if a.cut else R.panel(scenes, design))]
    main_ = conditions(runs, scenes, design, "five", True)
    line = compare([p[:2] for p in main_])
    known = conditions(runs, scenes, design, "fixed")
    line = {"contrast": "five levels against exact, all scenes (PRIMARY)", "verdict": verdict(line, compare([p[:2] for p in known])), "mean_error_cm": rounded(100 * np.mean([abs(p[1]["search_h"] - p[1]["h"]) for p in main_]), 2), **line}
    print(json.dumps(line, indent=1))
    group = lambda s: [("all", 1), (R.band(s["heights"][0]) + " shelf", 1), ("9-10 others" if s["n_objects"] <= 10 else "11-12 others", 1)]
    table, more, times, curves = [line], [], [], []
    for name in ("fixed", "three", "five", "nine"):
        some = conditions(runs, scenes, design, name)
        if some:
            table.append({"contrast": f"{name} against exact, scenes with all conditions", "verdict": "", "mean_error_cm": rounded(100 * np.mean([abs(p[1]["search_h"] - p[1]["h"]) for p in some]), 2), **compare([p[:2] for p in some])})
            times += [{"condition": name, "by_s": t, **compare([p[:2] for p in some], t)} for t in TIMES]
    times += [{"condition": "five, all scenes", "by_s": t, **compare([p[:2] for p in main_], t)} for t in TIMES]
    for name, everyone in (("five", True), ("fixed", False), ("three", False), ("nine", False)):
        by = defaultdict(list)
        for e, r, s in conditions(runs, scenes, design, name, everyone):
            for g, _ in group(s)[1:]:
                by[g].append((e, r))
        more += [{"condition": name, "group": g, **compare(v)} for g, v in sorted(by.items())]
    for g, lo, hi in (("error below 2 cm", 0, .02), ("error 2 to 5 cm", .02, .05), ("error above 5 cm", .05, 1)):
        v = [p[:2] for p in main_ if lo <= abs(p[1]["search_h"] - p[1]["h"]) < hi]
        more += [{"condition": "five", "group": g, **compare(v)}] if v else []
    write(a.out / "primary_and_conditions.csv", table), write(a.out / "over_time.csv", times), write(a.out / "by_group.csv", more)
    rows = {"exact": [p[0] for p in conditions(runs, scenes, design, "exact")], **{n: [p[1] for p in conditions(runs, scenes, design, n)] for n in ("nine", "five", "three", "fixed")}}
    write(a.out / "summary.csv", [describe(v, n, "all conditions") for n, v in rows.items() if v] + [describe([p[k] for p in main_], n, "all scenes") for n, k in (("exact", 0), ("five", 1))])
    for n, v in rows.items():
        curves += [{"condition": n, "cpu_s": t, "solved_pct": rounded(100 * np.mean([plan_at(r, t) is not None for r in v]), 2)} for t in (*range(0, 93, 2), BUDGET) if v]
    write(a.out / "curve.csv", curves)
    # equal weight per cm of height instead of per band
    width, count = {b: hi - lo for b, (lo, hi) in R.BANDS.items()}, Counter(R.band(p[2]["heights"][0]) for p in main_)
    w = np.array([width[R.band(p[2]["heights"][0])] / count[R.band(p[2]["heights"][0])] for p in main_])
    d, sv = np.array([loss(*p[:2]) for p in main_]), np.array([(number(p[0]) < NONE) - (number(p[1]) < NONE) for p in main_], float)
    write(a.out / "uniform_height.csv", [{"what": k, "points": rounded(100 * (w * v).sum() / w.sum(), 2)} for k, v in (("net loss, five levels", d), ("solved loss, five levels", sv))])
    everything = [(abs(q[0] - k[1]), q[0] - k[1], loss(p[k[1], 0], r), k[0]) for k, p in runs.items() if (k[1], 0) in p for q, r in p.items() if q[0] != k[1] and q[1] == 0]
    if a.offset:
        off = load(a.offset)
        checks.append(demand("offset", off, None if a.cut else R.panel(scenes, design, True)))
        looks, out = {x["scene"]: x for x in [y for f in a.offset_scan for y in R.read(f)]}, []
        found = []
        for (s, h), p in off.items():
            e = runs.get((s, h), {}).get((h, 0))
            low, high = (p.get((round(h + z * R.OFFSET, 6), 0)) for z in (-1, 1))
            if None not in (e, low, high):
                kinds = [kind(looks[s]["at"], v) for v in looks[s]["levels"]] if s in looks else [None, None]
                found.append((e, low, high, kinds))
                everything += [(R.OFFSET, -R.OFFSET, loss(e, low), s), (R.OFFSET, R.OFFSET, loss(e, high), s)]
        for name, k in (("assumed 8 cm too low", 1), ("assumed 8 cm too high", 2)):
            out.append({"contrast": name, "sets": "all", **compare([(f[0], f[k]) for f in found])})
            for q in KINDS:
                v = [(f[0], f[k]) for f in found if f[3][k - 1] == q]
                out += [{"contrast": name, "sets": q, **compare(v)}] if v else []
        for q in KINDS:
            v = [(f[0], f[k]) for f in found for k in (1, 2) if f[3][k - 1] == q]
            out += [{"contrast": "either sign (up to two per scene)", "sets": q, **compare(v)}] if v else []
        write(a.out / "offset.csv", out)
        print("offset scenes", len(found), "| too high minus too low", interval([loss(f[0], f[2]) - loss(f[0], f[1]) for f in found]), "| with both errors", sum(set(KINDS[:2]) == set(f[3]) for f in found))
    edges, sized = (0, .0331250001, .0662500001, .1325000001, .20, .40), []
    for lo, hi in zip(edges, edges[1:]):
        for name, sign in (("both", 0), ("assumed too low", -1), ("assumed too high", 1)):
            v = [q for q in everything if lo < q[0] <= hi and (not sign or q[1] * sign > 0)]
            if v:
                by = defaultdict(list)
                for q in v:
                    by[q[3]].append(q[2])
                some = np.array([[sum(x), len(x)] for x in by.values()])          # whole scenes are drawn again: one scene gives several runs
                draws = some[np.random.default_rng(0).integers(0, len(some), (4000, len(some)))].sum(1)
                sized.append({"error_cm_above": rounded(100 * lo, 2), "error_cm_up_to": rounded(100 * hi, 2), "sign": name, "runs": len(v), "scenes": len({q[3] for q in v}), "exact_better": sum(q[2] > 0 for q in v), "assumed_better": sum(q[2] < 0 for q in v),
                              "loss_points": rounded(100 * np.mean([q[2] for q in v])), "low": rounded(np.percentile(100 * draws[:, 0] / draws[:, 1], 2.5)), "high": rounded(np.percentile(100 * draws[:, 0] / draws[:, 1], 97.5)),
                              "mean_error_cm": rounded(100 * np.mean([q[0] for q in v]))})
    write(a.out / "by_error.csv", sized)
    if scans:
        write(a.out / "sets_by_distance.csv", gaps(scans))
        out, by = [], {x["scene"]: x for x in scans}
        for name in ("five", "three"):
            groups = defaultdict(list)
            for e, r, s in conditions(runs, scenes, design, name, name == "five"):
                x = by.get(s["root_id"])
                if x:
                    level = next(v for v in x["levels"] if v["h"] == r["search_h"])
                    groups[kind(x["at"], level) or "no set at one height"].append((e, r))
            out += [{"condition": name, "sets": k, **compare(v), "refused_median_exact": float(np.median([refused(e) for e, _ in v])), "refused_median_assumed": float(np.median([refused(r) for _, r in v]))} for k, v in sorted(groups.items())]
        write(a.out / "by_sets.csv", out)
    result, single, share, chance = [], [], [], []
    for name, files, chosen in (("triple", a.triple, a.triple_chosen), ("crossed", a.crossed, a.crossed_chosen)):
        if files:
            rev, chosen = load(files), [c for f in chosen for c in R.read(f)]
            checks.append(demand(name, rev))
            some = gathered(rev, chosen)
            zero = [x for x in some if min(x["case"]["needed"].values()) > 0]
            print(name, len(some), "of", len(chosen), "| error cm", rounded(100 * np.mean([abs(x["case"][w][0] - x["case"][w][1]) for x in some for w in ("careful", "bold")])))
            for g, v in ((name, some), (f"{name}, no empty set", zero)):
                if v:
                    result += [{"group": g, **q} for q in differences(v)]
                    single += [{"group": g, **q} for q in one_by_one(v)]
                    share += [{"group": g, **q} for q in forced(v)]
            chance += [{"group": name, **q} for q in noise(some) if q["scenes"]]
            print(next(q for q in result if q["group"] == name))
    for name, v in (("both_errors", result), ("both_errors_one_by_one", single), ("forced", share), ("seed_noise", chance)):
        if v:
            write(a.out / f"{name}.csv", v)
    keys = list(dict.fromkeys(k for c in checks for k in c))
    write(a.out / "audit.csv", [{k: c.get(k, 0) for k in keys} for c in checks])
    print(checks)


if __name__ == "__main__":
    main()
