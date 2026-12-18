"""P3-K1 pre-declared analysis and report reconciliation. No MuJoCo.

python -m vheight.p3.k1_analyze --plan PLAN.json --rows ROWS.jsonl --pilot PILOT --out DIR
python -m vheight.p3.k1_analyze ... --check-report docs/reports/P3_K1_ik_seed.md

Non-VERIFIED outcomes (UNKNOWN, ADMIN_WALL, ERROR) are never treated as infeasible; a flip
means VERIFIED under a non-default IK sampler where the default gave UNKNOWN, or the reverse.
"""

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from hashlib import sha256
from itertools import permutations
import json
import math
from pathlib import Path
from statistics import median

from ..p2.gate import gate_statistics
from ..p2.protocol import canonical
from .k1 import ALT_SEEDS, RIMOR_CONFIGS, labels, lengths, load_pilot, pose_key

Z = 1.959963984540054
SEED_ORDER = ("ik7", *ALT_SEEDS)


def wilson(k, n):
    if n == 0:
        return None, None
    p = k / n
    centre = (p + Z * Z / (2 * n)) / (1 + Z * Z / n)
    half = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / (1 + Z * Z / n)
    return max(0., centre - half), min(1., centre + half)


def rate(k, n):
    lo, hi = wilson(k, n)
    return {"k": k, "n": n, "p": k / n if n else None, "lo": lo, "hi": hi}


def fmt(r):
    if not r["n"]:
        return "0/0"
    return f"{r['k']}/{r['n']} ({100 * r['p']:.1f}%; {100 * r['lo']:.1f}–{100 * r['hi']:.1f})"


def read_rows(path):
    rows = {}
    for line in Path(path).read_text().splitlines():
        if line.strip():
            row = json.loads(line)
            if row["job_id"] in rows:
                raise ValueError(f"Duplicate job row {row['job_id']}")
            rows[row["job_id"]] = row
    return rows


def ok(row):
    return row is not None and row.get("outcome") == "VERIFIED"


def cm(v):
    return f"{round(v * 100):+d}"


def gate_variant(pilot_rows, frozen, cells, outcome_of):
    """Gate (c) after replacing the tested cells' T5 outcomes (all three RRT-seed rows)."""
    rows = deepcopy(pilot_rows)
    index = {(c["root_id"], tuple(c["pose"]), c["candidate"]): c for c in cells}
    for rid, items in rows.items():
        for row in items:
            cell = index.get((rid, row["pose"], row["candidate"])) if row["test"] == "T5_candidate_matrix" else None
            if cell is not None:
                new = outcome_of(cell)
                if new is not None:
                    row["outcome"] = new
    stats = gate_statistics(rows, lengths(frozen))
    by_root = {rid: len({frozenset(map(pose_key, i["poses"])) for i in r["criteria"]["c"]})
               for rid, r in stats["roots"].items()}
    return {"c_roots": stats["root_counts"]["c"], "c_pairs": stats["pair_counts"]["c"],
            "adjacent": stats["adjacent"]["mean"], "extreme": stats["extreme"]["mean"],
            "c_pairs_by_root": by_root}


def analyze(plan, rows, pilot):
    cells = {c["cell_id"]: c for c in plan["cells"]}
    expected = {j["job_id"] for j in plan["jobs"]}
    if set(rows) - expected:
        raise ValueError("Rows for unplanned jobs")
    result = {"rows": len(rows), "planned": len(expected),
              "missing": sorted(expected - set(rows)),
              "rows_sha_note": "see rows_sha256", "ik_seed_in_every_row": all("ik_seed" in r and "ik" in r for r in rows.values()),
              "source_hash_in_every_row": all(r.get("source_files") and r.get("root_sha256")
                                              for r in rows.values() if r.get("outcome") != "ERROR"),
              "errors": sum(r.get("outcome") == "ERROR" for r in rows.values()),
              "admin_wall": sum(r.get("reason") == "ADMIN_WALL" for r in rows.values())}
    get = lambda cid, cfg: rows.get(f"T5:{cid}:{cfg}")
    failing = [c for c in plan["cells"] if c["side"] == "failing"]
    control = [c for c in plan["cells"] if c["side"] == "control"]

    # 1. Reproduction at the default sampler (RRT seed 0) against the recorded P2 seed-0 rows.
    repro = Counter()
    for c in plan["cells"]:
        row, want = get(c["cell_id"], "ik7"), c["recorded"]["0"]
        if row is None:
            repro["missing"] += 1
        elif (row["outcome"], row.get("failed_step"), row.get("witnesses")) == (
                want["outcome"], want["failed_step"], want["witnesses"]):
            repro["exact"] += 1
        elif row["outcome"] == want["outcome"]:
            repro["outcome_only"] += 1
        else:
            repro["differs"] += 1
    result["reproduction"] = dict(repro)

    # 2. Flip rates per configuration (cells), complete-case only.
    def flips(group, cfg, want_ok):
        done = [c for c in group if get(c["cell_id"], cfg) is not None]
        return rate(sum(ok(get(c["cell_id"], cfg)) == want_ok for c in done), len(done))

    table = {}
    for cfg in (*ALT_SEEDS, "ikB4"):
        table[cfg] = {"fail_to_verified": flips(failing, cfg, True),
                      "verified_to_not": flips(control, cfg, False)}
    alt_done_f = [c for c in failing if all(get(c["cell_id"], s) for s in ALT_SEEDS)]
    alt_done_c = [c for c in control if all(get(c["cell_id"], s) for s in ALT_SEEDS)]
    any_f = {c["cell_id"] for c in alt_done_f if any(ok(get(c["cell_id"], s)) for s in ALT_SEEDS)}
    table["any_of_4"] = {
        "fail_to_verified": rate(len(any_f), len(alt_done_f)),
        "verified_to_not": rate(sum(any(not ok(get(c["cell_id"], s)) for s in ALT_SEEDS)
                                    for c in alt_done_c), len(alt_done_c))}
    table["all_of_4"] = {
        "fail_to_verified": rate(sum(all(ok(get(c["cell_id"], s)) for s in ALT_SEEDS)
                                     for c in alt_done_f), len(alt_done_f)),
        "verified_to_not": rate(sum(all(not ok(get(c["cell_id"], s)) for s in ALT_SEEDS)
                                    for c in alt_done_c), len(alt_done_c))}
    result["flips"] = table
    result["primary_F_any"] = table["any_of_4"]["fail_to_verified"]

    # Step-level: the step that failed in P2 (seed 0) now passes, under any alternative seed.
    def progressed(c, cfg):
        row = get(c["cell_id"], cfg)
        if row is None:
            return False
        old = c["recorded"]["0"]["failed_step"]
        index = len(c["sequence"]) if old == "target" else old
        steps = row.get("steps") or []
        return len(steps) > index and bool(steps[index].get("ok"))
    result["failed_step_passes_any"] = rate(sum(any(progressed(c, s) for s in ALT_SEEDS)
                                                for c in alt_done_f), len(alt_done_f))

    # 3. Breakdowns of the primary statistic.
    def breakdown(key):
        groups = defaultdict(list)
        for c in alt_done_f:
            groups[key(c)].append(c["cell_id"] in any_f)
        return {str(k): rate(sum(v), len(v)) for k, v in sorted(groups.items())}
    result["by_failing_h_cm"] = breakdown(lambda c: cm(c["pose"][1]))
    result["by_failing_u_cm"] = breakdown(lambda c: cm(c["pose"][0]))
    result["by_K_relocations"] = breakdown(lambda c: c["K"])
    result["by_root_stratum"] = breakdown(lambda c: c["label"].split("-")[0])
    instances = defaultdict(list)
    fail_cell = {}
    for c in alt_done_f:
        for i in c["instances"]:
            fail_cell[i] = c["cell_id"]
    for i, e in enumerate(plan["examples"]):
        if i in fail_cell:
            instances[e["pair_type"]].append(fail_cell[i] in any_f)
    result["instances_by_pair_type"] = {k: rate(sum(v), len(v)) for k, v in sorted(instances.items())}
    result["instances_all"] = rate(sum(sum(v) for v in instances.values()),
                                   sum(len(v) for v in instances.values()))
    for name, cfg_set in (("control_by_h_cm", None),):
        groups = defaultdict(list)
        for c in alt_done_c:
            groups[cm(c["pose"][1])].append(any(not ok(get(c["cell_id"], s)) for s in ALT_SEEDS))
        result[name] = {k: rate(sum(v), len(v)) for k, v in sorted(groups.items())}

    # 4. Marginal gain of IK seeds in the union (fixed order and averaged over orders).
    complete = [c for c in alt_done_f if get(c["cell_id"], "ik7")]
    fixed = []
    found = set()
    for s in SEED_ORDER:
        found |= {c["cell_id"] for c in complete if ok(get(c["cell_id"], s))}
        fixed.append(len(found))
    averaged = [0.] * len(SEED_ORDER)
    orders = list(permutations(ALT_SEEDS))
    for order in orders:
        found = set()
        for n, s in enumerate(("ik7", *order)):
            found |= {c["cell_id"] for c in complete if ok(get(c["cell_id"], s))}
            averaged[n] += len(found) / len(orders)
    result["union_curve"] = {"n_cells": len(complete), "fixed_order": list(SEED_ORDER),
                             "fixed_cumulative": fixed, "averaged_cumulative": averaged}
    ctrl_complete = [c for c in alt_done_c if get(c["cell_id"], "ik7")]
    result["control_union_verified"] = rate(
        sum(any(ok(get(c["cell_id"], s)) for s in SEED_ORDER) for c in ctrl_complete), len(ctrl_complete))

    # 5. Gate (c) under alternative samplers (tested cells only; untested cells keep P2 values).
    manifest_labels = None
    pilot_rows = load_pilot(pilot)
    frozen = json.loads((Path(pilot) / "candidates.json").read_text())
    tested = alt_done_f + alt_done_c
    variants = {"P2 (ik7, recorded)": gate_variant(pilot_rows, frozen, tested, lambda c: None)}
    for s in ALT_SEEDS + ("ikB4",):
        def single(c, s=s):
            row = get(c["cell_id"], s)
            return None if row is None else ("VERIFIED" if ok(row) else "UNKNOWN")
        variants[f"{s} replaces ik7"] = gate_variant(pilot_rows, frozen, tested, single)
    variants["union ik7+4 seeds"] = gate_variant(
        pilot_rows, frozen, tested,
        lambda c: "VERIFIED" if c["cell_id"] in any_f or c["side"] == "control" else None)
    result["gate_variants"] = variants
    del manifest_labels

    # 6. RIMOR X/Y failing rows under alternative IK seeds.
    teacher_ok = defaultdict(bool)
    for rid, items in pilot_rows.items():
        for row in items:
            if row["outcome"] == "VERIFIED" and row["test"] in ("T4_teacher", "T5_candidate_matrix"):
                teacher_ok[rid, row["pose"]] = True
    t6 = defaultdict(dict)
    for row in rows.values():
        if row["kind"] == "T6":
            t6[(row["root_id"], pose_key(row["pose"]), row["rrt_seed"])][row["config"]] = row
    rim = {}
    for cfg in RIMOR_CONFIGS:
        rim[cfg] = rate(sum(ok(v.get(cfg)) for v in t6.values() if cfg in v),
                        sum(cfg in v for v in t6.values()))
    both = [v for v in t6.values() if all(c in v for c in RIMOR_CONFIGS)]
    rim["either"] = rate(sum(any(ok(v[c]) for c in RIMOR_CONFIGS) for v in both), len(both))
    split = defaultdict(list)
    for key, v in t6.items():
        if all(c in v for c in RIMOR_CONFIGS):
            rec = next(iter(v.values()))["recorded"]["xy_status"]
            split[(rec, "teacher verified at pose" if teacher_ok[key[0], key[1]] else "teacher found nothing")].append(
                any(ok(v[c]) for c in RIMOR_CONFIGS))
    rim["by_status_and_teacher"] = {f"{a} | {b}": rate(sum(x), len(x)) for (a, b), x in sorted(split.items())}
    result["rimor"] = rim

    # 7. Cost by configuration.
    cost = {}
    for cfg in ("ik7", *ALT_SEEDS, "ikB4"):
        for side in ("failing", "control"):
            walls = [r["wall_s"] for r in rows.values() if r.get("config") == cfg and r.get("side") == side
                     and "wall_s" in r]
            if walls:
                walls.sort()
                cost[f"{cfg}|{side}"] = {"n": len(walls), "median_s": median(walls),
                                         "p90_s": walls[int(0.9 * (len(walls) - 1))], "sum_h": sum(walls) / 3600}
    t6walls = sorted(r["wall_s"] for r in rows.values() if r["kind"] == "T6" and "wall_s" in r)
    if t6walls:
        cost["T6|rimor"] = {"n": len(t6walls), "median_s": median(t6walls),
                            "p90_s": t6walls[int(0.9 * (len(t6walls) - 1))], "sum_h": sum(t6walls) / 3600}
    result["cost"] = cost
    return result


def tables(a):
    t = []
    t += ["| Configuration | Failing cells → VERIFIED | Control cells → not VERIFIED |",
          "| --- | --- | --- |"]
    names = {"ik11": "IK seed 11", "ik23": "IK seed 23", "ik101": "IK seed 101", "ik1009": "IK seed 1009",
             "any_of_4": "Any of the 4 alternative seeds", "all_of_4": "All 4 alternative seeds",
             "ikB4": "IK budget ×4 (seed 7 stream)"}
    for key in ("ik11", "ik23", "ik101", "ik1009", "any_of_4", "all_of_4", "ikB4"):
        f = a["flips"][key]
        t.append(f"| {names[key]} | {fmt(f['fail_to_verified'])} | {fmt(f['verified_to_not'])} |")
    t += ["", "| Failing-cell group (any of 4 seeds) | Flipped to VERIFIED |", "| --- | --- |"]
    for title, key in (("Failing pose h", "by_failing_h_cm"), ("Failing pose u", "by_failing_u_cm"),
                       ("Candidate relocations K", "by_K_relocations"), ("Root stratum", "by_root_stratum")):
        for k, r in a[key].items():
            unit = " cm" if key.endswith("cm") else ""
            t.append(f"| {title} = {k}{unit} | {fmt(r)} |")
    t += ["", "| (c) instance pair type | Instances whose failing side flipped (any of 4) |", "| --- | --- |"]
    for k, r in a["instances_by_pair_type"].items():
        t.append(f"| {k} | {fmt(r)} |")
    t.append(f"| all | {fmt(a['instances_all'])} |")
    t += ["", "| Gate variant | (c) roots | (c) pairs | Adjacent Jaccard | Extreme Jaccard |",
          "| --- | ---: | ---: | ---: | ---: |"]
    for k, g in a["gate_variants"].items():
        t.append(f"| {k} | {g['c_roots']} | {g['c_pairs']} | {g['adjacent']:.3f} | {g['extreme']:.3f} |")
    curve = a["union_curve"]
    t += ["", "| IK seeds in union | Failing cells VERIFIED, fixed order | Averaged over orders |",
          "| ---: | ---: | ---: |"]
    for n, (x, y) in enumerate(zip(curve["fixed_cumulative"], curve["averaged_cumulative"]), 1):
        t.append(f"| {n} | {x}/{curve['n_cells']} | {y:.2f}/{curve['n_cells']} |")
    t += ["", "| RIMOR X/Y failing rows | Flipped to SUCCESS |", "| --- | --- |"]
    for k in (*RIMOR_CONFIGS, "either"):
        t.append(f"| {k} | {fmt(a['rimor'][k])} |")
    for k, r in a["rimor"]["by_status_and_teacher"].items():
        t.append(f"| either, {k} | {fmt(r)} |")
    t += ["", "| Configuration, side | Runs | Median wall (s) | p90 wall (s) | Total (h) |",
          "| --- | ---: | ---: | ---: | ---: |"]
    for k, c in a["cost"].items():
        t.append(f"| {k.replace('|', ', ')} | {c['n']} | {c['median_s']:.1f} | {c['p90_s']:.1f} | {c['sum_h']:.2f} |")
    return t


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--rows", type=Path, required=True)
    parser.add_argument("--pilot", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--check-report", type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    rows = read_rows(args.rows)
    result = analyze(plan, rows, args.pilot)
    result["rows_sha256"] = sha256(args.rows.read_bytes()).hexdigest()
    result["plan_sha256"] = sha256(args.plan.read_bytes()).hexdigest()
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "analysis.json").write_text(canonical(result) + "\n")
    lines = tables(result)
    (args.out / "tables.md").write_text("\n".join(lines) + "\n")
    print(json.dumps({k: result[k] for k in ("rows", "planned", "errors", "admin_wall", "reproduction",
                                              "primary_F_any")}, indent=1))
    if args.check_report:
        report = args.check_report.read_text()
        missing = [line for line in lines if line and line not in report]
        if missing:
            raise SystemExit("Report does not reconcile with rows:\n" + "\n".join(missing))
        print("report reconciles:", len([l for l in lines if l]), "table lines")


if __name__ == "__main__":
    main()
