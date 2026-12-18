"""Post-hoc diagnostic D1: re-run the failing actions of (c)-discordant candidates in isolation.

D1 was declared by the lead after the A4 gate statistics were seen. It does not change the gate and
every output is labelled "post-hoc diagnostic". For each (c)-qualifying pose pair (p, q) of the
primary class, each candidate verified at one pose and absent from V at the other has its seed-0
failing step read at the failing pose. The distinct (root, pose, object, source cell, destination)
actions are executed alone on an otherwise empty shelf from q_ref with seeds 0-2, using the
teacher's own query and the harness execution checks. Target-step failures use the pilot's T1 row
at the failing pose. The teacher's virtual arm ceiling follows the tallest present object, so an
isolated short object can get a lower ceiling than in the cluttered scene (as in T1); the height
relation is recorded per action.
"""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
import json
import os
from pathlib import Path
import re
import resource
import signal
import time

from .gate import SEEDS, T1, T5, gate_statistics
from .protocol import POSES, canonical, classify

LABEL = "post-hoc diagnostic"
WALL_S = 1800
RAM_FLOOR_KIB = 8 * 1024**2

# P2_E1_harness reason table, in source order. Matching uses the stored (possibly truncated) text.
REASONS = (
    ("FREE_MOVE_ENDPOINT", r"free move: RRT-Connect: (start|goal) configuration is in collision"),
    ("FREE_MOVE_NO_ROUTE", r"free move: RRT-Connect found no joint-space route"),
    ("GRASP_POSE_OUT_OF_REACH", r"grasp pose .* is out of reach"),
    ("HOVER_OUT_OF_REACH", r"hover pose .* is out of reach"),
    ("OUT_OF_REACH", r"out of reach at "),
    ("STRUCTURE_HIT", r"the arm / hand would hit the "),
    ("OBJECT_HIT", r"the arm / hand would hit "),
    ("IK_BRANCH_JUMP", r"IK jumps branch near"),
    ("GOAL_OCCUPIED", r"goal cell .* is occupied by"),
    ("CARRY_OVERLAP", r"the hand \(closing axis .* would overlap a neighbour"),
    ("CARRY_RRT_ENDPOINT", r"RRT-Connect: (start|goal) configuration is in collision"),
    ("NO_SIDEWAYS_ROUTE", r"no sideways route for "),
)


def reason_class(text):
    for name, pattern in REASONS:
        if re.match(pattern, text):
            return name
    return "OTHER"


def pair_type(p, q):
    lateral, height = p[0] != q[0], p[1] != q[1]
    return "diagonal" if lateral and height else "lateral-only" if lateral else "height-only"


def pose_key(pose):
    return tuple(round(float(v), 4) for v in pose)


def load_rows(directory):
    rows = defaultdict(list)
    for path in sorted(Path(directory).glob("*_pose*_seed*.jsonl")):
        with path.open() as handle:
            for line in handle:
                row = json.loads(line)
                row["pose"] = pose_key(row["pose"])
                rows[row["root_id"]].append(row)
    return rows


def candidate_lengths(frozen):
    return {rid: {c["candidate"]: len(c["sequence"]) for c in root["candidates"]}
            for rid, root in frozen.items()}


def gate_check(rows, frozen):
    """Recompute the A4 statistics and the per-root breakdowns requested for P2-E1c."""
    lengths = candidate_lengths(frozen)
    report = {}
    for name, flag in (("primary", False), ("contact_free", True)):
        stats = gate_statistics(rows, lengths, contact_free=flag)
        roots = {}
        for rid, result in stats["roots"].items():
            types = Counter(pair_type(*item["poses"]) for item in result["criteria"]["c"])
            roots[rid] = {"t1_eligible": sorted(result["empty_ok"]),
                          "c_pairs": {kind: types[kind] for kind in
                                      ("lateral-only", "height-only", "diagonal")},
                          "v_sizes": {str(p): len(result["v"][p]) for p in POSES}}
        report[name] = {key: stats[key] for key in
                        ("root_counts", "pair_counts", "any_criterion_roots", "noise",
                         "adjacent", "extreme", "median_t4_seed0_wall_s", "t4_seed0_wall_n")}
        report[name]["roots"] = roots
    return report


def source_cell(root, steps, index):
    """Cell of steps[index]'s object immediately before that step."""
    obj = steps[index][0]
    cell = tuple(root["initial_cells"][obj])
    for earlier, dest in steps[:index]:
        if earlier == obj:
            cell = tuple(dest)
    return cell


def failing_step(root, row):
    """Describe the failing step of a non-VERIFIED seed-0 T5 row."""
    if row["outcome"] == "VERIFIED":
        raise ValueError("Row is verified")
    if row.get("reason") == "ADMIN_WALL" or not row.get("steps"):
        return {"kind": "NO_STEP_RECORD", "reason": row.get("reason")}
    sequence = [(obj, tuple(dest)) for obj, dest in row["sequence"]]
    index = row["failed_step"]
    step = row["steps"][-1]
    target = index == "target"
    position = len(sequence) if target else index
    if len(row["steps"]) != position + 1:
        raise ValueError("Failing step does not match the step record")
    obj, dest = ("t0", tuple(root["goal"][:2])) if target else sequence[index]
    if step["object"] != obj or tuple(step["dest"][:2]) != dest:
        raise ValueError("Failing step object or destination mismatch")
    source = tuple(root["initial_cells"]["t0"]) if target else source_cell(root, sequence, index)
    reason = row.get("reason", "")
    if reason.startswith("EXECUTION_NOT_VERIFIED"):
        kind, classes = "EXECUTION_NOT_VERIFIED", Counter()
    elif reason.startswith("GRASP_FAILED"):
        kind, classes = "GRASP_FAILED", Counter()
    elif "end_cell" not in step and step.get("raw_grasp_reasons"):
        kind = "QUERY_NO_GRASP"
        classes = Counter(reason_class(text) for text in step["raw_grasp_reasons"].values())
    else:
        kind, classes = "OTHER", Counter()
    return {"kind": kind, "target": target, "step": index, "object": obj,
            "source": list(source), "dest": list(dest), "reason": reason[:120],
            "grasp_reason_classes": dict(classes)}


def plan(rows_by_root, frozen, roots, gate=None):
    """Return candidate instances and the distinct isolated actions they need."""
    gate = gate or gate_statistics(rows_by_root, candidate_lengths(frozen))
    instances, actions = [], {}
    for rid, result in gate["roots"].items():
        index = {(row["pose"], row["seed"], row["test"], row["candidate"]): row
                 for row in rows_by_root[rid]}
        root = roots[rid]
        tallest = max(obj["height"] for obj in root["objects"])
        for item in result["criteria"]["c"]:
            p, q = (pose_key(x) for x in item["poses"])
            for good, bad in ((p, q), (q, p)):
                for candidate in sorted(result["v"][good] - result["v"][bad]):
                    info = failing_step(root, index[bad, 0, T5, candidate])
                    key = None
                    if info["kind"] != "NO_STEP_RECORD":
                        key = canonical([rid, list(bad), info["object"], info["source"], info["dest"]])
                        height = next(o["height"] for o in root["objects"] if o["id"] == info["object"])
                        actions.setdefault(key, {
                            "key": key, "root_id": rid, "pose": list(bad), "object": info["object"],
                            "source": info["source"], "dest": info["dest"], "target": info["target"],
                            "object_height": height, "tallest_height": tallest,
                            "ceiling_lowered_in_isolation": height < tallest})
                    instances.append({"root_id": rid, "pair": [list(p), list(q)],
                                      "pair_type": pair_type(p, q), "verified_at": list(good),
                                      "failing_at": list(bad), "candidate": candidate,
                                      "failure": info, "action": key})
    return instances, sorted(actions.values(), key=lambda a: a["key"])


def isolated(root, obj, cell):
    entry = next(o for o in root["objects"] if o["id"] == obj)
    return {**root, "objects": [entry], "initial_cells": {obj: list(cell)}}


def run_action(root, pose, obj, source, dest, store, seed):
    """Execute one teacher query and harness checks for a single object (MuJoCo)."""
    from ..source import teacher
    from .contact import assurance, observe_execution
    from .teacher import build_env, capture_reasons

    A = teacher().A
    sub = isolated(root, obj, source)
    env = build_env(sub, pose)
    events = []
    with observe_execution(env, A.env()["TS"], events):
        A.settle(env, sub["initial_cells"])
        reasons = {}
        with capture_reasons(env, reasons):
            plan_, query = A.query(env, obj, list(dest), seed=seed)
        step = {"object": obj, "dest": list(dest), **query, "raw_grasp_reasons": reasons}
        failure = None
        if plan_ is None:
            failure = A.label(None, query)
        else:
            witness = A.witness(store, plan_)
            step["witness"] = witness
            try:
                env.run_plan(plan_)
            except A.env()["TS"].GraspFailed as err:
                failure = A.bc.binary(False, f"GRASP_FAILED:{str(err)[:80]}", "OTHER_FAILURE")
            if failure is None:
                z = env.obj_pos(obj)[2] - env.table_z - sub["objects"][0]["height"] / 2
                step.update(end_cell=env.cell_of(obj), z_err=float(z))
                if env.cell_of(obj) != tuple(dest) or abs(z) > 0.01:
                    failure = A.bc.binary(False, f"EXECUTION_NOT_VERIFIED:end={env.cell_of(obj)} "
                                          f"z_err={z:.3f}", "OTHER_FAILURE")
    result = (A.bc.binary(True, "executed") if failure is None else dict(failure))
    result.update(steps=[{**step, "ok": failure is None}], contact_audit=events,
                  table_z=float(env.table_z))
    if failure is None:
        result.update(assurance(events))
    return result


class AdminWall(BaseException):
    pass


def _job(root, action, seed, store_dir):
    from ..source import teacher
    from .run import normalized

    def expired(*_):
        raise AdminWall()

    signal.signal(signal.SIGALRM, expired)
    wall, cpu = time.monotonic(), time.process_time()
    signal.alarm(WALL_S)
    try:
        store = teacher().A.bc.Store(Path(store_dir))
        data = run_action(root, tuple(action["pose"]), action["object"], action["source"],
                          action["dest"], store, seed)
        data = {**normalized(data), "outcome": classify(data)}
    except AdminWall:
        data = {"outcome": "UNKNOWN", "reason": "ADMIN_WALL"}
    finally:
        signal.alarm(0)
    return {"diagnostic": LABEL, "key": action["key"], "seed": seed, **data,
            "wall_s": time.monotonic() - wall, "cpu_s": time.process_time() - cpu,
            "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}


def _parity_job(root, row, store_dir):
    from ..source import teacher
    from .run import normalized

    store = teacher().A.bc.Store(Path(store_dir))
    data = run_action(root, tuple(row["pose"]), "t0", root["initial_cells"]["t0"], root["goal"],
                      store, row["seed"])
    data = normalized(data)
    observed = {"outcome": classify(data), "witnesses": [s["witness"] for s in data["steps"]
                                                         if "witness" in s],
                "assurance": data.get("assurance")}
    expected = {"outcome": row["outcome"], "witnesses": row.get("witnesses", []),
                "assurance": row.get("assurance")}
    return {"root_id": row["root_id"], "pose": list(row["pose"]), "seed": row["seed"],
            "expected": expected, "observed": observed, "equal": expected == observed}


def parity(rows_by_root, actions, roots, out, workers):
    """Instrument check: run_action on the target alone must reproduce the pilot's T1 rows."""
    picks, chosen = [], set()
    for action in actions:
        key = action["root_id"], tuple(action["pose"])
        if key[0] in chosen or action["target"]:
            continue
        chosen.add(key[0])
        picks += [row for row in rows_by_root[key[0]]
                  if row["test"] == T1 and row["pose"] == key[1]]
    with ProcessPoolExecutor(workers) as pool:
        results = list(pool.map(_parity_job, [roots[r["root_id"]] for r in picks], picks,
                                [str(out / "parity_store")] * len(picks)))
    (out / "parity.json").write_text(json.dumps(results, indent=1) + "\n")
    return results


def available_kib():
    with open("/proc/meminfo") as handle:
        return next(int(line.split()[1]) for line in handle if line.startswith("MemAvailable:"))


def execute(actions, roots, out, workers):
    log = out / "isolated.jsonl"
    done = set()
    if log.exists():
        with log.open() as handle:
            done = {(row["key"], row["seed"]) for row in map(json.loads, handle)}
    jobs = [(a, s) for a in actions if not a["target"] for s in SEEDS if (a["key"], s) not in done]
    stop = out / "STOP"
    with log.open("a") as handle, ProcessPoolExecutor(workers) as pool:
        active = set()
        while jobs or active:
            while (jobs and len(active) < workers and not stop.exists()
                   and available_kib() >= RAM_FLOOR_KIB + 1024**2):
                action, seed = jobs.pop(0)
                active.add(pool.submit(_job, roots[action["root_id"]], action, seed,
                                       str(out / "store")))
            if not active:
                if stop.exists() or not jobs:
                    break
                time.sleep(5)
                continue
            finished, active = wait(active, timeout=30, return_when=FIRST_COMPLETED)
            for future in finished:
                handle.write(canonical(future.result()) + "\n")
                handle.flush()
                os.fsync(handle.fileno())


def classify_action(action, isolated_rows, t1_rows):
    if action["target"]:
        rows = t1_rows
    else:
        rows = isolated_rows
    if any(row["outcome"] == "VERIFIED" for row in rows):
        return "ISOLATED_OK"
    if len(rows) == len(SEEDS) and all(row.get("reason") != "ADMIN_WALL" for row in rows):
        return "ISOLATED_FAIL"
    return "UNRESOLVED"


def report(instances, actions, isolated_rows, t1_by_pose, labels):
    by_key = defaultdict(list)
    for row in isolated_rows:
        by_key[row["key"]].append(row)
    verdict = {a["key"]: classify_action(a, by_key[a["key"]],
                                         t1_by_pose[a["root_id"], tuple(a["pose"])])
               for a in actions}
    per_root = defaultdict(lambda: {"actions": Counter(), "instances": Counter()})
    for action in actions:
        per_root[labels[action["root_id"]]]["actions"][verdict[action["key"]]] += 1
    for item in instances:
        per_root[labels[item["root_id"]]]["instances"][
            verdict[item["action"]] if item["action"] else "NO_STEP_RECORD"] += 1
    kinds = Counter(item["failure"]["kind"] for item in instances)
    target = Counter("target" if item["failure"].get("target") else "relocation"
                     for item in instances if item["failure"]["kind"] != "NO_STEP_RECORD")
    grasp = Counter()
    signature = Counter()
    for item in instances:
        classes = item["failure"].get("grasp_reason_classes") or {}
        grasp.update(classes)
        if classes:
            signature["any OBJECT_HIT" if "OBJECT_HIT" in classes else "no OBJECT_HIT"] += 1
    by_object_hit = defaultdict(Counter)
    for item in instances:
        classes = item["failure"].get("grasp_reason_classes") or {}
        if item["action"] and classes:
            by_object_hit["OBJECT_HIT" in classes][verdict[item["action"]]] += 1
    ceiling = Counter((a["ceiling_lowered_in_isolation"], verdict[a["key"]]) for a in actions
                      if not a["target"])
    relocation = {a["key"] for a in actions if not a["target"]}
    per_root_relocation = defaultdict(lambda: {"actions": Counter(), "instances": Counter()})
    for action in actions:
        if action["key"] in relocation:
            per_root_relocation[labels[action["root_id"]]]["actions"][verdict[action["key"]]] += 1
    for item in instances:
        if item["action"] in relocation:
            per_root_relocation[labels[item["root_id"]]]["instances"][verdict[item["action"]]] += 1
    pair_split = Counter(f"{item['pair_type']}|{'target' if item['failure'].get('target') else 'relocation'}"
                         f"|{verdict[item['action']] if item['action'] else 'NO_STEP_RECORD'}"
                         for item in instances)
    seeds_verified = Counter(sum(row["outcome"] == "VERIFIED" for row in by_key[key])
                             for key in relocation)
    isolated_reasons = Counter()
    for key in relocation:
        for row in by_key[key]:
            for step in row.get("steps", []):
                if not step.get("ok"):
                    isolated_reasons.update(reason_class(t) for t in step.get("raw_grasp_reasons", {}).values())
    return {"diagnostic": LABEL, "verdicts": verdict,
            "overall": {"actions": dict(Counter(verdict.values())),
                        "instances": dict(Counter(verdict[i["action"]] if i["action"]
                                                  else "NO_STEP_RECORD" for i in instances))},
            "per_root": {k: {n: dict(v) for n, v in d.items()} for k, d in sorted(per_root.items())},
            "failure_kinds": dict(kinds), "failing_step_role": dict(target),
            "grasp_reason_classes": dict(grasp), "object_hit_signature": dict(signature),
            "verdict_by_object_hit": {str(k): dict(v) for k, v in by_object_hit.items()},
            "ceiling_lowered_vs_verdict": {f"{k[0]}|{k[1]}": v for k, v in ceiling.items()},
            "relocation_only": {
                "actions": dict(Counter(verdict[k] for k in relocation)),
                "instances": dict(Counter(verdict[i["action"]] for i in instances
                                          if i["action"] in relocation)),
                "per_root": {k: {n: dict(v) for n, v in d.items()}
                             for k, d in sorted(per_root_relocation.items())},
                "seeds_verified_per_action": {str(k): v for k, v in sorted(seeds_verified.items())},
                "isolated_failure_grasp_reason_classes": dict(isolated_reasons)},
            "pair_type_role_verdict": dict(pair_split)}


def labels_from_manifest(manifest):
    labels = {}
    for stratum, entries in manifest["pilot"].items():
        for index, entry in enumerate(entries):
            labels[entry["root_id"]] = f"{'K' if stratum != 'NONE' else ''}{stratum}-{chr(97 + index)}"
    return labels


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("gate", "plan", "parity", "run", "report"))
    parser.add_argument("--pilot", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=8)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    frozen = json.loads((args.pilot / "candidates.json").read_text())
    manifest = json.loads((args.inputs / "P2_root_manifest_FROZEN.json").read_text())
    labels = labels_from_manifest(manifest)
    roots = {rid: json.loads((args.inputs / "roots" / f"{rid}.json").read_text()) for rid in frozen}
    rows = load_rows(args.pilot)
    if args.command == "gate":
        result = gate_check(rows, frozen)
        for part in result.values():
            part["roots"] = {labels[rid]: value for rid, value in part["roots"].items()}
        (args.out / "gate_check.json").write_text(json.dumps(result, indent=1, sort_keys=True) + "\n")
        return
    plan_path = args.out / "plan.json"
    if args.command == "plan":
        instances, actions = plan(rows, frozen, roots)
        plan_path.write_text(json.dumps({"diagnostic": LABEL, "instances": instances,
                                         "actions": actions}, indent=1) + "\n")
        print(f"{LABEL}: {len(instances)} instances, {len(actions)} actions, "
              f"{sum(not a['target'] for a in actions)} to execute", flush=True)
        return
    planned = json.loads(plan_path.read_text())
    if args.command == "parity":
        results = parity(rows, planned["actions"], roots, args.out, args.workers)
        print(f"{LABEL} parity: {sum(r['equal'] for r in results)}/{len(results)} T1 rows reproduced")
        return
    if args.command == "run":
        execute(planned["actions"], roots, args.out, args.workers)
        return
    isolated_rows = []
    log = args.out / "isolated.jsonl"
    if log.exists():
        isolated_rows = [json.loads(line) for line in log.open()]
    t1 = defaultdict(list)
    for rid, items in rows.items():
        for row in items:
            if row["test"] == T1:
                t1[rid, row["pose"]].append(row)
    result = report(planned["instances"], planned["actions"], isolated_rows, t1, labels)
    (args.out / "report.json").write_text(json.dumps(result, indent=1, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
