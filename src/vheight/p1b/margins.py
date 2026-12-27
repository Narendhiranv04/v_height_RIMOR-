"""Analysis of protocol `p1b-margin-v1`. Pure; written before its rows were read. No scene ids in the output.

    python -m vheight.p1b.margins --trajectory FILE ... --sequence FILE ... --out DIR
"""

import argparse
import json
from pathlib import Path

import numpy as np

from .table import mcnemar, write

NEAR, PROBLEM, HALF, POINTS = .0085, .20, .5, .10


def read(files):
    return [json.loads(line) for f in files for line in Path(f).open()]


def interval(values, draws=10000, seed=20261227):
    v = np.asarray(values, float)
    means = v[np.random.default_rng(seed).integers(0, len(v), (draws, len(v)))].mean(1)
    return [round(float(x), 3) for x in (v.mean(), *np.percentile(means, [2.5, 97.5]))]


def fails(tests, most=NEAR):
    """Does the trajectory fail at some offset of at most ``most``? Offsets are strings in a file."""
    return any(not t["works"] for e, t in tests.items() if abs(float(e)) <= most)


def trajectory(rows):
    ordinary, found = [fails(r["ordinary"]) for r in rows], [bool(r["checked"]) for r in rows]
    # a pair without a tolerant plan keeps its ordinary one
    after = [fails(r["checked"]) if r["checked"] else o for r, o in zip(rows, ordinary)]
    offsets = sorted({float(e) for r in rows for e in r["ordinary"]})
    curve = []
    for e in offsets:
        at = lambda tests: next(t["works"] for k, t in tests.items() if float(k) == e)
        curve.append({"offset_mm": round(e * 1000, 1), "pairs": len(rows), "ordinary_works": sum(at(r["ordinary"]) for r in rows),
                      "checked_works": sum(at(r["checked"] or r["ordinary"]) for r in rows)})
    why = {}
    for r in rows:
        for e, t in r["ordinary"].items():
            if not t["works"]:
                key = ("shelf higher" if float(e) > 0 else "shelf lower", t["why"] + (": " + ",".join(t["groups"]) if t.get("groups") else ""), t.get("level") or "")
                why.setdefault(key, set()).add(r["pair"])
    broken = [r for r in rows if r["check"]["ended"] != "tolerant as it was"]
    cpu = [r["check"]["cpu_s"] for r in broken]
    result = {"pairs": len(rows), "ordinary_fail_within_8mm": sum(ordinary), "with_check_fail_within_8mm": sum(after), "p": round(mcnemar(sum(a and not b for a, b in zip(ordinary, after)), sum(b and not a for a, b in zip(ordinary, after))), 5),
              "problem_exists": sum(ordinary) >= PROBLEM * len(rows), "half_repaired": sum(after) <= HALF * sum(ordinary), "check_refused": len(broken),
              "ended": {k: sum(r["check"]["ended"] == k for r in rows) for k in sorted({r["check"]["ended"] for r in rows})},
              "check_cpu_s_if_refused_mean": round(float(np.mean(cpu)), 1) if cpu else None, "check_cpu_s_if_tolerant_mean": round(float(np.mean([r["check"]["cpu_s"] for r in rows if r not in broken] or [0])), 1),
              "ordinary_fail_within_12mm": sum(fails(r["ordinary"], .0125) for r in rows), "with_check_fail_within_12mm": sum(fails(r["checked"] or r["ordinary"], .0125) for r in rows),
              "tolerant_found_but_fails_between": sum(bool(r["checked"]) and fails(r["checked"]) for r in rows)}
    result["decision"] = "go on" if result["problem_exists"] and result["half_repaired"] else "drop"
    return result, curve, [{"side": k[0], "why": k[1], "grasp_level": k[2], "pairs": len(v)} for k, v in sorted(why.items(), key=lambda x: -len(x[1]))]


def sequence(rows):
    rows = [r for r in rows if r.get("chosen")]
    share = lambda r, who: np.mean([t["works"] for t in r["tried"][str(r["chosen"][who])]["sequence"].values()]) if r["tried"] else None
    out = {"pairs": len(rows), "with_one_candidate": sum(r["candidates"] == 1 for r in rows)}
    for who in ("wide", "wider"):
        other = [r for r in rows if r["chosen"][who] != r["chosen"]["first"]]
        diff = [share(r, who) - share(r, "first") if r in other else 0.0 for r in rows]
        mean, low, high = interval(diff)
        out[who] = {"chose_another_plan": len(other), "difference": mean, "low": low, "high": high, "decision": "go on" if mean >= POINTS and low > 0 else "drop",
                    "first_works_there": round(float(np.mean([share(r, "first") for r in other])), 3) if other else None, "chosen_works_there": round(float(np.mean([share(r, who) for r in other])), 3) if other else None,
                    "at_h_first": sum(r["tried"][str(r["chosen"]["first"])]["at_h"] for r in other), "at_h_chosen": sum(r["tried"][str(r["chosen"][who])]["at_h"] for r in other)}
    first = [r["margins"][0] for r in rows]
    out["first_margin_cm"] = {str(m * 100): sum(x[1] == m for x in first) for m in sorted({x[1] for x in first})}
    out["best_margin_cm_same_size"] = {str(m * 100): sum(max(x[1] for x in r["margins"] if x[0] == r["margins"][0][0]) == m for r in rows) for m in (0.0, .02, .04)}
    return out


def overlaps(rows):
    """One line per plan that fails within 8 mm: deepest geometric overlap of robot and shelf along the commanded path."""
    out = []
    for r in rows:
        worst = max(((s[0], s[1], float(e)) for e, steps in r["at"].items() for s in steps), key=lambda x: x[0])
        part = next((g for g in worst[1] or () if g in ("floor_board", "ceiling")), "none" if not worst[1] else "other")
        out.append({"overlap_mm": round(worst[0], 2), "shelf_part": part, "offset_mm": round(worst[2] * 1000, 1), "finger_pad": any("finger" in g for g in worst[1] or ()),
                    "overlap_at_assumed_height_mm": round(max(s[0] for s in r["assumed"]), 2), "smallest_failing_offset_mm": round(min(abs(float(e)) for e in r["at"]) * 1000, 1)})
    return sorted(out, key=lambda x: x["overlap_mm"])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--trajectory", nargs="+", required=True)
    ap.add_argument("--sequence", nargs="*", default=[])
    ap.add_argument("--overlap", nargs="*", default=[])
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    result, curve, why = trajectory(read(a.trajectory))
    write(a.out / "trajectory_by_offset.csv", curve)
    if why:
        write(a.out / "trajectory_why.csv", why)
    if a.overlap:
        write(a.out / "overlap.csv", overlaps(read(a.overlap)))
    result = {"trajectory": result, **({"sequence": sequence(read(a.sequence))} if a.sequence else {})}
    (a.out / "margin.json").write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
