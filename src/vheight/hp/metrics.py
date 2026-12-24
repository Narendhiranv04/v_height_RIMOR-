"""Tables of `rimor-hp-v1` from the raw rows. Pure: no MuJoCo.

    python -m vheight.hp.metrics --scenes DIR --rows METHOD_ROWS [WITNESS_ROWS AUDIT_ROWS ...] --out DIR

A solve counts at checkpoint c if its class is VERIFIED_CONTACT_FREE and its first ``confirmed_cpu_s`` <= c.

Sets of pairs. ``all``: every valid pair for which all methods ran. ``W``: those with a plan from the
constructive or unguided source, M1 or M2, so no evidence from M3 or M4. ``W_off``: offline sources only.
A plan is evidence of solvability whenever it was confirmed, also after the last checkpoint.

An unsolved pair is UNKNOWN, never infeasible. Rates are fractions. The tables hold no scene id.
"""

import argparse
from collections import Counter, defaultdict
import csv
import json
from math import comb
from pathlib import Path
from statistics import mean, median

import numpy as np

FREE = "VERIFIED_CONTACT_FREE"
METHODS = ("M1", "M2", "M3", "M4")
CHECKPOINTS = (23.43, 46.86, 93.72)
FULL = CHECKPOINTS[-1]
CONTRASTS = (("M4", "M3"), ("M4", "M2"), ("M4", "M1"))
SETS = ("all", "W", "W_off")
THIRDS = ("lower", "middle", "upper")
SOURCES = ("constructive", "unguided")
NOMINAL, REGION = 0.55, (0.305, 0.68)
HEIGHT_BINS = 5
DISTANCE_BINS = ((0, .05), (.05, .10), (.10, .15), (.15, 1.))
RESAMPLES, BOOT_SEED = 10000, 20261224
GRID = tuple(range(0, 94, 2)) + (FULL,)
OWN = "W contains the baseline's own solutions, which works against M4"
RESCUE = ("same sequence", "other destination or order", "subset", "other or additional object")


# ----------------------------------------------------------------------------------- one solve


def plans(row, until=None, net=False):
    """Confirmed contact-free plans of a solve, in time order. ``net`` takes the guidance CPU off."""
    if row.get("class") != FREE:
        return []
    found = [{**i, "at": i["confirmed_cpu_s"] - (i["guidance_cpu_s"] if net else 0.0)} for i in row["incumbents"]]
    return [i for i in found if until is None or i["at"] <= until]


def solved(row, until, net=False):
    return bool(plans(row, until, net))


def best(row, until=FULL):
    """Fewest relocations, then shortest motion, among the plans confirmed in time."""
    return min(plans(row, until), key=lambda i: (i["relocations"], i["duration_s"]))


def rescue_class(sequence, original):
    """How a plan differs from the original sequence (classes of HP-B)."""
    names, before = {n for n, _ in sequence}, {n for n, _ in original}
    if sequence == original:
        return RESCUE[0]
    return RESCUE[1] if names == before else RESCUE[2] if names < before else RESCUE[3]


# -------------------------------------------------------------------------------- pairs and sets


class Study:
    """Rows joined to the frozen scene list. ``valid``: pairs that can be compared."""

    def __init__(self, scenes, rows, region=REGION, methods=METHODS):
        if len({bool(r["ceiling_relaxed"]) for r in rows}) > 1:
            raise ValueError("Rows of two tracks")
        self.region, self.methods, self.pairs = region, methods, []
        found = defaultdict(dict)
        for row in rows:
            slot = found[row["root_id"], float(row["h"])]
            if (row["role"], row["what"]) in slot:
                raise ValueError("Two rows for one job of a pair")
            slot[row["role"], row["what"]] = row
        for scene in scenes:
            for third, h in enumerate(scene["heights"]):
                have = found.pop((scene["root_id"], float(h)), {})
                self.pairs.append(self.pair(scene, THIRDS[third], float(h), have))
        if found:
            raise ValueError("Rows of pairs that are not in the scene list")
        self.valid = [p for p in self.pairs if p["complete"] and not p["invalid"]]

    def pair(self, scene, third, h, have):
        runs = {m: have["method", m] for m in self.methods if ("method", m) in have}
        by = [s for s in SOURCES if have.get(("witness", s), {}).get("class") == FREE
              and have["witness", s]["solved"]]
        own = [m for m in ("M1", "M2") if m in runs and plans(runs[m])]
        return {"scene": scene["root_id"], "stratum": scene["stratum"], "third": third, "h": h, "runs": runs,
                "complete": len(runs) == len(self.methods), "by": by + own, "W_off": bool(by), "W": bool(by + own),
                "all": True, "guided": any(m in runs and plans(runs[m]) for m in ("M3", "M4")),
                "invalid": any(r["stop_reason"] == "INVALID_START" for r in have.values()),
                "audit": next((r for (role, _), r in have.items() if role == "audit"), None),
                "crashes": sum(r["stop_reason"] in ("EXCEPTION", "WORKER_EXIT") for r in have.values()),
                "walls": sum(r["stop_reason"] == "ADMIN_WALL" for r in have.values())}

    def within(self, name):
        return [p for p in self.valid if p[name]]

    def groups(self):
        """[(label, test)]: everything, then strata, then thirds."""
        strata = sorted({p["stratum"] for p in self.pairs})
        return [("all", lambda p: True)] + [(f"stratum:{s}", lambda p, s=s: p["stratum"] == s) for s in strata] + \
            [(f"third:{t}", lambda p, t=t: p["third"] == t) for t in THIRDS]


# ------------------------------------------------------------------------------------ statistics


def per_scene(pairs, values):
    """(sums, counts) by scene, scenes in sorted order."""
    names = sorted({p["scene"] for p in pairs})
    index = {n: k for k, n in enumerate(names)}
    total, count = np.zeros(len(names)), np.zeros(len(names))
    for pair, value in zip(pairs, values):
        total[index[pair["scene"]]] += value
        count[index[pair["scene"]]] += 1
    return total, count


def draws(n):
    """Resampled scene positions. The recount draws the same numbers from the same seed."""
    return np.random.default_rng(BOOT_SEED).integers(0, n, size=(RESAMPLES, n))


def interval(statistic):
    low, high = np.percentile(statistic, (2.5, 97.5))
    return float(low), float(high)


def scene_interval(pairs, values):
    if len({p["scene"] for p in pairs}) < 2:
        return None, None
    total, count = per_scene(pairs, values)
    pick = draws(len(total))
    return interval(total[pick].sum(1) / count[pick].sum(1))


def sign_test(plus, minus):
    """Exact two-sided binomial test on the scenes with a net win or loss."""
    n = plus + minus
    return min(1.0, 2 * sum(comb(n, k) for k in range(min(plus, minus) + 1)) / 2 ** n) if n else 1.0


def average(values):
    return float(mean(values)) if values else None


def middle(values):
    return float(median(values)) if values else None


def differences(pairs, new, old, until, net=False):
    return [solved(p["runs"][new], until, net) - solved(p["runs"][old], until, net) for p in pairs]


# ---------------------------------------------------------------------------------------- tables


def flow(study):
    cells = [("all", lambda p: True)] + study.groups()[1:]
    cells += [(f"{s[8:]}/{t}", lambda p, s=s, t=t: p["stratum"] == s[8:] and p["third"] == t)
              for s, _ in study.groups() if s.startswith("stratum:") for t in THIRDS]
    rows = []
    for label, test in cells:
        drawn = [p for p in study.pairs if test(p)]
        kept = [p for p in drawn if p["complete"] and not p["invalid"]]
        rows.append({
            "group": label, "scenes": len({p["scene"] for p in drawn}), "drawn": len(drawn),
            "not_started": sum(not p["runs"] and not p["invalid"] for p in drawn),
            "incomplete": sum(bool(p["runs"]) and not p["complete"] and not p["invalid"] for p in drawn),
            "invalid_start": sum(p["invalid"] for p in drawn), "evaluated": len(kept),
            **{f"witnessed_{s}": sum(s in p["by"] for p in kept) for s in (*SOURCES, "M1", "M2")},
            "W_off": sum(p["W_off"] for p in kept), "W": sum(p["W"] for p in kept),
            "only_M3_or_M4": sum(p["guided"] and not p["W"] for p in kept),
            "unresolved": sum(not p["guided"] and not p["W"] for p in kept),
            "audited": sum(p["audit"] is not None for p in kept),
            "audit_found_plan": sum(p["audit"] is not None and bool(plans(p["audit"])) for p in kept),
            "crashed_jobs": sum(p["crashes"] for p in drawn), "wall_stops": sum(p["walls"] for p in drawn)})
    return rows


def rates(study):
    rows = []
    for name in SETS:
        for label, test in study.groups():
            pairs = [p for p in study.within(name) if test(p)]
            for method in study.methods:
                for until in CHECKPOINTS:
                    k = sum(solved(p["runs"][method], until) for p in pairs)
                    rows.append({"set": name, "group": label, "method": method, "checkpoint": until, "k": k,
                                 "n": len(pairs), "rate": k / len(pairs) if pairs else None})
    return rows


def contrast(pairs, new, old, until, net=False):
    diff = differences(pairs, new, old, until, net)
    total, _ = per_scene(pairs, diff)
    plus, minus = int((total > 0).sum()), int((total < 0).sum())
    low, high = scene_interval(pairs, diff)
    return {"n": len(pairs), "scenes": len(total), "wins": diff.count(1), "losses": diff.count(-1),
            "difference": average(diff), "low95": low, "high95": high, "scenes_plus": plus, "scenes_minus": minus,
            "sign_p": sign_test(plus, minus)}


def contrasts(study):
    """Groups at the full budget; ``net`` = guidance CPU removed. Net times cannot add plans that a
    method would have found with the CPU it spent on guidance."""
    rows = []
    for name in SETS:
        for new, old in CONTRASTS:
            note = OWN if old in ("M1", "M2") and name == "W" else ""
            for label, test in study.groups():
                for until in CHECKPOINTS if label == "all" else (FULL,):
                    for clock in ("charged", "net") if label == "all" else ("charged",):
                        pairs = [p for p in study.within(name) if test(p)]
                        rows.append({"set": name, "group": label, "contrast": f"{new}-{old}", "checkpoint": until,
                                     "clock": clock, **contrast(pairs, new, old, until, clock == "net"), "note": note})
    return rows


def net_rates(study):
    return [{"set": name, "method": m, "checkpoint": c, "n": len(study.within(name)),
             "k": sum(solved(p["runs"][m], c, net=True) for p in study.within(name))}
            for name in SETS for m in study.methods for c in CHECKPOINTS]


def relocations(study):
    rows = []
    for name in SETS:
        pairs = study.within(name)
        for method in study.methods:
            moves = [best(p["runs"][method])["relocations"] for p in pairs if solved(p["runs"][method], FULL)]
            for most in range(4):
                k = sum(v <= most for v in moves)
                rows.append({"set": name, "method": method, "at_most": most, "k": k, "n": len(pairs),
                             "share": k / len(pairs) if pairs else None})
    return rows


def times(study):
    """Restricted mean: an unsolved pair counts with the full budget."""
    rows = []
    for name in SETS:
        for method in study.methods:
            first = [plans(p["runs"][method], FULL)[0]["at"] if solved(p["runs"][method], FULL) else None
                     for p in study.within(name)]
            known = [t for t in first if t is not None]
            rows.append({"set": name, "method": method, "n": len(first), "solved": len(known), "median_s": middle(known),
                         "mean_s": average(known),
                         "restricted_mean_s": average([FULL if t is None else t for t in first])})
    return rows


def joint(study):
    rows = []
    for new, old in CONTRASTS:
        both = [(p["runs"][new], p["runs"][old]) for p in study.valid
                if solved(p["runs"][new], FULL) and solved(p["runs"][old], FULL)]
        moves = [best(a)["relocations"] - best(b)["relocations"] for a, b in both]
        motion = [best(a)["duration_s"] - best(b)["duration_s"] for a, b in both]
        first = [plans(a)[0]["at"] - plans(b)[0]["at"] for a, b in both]
        rows.append({"contrast": f"{new}-{old}", "n": len(both), "of": len(study.valid),
                     "fewer_relocations": sum(v < 0 for v in moves), "equal_relocations": sum(v == 0 for v in moves),
                     "more_relocations": sum(v > 0 for v in moves), "mean_relocations": average(moves),
                     "median_execution_s": middle(motion), "mean_execution_s": average(motion),
                     "median_first_solution_s": middle(first)})
    return rows


def failures(study):
    """Furthest stage of every solve without a plan at the full budget."""
    rows = []
    for method in study.methods:
        counts = Counter()
        for p in study.valid:
            row = p["runs"][method]
            if not solved(row, FULL):
                failure = row.get("failure") or {}
                where = "target" if failure.get("object") == "t0" else "relocation" if failure.get("object") else "none"
                counts["confirmed late" if plans(row) else failure.get("stage", row["stop_reason"]), where] += 1
        rows += [{"method": method, "stage": stage, "step": where, "count": n, "unsolved": sum(counts.values())}
                 for (stage, where), n in sorted(counts.items())]
    return rows


def rescues(study):
    """Pairs that M4 solves and the baseline does not: M4's best plan against the ORIGINAL sequence.
    ``in_bank``: that plan is one of the six bank plans."""
    rows = []
    for old in ("M1", "M2"):
        won = [p["runs"]["M4"] for p in study.valid if solved(p["runs"]["M4"], FULL) and not solved(p["runs"][old], FULL)]
        kinds = [(rescue_class(best(r)["sequence"], r["bank_sequences"][0]), best(r)["sequence"] in r["bank_sequences"])
                 for r in won]
        rows += [{"baseline": old, "class": c, "count": sum(k == c for k, _ in kinds),
                  "in_bank": sum(k == c and b for k, b in kinds), "rescued": len(won)} for c in RESCUE]
    return rows


def sensitivity(study):
    """The full-budget difference with every pair, every scene or every height third weighted equally."""
    rows = []
    for name in SETS:
        pairs = study.within(name)
        for new, old in CONTRASTS:
            diff = differences(pairs, new, old, FULL)
            total, count = per_scene(pairs, diff)
            thirds = [[d for d, p in zip(diff, pairs) if p["third"] == t] for t in THIRDS]
            rows.append({"set": name, "contrast": f"{new}-{old}", "n": len(pairs), "pair_equal": average(diff),
                         "scene_equal": average((total / count).tolist()) if len(total) else None,
                         "third_equal": average([mean(t) for t in thirds if t])})
    return rows


def height_relation(study):
    """M4 - M3 against the distance from the nominal height: bins, then a least-squares slope per 0.1 m."""
    rows = []
    for name in ("all", "W"):
        pairs = study.within(name)
        diff = differences(pairs, "M4", "M3", FULL)
        gap = [round(abs(p["h"] - NOMINAL), 6) for p in pairs]
        for low, high in DISTANCE_BINS:
            part = [d for d, g in zip(diff, gap) if low <= g < high]
            rows.append({"set": name, "what": f"{low:.2f}-{high:.2f} m", "n": len(part), "wins": part.count(1),
                         "losses": part.count(-1), "value": average(part), "low95": None, "high95": None})
        slope, limits = None, (None, None)
        if len(set(gap)) > 1:
            x, y = np.array(gap) * 10, np.array(diff, float)
            sums = np.stack([per_scene(pairs, v)[0] for v in (np.ones(len(x)), x, y, x * x, x * y)])

            def fit(s):
                below = s[0] * s[3] - s[1] ** 2
                usable = np.abs(below) > 1e-9                    # else all heights drawn are equally far
                return np.where(usable, (s[0] * s[4] - s[1] * s[2]) / np.where(usable, below, 1), np.nan)

            slope = float(fit(sums.sum(1)))
            if sums.shape[1] > 1:
                found = fit(sums[:, draws(sums.shape[1])].sum(2))
                limits = interval(found[np.isfinite(found)])
        rows.append({"set": name, "what": "slope per 0.1 m", "n": len(pairs), "wins": diff.count(1),
                     "losses": diff.count(-1), "value": slope, "low95": limits[0], "high95": limits[1]})
    return rows


def repeated_scenes(study):
    """Scenes that are in W at exactly two or at all three heights."""
    rows, members = [], defaultdict(list)
    for p in study.within("W"):
        members[p["scene"]].append(p)
    for count in (2, 3):
        pairs = [p for group in members.values() if len(group) == count for p in group]
        diff = differences(pairs, "M4", "M3", FULL)
        rows.append({"heights_in_W": count, "scenes": len(pairs) // count, "n": len(pairs),
                     **{f"solved_{m}": sum(solved(p["runs"][m], FULL) for p in pairs) for m in study.methods},
                     "M4-M3": average(diff)})
    return rows


def height_bins(study):
    """Five equal bins of the operating region; development heights outside it go to the end bins."""
    low, high = (round(v * 10000) for v in study.region)                 # whole tenths of a millimetre
    rows = []
    for name in SETS:
        for k in range(HEIGHT_BINS):
            pairs = [p for p in study.within(name)
                     if min(max((round(p["h"] * 10000) - low) * HEIGHT_BINS // (high - low), 0), HEIGHT_BINS - 1) == k]
            for method in study.methods:
                rows.append({"set": name, "bin": k, "from_m": round((low + k * (high - low) / HEIGHT_BINS) / 10000, 5),
                             "to_m": round((low + (k + 1) * (high - low) / HEIGHT_BINS) / 10000, 5), "method": method, "n": len(pairs),
                             "k": sum(solved(p["runs"][method], FULL) for p in pairs)})
    return rows


def cumulative(study):
    return [{"set": name, "method": m, "cpu_s": t, "n": len(study.within(name)),
             "k": sum(solved(p["runs"][m], t) for p in study.within(name))}
            for name in SETS for m in study.methods for t in GRID]


def nominal_check(study):
    """At 0.55 m M3 and M4 must propose the same sequences, as far as both got."""
    result = Counter()
    for p in study.pairs:
        if p["h"] == NOMINAL and {"M3", "M4"} <= set(p["runs"]):
            a, b = ([c["sequence"] for c in p["runs"][m].get("candidates", [])] for m in ("M3", "M4"))
            shared = min(len(a), len(b))
            result["pairs"] += 1
            result["compared_sequences"] += shared
            result["pairs_that_differ"] += a[:shared] != b[:shared]
    return [{k: result[k] for k in ("pairs", "compared_sequences", "pairs_that_differ")}]


TABLES = {f.__name__: f for f in (flow, rates, contrasts, net_rates, relocations, times, joint, failures, rescues,
                                  sensitivity, height_relation, repeated_scenes, height_bins, cumulative,
                                  nominal_check)}


def tables(scenes, rows, region=REGION):
    study = Study(scenes, rows, tuple(region))
    return {name: function(study) for name, function in TABLES.items()}


# ------------------------------------------------------------------------------------------ files


def read_input(folder, row_files):
    folder = Path(folder)
    lines = [[json.loads(x) for x in Path(p).read_text().splitlines() if x.strip()]
             for p in (folder / "scenes.jsonl", *row_files)]
    manifest = folder / "MANIFEST.json"
    region = json.loads(manifest.read_text()).get("region_m", REGION) if manifest.exists() else REGION
    return lines[0], [r for part in lines[1:] for r in part], region


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scenes", required=True)
    ap.add_argument("--rows", nargs="+", required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    result = tables(*read_input(args.scenes, args.rows))
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "tables.json").write_text(json.dumps(result, indent=1, allow_nan=False) + "\n")
    for name, rows in result.items():
        with (args.out / f"{name}.csv").open("w", newline="") as handle:
            writer = csv.DictWriter(handle, list(rows[0]) if rows else ["empty"])
            writer.writeheader()
            writer.writerows(rows)
    print(f"{len(result)} tables in {args.out}")


if __name__ == "__main__":
    main()
