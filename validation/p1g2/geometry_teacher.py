"""Independent assertions against the pinned teacher and compiled scene."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from textwrap import dedent

import mujoco
import numpy as np

from vheight.scene_adapter import A, BINDING, S, build_at, method_text, teacher_at
from vheight.source import ROOTS, read_root

SHELF = {"base", "floor_board", "back_wall", "ceiling", "front_step", "arm_ceiling"}
POSES = ((-0.10, 0.10), (0.07, -0.04), (0.0, -0.10))


def report(**fields):
    print(json.dumps(fields), flush=True)


def binary_model(model):
    buf = np.empty(mujoco.mj_sizeModel(model), dtype=np.uint8)
    mujoco.mj_saveModel(model, None, buf)
    return buf.tobytes()


def source_text():
    import difflib
    lines = Path(S.__file__).read_text().splitlines(keepends=True)
    changes = {
        "__init__": (512, 571, []),
        "_build_static_ck": (678, 706, [(687, "2, 0.0,", "2, self.y0,")]),
        "plan_carry_xy": (964, 1044, [(1032, "[self.x0, 0.0]", "[self.x0, self.y0]")]),
        "reset": (799, 816, []),
    }
    for method, (first, end, edits) in changes.items():
        source, actual = method_text(method)
        expected = lines[first - 1:end].copy()
        if method == "reset":
            assert "q = self.ik_pose" in lines[806 - 1]
            assert "self.q_ready = q if" in lines[807 - 1]
            expected[806-first:808-first] = ["        self.q_ready = self.q_ref.copy()\n"]
        for line, before, after in edits:
            assert lines[line - 1].count(before) == (2 if method == "plan_carry_xy" else 1)
            expected[line-first] = expected[line-first].replace(before, after)
        raw = dedent("".join(lines[first - 1:end])).rstrip()
        assert raw == source.rstrip(), method
        assert dedent("".join(expected)).rstrip() == actual.rstrip(), method
        report(method=method, diff=list(difflib.unified_diff(raw.splitlines(), actual.splitlines())))


def parity(index):
    import bd_core
    import bd_3dt_plus
    from run_shelf66_full import scene_of

    root_id = ROOTS[index]
    record = read_root(root_id)
    scene = scene_of(record)
    A.POOL_CAP = bd_3dt_plus.POOL_CAP_K4 if record["spec"]["K"] >= 4 else bd_3dt_plus.POOL_CAP
    original = BINDING.build(scene["objs"], scene["cells"])
    actual = build_at(scene["objs"], scene["cells"], (0., 0.))
    xmls = [S.build_scene_xml(env.objects, env.scene, columns=S.NO_OVERPASS)
            for env in (original, actual)]
    assert xmls[0] == xmls[1]
    for name, aa, bb in (("physics", original.model, actual.model),
                         ("static", original.static_ck.m, actual.static_ck.m)):
        saved = binary_model(aa)
        assert saved == binary_model(bb), name
        report(model=name, sha256=sha256(saved).hexdigest())
    np.testing.assert_array_equal(original.data.qpos, actual.data.qpos)
    np.testing.assert_array_equal(original.q_ready, actual.q_ready)
    baseline = A.teach(scene, bd_core.Store(Path(f"../parity-audit-{index}-source")), root_id)
    with teacher_at((0., 0.)):
        adapted = A.teach(scene, bd_core.Store(Path(f"../parity-audit-{index}-adapter")), root_id)
    fields = ("labels", "verified_K")
    canonical = lambda item: json.dumps({key: item[key] for key in fields}, sort_keys=True)
    first, second, stored = [json.loads(canonical(item)) for item in (baseline, adapted, record)]
    for name, other in (("adapter", second), ("stored", stored)):
        def diff(left, right, path=""):
            if isinstance(left, dict) and isinstance(right, dict):
                for key in sorted(left.keys() | right.keys()):
                    if key not in left or key not in right:
                        yield [f"{path}/{key}", key in left, key in right, left.get(key), right.get(key)]
                    else:
                        yield from diff(left[key], right[key], f"{path}/{key}")
            elif isinstance(left, list) and isinstance(right, list) and len(left) == len(right):
                for i, (a, b) in enumerate(zip(left, right)):
                    yield from diff(a, b, f"{path}/{i}")
            elif left != right:
                yield [path, left, right]
        mismatches = list(diff(first, other))
        report(root=root_id, comparison=name, mismatch_count=len(mismatches), mismatches=mismatches)
    assert first == second == stored
    report(root=root_id, xml_sha256=sha256(xmls[0].encode()).hexdigest(),
           labels_match=True, K=record["verified_K"])


def ports(env, goal):
    home = {obj["name"]: env.model.body(obj["name"]).pos.copy() for obj in env.objects}
    cells = {(r, c): np.r_[env.cell_xy((r, c)), env.table_z]
             for r in range(6) for c in range(6)}
    assert all(env.cell_at(xyz[:2]) == key for key, xyz in cells.items())
    grasps = {}
    for obj in env.objects:
        for g in S.grasp_poses(dict(obj, pos=home[obj["name"]]), env.table_z):
            grasps[obj["name"], g["azimuth_deg"], g["grasp_level"]] = (g["position"], g["R"])
    return home, cells, cells[tuple(goal)], grasps


def transform():
    root = read_root(ROOTS[0])
    original = BINDING.build(root["objects"], root["initial_cells"])
    home0, cells0, goal0, grasp0 = ports(original, root["goal"])
    objects = set(home0)
    for u, h in POSES:
        env = build_at(root["objects"], root["initial_cells"], (u, h))
        expected = np.array([0., u, h])
        errors = {}

        def check(group, actual, baseline, delta=expected):
            err = float(np.max(np.abs(actual - baseline - delta)))
            errors[group] = max(errors.get(group, 0.), err)
            assert err < 1e-9, (group, err)

        for group, a, b in (("physics", original.model, env.model),
                             ("static", original.static_ck.m, env.static_ck.m)):
            d0, d1 = mujoco.MjData(a), mujoco.MjData(b)
            mujoco.mj_forward(a, d0)
            mujoco.mj_forward(b, d1)
            assert a.ngeom == b.ngeom
            for i in range(a.ngeom):
                name = a.geom(i).name
                assert b.geom(i).name == name
                moves = name in SHELF or name.startswith("grid0_") or any(
                    name in {obj + "_g", obj + "_col"} for obj in objects)
                check(group, d1.geom_xpos[i], d0.geom_xpos[i], expected if moves else 0.)
                check("geom_size", b.geom_size[i], a.geom_size[i], 0.)
            for name in objects | {"link_base"} if group == "physics" else {"link_base"}:
                check("bodies", d1.xpos[b.body(name).id], d0.xpos[a.body(name).id],
                      0. if name == "link_base" else expected)
            for i in range(a.nlight):
                check("lights", d1.light_xpos[i], d0.light_xpos[i],
                      expected if a.light(i).name == "shelf_led" else 0.)
        home, cells, goal, grasps = ports(env, root["goal"])
        for group, after, before in (("home", home, home0), ("cells", cells, cells0)):
            for key in before:
                check(group, after[key], before[key])
        check("goal", goal, goal0)
        assert grasps.keys() == grasp0.keys()
        for key, (p, r) in grasps.items():
            check("grasp_position", p, grasp0[key][0])
            np.testing.assert_array_equal(r, grasp0[key][1])
        np.testing.assert_array_equal(env.q_ready, original.q_ready)
        static = env._static_hits(env.q_ready)
        clutter = env._object_hits(env.q_ready, every=True)
        assert not static and not clutter
        report(pose=[u, h], max_errors_m=errors, static_hits=static, object_hits=clutter,
               q_ref_sha256=sha256(env.q_ready.astype("<f8").tobytes()).hexdigest())


def calibrate(u, h):
    ref = dict(id="ref", shape="cylinder", size=0.018, height=0.15, color="green")
    env = build_at([ref], {"ref": (0, 0)}, (u, h))
    hits = env._static_hits(env.q_ready)
    object_hits = env._object_hits(env.q_ready, every=True)
    reach = env.reach_map()
    report(pose=[u, h], static_hits=hits, object_hits=object_hits,
           reachable=int(np.count_nonzero(reach)), counts=reach.tolist())
    assert not hits and not object_hits and np.all(reach > 0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("check", choices=("parity", "source", "transform", "calibrate"))
    parser.add_argument("args", nargs="*", type=float)
    options = parser.parse_args()
    if options.check == "parity":
        parity(int(options.args[0]))
    elif options.check == "source":
        source_text()
    elif options.check == "transform":
        transform()
    else:
        calibrate(*options.args)
