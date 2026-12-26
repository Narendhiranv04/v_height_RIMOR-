"""Tables of `rimor-hp-v2` from the raw rows. Pure: no MuJoCo.

    python -m vheight.hp.metrics2 --scenes DIR --rows METHOD_ROWS [WITNESS_ROWS ...] --methods M3 ... --out DIR

A solve counts at checkpoint c if its plan is contact-free and confirmed by the replay within c CPU seconds.
Time to first verified plan is capped at the full budget, so a pair without a plan counts 93.72 s.
Sets: ``all`` = every pair with a valid start for which every listed method ran; ``W`` = those of them that an
offline witness source solved (no compared method is one). An unsolved pair is UNKNOWN, never infeasible.
The tables hold no scene id.
"""

import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
from statistics import mean, median

import numpy as np

from .metrics import CHECKPOINTS, FREE, FULL, GRID, best, draws, interval, per_scene, plans, sign_test, solved

LOW, NOMINAL = 0.47, 0.55
BINS = ((.15, .25), (.25, .35), (.35, .47), (.47, .5499), (.5499, .5501), (.5501, .62), (.62, .6801))
PAIRS = (("M6", "M4"), ("M6", "M3"), ("M6", "M3R"), ("M6", "M6C"), ("M6", "M6N"), ("M6C", "M4"),
         ("M4", "M3R"), ("M4", "M3"), ("M3R", "M3"),
         ("M4", "M4H"), ("M4H", "M3R"), ("M4H", "M3"), ("M6", "M4H"),
         ("M4H", "M3H"), ("M3H", "M3"), ("M3H", "M3R"), ("M4", "M3H"))        # post hoc


def capped(row, until=FULL):
    found = plans(row, until)
    return found[0]["at"] if found else until


def order(new, old):
    """1 if ``new`` has the better outcome at the full budget (a plan where the other has none, or fewer moves),
    -1 if ``old`` has, else 0. Duration is left out: every pair would count."""
    a, b = (best(r)["relocations"] if solved(r, FULL) else 99 for r in (new, old))
    return (a < b) - (a > b)


def load(scenes, rows, methods):
    """-> (compared pairs, flow counts). One dictionary per pair with the rows of every method."""
    have = defaultdict(dict)
    for row in rows:
        slot = have[row["root_id"], float(row["h"])]
        if (row["role"], row["what"]) in slot:
            raise ValueError("Two rows for one job of a pair")
        slot[row["role"], row["what"]] = row
    pairs, flow = [], defaultdict(int)
    for scene in scenes:
        for h in map(float, scene["heights"]):
            found = have.pop((scene["root_id"], h), {})
            runs = {m: found["method", m] for m in methods if ("method", m) in found}
            invalid = any(r["stop_reason"] == "INVALID_START" for r in found.values())
            witness = [r["what"] for (role, _), r in found.items() if role == "witness" and r.get("class") == FREE and r["solved"]]
            flow["drawn"] += 1
            flow["invalid_start"] += invalid
            flow["not_run"] += not invalid and len(runs) < len(methods)
            flow["crashed_jobs"] += sum(r["stop_reason"] in ("EXCEPTION", "WORKER_EXIT", "ADMIN_WALL") for r in found.values())
            if invalid or len(runs) < len(methods):
                continue
            flow["compared"] += 1
            flow["with_offline_witness"] += bool(witness)
            solvable = bool(witness) or any(plans(r) for r in runs.values())
            flow["some_plan_known"] += solvable
            pairs.append({"scene": scene["root_id"], "stratum": scene["stratum"], "class": scene["requested_class"],
                          "h": h, "runs": runs, "W": bool(witness), "all": True, "known": solvable})
    if have:
        raise ValueError("Rows of pairs that are not in the scene list")
    return pairs, dict(flow)


def groups(pairs):
    found = [("all", lambda p: True), ("low", lambda p: p["h"] < LOW), ("high", lambda p: p["h"] >= LOW),
             ("nominal", lambda p: p["h"] == NOMINAL)]
    found += [(f"source:{s}", lambda p, s=s: p["stratum"] == s) for s in sorted({p["stratum"] for p in pairs})]
    return found


def summary(pairs, methods, checkpoints=CHECKPOINTS):
    rows = []
    for name in ("all", "W"):
        for label, test in groups(pairs):
            chosen = [p for p in pairs if p[name] and test(p)]
            for m in methods if chosen else ():
                runs = [p["runs"][m] for p in chosen]
                times = [capped(r) for r in runs]
                done = [best(r) for r in runs if solved(r, FULL)]
                rows.append({"set": name, "group": label, "method": m, "pairs": len(chosen),
                             **{f"solved_{c}": sum(solved(r, c) for r in runs) for c in checkpoints},
                             "capped_mean_s": mean(times), "capped_median_s": median(times),
                             **{f"within_{k}_moves": sum(b["relocations"] <= k for b in done) for k in range(4)},
                             "mean_moves": mean([b["relocations"] for b in done]) if done else None,
                             "mean_duration_s": mean([b["duration_s"] for b in done]) if done else None})
    return rows


def ratio_interval(pairs, new, old):
    """Scene bootstrap of mean(new) / mean(old)."""
    if len({p["scene"] for p in pairs}) < 2:
        return None, None
    a, _ = per_scene(pairs, new)
    b, _ = per_scene(pairs, old)
    pick = draws(len(a))
    return interval(a[pick].sum(1) / b[pick].sum(1))


def difference_interval(pairs, values):
    if len({p["scene"] for p in pairs}) < 2:
        return None, None
    total, count = per_scene(pairs, values)
    pick = draws(len(total))
    return interval(total[pick].sum(1) / count[pick].sum(1))


def compare(pairs, methods, contrasts=PAIRS, checkpoints=CHECKPOINTS):
    """Paired comparisons: coverage at every checkpoint, capped time, moves and duration where both solve."""
    rows = []
    for name in ("all", "W"):
        for label, test in groups(pairs):
            chosen = [p for p in pairs if p[name] and test(p)]
            for new, old in contrasts if chosen else ():
                if not {new, old} <= set(methods):
                    continue
                row = {"set": name, "group": label, "new": new, "old": old, "pairs": len(chosen),
                       "scenes": len({p["scene"] for p in chosen})}
                for c in checkpoints:
                    diff = [solved(p["runs"][new], c) - solved(p["runs"][old], c) for p in chosen]
                    total, _ = per_scene(chosen, diff)
                    low, high = difference_interval(chosen, diff)
                    row.update({f"wins_{c}": diff.count(1), f"losses_{c}": diff.count(-1), f"ties_{c}": diff.count(0),
                                f"diff_{c}": mean(diff), f"low_{c}": low, f"high_{c}": high,
                                f"sign_p_{c}": sign_test(int((total > 0).sum()), int((total < 0).sum()))})
                a, b = ([capped(p["runs"][m]) for p in chosen] for m in (new, old))
                total, _ = per_scene(chosen, [x - y for x, y in zip(a, b)])
                low, high = ratio_interval(chosen, a, b)
                row.update(time_ratio=mean(a) / mean(b), ratio_low=low, ratio_high=high, faster=sum(x < y for x, y in zip(a, b)),
                           slower=sum(x > y for x, y in zip(a, b)), scenes_faster=int((total < 0).sum()),
                           scenes_slower=int((total > 0).sum()),
                           time_sign_p=sign_test(int((total < 0).sum()), int((total > 0).sum())))
                both = [(best(p["runs"][new]), best(p["runs"][old])) for p in chosen
                        if solved(p["runs"][new], FULL) and solved(p["runs"][old], FULL)]
                moves = [x["relocations"] - y["relocations"] for x, y in both]
                rank = [order(p["runs"][new], p["runs"][old]) for p in chosen]
                total, _ = per_scene(chosen, rank)
                low, high = difference_interval(chosen, rank)
                row.update(better_plan=rank.count(1), worse_plan=rank.count(-1), plan_diff=mean(rank), plan_low=low,
                           plan_high=high, plan_sign_p=sign_test(int((total > 0).sum()), int((total < 0).sum())))
                row.update(both_solved=len(both), fewer_moves=sum(v < 0 for v in moves), more_moves=sum(v > 0 for v in moves),
                           duration_change_s=mean([x["duration_s"] - y["duration_s"] for x, y in both]) if both else None)
                rows.append(row)
    return rows


def heights_table(pairs, methods):
    rows = []
    for low, high in BINS:
        chosen = [p for p in pairs if low <= p["h"] < high]
        for m in methods if chosen else ():
            values = [solved(p["runs"][m], FULL) for p in chosen]
            limits = difference_interval(chosen, values)
            rows.append({"from_m": low, "to_m": high, "method": m, "pairs": len(chosen), "solved": sum(values),
                         "low95": limits[0], "high95": limits[1], "known_solvable": sum(p["known"] for p in chosen),
                         "capped_mean_s": mean(capped(p["runs"][m]) for p in chosen)})
    return rows


def curve(pairs, methods, times=None):
    return [{"set": name, "method": m, "cpu_s": t, "pairs": len(chosen), "solved": sum(solved(p["runs"][m], t) for p in chosen)}
            for name in ("all", "W") for chosen in [[p for p in pairs if p[name]]] for m in methods for t in times or (2, 4, 6, *GRID[4:])]


def spent(pairs, methods):
    """Where the CPU went until the first verified plan (or the end)."""
    rows = []
    for m in methods:
        parts = defaultdict(list)
        for p in pairs:
            row = p["runs"][m]
            first = plans(row)[0] if plans(row) else None
            end = first["at"] if first else row["cpu_s"]
            failed = sum(min(c.get("end_cpu_s", end), end) - c["start_cpu_s"] for c in row["candidates"]
                         if c["start_cpu_s"] < end and not c.get("solved"))
            guidance = first["guidance_cpu_s"] if first else row["counters"]["guidance_cpu_s"]
            replay = first["replay_cpu_s"] if first else 0.0
            for key, value in (("until_first_s", end), ("guidance_s", guidance), ("failed_attempts_s", failed),
                               ("replay_s", replay), ("other_s", end - guidance - failed - replay),
                               ("failed_attempts", sum(not c.get("solved") and c["start_cpu_s"] < end for c in row["candidates"]))):
                parts[key].append(value)
        rows.append({"method": m, "pairs": len(pairs), **{k: mean(v) for k, v in parts.items()}})
    return rows


def write(path, rows):
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(path, "w", newline="") as handle:
        out = csv.DictWriter(handle, keys, lineterminator="\n")
        out.writeheader()
        out.writerows({k: round(v, 4) if isinstance(v, (float, np.floating)) else v for k, v in r.items()} for r in rows)


def tables(scenes, rows, methods):
    pairs, flow = load(scenes, rows, methods)
    return {"flow": [flow], "summary": summary(pairs, methods), "comparisons": compare(pairs, methods),
            "heights": heights_table(pairs, methods), "budget_curve": curve(pairs, methods), "time_use": spent(pairs, methods)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scenes", type=Path, required=True)
    ap.add_argument("--rows", type=Path, nargs="+", required=True)
    ap.add_argument("--methods", nargs="+", required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    read = lambda p: [json.loads(line) for line in p.read_text().splitlines() if line.strip()]
    args.out.mkdir(parents=True, exist_ok=True)
    for name, rows in tables(read(args.scenes / "scenes.jsonl"), [r for p in args.rows for r in read(p)], args.methods).items():
        write(args.out / f"{name}.csv", rows)


if __name__ == "__main__":
    main()
