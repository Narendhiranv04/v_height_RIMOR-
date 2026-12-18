"""Nominal parity, translated geometry checks and empty-shelf calibration."""

from hashlib import sha256
from itertools import product
import json

import mujoco
import numpy as np

from .frames import delta_world
from .scene_adapter import (
    A, BINDING, EDITS, S, build_at, build_scene_xml, method_text,
    scene_at, teacher_at,
)
from .source import ROOTS, read_root

SHELF = {"base", "floor_board", "back_wall", "ceiling", "front_step", "arm_ceiling"}
REFERENCE_OBJECT = {"id": "ref", "shape": "cylinder", "size": 0.018, "height": 0.15, "color": "green"}


def canonical(value):
    return json.loads(json.dumps(value, sort_keys=True))


def differences(first, second, path=""):
    if isinstance(first, dict) and isinstance(second, dict):
        result = []
        for key in sorted(first.keys() | second.keys()):
            result.extend(differences(first.get(key), second.get(key), f"{path}/{key}"))
        return result
    if isinstance(first, list) and isinstance(second, list) and len(first) == len(second):
        return [diff for i, (left, right) in enumerate(zip(first, second))
                for diff in differences(left, right, f"{path}/{i}")]
    return [] if first == second else [{"path": path, "left": first, "right": second}]


def compare_models(source, adapted):
    for model_a, model_b in ((source.model, adapted.model), (source.static_ck.m, adapted.static_ck.m)):
        assert mujoco.mj_sizeModel(model_a) == mujoco.mj_sizeModel(model_b)
        # Compare the compiled serialized models, including mesh, joint and collision data.
        buffers = [np.empty(mujoco.mj_sizeModel(model), np.uint8) for model in (model_a, model_b)]
        for model, buf in zip((model_a, model_b), buffers):
            mujoco.mj_saveModel(model, None, buf)
        np.testing.assert_array_equal(*buffers)
    np.testing.assert_array_equal(source.data.qpos, adapted.data.qpos)
    np.testing.assert_array_equal(source.q_ready, adapted.q_ready)
    for left, right in zip(source._grip_cal, adapted._grip_cal):
        np.testing.assert_array_equal(left, right)
    assert source._static_hits(source.q_ready) == adapted._static_hits(adapted.q_ready)
    assert source._object_hits(source.q_ready, every=True) == adapted._object_hits(adapted.q_ready, every=True)


def parity(root_ids, directory, emit):
    import run_shelf66_full as reteacher
    import bd_3dt_plus as plus
    import bd_core

    for name, replacements in EDITS.items():
        original, adapted = method_text(name)
        for old, new, count in reversed(replacements):
            assert adapted.count(new) == count
            adapted = adapted.replace(new, old)
        assert original == adapted
    store = bd_core.Store(directory / "teacher")
    for rid in root_ids:
        record = read_root(rid)
        c = reteacher.scene_of(record)
        A.POOL_CAP = plus.POOL_CAP_K4 if record["spec"]["K"] >= 4 else plus.POOL_CAP
        source = BINDING.build(c["objs"], c["cells"])
        adapted = build_at(c["objs"], c["cells"], (0., 0.))
        xml = S.build_scene_xml(source.objects, S.scene_confined(), columns=S.NO_OVERPASS)
        assert xml == build_scene_xml(adapted.objects, scene_at((0., 0.)), columns=S.NO_OVERPASS)
        assert S.scene_confined()["statics"] == scene_at((0., 0.))["statics"]
        assert S.scene_confined()["decals"] == scene_at((0., 0.))["decals"]
        compare_models(source, adapted)
        original = A.teach(c, store, rid)
        with teacher_at((0., 0.)) as teacher:
            variant = teacher.teach(c, store, rid)
        select = lambda item: canonical({k: item[k] for k in ("labels", "verified_K")})
        first, second, stored = map(select, (original, variant, record))
        diffs = differences(first, second)
        stored_diffs = differences(stored, first)
        emit({"root": rid, "pose": [0, 0], "xml_sha256": sha256(xml.encode()).hexdigest(),
              "compiled_models_equal": True, "original": first, "adapter_differences": diffs,
              "stored_differences": stored_diffs,
              "source_wall_s": original["teacher_wall_s"], "adapter_wall_s": variant["teacher_wall_s"]})
        if diffs or stored_diffs:
            raise RuntimeError(f"Nominal teacher parity failed for {rid}")


def body_and_geoms(model, data, q, qadr):
    data.qpos[qadr] = q
    mujoco.mj_forward(model, data)
    return {model.geom(i).name or f"geom:{i}": data.geom_xpos[i].copy()
            for i in range(model.ngeom)}


def geometry(env):
    q = env.q_ready
    physics = body_and_geoms(env.model, env.data, q, env.qadr)
    ck = env.static_ck
    qadr = [ck.m.joint(j).qposadr[0] for j in S.ARM_JOINTS]
    static = body_and_geoms(ck.m, mujoco.MjData(ck.m), q, qadr)
    lights = {env.model.light(i).name: env.data.light_xpos[i].copy() for i in range(env.model.nlight)}
    return physics, static, lights


def ports(env, root):
    cells = {(r, c): np.r_[env.cell_xy((r, c)), env.table_z]
             for r, c in product(range(env.rows), range(env.cols))}
    assert all(env.cell_at(position[:2]) == cell for cell, position in cells.items())
    home = {obj["name"]: obj["home_pos"] for obj in env.objects}
    # Use home positions so small physics settling differences cannot mask a transform error.
    grasps = {}
    for obj in env.objects:
        for grasp in S.grasp_poses(dict(obj, pos=obj["home_pos"]), env.table_z):
            key = (obj["name"], grasp["azimuth_deg"], grasp["grasp_level"])
            if key in grasps:
                raise RuntimeError(f"Duplicate grasp port {key}")
            grasps[key] = grasp["position"]
    return cells, {tuple(root["goal"]): cells[tuple(root["goal"])]}, home, grasps


def translated_error(nominal, posed, delta, moves):
    assert nominal.keys() == posed.keys()
    result = 0.
    for key in nominal:
        error = np.max(np.abs(posed[key] - nominal[key] - (delta if moves(key) else 0.)))
        if error > 1e-9:
            raise AssertionError(f"Unexpected transform for {key}: {error:.3g} m")
        result = max(result, float(error))
    return result


def transform_check(root_id, emit):
    root = read_root(root_id)
    nominal = build_at(root["objects"], root["initial_cells"], (0., 0.))
    baseline = geometry(nominal)
    nominal_ports = ports(nominal, root)
    nominal_bodies = {obj["name"]: nominal.model.body(obj["name"]).pos.copy() for obj in nominal.objects}
    object_names = {obj["name"] + suffix for obj in nominal.objects for suffix in ("_g", "_col")}
    attached = lambda name: name in SHELF or name in object_names or name.startswith("grid0_")
    for pose in product((0., -0.05, 0.05, -0.1, 0.1), repeat=2):
        env = build_at(root["objects"], root["initial_cells"], pose)
        delta = delta_world(pose)
        env_geometry = geometry(env)
        # Object geoms in dynamic data have settled. Compare compiled home geometry in a fresh data state.
        for model, names in ((nominal.model, baseline[0]), (env.model, env_geometry[0])):
            data = mujoco.MjData(model)
            mujoco.mj_forward(model, data)
            for name in object_names:
                names[name] = data.geom_xpos[model.geom(name).id].copy()
        metrics = {name: translated_error(a, b, delta, predicate)
                   for name, a, b, predicate in zip(
                       ("physics", "static_checker", "lights"), baseline, env_geometry,
                       (attached, attached, lambda name: name == "shelf_led"),
                   )}
        for name, a, b in zip(("cells", "goal", "object_home", "grasp_ports"), nominal_ports, ports(env, root)):
            metrics[name] = translated_error(a, b, delta, lambda _: True)
        bodies = {obj["name"]: env.model.body(obj["name"]).pos.copy() for obj in env.objects}
        metrics["compiled_object_bodies"] = translated_error(nominal_bodies, bodies, delta, lambda _: True)
        np.testing.assert_array_equal(env.q_ready, nominal.q_ready)
        static_hits = env._static_hits(env.q_ready)
        object_hits = env._object_hits(env.q_ready, every=True)
        emit({"root": root_id, "pose": pose, "delta_world": delta.tolist(), "errors_m": metrics,
              "geom_counts": [len(items) for items in env_geometry],
              "static_hits": static_hits, "object_hits": object_hits,
              "start": "INVALID_START" if static_hits or object_hits else "valid"})


def calibrate(ranges, emit, pose_index=None):
    cached = {}
    for distance in ranges:
        for index, pose in enumerate(product((-distance, 0., distance), repeat=2)):
            if pose_index is not None and index != pose_index:
                continue
            if pose not in cached:
                env = build_at([REFERENCE_OBJECT], {"ref": (0, 0)}, pose)
                hits = env._static_hits(env.q_ready)
                reach = env.reach_map()
                cached[pose] = {"static_hits": hits, "start": "INVALID_START" if hits else "valid",
                                "reachable_cells": int(np.count_nonzero(reach)), "grasp_counts": reach.tolist(),
                                "ceiling_geom_pos": env.static_ck.m.geom("arm_ceiling").pos.tolist(),
                                "reference": REFERENCE_OBJECT}
            emit({"range_m": distance, "pose": pose, **cached[pose]})
