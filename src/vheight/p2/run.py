"""Frozen experiment launcher and append-only evidence records."""

import ast
from contextlib import contextmanager
from fcntl import LOCK_EX, LOCK_NB, flock
import json
import os
from pathlib import Path
import resource
import signal
import time

from .. import ik
from ..source import PROTOCOL, SOURCE_COMMIT, SOURCE_FILES, teacher
from .protocol import NOMINAL, POSES, candidates, canonical, classify, digest, minimal, pool_cap
from .teacher import build_env, check_start, direct, model_hash, run_sequence, teach

MANIFEST = "P2_root_manifest_FROZEN.json"
MANIFEST_SHA = "c579c67d2c550b79f7681045ad969649f772ba7a54b600e3893bb294326e8401"
PROTOCOL_SHA = "5878fb94da7753c297c24f7406a1b5f95b0a166e9581458ec0041dcbc3ccadf5"
A4_SHA = "a1159fee9cdaf20beb54562585ad12a12be170cbe02deabd99d393d7f8d1fc73"
DEADLINE = 3600


class AdminWall(BaseException):
    pass


class StopWork(BaseException):
    pass


@contextmanager
def wall_cap():
    def expired(*_):
        raise AdminWall()

    def interrupted(*_):
        raise StopWork()

    previous = signal.signal(signal.SIGALRM, expired)
    previous_stop = signal.signal(signal.SIGUSR1, interrupted)
    signal.alarm(DEADLINE)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)
        signal.signal(signal.SIGUSR1, previous_stop)


def native(item):
    if hasattr(item, "tolist"):
        return item.tolist()
    raise TypeError(f"Unexpected teacher evidence type: {type(item)}")


def normalized(item):
    return json.loads(json.dumps(item, default=native, allow_nan=False))


def legacy(item):
    if isinstance(item, dict):
        return {("legacy_kind" if key == "negative_kind" else key): legacy(value)
                for key, value in item.items()}
    if isinstance(item, list):
        return [legacy(value) for value in item]
    return item


def pin(path, item):
    expected = canonical(normalized(item)) + "\n"
    try:
        with path.open("x") as handle:
            handle.write(expected)
    except FileExistsError:
        if path.read_text() != expected:
            raise ValueError(f"Frozen metadata changed: {path.name}")


def verify_inputs(args, pilot=False):
    checksums = args.inputs / "SHA256SUMS"
    file_hashes = {}
    for line in checksums.read_text().splitlines():
        expected, name = line.split(maxsplit=1)
        name = name.lstrip("*")
        if digest(args.inputs / name) != expected:
            raise ValueError(f"Input checksum mismatch: {name}")
        file_hashes[name] = expected
    if file_hashes.get(MANIFEST) != MANIFEST_SHA:
        raise ValueError("Manifest is not the frozen P2 manifest")
    if digest(args.protocol) not in ({A4_SHA} if pilot else {PROTOCOL_SHA, A4_SHA}):
        raise ValueError("Protocol hash does not match the required frozen revision")
    calibration = [json.loads(line) for line in args.calibration.read_text().splitlines()]
    reach = {tuple(row["pose"]) for row in calibration if row["range_m"] == 0.10
             and row["start"] == "valid" and row["reachable_cells"] >= 30}
    if reach != set(POSES):
        raise ValueError("P1 calibration does not cover all frozen P2 poses")
    manifest = json.loads((args.inputs / MANIFEST).read_text())
    roots = {}
    selection = manifest["pilot"] if pilot else {k: manifest["calibration"][k] for k in ("1", "2")}
    for stratum, entries in selection.items():
        for entry in entries:
            rid = entry["root_id"]
            name = f"roots/{rid}.json"
            root = json.loads((args.inputs / name).read_text())
            nominal = None if stratum == "NONE" else int(stratum)
            if (file_hashes.get(name) != entry["root_sha256"]
                    or root["ids"]["root_id"] != rid
                    or entry["K_nominal"] != stratum
                    or root["verified_K"] != nominal
                    or root["source_files"] != SOURCE_FILES
                    or root["ids"]["robot_protocol"] != PROTOCOL
                    or root["ids"]["config_hash"] != "8d521b1f6d23db23"
                    or root["budget"] != {"rrt_max_iters": 5000, "seq_tries": 8,
                                          "pool_cap": pool_cap(root)}):
                raise ValueError("Frozen root provenance mismatch")
            roots[rid if pilot else stratum] = (root, file_hashes[name])
    hashes = {"manifest": MANIFEST_SHA, "input_sha256sums": digest(checksums),
              "p1_calibration": digest(args.calibration), "protocol": digest(args.protocol),
              "perm3d": file_hashes["rimor_code/perm3d.py"]}
    if pilot:
        hashes["rimor_sealed"] = file_hashes["rimor_sealed_pilot.jsonl"]
    return roots, hashes


def nominal_reference_seq(path, store):
    """Compile only the pinned function body, without its hard-coded launcher."""
    tree = ast.parse(path.read_text())
    seq = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "seq")
    A = teacher().A
    namespace = {"_M": {"A": A, "bc": A.bc, "store": store}}
    exec(compile(ast.Module(body=[seq], type_ignores=[]), path.name, "exec"), namespace)
    return namespace["seq"]


def teacher_signature(result):
    labels = result["labels"]
    entry = minimal(result)
    return normalized({"verified_K": result["verified_K"], "original": labels["original"],
                       "minimal_witnesses": entry["witnesses"] if entry else None})


def acceptance(args, root, frozen, store):
    t0 = time.monotonic()
    expected = teacher_signature(root)
    with wall_cap():
        observed = teacher_signature(teach(root, NOMINAL, store))
    signature = {"matches": {key: expected[key] == observed[key] for key in expected},
                 "expected": expected, "observed": observed, "wall_s": time.monotonic() - t0}
    if not all(signature["matches"].values()):
        return {"T4": legacy(signature), "T5": [], "passed": False}
    compare = nominal_reference_seq(args.inputs / "rimor_code/perm3d.py", store)
    comparisons = []
    for candidate in frozen["candidates"]:
        steps = candidate["sequence"]
        with wall_cap():
            reference = normalized(compare(root, steps))
            state_check = bool(candidate["roles"])
            adapted = normalized(run_sequence(root, NOMINAL, steps, store, capture_state=state_check))
            without_audit = (normalized(run_sequence(root, NOMINAL, steps, store,
                                                     audit=False, capture_state=True))
                             if state_check else None)
        audited = {k: v for k, v in adapted.items()
                   if k not in ("contact_audit", "assurance", "max_penetration_mm")}
        contact_match = None if without_audit is None else {
            "equal": audited == without_audit,
            "audited_state_bits": audited["final_state_bits"],
            "plain_state_bits": without_audit["final_state_bits"],
        }
        adapted = audited
        adapted.pop("final_state_bits", None)
        for step in adapted["steps"]:
            step.pop("raw_grasp_reasons")
        comparisons.append({"candidate": candidate["candidate"], "roles": candidate["roles"],
                            "equal": reference == adapted, "contact_match": contact_match,
                            "reference": legacy(reference),
                            "adapted": legacy(adapted)})
    return {"T4": legacy(signature), "T5": comparisons,
            "passed": all(signature["matches"].values()) and all(c["equal"] and (c["contact_match"] is None or c["contact_match"]["equal"])
                          for c in comparisons)}


def emit(handle, metadata, test, candidate, operation, **fields):
    wall, cpu = time.monotonic(), time.process_time()
    try:
        with wall_cap():
            data = operation()
    except AdminWall:
        data = {"outcome": "UNKNOWN", "reason": "ADMIN_WALL"}
    row = {**metadata, **fields, **legacy(normalized(data)), "test": test, "candidate": candidate,
           "wall_s": time.monotonic() - wall, "cpu_s": time.process_time() - cpu,
           "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    handle.write(canonical(row) + "\n")
    handle.flush()
    os.fsync(handle.fileno())
    return row


def evidence(result):
    return {**result, "outcome": classify(result)}


def teacher_evidence(result):
    executed = [label for label in result["labels"]["B"] if label["y"]]
    return {**result, "outcome": "VERIFIED" if executed else "UNKNOWN",
            "executed_K_upper_bound": min((len(label["sequence"]) for label in executed), default=None)}


def shard_path(out, key, pose_index, seed):
    return out / f"{key}_pose{pose_index}_seed{seed}.jsonl"


def run_pose(args, root, frozen, metadata, store, pilot=False):
    pose = POSES[args.pose_index]
    key = metadata["root_id"] if pilot else f"K{args.stratum}"
    filename = shard_path(args.out, key, args.pose_index, args.seed)
    with filename.open("a+") as handle:
        flock(handle, LOCK_EX | LOCK_NB)
        handle.seek(0)
        done = {(row["test"], row["candidate"]): row for row in map(json.loads, handle)}
        stopped = args.out / "STOP"
        metadata.update(pose=pose, seed=args.seed)
        if stopped.exists():
            return

        def start():
            env = build_env(root, pose)
            return {**check_start(root, env), "model_sha256": model_hash(env)}

        start_row = done.get(("T0_start", None))
        if pilot and args.seed:
            primary = shard_path(args.out, key, args.pose_index, 0)
            with primary.open() as primary_rows:
                start_row = json.loads(next(primary_rows))
            if start_row["test"] != "T0_start" or start_row["input_hashes"] != metadata["input_hashes"]:
                raise ValueError("Missing matching seed-0 start evidence")
        elif start_row is None:
            start_row = emit(handle, metadata, "T0_start", None, start)
        metadata["model_sha256"] = start_row.get("model_sha256")
        target = {**root, "objects": [obj for obj in root["objects"] if obj["id"] == "t0"],
                  "initial_cells": {"t0": root["initial_cells"]["t0"]}}

        def empty():
            env = build_env(target, pose)
            return {**evidence(direct(target, pose, store, args.seed)),
                    "evaluated_model_sha256": model_hash(env)}

        jobs = [
            ("T1_empty_target", None, empty),
            ("T2_static_reach", None, lambda: {"outcome": "NOT_RUN", "reason": "P1_CALIBRATION_REFERENCE"}),
            ("T3_direct", None, lambda: evidence(direct(root, pose, store, args.seed))),
            ("T4_teacher", None, lambda: teacher_evidence(teach(root, pose, store, args.seed))),
        ]
        if pilot and args.seed:
            jobs = [job for job in jobs if job[0] != "T2_static_reach"]
        jobs += [
            ("T5_candidate_matrix", item["candidate"],
             lambda item=item: evidence(run_sequence(root, pose, item["sequence"], store, args.seed)))
            for item in frozen["candidates"]
        ]
        for test, candidate, operation in jobs:
            if stopped.exists():
                return
            if (test, candidate) in done:
                continue
            if start_row["outcome"] != "VERIFIED":
                operation = lambda: {"outcome": "NOT_RUN", "reason": "T0_ADMISSION_FAILED"}
            emit(handle, metadata, test, candidate, operation)


def register(commands):
    for name in ("p2-freeze", "p2-accept", "p2-smoke", "p2-pilot"):
        command = commands.add_parser(name)
        command.add_argument("--inputs", type=Path, required=True)
        command.add_argument("--calibration", type=Path, required=True)
        command.add_argument("--protocol", type=Path, required=True)
        if name in ("p2-accept", "p2-smoke"):
            command.add_argument("--stratum", choices=("1", "2"), required=True)
        if name == "p2-pilot":
            command.add_argument("--freeze-only", action="store_true")
        if name == "p2-smoke":
            command.add_argument("--pose-index", type=int, choices=range(len(POSES)), required=True)
            command.add_argument("--seed", type=int, choices=(0, 1, 2), default=0)


def dispatch(args):
    if args.command == "p2-pilot":
        from .pilot import drive

        drive(args)
        return
    roots, hashes = verify_inputs(args)
    args.out.mkdir(parents=True, exist_ok=True)
    metadata = {"commit": args.commit, "source_commit": SOURCE_COMMIT, "source_files": SOURCE_FILES,
                "protocol": PROTOCOL, "input_hashes": hashes}
    pin(args.out / "provenance.json", metadata)
    candidate_file = args.out / "candidates.json"
    prepared = {k: candidates(root) for k, (root, _) in roots.items()}
    if args.command == "p2-freeze":
        pin(candidate_file, prepared)
        pin(args.out / "candidates.sha256.json", digest(candidate_file))
        return
    candidate_hash = digest(candidate_file)
    if (json.loads(candidate_file.read_text()) != prepared
            or json.loads((args.out / "candidates.sha256.json").read_text()) != candidate_hash):
        raise RuntimeError("Candidate freeze differs from the pinned input")
    root, root_hash = roots[args.stratum]
    frozen = prepared[args.stratum]
    metadata.update(stratum=args.stratum, root_id=root["ids"]["root_id"], ik=ik.current(),
                    input_hashes={**hashes, "root": root_hash, "candidates": candidate_hash})
    store = teacher().A.bc.Store(args.out / "store")
    if args.command == "p2-accept":
        if (args.out / "STOP").exists():
            return
        record = acceptance(args, root, frozen, store)
        path = args.out / f"accept_K{args.stratum}.json"
        pin(path, {"metadata": metadata, **record})
        if not record["passed"]:
            raise RuntimeError("Nominal acceptance failed")
        return
    for stratum in roots:
        record = json.loads((args.out / f"accept_K{stratum}.json").read_text())
        if not record["passed"] or record["metadata"]["commit"] != args.commit:
            raise RuntimeError("Smoke requires passing acceptance on both calibration roots")
    run_pose(args, root, frozen, metadata, store)
