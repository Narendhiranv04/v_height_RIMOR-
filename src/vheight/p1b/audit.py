"""Second, separate computation of the main results from the raw rows, and an account of every placement in the stored traces.

    python -m vheight.p1b.audit rows   --rows ROWS.jsonl ... --scenes FROZEN/crowded/scenes.jsonl --compare JV8:XC8 JD8:JXC8
    python -m vheight.p1b.audit places --rows ROWS.jsonl --traces DIR --method JD8 --out placements.csv

Shares no code with ``final_result``. It was written because the audit script named in the assignment of 2026-12-30 was not on the machine.
A run has the plan with the fewest relocations among those whose verification ended by the deadline. Ties go to the shorter motion.
Rows, traces and scene names stay private. What is printed are counts and distributions.
"""

import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np

DEADLINE, CELL, MIDDLE = 93.72, .075, (.42, 0.)


def read(files):
    out = []
    for f in files:
        with open(f) as lines:
            out += [r for r in map(json.loads, lines) if "solved" in r]
    return out


def chosen(row, deadline=DEADLINE):
    """(index, plan) of the plan that counts, or None."""
    timely = [(i["relocations"], i["duration_s"], i["confirmed_cpu_s"], n) for n, i in enumerate(row["incumbents"]) if i["confirmed_cpu_s"] <= deadline]
    return (min(timely)[3], row["incumbents"][min(timely)[3]]) if timely else None


def interval(values, scenes, draws=20000, seed=7):
    """Mean of ``values`` over pairs and its 95% interval from resampling whole scenes."""
    names = sorted(set(scenes))
    total, count = np.zeros(len(names)), np.zeros(len(names))
    for v, s in zip(values, scenes):
        total[names.index(s)] += v
        count[names.index(s)] += 1
    pick = np.random.default_rng(seed).integers(0, len(names), (draws, len(names)))
    return float(np.mean(values)), *np.percentile(total[pick].sum(1) / count[pick].sum(1), [2.5, 97.5])


def check(rows, scenes=None):
    """What must hold in the raw rows before any comparison. Returns the list of problems."""
    seen, bad = Counter((r["root_id"], r["h"], r["method"], r["seed"]) for r in rows), []
    bad += [f"{n} rows for one pair, method and seed" for n in seen.values() if n > 1]
    for r in rows:
        inc = r["incumbents"]
        where = r["method"]
        if r["budget_s"] != DEADLINE:
            bad.append(f"{where}: budget {r['budget_s']}")
        if any(i["confirmed_cpu_s"] < i["cpu_s"] for i in inc) or [i["confirmed_cpu_s"] for i in inc] != sorted(i["confirmed_cpu_s"] for i in inc):
            bad.append(f"{where}: times out of order")
        if any(a["relocations"] <= b["relocations"] for a, b in zip(inc, inc[1:])):
            bad.append(f"{where}: a later plan is not shorter")
        if any(len(i["sequence"]) != i["relocations"] or len({m[0] for m in i["sequence"]}) != i["relocations"] or i["relocations"] > r["max_moves"] for i in inc):
            bad.append(f"{where}: sequence and number of relocations do not agree")
        if bool(inc) != r["solved"] or r["stop_reason"] in ("EXCEPTION", "INVALID_START"):
            bad.append(f"{where}: solved={r['solved']} with {len(inc)} plans, {r['stop_reason']}")
        if scenes is not None and (r["root_id"] not in scenes or r["n_objects"] != scenes[r["root_id"]]):
            bad.append(f"{where}: scene not frozen or another number of objects")
    return bad


def pair(rows, new, old):
    """All numbers of one comparison, from the rows of seed 0."""
    table = defaultdict(dict)
    for r in rows:
        if r["seed"] == 0:
            table[r["root_id"], r["h"]][r["method"]] = r
    keys = sorted(k for k, v in table.items() if new in v and old in v)
    only = sum((new in v) != (old in v) for v in table.values())
    out, scenes = {"new": new, "old": old, "pairs": len(keys), "scenes": len({k[0] for k in keys}), "pairs_of_one_method_only": only}, [k[0] for k in keys]
    cover, net, t, moves, motion, tally, used = [], [], [], [], [], Counter(), defaultdict(list)
    for k in keys:
        a, b = chosen(table[k][new]), chosen(table[k][old])
        cover.append((a is not None) - (b is not None))
        if a and b:
            d = a[1]["relocations"] - b[1]["relocations"]
            moves.append(d), motion.append(a[1]["duration_s"] - b[1]["duration_s"])
            tally["shorter" if d < 0 else "longer" if d else "equal"] += 1
            net.append(-np.sign(d))
        else:
            net.append(cover[-1])
            tally["only_new" if a else "only_old" if b else "neither"] += 1
        t.append([min([i["confirmed_cpu_s"] for i in table[k][m]["incumbents"]] + [DEADLINE]) for m in (new, old)])
        for m in (new, old):
            used[m].append(table[k][m]["cpu_s"])
            tally[f"late_only:{m}"] += bool(table[k][m]["incumbents"]) and chosen(table[k][m]) is None
            tally[f"late_shorter:{m}"] += chosen(table[k][m]) is not None and chosen(table[k][m])[0] != len(table[k][m]["incumbents"]) - 1
    t = np.array(t)
    out |= {f"solved_{n}": tally["shorter"] + tally["equal"] + tally["longer"] + tally[f"only_{n}"] for n in ("new", "old")} | {k: tally[k] for k in ("only_new", "only_old", "shorter", "equal", "longer", "neither")}
    out |= {name: [round(float(100 * v), 2) for v in interval(x, scenes)] for name, x in (("coverage_points", cover), ("better_minus_worse_points", net))}
    names = sorted(set(scenes))
    sums = np.array([[t[[s == n for s in scenes], j].sum() for j in (0, 1)] for n in names])
    pick = np.random.default_rng(7).integers(0, len(names), (20000, len(names)))
    ratio = sums[pick].sum(1)
    out["first_plan_time_ratio"] = [round(float(v), 3) for v in (t[:, 0].sum() / t[:, 1].sum(), *np.percentile(ratio[:, 0] / ratio[:, 1], [2.5, 97.5]))]
    out |= {"relocations_new_minus_old": round(float(np.mean(moves)), 3), "robot_s_new_minus_old": round(float(np.mean(motion)), 1)}
    for m in (new, old):
        x = np.array(used[m])
        stop = Counter(table[k][m]["stop_reason"] for k in keys)
        out |= {f"cpu_s_{m}": round(float(x.mean()), 2), f"unused_s_{m}": round(float(np.maximum(DEADLINE - x, 0).mean()), 2), f"stops_{m}": dict(stop),
                f"ended_early_without_plan_{m}": sum(chosen(table[k][m]) is None and table[k][m]["cpu_s"] < DEADLINE - .5 for k in keys),
                f"late_only_{m}": tally[f"late_only:{m}"], f"late_shorter_{m}": tally[f"late_shorter:{m}"]}
    return out


def places(rows, folder, method, deadline=DEADLINE):
    """Every put-down of every stored trace of ``method`` (seed 0): which plan the trace belongs to, and how far off the cell centre."""
    count, out, files = Counter(), [], Counter()
    for r in rows:
        if r["method"] != method or r["seed"] != 0:
            continue
        count["runs"] += 1
        good = chosen(r, deadline)
        name = r.get("trace_file")
        if good:
            count["runs_with_plan"] += 1
            count["put_downs_wanted_other"] += good[1]["relocations"]
            count["put_downs_wanted_target"] += 1
        if not name:
            count["runs_without_trace"] += 1
            continue
        path, files[name] = Path(folder) / Path(name).name, files[name] + 1
        if not path.exists():
            count["trace_missing"] += 1
            continue
        raw = path.read_bytes()
        if r.get("trace_file_sha256") and hashlib.sha256(raw).hexdigest() != r["trace_file_sha256"]:
            count["trace_changed"] += 1
        steps = [s for s in json.loads(gzip.decompress(raw))["steps"] if s["op"] == "move"]
        plan = [[s["object"], list(s["dest"])] for s in steps[:-1]]
        match = [n for n, i in enumerate(r["incumbents"]) if [[o, list(c)] for o, c in i["sequence"]] == plan]
        kind = "unmatched" if len(match) != 1 else "counts" if good and match[0] == good[0] else "late_instead_of_timely" if good else "late_only"
        count[f"traces_{kind}"] += 1
        if kind == "late_instead_of_timely":
            count["put_downs_lost_other"] += good[1]["relocations"]
            count["put_downs_lost_target"] += 1
        for n, s in enumerate(steps):
            at = np.array(s["after"]["objects"][s["object"]][:2]) - MIDDLE - CELL * (np.array(s["dest"]) - 2.5)
            a = np.radians(s["azimuth"])
            u = -np.array([np.cos(a), np.sin(a)])                  # the approach: the azimuth of a grasp says where the hand comes from
            later = [x["after"]["objects"][s["object"]][:2] for x in steps[n + 1:]]
            shift = max((float(np.hypot(*(np.array(p) - s["after"]["objects"][s["object"]][:2]))) for p in later), default=0.)
            out.append({"trace": kind, "what": "target" if n == len(steps) - 1 else "other", "off_mm": 1000 * float(np.hypot(*at)), "along_mm": 1000 * float(at @ u),
                        "across_mm": 1000 * float(at @ (-u[1], u[0])), "moved_later_mm": 1000 * shift, "h": r["h"]})
            count[f"put_downs_{kind}_{out[-1]['what']}"] += 1
    count["trace_used_twice"] = sum(n - 1 for n in files.values())
    return dict(sorted(count.items())), out


def spread(values):
    q = np.percentile(values, [5, 25, 50, 75, 95])
    return {"n": len(values), "mean": round(float(np.mean(values)), 2), "sd": round(float(np.std(values)), 2), **{f"p{p}": round(float(v), 2) for p, v in zip((5, 25, 50, 75, 95), q)}, "min": round(float(np.min(values)), 2), "max": round(float(np.max(values)), 2)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("rows", "places"))
    ap.add_argument("--rows", nargs="+", required=True)
    ap.add_argument("--scenes")
    ap.add_argument("--compare", nargs="*", default=[], metavar="NEW:OLD")
    ap.add_argument("--traces")
    ap.add_argument("--method", default="JD8")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    rows = read(a.rows)
    if a.what == "rows":
        scenes = {s["root_id"]: s["n_objects"] for s in map(json.loads, open(a.scenes))} if a.scenes else None
        bad = check(rows, scenes)
        print(json.dumps({"rows": len(rows), "problems": dict(Counter(bad))}))
        out = [pair(rows, *text.split(":")) for text in a.compare]
        for r in out:
            print(json.dumps(r))
        if a.out:
            a.out.write_text(json.dumps(out, indent=1))
        return 1 if bad else 0
    count, out = places(rows, a.traces, a.method)
    print(json.dumps(count, indent=1))
    table = []
    for what in ("target", "other"):
        some = [r for r in out if r["trace"] == "counts" and r["what"] == what]
        table += [{"what": what, "measure": m, **spread([r[m] for r in some])} for m in ("off_mm", "along_mm", "across_mm", "moved_later_mm")]
        print(what, "share more than 3 mm off", round(float(np.mean([r["off_mm"] > 3 for r in some])), 3), "more than 10 mm", sum(r["off_mm"] > 10 for r in some))
    for r in table:
        print(r)
    if a.out:
        from .table import write
        write(a.out, table)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
