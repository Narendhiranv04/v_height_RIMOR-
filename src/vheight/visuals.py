"""Fixed-camera compiled-scene figures and an offline artifact index."""

from hashlib import sha256
from html import escape
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import mujoco
import numpy as np

from .replay import distance, geometry_pairs
from .scene_adapter import S, build_at
from .source import read_root

CAMS = {
    "3D": (35, -18), "side": (90, 0), "front": (0, 0), "top": (0, -89.9),
}


def camera(view):
    cam = mujoco.MjvCamera()
    cam.type = mujoco.mjtCamera.mjCAMERA_FREE
    cam.lookat[:] = [0.30, 0.0, 0.58]
    cam.distance = 2.05
    cam.azimuth, cam.elevation = CAMS[view]
    cam.orthographic = True
    return cam


def render_pose(env, view, markers=False):
    model = env.model
    room = [i for i in range(model.ngeom) if model.geom(i).name.startswith(("room_wall_", "skirt_"))]
    groups = model.geom_group[room].copy()
    roof = model.geom("ceiling").id
    roof_alpha = model.geom_rgba[roof, 3]
    model.geom_group[room] = 5
    if view == "top":
        model.geom_rgba[roof, 3] = 0.25
    try:
        with mujoco.Renderer(model, width=600, height=480, max_geom=2000) as renderer:
            opt = mujoco.MjvOption()
            opt.geomgroup[3] = 0
            opt.geomgroup[5] = 0
            renderer.update_scene(env.data, camera(view), opt)
            scene = renderer.scene
            if markers:
                for obj in env.objects:
                    g = scene.geoms[scene.ngeom]
                    centre = np.r_[env.cell_xy(obj["cell"]), env.table_z + obj["height"] + 0.006]
                    rgba = [0.12, 0.95, 0.27, 1] if obj["name"] == "t0" else [0.15, 0.75, 1, 1]
                    mujoco.mjv_initGeom(g, mujoco.mjtGeom.mjGEOM_SPHERE,
                                        np.full(3, 0.009), centre, np.eye(3).ravel(),
                                        np.array(rgba, dtype=np.float32))
                    scene.ngeom += 1
            return renderer.render().copy()
    finally:
        model.geom_group[room] = groups
        model.geom_rgba[roof, 3] = roof_alpha


def view_sets(distance):
    return ((0., 0.), (-distance, 0.), (distance, 0.),
            (0., -distance), (0., distance), (distance, distance))


def pose_label(pose):
    return f"u = {pose[0]*100:+g} cm, h = {pose[1]*100:+g} cm"


def setup(root, pose):
    env = build_at(root["objects"], root["initial_cells"], pose)
    env.data.qpos[env.qadr] = env.q_ready
    mujoco.mj_forward(env.model, env.data)
    return env


def ik_sanity(env, azimuth, height_rank):
    obj = dict(env.objects[env.obj_id("t0")])
    obj["pos"] = obj["home_pos"]
    grasps = sorted((g for g in S.grasp_poses(obj, env.table_z) if g["azimuth_deg"] == azimuth),
                    key=lambda grasp: grasp["position"][2])
    grasp = grasps[height_rank]
    q = env.ik_pose(grasp["position"], grasp["R"], env.q_ref)
    result = {"azimuth_deg": azimuth, "height_rank": height_rank, "grasp_id": grasp["id"],
              "target_position_m": grasp["position"].tolist(), "q_ik": None,
              "position_error_m": None, "rotation_error_rad": None}
    if q is not None:
        pos_error, _ = env.pose_error(q, grasp["position"], grasp["R"])
        rotation = env.ik_data.site_xmat[env.site_id].reshape(3, 3)
        relative = grasp["R"].T @ rotation
        sine = np.linalg.norm(relative - relative.T) / np.sqrt(8.)
        cosine = (np.trace(relative) - 1.) / 2.
        rot_error = np.arctan2(sine, cosine)
        result.update(q_ik=q.tolist(), position_error_m=float(pos_error),
                      rotation_error_rad=float(rot_error), static_hits=env._static_hits(q))
    return result


def save(fig, directory, title):
    for suffix in ("png", "pdf"):
        fig.savefig(directory / f"{title}.{suffix}", dpi=135)
    plt.close(fig)


def replay_frames(root, root_id, replay_record, directory, stamp):
    rows = [json.loads(line) for line in replay_record.read_text().splitlines()]
    if any(row["root"] != root_id or row["pose"] != [0., 0.] for row in rows):
        raise ValueError("Replay figure input requires matching nominal witness records")
    figure, axes = plt.subplots(len(rows), 4, figsize=(12, 2.35 * len(rows)), layout="constrained")
    figure.suptitle(f"P1 | Stored witness replay samples\n{stamp}")
    env = setup(root, (0., 0.))
    for row, axis in zip(rows, axes, strict=True):
        by_phase = {phase["phase"]: phase for phase in row["per_phase"]}
        snapshots = [(phase, by_phase[phase]["end_qpos"]) for phase in ("approach", "lift", "lower", "retreat")]
        status = "Clear in dense replay"
        if row["penetrations"]:
            hit = min(row["penetrations"], key=lambda item: item["distance_m"])
            snapshots[1] = (f"{hit['phase']} ({hit['distance_m'] * 1000:.3f} mm)", hit["qpos"])
            status = "Penetration flagged"
        for ax, (label, qpos) in zip(axis, snapshots, strict=True):
            env.data.qpos[:] = qpos
            mujoco.mj_forward(env.model, env.data)
            ax.imshow(render_pose(env, "3D"))
            ax.set_title(label.replace("_", " "))
            ax.set_xticks([])
            ax.set_yticks([])
        axis[0].set_ylabel(f"{row['object']}  {row['witness'][:8]}\n{status}", fontsize=8)
    figure.supxlabel("Dense joint interpolation | Rigid grasp-relative payload | Figured from archived joint paths")
    save(figure, directory, "replay_frames")


def render(root_id, directory, manifest, emit, parity_record=None, replay_record=None):
    root = read_root(root_id)
    backend = os.environ.get("MUJOCO_GL", "default")
    stamp = f"{root_id} | {manifest['run_id'][:12]} | MuJoCo {mujoco.__version__} {backend}"
    parity = None
    if parity_record is not None:
        rows = [json.loads(line) for line in parity_record.read_text().splitlines()]
        parity = next(row for row in rows if row["root"] == root_id)
        if parity["adapter_differences"] or not parity["compiled_models_equal"]:
            raise ValueError("V02 requires passed nominal parity")
    poses = tuple(dict.fromkeys(view_sets(0.05) + view_sets(0.1)))
    edited = next(label for label in root["labels"]["D"] if label["y"])
    nominal = setup(root, (0., 0.))
    target = nominal.objects[nominal.obj_id("t0")]
    pair = sorted((g for g in S.grasp_poses(target, nominal.table_z)
                   if g["azimuth_deg"] == edited["azimuth"]), key=lambda g: g["position"][2])
    rank = next(i for i, grasp in enumerate(pair) if grasp["id"] == edited["grasp_id"])
    measurements = {}
    images = {}
    for pose in poses:
        env = setup(root, pose)
        clearance = distance(env.model, env.data, geometry_pairs(env, shelf_only=True)["robot_structure"])
        ik = ik_sanity(env, edited["azimuth"], rank)
        measurements[pose] = {"clearance": clearance, "ik": ik}
        emit({"pose": pose, "root": root_id, "backend": backend,
              "parity_record_sha256": sha256(parity_record.read_bytes()).hexdigest() if parity_record else None,
              "replay_record_sha256": sha256(replay_record.read_bytes()).hexdigest() if replay_record else None,
              "compiled_objects": {o["name"]: {"cell": o["cell"], "position_m": env.obj_pos(o["name"]).tolist()}
                                   for o in env.objects},
              "camera": {"lookat": [0.30, 0., 0.58], "distance": 2.05, "views": CAMS, "orthographic": True,
                         "hide_room_walls": True, "top_roof_alpha": 0.25},
              **measurements[pose]})
        images[pose] = render_pose(env, "3D", markers=True)
        for view in ("side", "front", "top"):
            image = render_pose(env, view)
            plt.imsave(directory / f"{view}_{pose[0]:+.2f}_{pose[1]:+.2f}.png", image)
    files = []
    for d in (0.05, 0.1):
        fig, axes = plt.subplots(2, 3, figsize=(12, 7.25), layout="constrained")
        fig.suptitle(f"V01 | Shelf translations at fixed q_ref\n{stamp}")
        for ax, pose in zip(axes.flat, view_sets(d)):
            ax.imshow(images[pose])
            ax.set_title(pose_label(pose))
            ax.axis("off")
        positions = ", ".join(f"{name} {tuple(cell)}" for name, cell in root["initial_cells"].items())
        fig.supxlabel(f"Fixed shelf cells (row, col)   {positions}    |    Green marker: target   Blue marker: other object")
        name = f"V01_{d*100:g}cm"
        save(fig, directory, name)
        files.append(name)

    fig = plt.figure(figsize=(15, 3 + 1.4 * len(poses)), layout="constrained")
    axes = fig.subplots(len(poses) + 1, 5, gridspec_kw={"height_ratios": [0.35] + [1.] * len(poses)})
    fig.suptitle(f"V02 | Physical shelf clearance at q_ref and target-grasp IK/FK\n{stamp}")
    for ax, label in zip(axes[0], ("Pose", "Side (−y)", "Front (−x)", "Top (+z)", "Measured values")):
        ax.text(0.5, 0.5, label, ha="center", va="center", weight="bold", transform=ax.transAxes)
    for row, pose in zip(axes[1:], poses):
        for ax, view in zip(row[1:4], ("side", "front", "top")):
            ax.imshow(plt.imread(directory / f"{view}_{pose[0]:+.2f}_{pose[1]:+.2f}.png"))
        record = measurements[pose]
        clearance, ik = record["clearance"], record["ik"]
        row[0].text(0.98, 0.5, pose_label(pose), ha="right", va="center", transform=row[0].transAxes)
        error = ("IK unresolved" if ik["q_ik"] is None else
                 f"IK/FK position {ik['position_error_m']*1000:.3f} mm\n"
                 f"IK/FK rotation {ik['rotation_error_rad']*1000:.3f} mrad")
        row[4].text(0.03, 0.5, f"Robot–shelf {clearance['distance_m']*1000:.2f} mm\n{error}",
                    ha="left", va="center", transform=row[4].transAxes)
    for ax in axes.flat:
        ax.axis("off")
    parity_text = (
        f"Nominal parity: XML, models and labels match (K={parity['original']['verified_K']})"
        if parity else "Nominal parity evidence supplied separately"
    )
    fig.supxlabel(f"Target grasp {edited['azimuth']:g}° | Height {'middle' if rank == 0 else 'top'}"
                  " | Physical geometry only | Top roof translucent\n" + parity_text)
    save(fig, directory, "V02")
    files.append("V02")
    if replay_record is not None:
        replay_frames(root, root_id, replay_record, directory, stamp)
        files.append("replay_frames")
    pages = "\n".join(f'<figure><a href="{name}.pdf"><img src="{name}.png" alt="{name}"></a></figure>' for name in files)
    (directory / "index.html").write_text(
        f'<!doctype html><meta charset="utf-8"><title>P1 scene figures</title>'
        f'<style>body{{font:16px system-ui;max-width:1100px;margin:auto}}img{{width:100%}}</style>'
        f'<h1>P1 scene figures</h1><p>{escape(stamp)}</p>'
        f'<p><a href="manifest.json">Manifest</a> · <a href="records.jsonl">Measurements</a></p>{pages}'
    )
