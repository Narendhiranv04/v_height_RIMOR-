"""Analysis of protocol `p1b-table-v1`. Pure; written before any row was read. No scene ids in the output.

    python -m vheight.p1b.table --rows table/rows.jsonl --real table_real/rows.jsonl --out DIR
"""

import argparse
from collections import Counter, defaultdict
import csv
import json
from math import comb
from pathlib import Path
from statistics import mean, median

BUDGET = 93.72
CLOCKS = ("charged", "table", "kernels")
NEEDED, LOST = 13, 2


def found(row, clock="charged", budget=BUDGET):
    """Seconds on ``clock`` to the first plan that replays, or None if there is none within the budget."""
    at = (row.get("probe") or {}).get("clocks_at_first_plan")
    return at[clock] if row["solved"] and at and at[clock] <= budget else None


def open_(row, clock, budget=BUDGET):
    """Ended without a plan and before the budget of this clock: twice the charged budget, or the end of another clock."""
    return not row["solved"] and row["probe"]["clocks_at_the_end"][clock] < budget - .5 and row["stop_reason"] == "budget"


def mcnemar(a, b):
    """Exact two-sided p value of ``a`` pairs won against ``b`` lost."""
    n, k = a + b, min(a, b)
    return min(1., 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n) if n else 1.


def complete(rows, methods):
    got = defaultdict(dict)
    for r in rows:
        got[r["root_id"], r["h"]][r["method"]] = r
    return [p for p in got.values() if set(methods) <= set(p)]


def counts(pairs, methods):
    """{(group, method, clock): solved}, and the open ones."""
    out = []
    for group in ("failed", "matched"):
        some = [p for p in pairs if next(iter(p.values()))["stratum"] == group]
        for m in methods:
            for c in CLOCKS if m in "XP" else CLOCKS[:1]:
                at = [found(p[m], c) for p in some]
                out.append({"group": group, "pairs": len(some), "variant": m, "clock": c, "solved": sum(t is not None for t in at),
                            "open_at_the_end": sum(open_(p[m], c) for p in some) if m in "XP" else 0,
                            "capped_mean_s": round(mean(BUDGET if t is None else t for t in at), 2) if at else None})
    return out


def compare(pairs, a, b):
    """``a`` and ``b`` are (variant, clock)."""
    out = {"new": "/".join(a), "old": "/".join(b)}
    for group in ("failed", "matched"):
        some = [p for p in pairs if p[a[0]]["stratum"] == group]
        A, B = [[found(p[m], c) for p in some] for m, c in (a, b)]
        won, lost = sum(x is not None and y is None for x, y in zip(A, B)), sum(x is None and y is not None for x, y in zip(A, B))
        both = [(x, y) for x, y in zip(A, B) if x is not None and y is not None]
        out.update({f"{group}_won": won, f"{group}_lost": lost, f"{group}_p": round(mcnemar(won, lost), 4), f"{group}_both": len(both),
                    f"{group}_cpu_ratio_both": round(sum(x for x, _ in both) / sum(y for _, y in both), 3) if both else None})
    return out


EFFECTS = (("fresh table against M7S", ("P", "table"), ("S", "charged")), ("batching", ("X", "charged"), ("S", "charged")),
           ("precomputation alone", ("X", "table"), ("X", "charged")), ("slow postures, paid", ("P", "charged"), ("X", "charged")),
           ("slow postures, free", ("P", "table"), ("X", "table")), ("any library, same postures", ("X", "kernels"), ("S", "charged")),
           ("any library, slow postures", ("P", "kernels"), ("S", "charged")))


def decision(pairs, planned=104):
    failed, matched = [[p for p in pairs if p["S"]["stratum"] == g] for g in ("failed", "matched")]
    on = lambda ps, m, c: sum(found(p[m], c) is not None for p in ps)
    gain, late = on(failed, "P", "table") - on(failed, "S", "charged"), sum(open_(p["P"], "table") for p in failed)
    lost = len(matched) - on(matched, "P", "table")
    passed = gain >= NEEDED and lost <= LOST
    return {"failed_pairs": len(failed), "matched_pairs": len(matched), "gain_over_new_seed": gain, "needed": NEEDED,
            "gain_if_all_open_runs_were_solved": gain + late, "matched_not_solved": lost, "allowed": LOST,
            "decision": "inconclusive: not all pairs done" if len(pairs) < planned else "continue" if passed else "stop",
            "library_of_same_postures": on(failed, "X", "table") - on(failed, "S", "charged"),
            "slow_postures_paid": on(failed, "P", "charged") - on(failed, "S", "charged")}


CALLED = {"no order can begin": "no complete order of picks", "no route in the plane": "no open cell with room for the hand and a route"}     # clearer than in the diary


def first_pass(r):
    """Charged CPU at the end of the last kept set of the first pass; None without one."""
    ends = [s["charged"] for s in r["probe"]["sets"] if not s["pass"]]
    return ends[-1] if ends else None


def diary(pairs, methods=("S", "X", "P")):
    """Of the guided search only. One line per variant, group and reason: how often a set ended there, all passes. A few pairs keep
    most of the sets, so the mean of the shares of the single pairs stands beside the share of all sets."""
    sets, parts, sources = [], [], []
    for group in ("failed", "matched"):
        for m in methods:
            rows = [p[m] for p in pairs if p[m]["stratum"] == group]
            why, steps, orders, own = Counter(), Counter(), [0, 0], []
            for r in rows:
                mine = Counter(s["why"] for s in r["probe"]["sets"] if not s["found"])
                if mine:
                    own.append({k: v / sum(mine.values()) for k, v in mine.items()})
                for s in r["probe"]["sets"]:
                    if not s["found"]:
                        why[s["why"]] += 1
                        steps[s["steps"]] += 1
                    orders[0] += s["orders"]
                    orders[1] += s["orders_left"]
            total = sum(why.values())
            sets += [{"group": group, "variant": m, "why": CALLED.get(w, w), "sets": n, "share": round(n / total, 3), "pairs_with_sets": len(own),
                      "mean_share_of_a_pair": round(sum(o.get(w, 0) for o in own) / len(own), 3)} for w, n in why.most_common()]
            sources.append({"group": group, "variant": m, "pairs": len(rows), "sets_per_pair": median(r["probe"]["sets_noted"] for r in rows),
                            "sets_with_a_sequence": sum(s["found"] for r in rows for s in r["probe"]["sets"]), "sets_without": total,
                            "orders_left_share": round(orders[1] / orders[0], 3) if orders[0] else None,
                            "guided_tried": sum(c["source"] == "sweep" for r in rows for c in r["candidates"]),
                            "random_tried": sum(c["source"] != "sweep" for r in rows for c in r["candidates"]),
                            "plans_guided": sum(r["solved"] and r["candidates"][-1]["source"] == "sweep" for r in rows),
                            "plans_random": sum(r["solved"] and r["candidates"][-1]["source"] != "sweep" for r in rows),
                            "passes_median": median(r["counters"]["passes"] for r in rows),
                            "pairs_with_sets_in_first_pass": sum(first_pass(r) is not None for r in rows),
                            "first_pass_ends_s_median": round(median(x for x in map(first_pass, rows) if x is not None), 1)})
            cpu = Counter()
            for r in rows:
                cpu.update(r["probe"]["exclusive_cpu_s"])
            all_ = sum(r["cpu_s"] for r in rows)
            parts += [{"group": group, "variant": m, "part": k, "cpu_s_per_pair": round(v / len(rows), 3), "share": round(v / all_, 3)} for k, v in cpu.most_common() if k != "diary"]
    return sets, sources, parts


def real(rows, lazy):
    """Real tables against the clock that stands for them."""
    out = []
    by = {(r["root_id"], r["h"], r["method"]): r for r in lazy}
    for r in rows:
        twin = by.get((r["root_id"], r["h"], {"F": "X", "T": "P"}[r["method"]]))
        held = r["probe"]["held"]
        out.append({"group": r["stratum"], "variant": r["method"], "objects": r["n_objects"], "table_cpu_s": round(held["table"].get("table_cpu_s", 0), 1),
                    "motions_asked": held["table"].get("table_moves"), "motions_kept": held["moves"], "waypoints": held["waypoints"], "maps": held["maps"],
                    "peak_mib": r["peak_rss_kib"] // 1024, "online_cpu_s": round(r["cpu_s"], 1), "solved": r["solved"],
                    "solved_by_stand_in": None if twin is None else found(twin, "table") is not None,
                    "same_plan": None if twin is None or not (r["solved"] and twin["solved"]) else r["sequence"] == twin["sequence"],
                    "first_plan_s": r["first_solution_cpu_s"] and round(r["first_solution_cpu_s"], 1),
                    "stand_in_first_plan_s": twin and found(twin, "table") and round(found(twin, "table"), 1), "peak_mib_without": twin and twin["peak_rss_kib"] // 1024})
    return sorted(out, key=lambda x: (x["group"], x["variant"], x["objects"]))


def write(path, rows):
    with path.open("w", newline="") as handle:
        w = csv.DictWriter(handle, list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for name in ("rows", "real", "out"):
        ap.add_argument("--" + name, type=Path, required=name != "real")
    a = ap.parse_args(argv)
    rows = [r for r in map(json.loads, a.rows.open()) if "solved" in r]
    pairs = complete(rows, "SXP")
    a.out.mkdir(parents=True, exist_ok=True)
    verdict = decision(pairs)
    (a.out / "decision.json").write_text(json.dumps(verdict, indent=1) + "\n")
    write(a.out / "solved.csv", counts(pairs, "SXP"))
    write(a.out / "effects.csv", [{"effect": e, **compare(pairs, x, y)} for e, x, y in EFFECTS])
    sets, sources, parts = diary(pairs)
    write(a.out / "why_sets_end.csv", sets)
    write(a.out / "search.csv", sources)
    write(a.out / "cpu_by_part.csv", parts)
    if a.real:
        write(a.out / "real_tables.csv", real([r for r in map(json.loads, a.real.open()) if "solved" in r], rows))
    print(json.dumps(verdict, indent=1))


if __name__ == "__main__":
    main()
