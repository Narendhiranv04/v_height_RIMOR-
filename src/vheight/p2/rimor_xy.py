"""Evaluate sealed benchmark decisions using independent X and Y resets."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
import csv
from fcntl import flock, LOCK_EX, LOCK_NB
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import resource
import signal
import time

from .. import ik
from ..source import PROTOCOL, SOURCE_COMMIT, SOURCE_FILES, teacher
from .contact import SHELF, assurance, observe_execution
from .protocol import NOMINAL, POSES, canonical, classify, decode_rimor, digest
from .teacher import build_env, capture_reasons

SEEDS = (0, 1, 2)
TOL_Q, TOL_PUSH = 0.02, 0.004
QREF3 = (-1.345029, -0.632166, 0.221281, 2.024222, 0.267756, 2.629261, 2.210774)
MANIFEST_SHA = "c579c67d2c550b79f7681045ad969649f772ba7a54b600e3893bb294326e8401"
SEALED_SHA = "b87b4f11d4b94f52f41882e61ebafd04134d2f8527616170295139dcdd7c37f0"


def view3d(rec):
    """Pure serialization of contracts.py:25–26,44–45,83–91."""
    def cell3(rc):
        return [0.42 + (rc[0] - 2.5) * 0.075, (rc[1] - 2.5) * 0.075]

    objects = rec["objects"]
    ids = [obj["id"] for obj in objects]
    tid = ids.index("t0")
    target = objects[tid]
    cells = [rec["initial_cells"][name] for name in ids]
    goal = rec["goal"]
    attrs = [[float(obj["shape"] == "box"), float(obj["shape"] == "cylinder"),
              obj["size"], obj["height"], float(i == tid)] for i, obj in enumerate(objects)]
    return {
        "ids": ids, "xy0": [cell3(cell) for cell in cells],
        "cells0": [r * 6 + c for r, c in cells], "attrs": attrs, "tid": tid,
        "goal": cell3(goal), "goal_cell": goal[0] * 6 + goal[1], "base": [0., 0.],
        "ctx": [math.sin(a) for a in QREF3] + [math.cos(a) for a in QREF3]
        + cell3(goal) + [target["size"], target["height"], float(target["shape"] == "box")],
        "grid": [6, 6], "legal_cells": list(range(36)), "q_ref": list(QREF3),
        "cell_xy": {str(c): cell3(divmod(c, 6)) for c in range(36)},
    }


def read_jsonl(path):
    with path.open() as handle:
        return [json.loads(line) for line in handle if line.strip()]


def load_inputs(directory):
    manifest = directory / "P2_root_manifest_FROZEN.json"
    sealed = directory / "rimor_sealed_pilot.jsonl"
    if digest(manifest) != MANIFEST_SHA or digest(sealed) != SEALED_SHA:
        raise ValueError("Frozen manifest or sealed rows checksum mismatch")
    decisions = {row["root_id"]: row for row in read_jsonl(sealed)}
    roots = {}
    for stratum, entries in json.loads(manifest.read_text())["pilot"].items():
        for index, entry in enumerate(entries):
            rid = entry["root_id"]
            path = directory / "roots" / (rid + ".json")
            if digest(path) != entry["root_sha256"]:
                raise ValueError("Frozen root checksum mismatch")
            root = json.loads(path.read_text())
            decision = decisions[rid]
            if (root["ids"]["root_id"] != rid or root["source_files"] != SOURCE_FILES
                    or root["ids"]["robot_protocol"] != PROTOCOL
                    or decision["decision"] != entry["rimor_decision"]
                    or decision["outcome"] != entry["rimor_outcome"]):
                raise ValueError("Root or sealed decision provenance mismatch")
            label = f"{'K' if stratum != 'NONE' else ''}{stratum}-{chr(97 + index)}"
            roots[rid] = (root, {**decision, "label": label,
                                "sequence": decode_rimor(root, decision["seq"] or [])})
    if len(roots) != 12 or set(roots) != set(decisions):
        raise ValueError("Unexpected frozen pilot membership")
    return roots


def endpoint(root, steps):
    return {**{name: tuple(cell) for name, cell in root["initial_cells"].items()},
            **{name: tuple(cell) for name, cell in steps}}


def contacts(env):
    # bwlphys.py:91–95 (endpoint contact count, original geom membership).
    robot = set(map(int, env._robot_geoms))
    objects = {int(g) for geoms in env._obj_geoms for g in geoms}
    return sum((c.geom1 in robot and c.geom2 in objects)
               or (c.geom2 in robot and c.geom1 in objects)
               for c in env.data.contact[:env.data.ncon])


def connector(env, scene, expected, seed, events):
    """bwlphys.py:98–118 with A4 seed and read-only per-step contacts."""
    import numpy as np

    initial = {name: env.obj_pos(name).copy() for name in env.obj_index}
    try:
        path = env.plan_free_move(env.q_now(), env.q_ready, seed=seed)
    except RuntimeError as err:
        return {"ok": False, "failure": "CONNECTOR_NO_PLAN", "reason": str(err)[:160]}, None

    robot = set(map(int, env._robot_geoms)) | {env.model.geom("pedestal").id}
    objects = {int(g) for geoms in env._obj_geoms for g in geoms}
    names = tuple(env.model.geom(i).name or f"geom:{i}" for i in range(env.model.ngeom))
    categories = {i: "robot_shelf" for i, name in enumerate(names) if name in SHELF}
    categories.update({i: "robot_other_object" for i in objects})
    pairs = {key: {} for key in ("robot_shelf", "robot_other_object", "handled_other")}
    original_step = env.step
    count = 0

    def step(n=1):
        nonlocal count
        for _ in range(n):
            original_step()
            count += 1
            for c in env.data.contact[:env.data.ncon]:
                a, b = int(c.geom1), int(c.geom2)
                if b in robot:
                    a, b = b, a
                if a in robot and b in categories:
                    group = pairs[categories[b]]
                    pair = tuple(sorted((names[a], names[b])))
                    group[pair] = max(group.get(pair, 0.), -1000. * float(c.dist))

    trajectory = scene.time_parameterize(path, scene.PLAN_VMAX, scene.PLAN_AMAX,
                                         env.model.opt.timestep)
    env.step = step
    try:
        lag = env.execute(trajectory)
        env.set_gripper(True)
        env.wait(200)
    finally:
        del env.step
        events.append({"operation": "connector", "physics_steps": count, "groups": {
            key: {"max_penetration_mm": max(values.values(), default=0.),
                  "pairs": [{"geoms": pair, "max_penetration_mm": depth}
                            for pair, depth in sorted(values.items())]}
            for key, values in pairs.items()}})
    dq = float(np.max(np.abs(env.q_now() - env.q_ready)))
    displacement = {name: float(np.linalg.norm(env.obj_pos(name) - pos))
                    for name, pos in initial.items()}
    pushed = {name: round(displacement[name] * 1000, 2)
              for name in sorted(displacement) if displacement[name] > TOL_PUSH}
    cells_ok = all(env.cell_of(name) == cell for name, cell in expected.items())
    count = int(contacts(env))
    ok = dq <= TOL_Q and not pushed and cells_ok and env.held is None and count == 0
    return ({"ok": ok, "failure": None if ok else "CONNECTOR_EXECUTION_NOT_VERIFIED",
             "waypoints": len(path), "dq_ready": dq, "max_track_err": float(lag),
             "pushed_mm": pushed, "cells_ok": cells_ok, "held": env.held,
             "robot_object_contacts": count,
             "direct": bool(getattr(env, "last_free", {}).get("direct", False))},
            np.asarray(path))


def execute_step(env, api, scene, root, obj, cell, seed, witnesses, *, target=False):
    """fin3d.py:107–120,136–148 and perm3d.py:72–92."""
    before = {name: env.cell_of(name) for name in env.obj_index if name != obj}
    reasons = {}
    with capture_reasons(env, reasons):
        plan, query = api.query(env, obj, cell, seed=seed)
    result = {**query, "object": obj, "dest": cell, "raw_grasp_reasons": reasons}
    if plan is None:
        return {**result, "status": api.label(None, query)["reason"], "ok": False}
    witnesses.append(api.witness(root["store"], plan))
    if target:
        before = {name: env.cell_of(name) for name in env.obj_index if name != obj}
    try:
        env.run_plan(plan)
    except scene.GraspFailed as err:
        return {**result, "status": f"GRASP_FAILED:{str(err)[:60]}", "ok": False}
    height = next(item["height"] for item in root["objects"] if item["id"] == obj)
    z = float(env.obj_pos(obj)[2] - env.table_z - height / 2)
    moved = sorted(name for name in before if env.cell_of(name) != before[name])
    end = env.cell_of(obj)
    height_ok = abs(z) <= 0.01 if target else not abs(z) > 0.01
    ok = end == cell and height_ok and not moved
    return {**result, "ok": ok, "status": "VERIFIED" if ok else "EXECUTION_NOT_VERIFIED",
            "end_cell": end, "z_err": z, "displaced": moved, "pushed": plan.get("pushed", [])}


class AdminWall(Exception):
    pass


def run_phase(root, pose, order, store, seed, phase):
    """fin3d.py:98–148. Y uses planned endpoint cells independently of X."""
    def expire(*_):
        raise AdminWall

    api = teacher().A
    scene = api.env()["TS"]
    wall = time.monotonic()
    events, steps, witnesses = [], [], []
    which = "target" if phase == "y" else "settle"
    result = {phase: None, "phase": which, "outcome": "UNKNOWN"}
    old = signal.signal(signal.SIGALRM, expire)
    signal.alarm(3600)
    try:
        env = build_env(root, pose)
        cells = endpoint(root, order)
        actions = order if phase == "x" else [("t0", root["goal"])]
        if phase == "x":
            api.bc.check_sequence(order)
        api.settle(env, root["initial_cells"] if phase == "x" else cells)
        with observe_execution(env, scene, events):
            for index, (obj, cell) in enumerate(actions):
                which = "target" if phase == "y" else f"relocation:{index}"
                step = execute_step(env, api, scene, {**root, "store": store}, obj, tuple(cell),
                                    seed, witnesses, target=phase == "y")
                steps.append(step)
                if not step["ok"]:
                    result = {phase: 0, "phase": which, "status": step["status"],
                              "outcome": classify({"steps": steps})}
                    break
            else:
                result = {phase: 1, "phase": None, "status": "VERIFIED", "outcome": "VERIFIED"}
        if phase == "x" and result["x"] == 1:
            which = "connector"
            check, path = connector(env, scene, cells, seed, events)
            if path is not None:
                witnesses.append(store.witness({"connector_q": path}))
            result.update(connector=check, dq_ready=check.get("dq_ready"))
            if not check["ok"]:
                result.update(x=0, phase=which, status=check["failure"], outcome="UNKNOWN")
    except AdminWall:
        result = {phase: None, "phase": which, "status": "ADMIN_WALL", "outcome": "UNKNOWN"}
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)
    return {**result, "steps": steps, "witnesses": witnesses, "contact_audit": events,
            "wall_s": time.monotonic() - wall}


def evaluate(root, decision, pose, seed, store_path):
    wall, cpu = time.monotonic(), time.process_time()
    store = teacher().A.bc.Store(store_path)
    order = decision["sequence"]
    x = run_phase(root, pose, order, store, seed, "x")
    y = run_phase(root, pose, order, store, seed, "y")
    xy_status = ("FAIL_X" if x["x"] == 0 else "UNKNOWN" if x["x"] is None else
                 {0: "FAIL_Y", 1: "SUCCESS", None: "UNKNOWN"}[y["y"]])
    outcome = y["outcome"] if x["outcome"] == "VERIFIED" else x["outcome"]
    row = {"root_id": decision["root_id"], "label": decision["label"],
           "decision": decision["decision"], "sequence": order, "pose": pose,
           "seed": seed, "ik": ik.current(), "test": "T6_rimor_xy", "source_commit": SOURCE_COMMIT,
           "manifest_sha256": MANIFEST_SHA, "sealed_sha256": SEALED_SHA,
           "x": x, "y": y, "xy_status": xy_status, "outcome": outcome,
           "wall_s": time.monotonic() - wall, "cpu_s": time.process_time() - cpu,
           "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    if outcome == "VERIFIED":
        row.update(assurance(x["contact_audit"] + y["contact_audit"]))
    from .run import normalized

    return normalized(row)


def row_key(row):
    return row["root_id"], tuple(row["pose"]), row["seed"]


def nominal_acceptance(roots, rows):
    checks = []
    for rid, (_, decision) in roots.items():
        if decision["decision"] != "REPAIR":
            continue
        row = rows.get((rid, NOMINAL, 0))
        expected = decision["outcome"]
        expected_phase = decision.get("failed_phase", decision.get("phase"))
        observed = row["xy_status"] if row else None
        phase = row["x"]["phase"] if row else None
        checks.append({"label": decision["label"], "expected": expected, "observed": observed,
                       "expected_phase": expected_phase, "phase": phase,
                       "match": row is not None and expected == observed
                       and (expected_phase is None or expected_phase == phase)})
    return checks


def mem_free():
    fields = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())
    return int(fields["MemFree"].split()[0]) / 1024**2


def append_row(handle, row):
    handle.write(canonical(row) + "\n")
    handle.flush()
    os.fsync(handle.fileno())


def run_jobs(pool, jobs, out, rows, handle, workers, deadline):
    pending = set()
    remaining = iter(jobs)
    while True:
        while (len(pending) < workers and time.monotonic() < deadline
               and not (out / "STOP").exists() and mem_free() >= 8):
            job = next(remaining, None)
            if job is None:
                break
            root, decision, pose, seed = job
            if (decision["root_id"], pose, seed) in rows:
                continue
            pending.add(pool.submit(evaluate, root, decision, pose, seed, out / "witnesses"))
        if not pending:
            if mem_free() < 8:
                raise RuntimeError("Free host RAM below 8 GiB")
            return
        if (out / "STOP").exists() or time.monotonic() >= deadline or mem_free() < 8:
            for process in pool._processes.values():
                process.terminate()
            return
        done, pending = wait(pending, timeout=1, return_when=FIRST_COMPLETED)
        for job in done:
            row = job.result()
            append_row(handle, row)
            rows[row_key(row)] = row


def launch(args, roots):
    args.out.mkdir(parents=True, exist_ok=True)
    log = args.out / "runs.jsonl"
    deadline = time.monotonic() + args.budget_s
    with log.open("a+") as handle:
        flock(handle, LOCK_EX | LOCK_NB)
        handle.seek(0)
        rows = {row_key(row): row for row in map(json.loads, handle)}
        hashes = {d["label"]: sha256(canonical(view3d(root)).encode()).hexdigest()
                  for root, d in roots.values()}
        path = args.out / "view3d_sha256.json"
        if path.exists() and json.loads(path.read_text()) != hashes:
            raise RuntimeError("Frozen view hashes changed on resume")
        if not path.exists():
            path.write_text(canonical(hashes) + "\n")
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            nominal = [(root, d, NOMINAL, 0) for root, d in roots.values()
                       if d["decision"] != "ABSTAIN"]
            run_jobs(pool, nominal, args.out, rows, handle, args.workers, deadline)
            checks = nominal_acceptance(roots, rows)
            passed = all(check["observed"] is not None for check in checks) and sum(
                not check["match"] for check in checks) <= 1
            (args.out / "acceptance.json").write_text(canonical(
                {"passed": passed, "checks": checks}) + "\n")
            print("nominal", "PASS" if passed else "BLOCKED", flush=True)
            if not passed or args.nominal_only:
                return
            if any(not check["match"] for check in checks) and not args.reviewed_mismatch:
                print("Nominal mismatch requires investigation before sweep", flush=True)
                return
            sweep = [(root, d, pose, seed) for seed in SEEDS for pose in POSES
                     for root, d in roots.values() if d["decision"] != "ABSTAIN"]
            run_jobs(pool, sweep, args.out, rows, handle, args.workers, deadline)


def pilot_records(directory, roots):
    """Read the teacher pilot once the complete comparison matrix is present."""
    if directory is None or not (directory / "candidates.json").is_file():
        return None
    candidates = json.loads((directory / "candidates.json").read_text())
    expected = set()
    for rid in roots:
        tests = [("T3_direct", None), ("T4_teacher", None)]
        tests.extend(("T5_candidate_matrix", item["candidate"])
                     for item in candidates[rid]["candidates"])
        expected.update((rid, pose, seed, test, candidate) for pose in POSES for seed in SEEDS
                        for test, candidate in tests)
    records = {}
    for path in sorted(directory.glob("*_pose*_seed*.jsonl")):
        try:
            rows = read_jsonl(path)
        except json.JSONDecodeError:
            return None  # A concurrent writer may be finishing a row.
        for row in rows:
            key = (*row_key(row), row["test"], row["candidate"])
            if key not in expected:
                continue
            hashes = row["input_hashes"]
            if (hashes["manifest"] != MANIFEST_SHA or hashes["rimor_sealed"] != SEALED_SHA
                    or row["source_commit"] != SOURCE_COMMIT):
                raise ValueError("Teacher pilot does not match frozen T6 inputs")
            if key in records:
                raise ValueError("Duplicate teacher pilot record")
            records[key] = row
    return records.values() if records.keys() == expected else None


def compare(roots, runs, teacher_rows):
    teacher_by_pose = defaultdict(list)
    for row in teacher_rows:
        teacher_by_pose[row["root_id"], tuple(row["pose"])].append(row)
    for rid, (_, decision) in roots.items():
        for pose in POSES:
            at_pose = teacher_by_pose[rid, pose]
            evidence = [row for row in at_pose if row["outcome"] == "VERIFIED"]
            direct = any(row["test"] == "T3_direct" for row in evidence)
            t4 = [row for row in evidence if row["test"] == "T4_teacher"]
            teacher_k = min((row["verified_K"] for row in t4
                             if row.get("verified_K") is not None), default=None)
            verified = sorted({row["candidate"] for row in evidence
                               if row["test"] == "T5_candidate_matrix"})
            observed = [runs.get((rid, pose, seed), {}) for seed in SEEDS]
            outcomes = [row.get("outcome", "NOT_RUN") for row in observed]
            successes = ["yes" if status == "VERIFIED" else "not run" if status == "NOT_RUN"
                         else "no" for status in outcomes]
            any_success = ("yes" if "yes" in successes else
                           "unresolved" if "not run" in successes else "no")
            kind = decision["decision"]
            k = len(decision["sequence"]) if kind != "ABSTAIN" else None
            relation = ""
            if kind == "REPAIR":
                if teacher_k is not None:
                    relation = ("shorter than best-found" if k < teacher_k else
                                "longer than best-found" if k > teacher_k else "equal to best-found")
            elif kind == "NOOP":
                relation = "supported at p" if direct else "unsupported (UNKNOWN)"
            else:
                relation = "contradicted at p" if verified or t4 else "not contradicted"
                any_success = "not applicable"
            yield {"root": decision["label"], "u_m": pose[0], "h_m": pose[1], "decision": kind,
                   **{f"seed_{seed}_outcome": status for seed, status in zip(SEEDS, outcomes)},
                   **{f"seed_{seed}_xy": row.get("xy_status", "NOT_RUN")
                      for seed, row in zip(SEEDS, observed)},
                   **{f"seed_{seed}_success": status for seed, status in zip(SEEDS, successes)},
                   "any_seed_success": any_success, "sealed_relocations": k,
                   "teacher_T3_verified": direct, "teacher_T4_K_upper_bound": teacher_k,
                   "teacher_T5_V": canonical(verified), "comparison": relation}


PLOT_KEYS = {
    "CF": ("#16755d", "Verified, contact-free"),
    "VC": ("#91c7a5", "Verified, with contact"),
    "DX": ("#bd6a59", "Domain exhausted in X"),
    "DY": ("#d88b63", "Domain exhausted in Y"),
    "UX": ("#efce78", "Unknown after X rejection"),
    "UY": ("#f3e5b4", "Unknown after Y rejection"),
    "U": ("#c9b4df", "Unknown, unresolved"),
    "A": ("#bac7d2", "Abstain"),
    "–": ("#eeeeee", "Not run"),
}


def plot_key(decision, row):
    if decision == "ABSTAIN":
        return "A"
    if not row:
        return "–"
    if row["outcome"] == "VERIFIED":
        return "CF" if row["assurance"] == "VERIFIED_CONTACT_FREE" else "VC"
    suffix = {"FAIL_X": "X", "FAIL_Y": "Y"}.get(row["xy_status"], "")
    return ("D" if row["outcome"] == "DOMAIN_EXHAUSTED" else "U") + suffix


def plot(path, roots, runs, record_sha):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch

    decisions = [d for _, d in roots.values()]
    key_order = list(PLOT_KEYS)
    cmap = ListedColormap([PLOT_KEYS[key][0] for key in key_order])
    fig, axes = plt.subplots(1, 3, figsize=(16, 7), sharey=True)
    for seed, ax in zip(SEEDS, axes):
        cells = [[plot_key(d["decision"], runs.get((d["root_id"], pose, seed)))
                  for pose in POSES] for d in decisions]
        ax.imshow([[key_order.index(key) for key in line] for line in cells],
                  cmap=cmap, vmin=-0.5, vmax=len(key_order)-0.5, aspect="auto")
        for i, line in enumerate(cells):
            for j, key in enumerate(line):
                ax.text(j, i, key, ha="center", va="center", fontsize=9,
                        color="white" if key == "CF" else "#182432")
        ax.set_title(f"Seed {seed}")
        ax.set_yticks(range(len(decisions)), [d["label"] for d in decisions])
        ax.set_xticks(range(len(POSES)), [f"{u*100:+.0f}, {h*100:+.0f}" for u, h in POSES],
                      rotation=55, ha="right")
    fig.suptitle("Sealed RIMOR V3.4 decisions across matched poses")
    fig.subplots_adjust(left=.06, right=.99, top=.90, bottom=.32, wspace=.08)
    fig.text(.5, .193, "Lateral, shelf height offsets (cm)", ha="center", fontsize=10)
    fig.legend(handles=[Patch(color=color, label=label) for color, label in PLOT_KEYS.values()],
               loc="lower center", bbox_to_anchor=(.5, .085), ncol=3, frameon=False)
    fig.text(.06, .046, f"T6 X/Y  ·  Teacher {SOURCE_COMMIT}  ·  "
             f"Frozen manifest SHA-256 {MANIFEST_SHA[:12]}  ·  Run log SHA-256 {record_sha[:12]}",
             fontsize=9)
    fig.text(.06, .022, "UX and UY record a protocol rejection with unresolved feasibility. "
             "Domain exhaustion applies to the finite grasp set.", fontsize=9)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def pose_label(pose):
    return f"({pose[0]*100:+.0f}, {pose[1]*100:+.0f})"


def rejection(row):
    """Which phase rejected a non-VERIFIED row: X relocation, X connector or Y target."""
    if row["outcome"] == "VERIFIED":
        return None
    if row["xy_status"] == "FAIL_X" or row["x"]["x"] is None:
        phase = row["x"]["phase"] or "unknown"
        where = "X connector" if phase == "connector" else f"X {phase}"
        return where, row["x"].get("status")
    return f"Y {row['y']['phase'] or 'unknown'}", row["y"].get("status")


def tables(decisions, runs):
    """Markdown tables by root x pose x seed, A3 assurance, rejection phase and pose."""
    executed = [d for d in decisions if d["decision"] != "ABSTAIN"]
    header = "| Root | Decision | K | " + " | ".join(map(pose_label, POSES)) + " |"
    lines = ["## Outcome codes by root and pose (seeds 0 / 1 / 2)", "",
             "Codes: " + "; ".join(f"{key} = {label}" for key, (_, label) in PLOT_KEYS.items()
                                  if key != "A") + ".", "",
             header, "| --- | --- | ---: |" + " :---: |" * len(POSES)]
    for d in executed:
        cells = [" ".join(plot_key(d["decision"], runs.get((d["root_id"], pose, seed)))
                          for seed in SEEDS) for pose in POSES]
        lines.append(f"| {d['label']} | {d['decision']} | {len(d['sequence'])} | "
                     + " | ".join(cells) + " |")

    lines += ["", "## A3 contact assurance of VERIFIED rows", "",
              "| Root | Executed | Verified | Contact-free | With contact | Max penetration (mm) |",
              "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for d in executed + [None]:
        rows = [row for (rid, _, _), row in runs.items()
                if d is None or rid == d["root_id"]]
        verified = [row for row in rows if row["outcome"] == "VERIFIED"]
        free = sum(row.get("assurance") == "VERIFIED_CONTACT_FREE" for row in verified)
        worst = max((row.get("max_penetration_mm", 0.) for row in verified), default=0.)
        lines.append(f"| {'All' if d is None else d['label']} | {len(rows)} | {len(verified)} | "
                     f"{free} | {len(verified) - free} | {worst:.3f} |")

    lines += ["", "## Rejecting phase of non-VERIFIED rows", "",
              "| Phase | Status | Outcome class | Rows |", "| --- | --- | --- | ---: |"]
    classes = Counter((rejection(row), row["outcome"]) for row in runs.values()
                      if row["outcome"] != "VERIFIED")
    for ((phase, status), outcome), count in sorted(classes.items(), key=lambda kv: kv[0][0]):
        lines.append(f"| {phase} | {status} | {outcome} | {count} |")
    lines.append(f"| Total | | | {sum(classes.values())} |")

    lines += ["", "## VERIFIED rate by pose", "",
              "| Pose (u, h), cm | All rows | REPAIR rows | NOOP rows | Contact-free | "
              "Roots VERIFIED under any seed |", "| --- | ---: | ---: | ---: | ---: | ---: |"]

    def rate(rows):
        ok = sum(row["outcome"] == "VERIFIED" for row in rows)
        return f"{ok}/{len(rows)}"

    for pose in POSES:
        at = {(d["root_id"], seed): runs.get((d["root_id"], pose, seed))
              for d in executed for seed in SEEDS}
        kinds = {d["root_id"]: d["decision"] for d in executed}
        rows = [row for row in at.values() if row]
        by_kind = {kind: [row for (rid, _), row in at.items() if row and kinds[rid] == kind]
                   for kind in ("REPAIR", "NOOP")}
        anyseed = sum(any((at[d["root_id"], s] or {}).get("outcome") == "VERIFIED" for s in SEEDS)
                      for d in executed)
        free = sum(row.get("assurance") == "VERIFIED_CONTACT_FREE" for row in rows)
        lines.append(f"| {pose_label(pose)} | {rate(rows)} | {rate(by_kind['REPAIR'])} | "
                     f"{rate(by_kind['NOOP'])} | {free}/{len(rows)} | {anyseed}/{len(executed)} |")
    return lines


def summarize(args, roots):
    log = args.out / "runs.jsonl"
    runs = {row_key(row): row for row in read_jsonl(log)}
    teacher_rows = pilot_records(args.pilot, roots)
    if teacher_rows is not None:
        comparison = list(compare(roots, runs, teacher_rows))
        with (args.out / "comparison.csv").open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(comparison[0]))
            writer.writeheader()
            writer.writerows(comparison)
    plot(args.out / "outcomes.png", roots, runs, digest(log))
    executed_roots = sum(d["decision"] != "ABSTAIN" for _, d in roots.values())
    expected = executed_roots * len(POSES) * len(SEEDS)
    rows = ["# Sealed RIMOR X/Y results", "",
            f"Run log SHA-256 `{digest(log)}`. Frozen manifest SHA-256 `{MANIFEST_SHA}`.", "",
            f"Completed {len(runs)} of {expected} execution rows. Two abstain decisions per pose.",
            "", "Teacher comparison " + ("complete." if teacher_rows is not None
                                         else "pending complete P2-E1 pilot records."), "",
            "| Pose (u, h), cm | Seed | Verified free | Verified with contact | "
            "Domain exhausted | Unknown | Not run |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for pose in POSES:
        for seed in SEEDS:
            trial = [runs.get((rid, pose, seed), {}) for rid, (_, d) in roots.items()
                     if d["decision"] != "ABSTAIN"]
            counts = Counter(row.get("outcome", "NOT_RUN") for row in trial)
            free = sum(row.get("assurance") == "VERIFIED_CONTACT_FREE" for row in trial)
            rows.append(f"| ({pose[0]*100:+.0f}, {pose[1]*100:+.0f}) | {seed} | {free} | "
                        f"{counts['VERIFIED']-free} | {counts['DOMAIN_EXHAUSTED']} | "
                        f"{counts['UNKNOWN']} | {counts['NOT_RUN']} |")
    rows += [""] + tables([d for _, d in roots.values()], runs)
    (args.out / "summary.md").write_text("\n".join(rows) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=4)
    parser.add_argument("--budget-s", type=int, default=14400)
    parser.add_argument("--nominal-only", action="store_true")
    parser.add_argument("--reviewed-mismatch", action="store_true")
    parser.add_argument("--summarize", action="store_true")
    parser.add_argument("--pilot", type=Path)
    ik.add_cli_options(parser)
    args = parser.parse_args()
    ik.apply_cli(args)
    roots = load_inputs(args.inputs)
    if args.summarize:
        summarize(args, roots)
    else:
        launch(args, roots)


if __name__ == "__main__":
    main()
