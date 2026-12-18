"""Dense kinematic replay plus source physics execution of archived actions."""

from hashlib import sha256
from itertools import product
import math

import mujoco
import numpy as np

from .checks import SHELF
from .scene_adapter import A, S, build_at
from .source import read_root, snapshot

DENSE_STEP = 0.005
PENETRATION_EPS = 1e-6
PHASES = ("open", "to_hover", "approach", "close", "lift", "carry", "lower", "release", "retreat")
ATTACHED = {"lift", "carry", "lower"}
GRIP_PHASES = {"open", "close", "release"}


def segments(archive):
    phases = tuple(archive["phases"])
    q, segment = archive["q"], archive["segment"]
    if (phases != PHASES or q.ndim != 2 or q.shape != (len(segment), 7)
            or not np.all(np.isfinite(q)) or np.any(np.diff(segment) < 0)):
        raise ValueError("Invalid witness phase order or joint arrays")
    if set(segment) != {i for i, phase in enumerate(phases) if phase not in GRIP_PHASES}:
        raise ValueError("Missing or unexpected witness segments")
    return [(phase, q[segment == i]) for i, phase in enumerate(phases)]


def interpolate(waypoints, first):
    q0 = first
    for q1 in waypoints:
        n = max(1, math.ceil(np.linalg.norm(q1 - q0) / DENSE_STEP))
        for i in range(1, n + 1):
            yield q0 + (q1 - q0) * i / n
        q0 = q1


def geom_label(model, i):
    body, geom = model.body(model.geom_bodyid[i]).name, model.geom(i).name
    return f"{body}/{geom or f'geom:{i}'}"


def distance(model, data, pairs):
    minimum = {"distance_m": None, "pair": None}
    for a, b in pairs:
        # A bound of 3 m exceeds the scene dimensions for the included pairs.
        separation = mujoco.mj_geomDistance(model, data, int(a), int(b), 3., None)
        if minimum["distance_m"] is None or separation < minimum["distance_m"]:
            minimum = {"distance_m": float(separation),
                       "pair": [geom_label(model, a), geom_label(model, b)]}
    return minimum


def geometry_pairs(env, handled=None, shelf_only=False):
    m = env.model
    solids = SHELF - {"arm_ceiling"}
    if not shelf_only:
        solids = solids | {"floor", "pedestal"}
    shelf = [g for g in range(m.ngeom) if m.geom(g).name in solids]
    robot = [g for g in env._robot_geoms if m.body_weldid[m.geom_bodyid[g]] != 0]
    if shelf_only:
        # Include fixed base collision mesh when measuring clearance to the shelf alone.
        robot = env._robot_geoms
    others = [g for i, geoms in enumerate(env._obj_geoms) if i != handled for g in geoms]
    payload = [] if handled is None else env._obj_geoms[handled]
    return {
        "robot_structure": list(product(robot, shelf)),
        "robot_non_handled": list(product(robot, others)),
        "payload_structure": list(product(payload, [g for g in shelf if m.geom(g).name != "floor_board"])),
        "payload_support": list(product(payload, [g for g in shelf if m.geom(g).name == "floor_board"])),
        "payload_non_handled": list(product(payload, others)),
    }


def dense_replay(env, paths, grasp, name):
    model, data = env.model, mujoco.MjData(env.model)
    data.qpos[:] = env.data.qpos
    i = env.obj_id(name)
    adr, site = env.obj_qadr[i], env.site_id
    initial = data.qpos[adr:adr + 7].copy()
    pairs = geometry_pairs(env, i)
    previous = paths[1][1][0]
    events = []
    attach_offset = attach_rotation = None
    for phase, points in paths:
        minima = {}
        samples = 0
        start_gap = float(np.linalg.norm(points[0] - previous)) if len(points) else 0.
        width = (grasp["shut_width"] if phase in ATTACHED else grasp["open_width"])
        # Grip events have no archived finger trajectory. Sample the before/after joint states.
        if phase in GRIP_PHASES:
            waypoints = (previous,)
            if phase == "close":
                width = grasp["shut_width"]
        else:
            waypoints = points
        data.qpos[env.grip_qadr] = env._finger_q(width)
        for q in interpolate(waypoints, previous):
            data.qpos[env.qadr] = q
            mujoco.mj_kinematics(model, data)
            p, rotation = data.site_xpos[site].copy(), data.site_xmat[site].reshape(3, 3).copy()
            if phase == "close":
                attach_offset = rotation.T @ (data.qpos[adr:adr + 3] - p)
                attach_rotation = rotation.T @ data.xmat[model.body(name).id].reshape(3, 3)
            if phase in ATTACHED:
                data.qpos[adr:adr + 3] = p + rotation @ attach_offset
                mujoco.mju_mat2Quat(data.qpos[adr + 3:adr + 7], (rotation @ attach_rotation).ravel())
                mujoco.mj_kinematics(model, data)
            for metric, ids in pairs.items():
                if metric.startswith("payload") and phase not in ATTACHED:
                    continue
                found = distance(model, data, ids)
                signed = found["distance_m"]
                if signed is not None and (metric not in minima or signed < minima[metric]["distance_m"]):
                    minima[metric] = {**found, "q_rad": q.tolist(), "sample_index": samples,
                                      "qpos": data.qpos.tolist()}
            samples += 1
        events.append({"phase": phase, "samples": samples, "minima": minima,
                       "join_gap_rad_l2": start_gap, "ee_end_m": p.tolist(),
                       "payload_end_m": data.qpos[adr:adr + 3].tolist(),
                       "end_qpos": data.qpos.tolist()})
        previous = np.asarray(waypoints[-1])
    return events, initial[:3]


def archive_action(env, wid, name, destination, gid, execute=True):
    path = snapshot() / "raw" / "witnesses" / wid[:2] / (wid + ".npz")
    with np.load(path, allow_pickle=False) as archive:
        paths = segments(archive)
        carry = archive["carry_xy"].copy()
    env._focus(name)
    i = env.obj_id(name)
    obj = dict(env.objects[i], pos=env.obj_pos(name))
    grasp = next(g for g in S.grasp_poses(obj, env.table_z) if g["id"] == gid)
    initial_arm_error = float(np.max(np.abs(paths[1][1][0] - env.q_now())))
    checks, start = dense_replay(env, paths, grasp, name)
    by_phase = {record["phase"]: record for record in checks}
    endpoint = np.r_[env.cell_xy(destination), grasp["position"][2]]
    lift = np.array([0., 0., S.CARRY_LIFT])
    expected = {"to_hover": grasp["position"] - grasp["approach"] * S.PRE_DIST,
                "approach": grasp["position"], "close": grasp["position"],
                "lift": grasp["position"] + lift, "carry": endpoint + lift,
                "lower": endpoint, "release": endpoint}
    endpoint_errors = {
        phase: float(np.linalg.norm(by_phase[phase]["ee_end_m"] - position))
        for phase, position in expected.items()
    }
    retreat = np.array(by_phase["retreat"]["ee_end_m"]) - endpoint
    retreat_along = float(-retreat @ grasp["approach"])
    retreat_cross = float(np.linalg.norm(retreat + retreat_along * grasp["approach"]))
    retreat_lengths = (S.RETREAT_DIST, 0.07, 0.09, 0.11, S.PRE_DIST) if S.DIRECT_MOVES else (
        S.PRE_DIST, 0.11, 0.09, 0.07, 0.05
    )
    retreat_length_error = min(abs(retreat_along - length) for length in retreat_lengths)
    carry_start_error = float(np.linalg.norm(carry[0] - start[:2]))
    carry_goal_error = float(np.linalg.norm(carry[-1] - endpoint[:2]))
    clashes = [{"phase": row["phase"], "metric": metric, **entry}
               for row in checks for metric, entry in row["minima"].items()
               if (metric != "payload_support" or row["phase"] == "carry")
               and entry["distance_m"] < -PENETRATION_EPS]
    output = {"action": "target_transfer_to_goal" if name == "t0" else "relocation",
              "object": name, "destination": destination, "grasp_id": gid, "witness": wid,
              "witness_file_sha256": sha256(path.read_bytes()).hexdigest(), "phase_order_ok": True,
              "initial_arm_error_rad_linf": initial_arm_error, "phase_endpoint_errors_m": endpoint_errors,
              "retreat_length_error_m": retreat_length_error, "retreat_cross_axis_m": retreat_cross,
              "carry_start_error_m": carry_start_error,
              "penetration_threshold_m": PENETRATION_EPS,
              "finger_state_model": "calibrated preshape or shut-width joint positions",
              "payload_state_model": "rigid grasp-relative pose during lift, carry and lower",
              "carry_goal_error_m": carry_goal_error, "per_phase": checks, "penetrations": clashes}
    # Recover the hover timing kind from the source query. Grip commands come
    # from the recorded grasp. Execute the archived joint arrays, even when
    # a fresh source query finds slightly different waypoints.
    if execute:
        plan, info = A.query(env, name, destination)
        if plan is None or info["grasp_id"] != gid:
            raise RuntimeError(f"Archived grasp could not be regenerated: {wid}")
        reconstructed = []
        for (phase, q), segment in zip(paths, plan["segments"], strict=True):
            assert phase == segment["phase"]
            if len(q):
                source_q = np.asarray(segment["q"])
                reconstructed.append({
                    "phase": phase, "timing_kind": segment["kind"],
                    "source_samples": len(source_q), "stored_samples": len(q),
                    "max_waypoint_delta_rad_linf": (
                        float(np.max(np.abs(q - source_q))) if q.shape == source_q.shape else None
                    ),
                })
                segment["q"] = q
        output["timing_reconstruction"] = reconstructed
        plan["carry_xy"] = carry
        before = {n: env.cell_of(n) for n in env.obj_index if n != name}
        grasp_failed = None
        try:
            env.run_plan(plan)
        except S.GraspFailed as error:
            grasp_failed = str(error)
        z_error = float(env.obj_pos(name)[2] - env.table_z - obj["height"] / 2)
        moved = sorted(n for n, cell in before.items() if cell != env.cell_of(n))
        passed = (grasp_failed is None and env.cell_of(name) == tuple(destination)
                  and abs(z_error) <= 0.01 and not moved)
        output["source_execution"] = {"status": "VERIFIED" if passed else "UNKNOWN",
                                      "end_cell": env.cell_of(name), "z_error_m": z_error,
                                      "displaced": moved, "pushed": plan["pushed"],
                                      "grasp_failed": grasp_failed}
    output["endpoint_consistent"] = (
        max(endpoint_errors.values()) <= 0.002 and retreat_cross <= 0.002
        and retreat_length_error <= 0.002 and initial_arm_error <= 0.002
        and carry_start_error <= 0.002 and carry_goal_error <= 1e-9
    )
    output["dense_clearance_status"] = "UNKNOWN" if clashes or not output["endpoint_consistent"] else "passed"
    return output


def replay_examples(root_id, emit):
    root = read_root(root_id)
    minimal = next(plan for plan in root["labels"]["B"] if plan["role"] == "minimal" and plan["y"])
    edit = next(label for label in root["labels"]["D"] if label["y"] and label.get("witness"))
    env = build_at(root["objects"], root["initial_cells"], (0., 0.))
    A.settle(env, root["initial_cells"])
    for step, wid in zip(minimal["steps"], minimal["witnesses"], strict=True):
        result = archive_action(env, wid, step["object"], step["dest"], step["grasp_id"])
        emit({"case": "stored_sequence", "root": root_id, "pose": [0., 0.],
              "assurance": "discrete dense replay", "joint_step_rad_l2": DENSE_STEP, **result})
        if not result["endpoint_consistent"] or result["source_execution"]["status"] != "VERIFIED":
            raise RuntimeError(f"Stored sequence replay failed: {wid}")
    A.settle(env, {**root["initial_cells"], **edit["edit"]})
    direct = archive_action(env, edit["witness"], "t0", root["goal"], edit["grasp_id"])
    emit({"case": "stored_direct_in_edited_arrangement", "root": root_id, "pose": [0., 0.],
          "edit": edit["edit"], "assurance": "discrete dense replay", "joint_step_rad_l2": DENSE_STEP, **direct})
    if not direct["endpoint_consistent"] or direct["source_execution"]["status"] != "VERIFIED":
        raise RuntimeError("Stored direct replay failed")
    A.settle(env, root["initial_cells"])
    blocked = archive_action(env, edit["witness"], "t0", root["goal"], edit["grasp_id"], execute=False)
    emit({"case": "blocked_original_arrangement", "root": root_id, "pose": [0., 0.],
          "assurance": "discrete dense replay", "joint_step_rad_l2": DENSE_STEP, **blocked})
    if not blocked["penetrations"]:
        raise RuntimeError("Blocked replay did not detect physical penetration")
