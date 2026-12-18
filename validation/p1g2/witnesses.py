"""Check archived witnesses directly with MuJoCo and the source executor."""
import argparse
import json
from pathlib import Path

import mujoco
import numpy as np

from vheight.scene_adapter import A, BINDING, S, build_at
from vheight.source import ROOTS, read_root, snapshot

PHASES = ("open", "to_hover", "approach", "close", "lift", "carry", "lower", "release", "retreat")


def report(**fields):
    print(json.dumps(fields), flush=True)


def archived(wid):
    path = snapshot() / "raw" / "witnesses" / wid[:2] / (wid + ".npz")
    with np.load(path, allow_pickle=False) as data:
        assert tuple(data["phases"]) == PHASES
        q, segment = data["q"], data["segment"]
        assert q.shape == (len(segment), 7) and np.all(np.isfinite(q))
        assert np.all(np.diff(segment) >= 0) and set(segment) == {1, 2, 4, 5, 6, 8}
        return {phase: q[segment == i] for i, phase in enumerate(PHASES) if i in segment}


def separation(model, data, one, other):
    return float(mujoco.mj_geomDistance(model, data, one, other, 3., None))


def resample(q):
    yield q[0]
    for a, b in zip(q[:-1], q[1:]):
        n = max(1, int(np.ceil(np.linalg.norm(b - a) / 0.005)))
        for k in range(1, n + 1):
            yield a + (b - a) * (k / n)


def measure(env, q, finger_width, pair):
    m, d = env.model, mujoco.MjData(env.model)
    d.qpos[:] = env.data.qpos
    d.qpos[env.grip_qadr] = env._finger_q(finger_width)
    minimum = float("inf")
    for arm in resample(q):
        d.qpos[env.qadr] = arm
        mujoco.mj_kinematics(m, d)
        distance = separation(m, d, *pair)
        if distance < minimum:
            minimum, at = distance, d.qpos.copy()
    return minimum, at


def ceiling_check(env, points, width):
    pad, roof = (env.model.geom(name).id for name in ("left_finger_pad_2", "ceiling"))
    signed, qpos = measure(env, points, width, (pad, roof))
    q = qpos[env.qadr]
    model, data = env.static_ck.m, env.static_ck.d
    finger_addr = [model.joint(j).qposadr[0] for j in S.GRIP_JOINTS]
    ids = {name: model.geom(name).id for name in ("left_finger_pad_2", "ceiling", "arm_ceiling")}
    clearances = {}
    for state in ("default", "preshape"):
        hits = env._static_hits(q)
        clearances[state] = {
            "hits": hits, "finger_joints": data.qpos[finger_addr].tolist(),
            **{name: separation(model, data, ids["left_finger_pad_2"], ids[name])
               for name in ("ceiling", "arm_ceiling")},
        }
        if state == "default":
            initial = data.qpos[finger_addr].copy()
            data.qpos[finger_addr] = qpos[env.grip_qadr]
    data.qpos[finger_addr] = initial
    sim = mujoco.MjData(env.model)
    sim.qpos[:] = qpos
    mujoco.mj_forward(env.model, sim)
    contact = [float(c.dist) for c in sim.contact if {c.geom1, c.geom2} == {pad, roof}]
    report(dense_pad_roof_m=signed, physical_contact_m=contact, arm_q=q.tolist(),
           checker=clearances, pad_role=int(env.static_ck.role[ids["left_finger_pad_2"]]),
           static_margin_m=env.static_ck.margin,
           ceiling_bounds_z={name: [float(model.geom_pos[i, 2] - model.geom_size[i, 2]),
                                    float(model.geom_pos[i, 2] + model.geom_size[i, 2])]
                             for name, i in ids.items() if name != "left_finger_pad_2"})
    assert abs(signed + 0.00012337805522050213) < 1e-7
    assert contact and not clearances["default"]["hits"]


def execute(env, plan, destination):
    name = plan["name"]
    others = {obj: env.cell_of(obj) for obj in env.obj_index if obj != name}
    assert tuple(seg["phase"] for seg in plan["segments"]) == PHASES
    step, timing = env.step, env.segment_traj
    contacts, phase = [], None
    roof = env.model.geom("ceiling").id
    robot = set(env._robot_geoms)

    def observe(n=1):
        for _ in range(n):
            step(1)
            for c in env.data.contact:
                pair = {c.geom1, c.geom2}
                if roof in pair and pair & robot:
                    geom = (pair - {roof}).pop()
                    contacts.append([phase, env.data.time, env.model.geom(geom).name, float(c.dist)])

    def timed(seg):
        nonlocal phase
        phase = seg["phase"]
        return timing(seg)

    env.step, env.segment_traj = observe, timed
    failure = None
    try:
        env.run_plan(plan)
    except S.GraspFailed as exc:
        failure = str(exc)
    finally:
        env.step, env.segment_traj = step, timing
    end = env.cell_of(name)
    z = float(env.obj_pos(name)[2] - env.table_z - env.objects[env.obj_id(name)]["height"] / 2)
    moved = [obj for obj, cell in others.items() if env.cell_of(obj) != cell]
    verified = not failure and end == tuple(destination) and abs(z) <= 0.01 and not moved
    report(object=name, action="target_transfer_to_goal" if name == "t0" else "relocation",
           end_cell=end, dz_m=z, moved=moved, pushed=plan["pushed"], failure=failure,
           verified=verified, ceiling_contacts=contacts)
    return verified, contacts


def nominal(root, factory, label):
    report(replay=label)
    env = factory(root["objects"], root["initial_cells"])
    A.settle(env, root["initial_cells"])
    sequence = next(plan for plan in root["labels"]["B"] if plan["role"] == "minimal")
    edit = next(row for row in root["labels"]["D"] if row["y"])
    for spec, wid in zip(sequence["steps"], sequence["witnesses"], strict=True):
        name, dest = spec["object"], spec["dest"]
        saved = archived(wid)
        plan, info = A.query(env, name, dest)
        assert plan and info["grasp_id"] == spec["grasp_id"]
        assert np.linalg.norm(env.q_now() - saved["to_hover"][0]) < 0.002
        for seg in plan["segments"]:
            if seg["kind"] != "grip":
                seg["q"] = saved[seg["phase"]]
        report(witness=wid, phase_samples={k: len(v) for k, v in saved.items()})
        if name == "t0":
            ceiling_check(env, saved["to_hover"], plan["segments"][0]["grip"])
        ok, contacts = execute(env, plan, dest)
        assert ok
        if name == "t0":
            assert len(contacts) == 3 and abs(min(row[-1] for row in contacts) + 0.00003018024) < 1e-7
    if label == "source":
        A.settle(env, root["initial_cells"])
        model = env.model
        target = dict(env.objects[env.obj_id("t0")], pos=env.obj_pos("t0"))
        grasp = next(g for g in S.grasp_poses(target, env.table_z) if g["id"] == edit["grasp_id"])
        carry = archived(edit["witness"])["carry"]
        dist, qpos = measure(env, carry, grasp["shut_width"], (41, model.geom("o00_g").id))
        assert model.body(model.geom_bodyid[41]).name == "xarm_gripper_base_link"
        assert abs(dist + 0.04837827108435293) < 1e-7
        report(blocked_witness=edit["witness"], phase="carry", penetration_m=dist,
               group="gripper_base versus o00", q=qpos[env.qadr].tolist())


def posed(root, pose):
    cells = root["initial_cells"]
    edit = next(row for row in root["labels"]["D"] if row["y"])
    for arrangement in ("original", "parked"):
        if arrangement == "parked":
            cells = {**cells, **edit["edit"]}
        env = build_at(root["objects"], cells, pose)
        env.data.qpos[env.qadr] = env.q_ref
        env.data.qvel[env.dadr] = 0.
        mujoco.mj_forward(env.model, env.data)
        np.testing.assert_array_equal(env.q_now(), env.q_ref)
        assert not env._static_hits(env.q_ref) and not env._object_hits(env.q_ref, every=True)
        plan, info = A.query(env, "t0", root["goal"])
        report(pose=pose, arrangement=arrangement, plan=plan is not None, info=info)
        if plan is None:
            continue
        ok, _ = execute(env, plan, root["goal"])
        assert ok
        np.savez_compressed(Path(f"../posed-{arrangement}.npz"),
                            **{s["phase"]: s["q"] for s in plan["segments"] if "q" in s})
        if arrangement == "parked":
            break
    else:
        report(blocked_control="NOT_RUN", reason="No successful path at this pose")
        return

    carry = next(s["q"] for s in plan["segments"] if s["phase"] == "carry")
    middle = carry[len(carry) // 2]
    height = max(obj["height"] for obj in root["objects"])
    obstacle = dict(id="extra", shape="cylinder", size=0.022, height=height, color="red")
    extra_cells = {**cells, "extra": (0, 0)}
    assert (0, 0) not in [tuple(cell) for cell in cells.values()]
    blocked = build_at([*root["objects"], obstacle], extra_cells, pose)
    d, m = blocked.data, blocked.model
    blocked._check_width = plan["segments"][0]["grip"]
    blocked._focus("t0")
    assert not blocked._object_hits(middle)
    d.qpos[blocked.qadr] = middle
    d.qpos[blocked.grip_qadr] = blocked._finger_q(blocked._check_width)
    mujoco.mj_forward(m, d)
    # Put the obstacle under the middle carry waypoint, with its bottom on the shelf.
    xyz = d.site_xpos[blocked.site_id].copy()
    adr = blocked.obj_qadr[blocked.obj_id("extra")]
    d.qpos[adr:adr + 3] = [*xyz[:2], blocked.table_z + obstacle["height"] / 2]
    mujoco.mj_forward(m, d)
    hits = blocked._object_hits(middle)
    assert "extra" in hits
    obstacle_id = m.geom("extra_g").id
    physical = min(separation(m, d, int(geom), obstacle_id) for geom in blocked._robot_geoms)
    report(blocked_pose=pose, obstacle_xyz=blocked.obj_pos("extra").tolist(), hits=hits,
           actual_robot_obstacle_distance_m=physical,
           waypoint=len(carry) // 2, original_waypoint_count=len(carry))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pose", nargs=2, type=float)
    options = parser.parse_args()
    record = read_root(ROOTS[0])
    if options.pose is None:
        nominal(record, BINDING.build, "source")
        nominal(record, lambda objs, cells: build_at(objs, cells, (0., 0.)), "adapter")
    else:
        posed(record, tuple(options.pose))
