"""How two methods search, pair by pair: is an equal time the same search, or two different ones? Pure, no scene ids.

    python -m vheight.hp.trajectory --rows ROWS [ROWS ...] --against R4 M7X [--against R3l M7X ...] --out DIR

An equal mean time has three possible reasons, which this module separates:
    the learned part had nothing to decide     (``dose``: how often its choice reached the executor at all)
    it decided the same                        (``agreement``: first candidates and plans that are equal)
    it decided otherwise, with mixed results   (``outcome``: the time of pairs in which the first candidates differ)
Everything is descriptive. Groups use what is known before the search (objects, source, height), or treat both methods alike
("a first candidate failed" means: of either method). Groups by the outcome of one method alone would favour the other.
Intervals are 95% bootstraps over scenes. Unsolved pairs count the full budget.
"""

import argparse
import json
from pathlib import Path
from statistics import mean, median

import numpy as np

from .metrics import FULL, best, solved
from .metrics2 import LOW, capped, difference_interval, ratio_interval, write
from .streams import TARGET

BANDS = (("up to 5 other objects", 0, 5), ("6 to 8", 6, 8), ("9 to 10", 9, 10), ("11 to 12", 11, 99))


def pairs_of(rows, new, old):
    """One entry per scene and height that both methods have run."""
    table = {}
    for r in rows:
        table.setdefault((r["root_id"], r["h"], r.get("max_moves")), {})[r["method"]] = r
    return [{"scene": k[0], "h": k[1], "runs": runs, "stratum": runs[new]["stratum"], "objects": runs[new]["n_objects"]}
            for k, runs in sorted(table.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2] or 0)) if {new, old} <= set(runs)]


def steps(sequence):
    return tuple((n, tuple(c)) for n, c in sequence)


def relation(a, b):
    """How plan ``b`` differs from ``a``, coarsest difference first."""
    if a is None or b is None:
        return "one has none" if a is not b else "none"
    a, b = steps(a), steps(b)
    if a == b:
        return "same plan"
    if {n for n, _ in a} != {n for n, _ in b}:
        return "other set of objects"
    return "other destinations" if set(a) != set(b) else "other order"


def first(r):
    c = r.get("candidates") or []
    return c[0]["sequence"] if c else None


def worked(r):
    c = r.get("candidates") or []
    return bool(c and c[0].get("solved") and c[0].get("replayed", True))


def tried(r):
    """Candidates that were started before the first plan was found, that plan included."""
    return [c for c in r.get("candidates") or [] if c["start_cpu_s"] < (r.get("first_solution_cpu_s") or np.inf)]


def stream(r):
    return (r.get("counters") or {}).get("stream") or {}


def dose(pairs, method):
    """How much of the search the learned part decided."""
    runs = [p["runs"][method] for p in pairs]
    seen = [tried(r) for r in runs]
    done = [r for r in runs if solved(r, FULL)]
    opening = [stream(r).get("first") for r in runs if stream(r).get("first")]
    share = lambda source: mean(any(c["source"] == source for c in s) for s in seen)
    return {"method": method, "pairs": len(runs), "candidates": sum(map(len, seen)),
            "from_rimor": sum(c["source"] == "rimor" for s in seen for c in s), "from_obstruction_search": sum(c["source"] == "sweep" for s in seen for c in s),
            "unguided": sum(c["source"] == "random" for s in seen for c in s),
            "queries_with_rimor_candidate": share("rimor"), "queries_opened_by_rimor": mean(bool(s) and s[0]["source"] == "rimor" for s in seen),
            "of_these_without_relocation": mean([not s[0]["sequence"] for s in seen if s and s[0]["source"] == "rimor"] or [0]),
            "plans_from_rimor": sum(best(r)["source"] == "rimor" for r in done if "source" in best(r)), "plans": len(done),
            "queries_in_which_networks_ranked": mean(x["scored"] > 0 for x in opening) if opening else None,
            "median_sequences_ranked": median(x["scored"] for x in opening) if opening else None,
            "networks_cpu_s": mean(stream(r).get("learned_cpu_s", 0.) for r in runs)}


def chosen_first(p, new, old):
    """``relation`` of the first candidates. Equal ones that both took from the common random sequence are no agreement."""
    a, b = p["runs"][old], p["runs"][new]
    kind = relation(first(a), first(b))
    return "both unguided" if kind == "same plan" and a["candidates"][0]["source"] == b["candidates"][0]["source"] == "random" else kind


def agreement(pairs, new, old):
    rows, plan = [], lambda r: best(r)["sequence"] if solved(r, FULL) else None
    for what, of in (("first candidate", lambda p: chosen_first(p, new, old)), ("verified plan", lambda p: relation(plan(p["runs"][old]), plan(p["runs"][new])))):
        kinds = list(map(of, pairs))
        rows += [{"what": what, "new": new, "old": old, "relation": k, "pairs": kinds.count(k), "share": kinds.count(k) / len(pairs)} for k in sorted(set(kinds))]
    return rows


def work(pairs, method):
    """Computation and quality, over all pairs and over those that every compared method solved."""
    r = [p["runs"][method] for p in pairs]
    both = [p["runs"][method] for p in pairs if all(solved(x, FULL) for x in p["runs"].values())]
    sets = lambda x: len({frozenset(n for n, _ in c["sequence"]) for c in tried(x)})
    counter = lambda x, name: (x.get("counters") or {}).get(name) or 0
    return {"method": method, "pairs": len(r), "candidates_mean": mean(len(tried(x)) for x in r), "different_sets_mean": mean(map(sets, r)),
            "steps_planned_mean": mean(counter(x, "steps_planned") for x in r), "guidance_s_mean": mean(counter(x, "guidance_cpu_s") for x in r),
            "ik_rows_mean": mean(((x.get("counters") or {}).get("work") or {}).get("ik_rows", 0) for x in r), "solved_by_all": len(both),
            "relocations_mean": mean(best(x)["relocations"] for x in both), "motion_s_mean": mean(best(x)["duration_s"] for x in both),
            "time_s_mean": mean(capped(x) for x in both)}


def plan_quality(pairs, new, old):
    """New minus old where both have a plan: relocations, motion of the robot, computation up to the first plan."""
    both, rows = [p for p in pairs if solved(p["runs"][new], FULL) and solved(p["runs"][old], FULL)], []
    for what, of in (("relocations", lambda r: best(r)["relocations"]), ("motion_s", lambda r: best(r)["duration_s"]), ("time_s", capped)):
        d = [float(of(p["runs"][new]) - of(p["runs"][old])) for p in both]
        low, high = difference_interval(both, d)
        rows.append({"what": what, "new": new, "old": old, "pairs": len(both), "difference": mean(d), "low95": low, "high95": high,
                     "less": sum(v < 0 for v in d), "equal": d.count(0.), "more": sum(v > 0 for v in d)})
    return rows


def first_failures(pairs, method):
    """Which step of the first candidate failed: the target although nothing was moved, the target after the moves, or a move.
    The share that works is also given by source of the scene and by height."""
    r = [p["runs"][method] for p in pairs]
    bad = [x["candidates"][0] for x in r if x.get("candidates") and not worked(x)]
    at = lambda c: c.get("object") == TARGET
    share = lambda test: mean(map(worked, chosen)) if (chosen := [p["runs"][method] for p in pairs if test(p)]) else None
    return {"method": method, "pairs": len(r), "first_fails": len(r) - sum(map(worked, r)), "nothing_moved_but_target_blocked": sum(at(c) and not c["sequence"] for c in bad),
            "target_blocked_after_moves": sum(at(c) and bool(c["sequence"]) for c in bad), "a_move_failed": sum(not at(c) for c in bad),
            **{f"works_{s}": share(lambda p, s=s: p["stratum"] == s) for s in sorted({p["stratum"] for p in pairs})},
            **{f"works_{a}_to_{b}_m": share(lambda p, a=a, b=b: a <= p["h"] < b) for a, b in ((.15, .31), (.31, .47), (.47, .63), (.63, .69))}}


def headroom(pairs, new, old):
    """What a perfect choice between the two would reach (an upper limit for a selector, not for learning in general), and
    which part of the search found the plans that only ``new`` has."""
    a, b = ([p["runs"][m] for p in pairs] for m in (new, old))
    only = [best(x)["source"] for x, y in zip(a, b) if solved(x, FULL) and not solved(y, FULL)]
    done = [y for y in b if solved(y, FULL)]
    return {"new": new, "old": old, "pairs": len(pairs), "mean_new_s": mean(map(capped, a)), "mean_old_s": mean(map(capped, b)),
            "mean_best_of_both_s": mean(min(capped(x), capped(y)) for x, y in zip(a, b)), "first_works_new": sum(map(worked, a)), "first_works_old": sum(map(worked, b)),
            "first_works_either": sum(worked(x) or worked(y) for x, y in zip(a, b)), "old_solved_time_s": mean(map(capped, done)),
            "old_solved_guidance_s": mean(best(y).get("guidance_cpu_s", 0.) for y in done), "only_new_solves": len(only),
            "of_these_by_rimor": only.count("rimor"), "of_these_by_obstruction_search": only.count("sweep"), "of_these_unguided": only.count("random")}


def outcome(pairs, new, old):
    """Time, solved pairs and first candidates in groups."""
    a, b = ("runs", new), ("runs", old)
    get = lambda p, m: p[m[0]][m[1]]
    same = lambda p: chosen_first(p, new, old)
    groups = [("all", lambda p: True), *((f"{label}", lambda p, lo=lo, hi=hi: lo <= p["objects"] <= hi) for label, lo, hi in BANDS),
              *((f"source: {s}", lambda p, s=s: p["stratum"] == s) for s in sorted({p["stratum"] for p in pairs})),
              ("below 0.47 m", lambda p: p["h"] < LOW), ("0.47 m and above", lambda p: p["h"] >= LOW),
              ("same first candidate", lambda p: same(p) == "same plan"), ("first candidate of both unguided", lambda p: same(p) == "both unguided"),
              ("other first candidate", lambda p: same(p) not in ("same plan", "both unguided")),
              ("first candidate of both works", lambda p: worked(get(p, a)) and worked(get(p, b))),
              ("a first candidate failed", lambda p: not (worked(get(p, a)) and worked(get(p, b))))]
    rows = []
    for label, test in groups:
        chosen = [p for p in pairs if test(p)]
        if not chosen:
            continue
        x, y = ([capped(get(p, m)) for p in chosen] for m in (a, b))
        wins = [float(worked(get(p, a))) - float(worked(get(p, b))) for p in chosen]
        low, high = ratio_interval(chosen, x, y)
        first_low, first_high = difference_interval(chosen, wins)
        rows.append({"group": label, "new": new, "old": old, "pairs": len(chosen), "scenes": len({p["scene"] for p in chosen}), "mean_new_s": mean(x), "mean_old_s": mean(y),
                     "ratio": mean(x) / mean(y), "low95": low, "high95": high, "faster": sum(u < v for u, v in zip(x, y)), "slower": sum(u > v for u, v in zip(x, y)),
                     "mean_abs_difference_s": mean(abs(u - v) for u, v in zip(x, y)), "solved_new": sum(solved(get(p, a), FULL) for p in chosen),
                     "solved_old": sum(solved(get(p, b), FULL) for p in chosen), "first_works_difference": mean(wins), "first_low95": first_low, "first_high95": first_high,
                     "only_new_first_works": wins.count(1.), "only_old_first_works": wins.count(-1.)})
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rows", nargs="+", required=True)
    ap.add_argument("--against", nargs=2, action="append", required=True, metavar=("NEW", "OLD"))
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    rows = [json.loads(line) for f in a.rows for line in open(f) if line.strip()]
    tables = {"dose": [], "agreement": [], "work": [], "plan_quality": [], "headroom": [], "first_failures": [], "outcome": []}
    methods = list(dict.fromkeys(m for c in a.against for m in c))
    for new, old in a.against:
        pairs = pairs_of(rows, new, old)
        tables["agreement"] += agreement(pairs, new, old)
        tables["plan_quality"] += plan_quality(pairs, new, old)
        tables["headroom"].append(headroom(pairs, new, old))
        tables["outcome"] += outcome(pairs, new, old)
    everywhere = [p for p in pairs_of(rows, methods[0], methods[1]) if set(methods) <= set(p["runs"])]
    everywhere = [{**p, "runs": {m: p["runs"][m] for m in methods}} for p in everywhere]
    tables["dose"] = [dose(everywhere, m) for m in methods]
    tables["first_failures"] = [first_failures(everywhere, m) for m in methods]
    tables["work"] = [work(everywhere, m) for m in methods]
    a.out.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        write(a.out / f"{name}.csv", table)
        print(f"-- {name}")
        for row in table:
            print("  ".join(f"{k}={v:.3f}" if isinstance(v, float) else f"{k}={v}" for k, v in row.items()))


if __name__ == "__main__":
    main()
