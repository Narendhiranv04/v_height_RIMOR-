"""Validate and summarize a finished or administratively stopped A4 run."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

from .gate import T1, T4, T5, gate_statistics
from .pilot import freeze, read_lines
from .protocol import POSES, digest
from .run import A4_SHA

TESTS = ("T0_start", T1, "T2_static_reach", "T3_direct", T4, T5)
CLASSES = ("VERIFIED", "DOMAIN_EXHAUSTED", "UNKNOWN", "INVALID_START", "NOT_RUN")
SEEDS = (0, 1, 2)


def expected_keys(frozen):
    for rid, root in frozen.items():
        for pose in POSES:
            for seed in SEEDS:
                for test in TESTS[:-1]:
                    if seed == 0 or test not in (TESTS[0], TESTS[2]):
                        yield rid, pose, seed, test, None
                for candidate in root["candidates"]:
                    yield rid, pose, seed, T5, candidate["candidate"]


def witness_ids(value):
    if isinstance(value, dict):
        if value.get("witness"):
            yield value["witness"]
        yield from value.get("witnesses", [])
        for nested in value.values():
            yield from witness_ids(nested)
    elif isinstance(value, list):
        for nested in value:
            yield from witness_ids(nested)


def validate_witnesses(out, identifiers):
    import numpy as np

    for wid in sorted(identifiers):
        digest = hashlib.sha256()
        with np.load(out / "store" / "witnesses" / wid[:2] / f"{wid}.npz") as arrays:
            for key in sorted(arrays):
                array = np.ascontiguousarray(arrays[key])
                digest.update(f"{key}|{array.dtype.str}|{array.shape}".encode())
                digest.update(array.tobytes())
        if digest.hexdigest()[:24] != wid:
            raise ValueError(f"Witness hash mismatch: {wid}")


def verify_audit(row):
    audit = row.get("contact_audit", [])
    for action in audit:
        if action["physics_steps"] <= 0:
            raise ValueError("Empty physics audit")
    if row["outcome"] == "VERIFIED" and row["test"] in (T1, TESTS[3], T5):
        groups = [group for action in audit for group in action["groups"].values()]
        contact = any(g["pairs"] for g in groups)
        expected = "VERIFIED_WITH_CONTACT" if contact else "VERIFIED_CONTACT_FREE"
        if not groups or row.get("assurance") != expected:
            raise ValueError("Verified execution has inconsistent contact assurance")


def validate(args, roots, frozen, provenance, budget):
    expected = set(expected_keys(frozen))
    by_key = {}
    by_root = defaultdict(list)
    identifiers = set()
    protocol = provenance["input_hashes"]["protocol"]
    if protocol != A4_SHA:
        raise ValueError("A4 protocol hash mismatch")
    sequences = {rid: {c["candidate"]: c["sequence"] for c in root["candidates"]}
                 for rid, root in frozen.items()}
    for path in sorted(args.out.glob("*_pose*_seed*.jsonl")):
        for row in read_lines(path):
            rid, pose, seed, test, candidate = (
                row["root_id"], tuple(row["pose"]), row["seed"], row["test"], row["candidate"])
            key = rid, pose, seed, test, candidate
            if key in by_key or key not in expected:
                raise ValueError(f"Unexpected or duplicate evidence key: {key}")
            hashes = {**provenance["input_hashes"], "root": roots[rid][1]}
            if row["input_hashes"] != hashes or row["commit"] != provenance["commit"]:
                raise ValueError(f"Evidence provenance mismatch: {key}")
            if row["outcome"] not in CLASSES or (row.get("reason") == "ADMIN_WALL"
                                                and (row["outcome"] != "UNKNOWN" or "y" in row)):
                raise ValueError(f"Invalid evidence outcome: {key}")
            if candidate and "sequence" in row and row["sequence"] != sequences[rid][candidate]:
                raise ValueError(f"Sequence differs from candidate freeze: {key}")
            verify_audit(row)
            by_key[key] = row
            by_root[rid].append(row)
            identifiers.update(witness_ids(row))
    for (rid, pose, _, test, _), row in by_key.items():
        if test == TESTS[0]:
            continue
        start = by_key.get((rid, pose, 0, TESTS[0], None))
        if start is None or row.get("model_sha256") != start.get("model_sha256"):
            raise ValueError(f"Missing or mismatched T0 evidence: {rid}, {pose}")
        if start["outcome"] != "VERIFIED" and row["outcome"] != "NOT_RUN":
            raise ValueError(f"Dependent execution was admitted by a failed T0: {rid}, {pose}")
    missing = expected - by_key.keys()
    if missing and not budget["stop_reason"]:
        raise ValueError(f"Completed run is missing {len(missing)} rows")
    validate_witnesses(args.out, identifiers)
    return by_root, {"expected_rows": len(expected), "observed_rows": len(by_key),
                     "missing_rows": len(missing), "witnesses": len(identifiers)}


def show_pose(pose):
    return "/".join(f"{round(value * 100):+d}" for value in pose)


def class_counts(rows):
    if not rows:
        return "—"
    counts = Counter(row["outcome"] for row in rows)
    return "/".join(str(counts[c]) for c in CLASSES)


def summary(out, by_root, frozen, provenance, budget, validation, primary, sensitivity):
    path = out / "summary.md"
    with path.open("w") as handle:
        def line(value=""):
            print(value, file=handle)

        line("# P2-E1b pilot")
        line()
        line(f"Execution commit `{provenance['commit']}`. A4 protocol SHA-256 "
             f"`{provenance['input_hashes']['protocol']}`. Candidate file SHA-256 "
             f"`{provenance['input_hashes']['candidates']}`.")
        line()
        line(f"Validated {validation['observed_rows']} of {validation['expected_rows']} scheduled rows "
             f"and {validation['witnesses']} referenced witnesses. "
             f"Stop reason `{budget['stop_reason'] or 'completed'}`.")
        line()
        line("Class counts are VERIFIED / DOMAIN_EXHAUSTED / UNKNOWN / INVALID_START / NOT_RUN. "
             "A dash means the test has no row for that seed. Both K columns are best-found upper bounds. "
             "The executed bound considers all verified T4 B labels.")
        line()
        line("| Root | Stratum | u/h (cm) | Seed | T0 | T1 | T2 | T3 | T4 | T5 | T4 verified_K | T4 executed_K_upper_bound |")
        line("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        rows = [r for records in by_root.values() for r in records]
        groups = defaultdict(list)
        for row in rows:
            groups[row["root_id"], tuple(row["pose"]), row["seed"], row["test"]].append(row)
        for rid, item in frozen.items():
            for pose in POSES:
                for seed in SEEDS:
                    selected = [groups[rid, pose, seed, test] for test in TESTS]
                    counts = " | ".join(class_counts(records) for records in selected)
                    label = selected[4][0] if selected[4] else {}
                    k, executed = label.get("verified_K"), label.get("executed_K_upper_bound")
                    line(f"| {rid} | {item['stratum']} | {show_pose(pose)} | {seed} | {counts} | "
                         f"{'—' if k is None else k} | {'—' if executed is None else executed} |")
        line()
        line("## A4 gate statistics")
        line()
        line("V(p) is the union over all seeds. Criterion (a) compares the smallest T4 verified_K observed "
             "over seeds and requires a nonempty same-length frozen candidate domain exhausted at the "
             "other pose in all seeds. Criterion (b) requires the verified and exhausted outcomes "
             "to hold in all seeds. T1 eligibility uses a primary VERIFIED execution at any seed. "
             "Contact-free sensitivity also restricts successful T4 minimal witnesses for (a). "
             "Empty/empty Jaccard is 1. Distance means pool pose pairs across roots. "
             "Incomplete candidate seed matrices are omitted from pair statistics.")
        for title, report in (("Primary VERIFIED", primary), ("VERIFIED_CONTACT_FREE", sensitivity)):
            line()
            line(f"### {title}")
            line()
            line(f"Roots satisfying (a), (b), (c), or any of the three respectively "
                 f"{report['root_counts']['a']}, {report['root_counts']['b']}, "
                 f"{report['root_counts']['c']}, {report['any_criterion_roots']}. "
                 f"Unique unordered pose-pair counts {report['pair_counts']['a']}, "
                 f"{report['pair_counts']['b']}, {report['pair_counts']['c']}.")
            line()
            for key, name in (("noise", "Within-pose cross-seed"),
                              ("adjacent", "Adjacent"), ("extreme", "Extreme")):
                value = report[key]["mean"]
                line(f"- {name} mean Jaccard: {value:.6f} across {report[key]['n']} pairs."
                     if value is not None else f"- {name} mean Jaccard: unavailable.")
            for rid, result in report["roots"].items():
                line()
                line(f"#### {rid}")
                line()
                line("| Pose (cm) | V(p) candidate IDs |")
                line("| --- | --- |")
                for pose in POSES:
                    pose_label = show_pose(pose) if pose in result["complete_poses"] else f"{show_pose(pose)} (partial)"
                    line(f"| {pose_label} | {', '.join(sorted(result['v'][pose])) or '∅'} |")
                line()
                for key, entries in result["criteria"].items():
                    line(f"- ({key}) {len(entries)} qualifying pair records.")
                    for item in entries:
                        pair = " ↔ ".join(show_pose(p) for p in item["poses"])
                        detail = {k: v for k, v in item.items() if k != "poses"}
                        line(f"  - {pair} · `{json.dumps(detail, sort_keys=True)}`")
        line()
        line("## Runtime and A3 contact audit")
        line()
        wall = primary["median_t4_seed0_wall_s"]
        if wall is not None:
            line(f"Median T4 seed-0 operation wall time {wall:.3f} s over "
                 f"{primary['t4_seed0_wall_n']} executed T4 jobs. Administrative caps are included.")
        line()
        line("| Test | Audited actions | With selected contact | Verified contact-free rows | Verified with-contact rows | Verified depth >0 / >0.5 / >1 mm | Max depth, all actions (mm) |")
        line("| --- | --- | --- | --- | --- | --- | --- |")
        for test in (T1, TESTS[3], T4, T5):
            records = [r for r in rows if r["test"] == test]
            actions = [a for r in records for a in r.get("contact_audit", [])]
            depths = [g["max_penetration_mm"] for a in actions for g in a["groups"].values()]
            hits = sum(any(g["pairs"] for g in a["groups"].values()) for a in actions)
            assurance = [r for r in records if r.get("assurance")]
            free = sum(r["assurance"] == "VERIFIED_CONTACT_FREE" for r in assurance)
            counts = " / ".join(str(sum(r["max_penetration_mm"] > threshold for r in assurance))
                                for threshold in (0., .5, 1.))
            line(f"| {test} | {len(actions)} | {hits} | {free if test != T4 else '—'} | "
                 f"{len(assurance)-free if test != T4 else '—'} | {counts if test != T4 else '—'} | "
                 f"{max(depths, default=0.):.6f} |")
        line()
        line(f"Scheduler wall time {budget['wall_s']/3600:.3f} h, CPU time "
             f"{budget['cpu_s']/3600:.3f} h, maximum {budget['max_workers']} simultaneous workers, "
             f"minimum sampled host free RAM {budget['min_free_kib']/1024**2:.2f} GiB, "
             f"maximum worker RSS {max((r['peak_rss_kib'] for r in rows), default=0)/1024:.1f} MiB.")
        group_hits = Counter(group for row in rows for action in row.get("contact_audit", [])
                             for group, detail in action["groups"].items() if detail["pairs"])
        line(f"Actions with contact by group: robot–shelf {group_hits['robot_shelf']}, "
             f"robot–non-handled object {group_hits['robot_other_object']}, "
             f"handled object–other {group_hits['handled_other']}.")
        line(f"Administrative wall rows {sum(r.get('reason') == 'ADMIN_WALL' for r in rows)}.")
        line("T1 was rerun at seeds 1 and 2 as directed. T0 and the T2 calibration reference "
             "have seed-0 rows only. T6 is tracked separately.")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("out", "inputs", "calibration", "protocol"):
        parser.add_argument(f"--{option}", required=True, type=Path)
    args = parser.parse_args()
    args.commit = json.loads((args.out / "provenance.json").read_text())["commit"]
    budget = json.loads((args.out / "budget.json").read_text())
    roots, frozen, provenance = freeze(args)
    by_root, validation = validate(args, roots, frozen, provenance, budget)
    lengths = {rid: {c["candidate"]: len(c["sequence"]) for c in root["candidates"]}
               for rid, root in frozen.items()}
    primary = gate_statistics(by_root, lengths)
    contact_free = gate_statistics(by_root, lengths, contact_free=True)
    print(summary(args.out, by_root, frozen, provenance, budget, validation, primary, contact_free))
    (args.out / "validation.json").write_text(json.dumps(validation, indent=2) + "\n")
    files = [p for p in args.out.iterdir() if p.is_file() and p.name != "SHA256SUMS" and p.suffix != ".lock"]
    files.extend((args.out / "store" / "witnesses").rglob("*.npz"))
    with (args.out / "SHA256SUMS").open("w") as handle:
        for path in sorted(files):
            print(f"{digest(path)}  {path.relative_to(args.out)}", file=handle)


if __name__ == "__main__":
    main()
