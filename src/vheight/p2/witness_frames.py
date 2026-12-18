"""V06 witness frame grids: kinematic replay of STORED witness joint waypoints in MuJoCo (EGL), compute host only.

For one selected example (root, candidate, poses p and q) the lowest-seed T5 row at each pose is replayed step by
step from the witness ids that row recorded.  Each executed step contributes five snapshots (approach, grasp,
carry, release, retreat) taken at stored waypoints, with the payload rigidly attached between grasp and release
(the P1 replay.dense_replay convention).  Between steps the scene is re-settled at the recorded end cells.  A step
whose planner returned no plan has no witness: that row shows the last executed state and the logged reason.
Nothing is re-planned and no physics is integrated; frames illustrate stored witnesses, they do not re-verify them.
"""

from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from .figures_core import decorate, pose_label, save, setup_matplotlib
from .figures import row_failure, seed_rows, short_seq
from .gate import T5

COLUMNS = ("approach", "grasp", "carry", "release", "retreat")
GRIP_PHASES = {"open", "close", "release"}
ATTACHED = {"lift", "carry", "lower"}
FRAME_W, FRAME_H = 420, 330
CAMERA = {"lookat": [0.42, 0.0, 0.55], "distance": 1.15, "azimuth": 90.0, "elevation": -40.0, "orthographic": True}
TARGET_RGBA = (0.12, 0.85, 0.27, 1.0)
MOVED_RGBA = (1.0, 0.55, 0.05, 1.0)


def witness_path(store, wid):
    return Path(store) / "witnesses" / wid[:2] / f"{wid}.npz"


def camera():
    import mujoco
    cam = mujoco.MjvCamera()
    cam.type = mujoco.mjtCamera.mjCAMERA_FREE
    cam.lookat[:] = CAMERA["lookat"]
    cam.distance = CAMERA["distance"]
    cam.azimuth, cam.elevation = CAMERA["azimuth"], CAMERA["elevation"]
    cam.orthographic = CAMERA["orthographic"]
    return cam


class SceneRenderer:
    """One renderer per posed model, identical camera for every pose (room walls hidden as in P1 visuals)."""

    def __init__(self, env):
        import mujoco
        self.mujoco, self.env, self.model = mujoco, env, env.model
        room = [i for i in range(self.model.ngeom) if self.model.geom(i).name.startswith(("room_wall_", "skirt_"))]
        self.model.geom_group[room] = 5
        self.renderer = mujoco.Renderer(self.model, width=FRAME_W, height=FRAME_H, max_geom=2000)
        self.opt = mujoco.MjvOption()
        self.opt.geomgroup[3] = 0
        self.opt.geomgroup[5] = 0

    def render(self, data, markers):
        mj = self.mujoco
        mj.mj_forward(self.model, data)
        self.renderer.update_scene(data, camera(), self.opt)
        scene = self.renderer.scene
        for pos, rgba in markers:
            g = scene.geoms[scene.ngeom]
            mj.mjv_initGeom(g, mj.mjtGeom.mjGEOM_SPHERE, np.full(3, 0.016), np.asarray(pos, float),
                            np.eye(3).ravel(), np.array(rgba, dtype=np.float32))
            scene.ngeom += 1
        return self.renderer.render().copy()

    def close(self):
        self.renderer.close()


def segments(archive):
    phases = [str(p) for p in archive["phases"]]
    q, seg = archive["q"], archive["segment"]
    if q.ndim != 2 or q.shape != (len(seg), 7) or not np.all(np.isfinite(q)) or np.any(np.diff(seg) < 0):
        raise ValueError("invalid witness joint arrays")
    return [(phase, q[seg == i]) for i, phase in enumerate(phases)]


def marker_positions(env, data, name, top=0.03):
    out = []
    for obj in env.objects:
        n = obj["name"]
        if n == "t0" or n == name:
            adr = env.obj_qadr[env.obj_id(n)]
            out.append((data.qpos[adr:adr + 3] + [0, 0, obj["height"] / 2 + top],
                        TARGET_RGBA if n == "t0" else MOVED_RGBA))
    return out


def replay_step(env, paths, grasp, name):
    """Snapshots (column -> qpos copy) at stored waypoints, payload rigidly attached from 'close' to 'release'."""
    import mujoco
    model, data = env.model, mujoco.MjData(env.model)
    data.qpos[:] = env.data.qpos
    i = env.obj_id(name)
    adr, site = env.obj_qadr[i], env.site_id
    previous = next(points[0] for _, points in paths if len(points))
    attach = None
    snaps, ends = {}, {}
    for phase, points in paths:
        if phase in GRIP_PHASES:
            waypoints = [previous]
            width = grasp["shut_width"] if phase == "close" else grasp["open_width"]
        else:
            waypoints = list(points)
            width = grasp["shut_width"] if phase in ATTACHED else grasp["open_width"]
        data.qpos[env.grip_qadr] = env._finger_q(width)
        mid = len(waypoints) // 2
        for k, q in enumerate(waypoints):
            data.qpos[env.qadr] = q
            mujoco.mj_kinematics(model, data)
            p, rot = data.site_xpos[site].copy(), data.site_xmat[site].reshape(3, 3).copy()
            if phase == "close" and attach is None:
                attach = (rot.T @ (data.qpos[adr:adr + 3] - p),
                          rot.T @ data.xmat[model.body(name).id].reshape(3, 3))
            if phase in ATTACHED and attach is not None:
                data.qpos[adr:adr + 3] = p + rot @ attach[0]
                mujoco.mju_mat2Quat(data.qpos[adr + 3:adr + 7], (rot @ attach[1]).ravel())
            if phase == "carry" and k == mid:
                snaps["carry"] = data.qpos.copy()
        ends[phase] = data.qpos.copy()
        if len(waypoints):
            previous = np.asarray(waypoints[-1])
    snaps["approach"] = ends.get("approach")
    snaps["grasp"] = ends.get("close")
    snaps.setdefault("carry", ends.get("lift"))
    snaps["release"] = ends.get("release")
    snaps["retreat"] = ends.get("retreat")
    payload_end = ends["retreat"][adr:adr + 3].copy()
    return snaps, data, payload_end


def replay_row(row, root, store, pose):
    """Replay one T5 row.  Returns (steps, renderer) where steps is a list of dicts with images and annotations."""
    from ..scene_adapter import S
    from .teacher import build_env
    from ..source import teacher
    A = teacher().A
    env = build_env(root, pose)
    cells = {k: tuple(v) for k, v in root["initial_cells"].items()}
    A.settle(env, cells)
    rend = SceneRenderer(env)
    import mujoco
    last = mujoco.MjData(env.model)
    last.qpos[:] = env.data.qpos
    wids = list(row.get("witnesses") or [])
    out = []
    plan = list(row.get("sequence") or []) + [["t0", root["goal"]]]
    steps = [s for s in row.get("steps") or [] if isinstance(s, dict)]
    for index, (obj, dest) in enumerate(plan):
        step = steps[index] if index < len(steps) else None
        entry = {"index": index, "object": obj, "dest": list(dest), "images": {}, "status": None, "note": "",
                 "witness": None, "witness_sha256": None, "end_cell_check": None}
        if step is None:
            entry["status"] = "not_attempted"
            out.append(entry)
            continue
        if "grasp_id" not in step:   # planner returned no plan: no witness exists for this step
            entry["status"] = "failed_no_plan"
            last_markers = marker_positions(env, last, obj)
            entry["images"]["last"] = rend.render(last, last_markers)
            out.append(entry)
            continue
        wid = wids.pop(0)
        path = witness_path(store, wid)
        with np.load(path, allow_pickle=False) as archive:
            paths = segments(archive)
        A.settle(env, cells)
        i = env.obj_id(obj)
        info = dict(env.objects[i], pos=env.obj_pos(obj))
        grasp = next(g for g in S.grasp_poses(info, env.table_z) if g["id"] == step["grasp_id"])
        snaps, data, payload_end = replay_step(env, paths, grasp, obj)
        for col in COLUMNS:
            if snaps.get(col) is not None:
                data.qpos[:] = snaps[col]
                entry["images"][col] = rend.render(data, marker_positions(env, data, obj))
        replay_cell = env.cell_at(payload_end[:2])
        replay_cell = None if replay_cell is None else list(replay_cell[:2])
        entry.update(witness=wid, witness_sha256=sha256(path.read_bytes()).hexdigest(), grasp_id=step["grasp_id"],
                     status="ok" if step.get("ok") else "failed_after_plan",
                     end_cell_check={"recorded_end_cell": step.get("end_cell"), "replay_payload_cell": replay_cell,
                                     "match": step.get("end_cell") is not None and replay_cell == list(step["end_cell"])})
        last = mujoco.MjData(env.model)
        last.qpos[:] = data.qpos
        out.append(entry)
        if not step.get("ok"):
            continue
        cells[obj] = tuple(step.get("end_cell") or dest)
    rend.close()
    return out


def failure_note(row):
    f = row_failure(row) or {}
    classes = ", ".join(f"{k.lower().replace('_', ' ')}×{n}" for k, n in sorted(f.get("classes", {}).items(),
                                                                              key=lambda kv: -kv[1])[:3])
    return (f"{row['outcome']}: {row.get('reason', '')}" + (f"\n[{f.get('category')}] {classes}" if classes else "")
            + f"\nfailed step: {row.get('failed_step')}")


def example_figure(rec, ex, replays, rows, out, banner):
    """Synchronized grid: rows = plan steps; left block pose p, right block pose q; columns = phases.
    Axes are placed in inches so image aspect is exact and the header never collides with the panels."""
    from matplotlib.patches import Rectangle
    plt = setup_matplotlib()
    poses = (ex["p"], ex["q"])
    nrow = max(len(replays[p]) for p in poses)
    pw, ph = 1.78, 1.78 * FRAME_H / FRAME_W
    left, mid, right, gap = 0.75, 0.35, 0.1, 0.62
    head, foot = 1.45, 0.4
    W = left + 2 * len(COLUMNS) * pw + mid + right
    H = head + nrow * (ph + gap) + foot
    fig = plt.figure(figsize=(W, H))

    def box(side, r, c, span=1):
        x = left + side * (len(COLUMNS) * pw + mid) + c * pw
        y = H - head - r * (ph + gap) - ph
        return fig.add_axes([x / W, y / H, span * pw / W - 0.02 / W, ph / H])

    for side, pose in enumerate(poses):
        row = rows[pose]
        verdict = row["outcome"] + (f" ({row.get('assurance', '')})" if row["outcome"] == "VERIFIED" else "")
        xc = (left + side * (len(COLUMNS) * pw + mid) + len(COLUMNS) * pw / 2) / W
        fig.text(xc, 1 - (head - 0.42) / H, f"pose u/h {pose_label(pose)} cm  ·  seed {row['seed']}  ·  {verdict}",
                 ha="center", va="bottom", fontsize=10, weight="bold",
                 color="#1d5e3a" if row["outcome"] == "VERIFIED" else "#333333")
        for c, col in enumerate(COLUMNS):
            fig.text((left + side * (len(COLUMNS) * pw + mid) + (c + .5) * pw) / W, 1 - (head - 0.08) / H, col,
                     ha="center", va="bottom", fontsize=8, weight="bold")
        for r, entry in enumerate(replays[pose]):
            st = entry["status"]
            if st == "not_attempted":
                ax = box(side, r, 0, len(COLUMNS))
                ax.axis("off")
                ax.text(0.01, 0.5, f"step {entry['index'] + 1} ({entry['object']}→{entry['dest'][0]},{entry['dest'][1]}): "
                        "not attempted (an earlier step failed)", fontsize=7.5, color="#555555", va="center")
                continue
            if st == "failed_no_plan":
                ax = box(side, r, 0)
                ax.imshow(entry["images"]["last"])
                ax.set_xticks([]), ax.set_yticks([])
                for s_ in ax.spines.values():
                    s_.set(edgecolor="#555555", linewidth=2.2, linestyle="--")
                ax.text(0.5, 0.02, "last executed state", transform=ax.transAxes, ha="center", va="bottom", fontsize=6.5,
                        bbox=dict(fc="white", ec="none", alpha=.85, pad=1))
                note = box(side, r, 1, len(COLUMNS) - 1)
                note.set_xlim(0, 1), note.set_ylim(0, 1), note.axis("off")
                note.add_patch(Rectangle((0.01, 0.04), 0.98, 0.92, fc="#e6e6e6", ec="#777777", hatch="////", lw=1))
                note.text(0.04, 0.5, "FAILED STEP — planner returned no plan, so no witness exists to show\n"
                          + failure_note(row) + "\nUNKNOWN ≠ infeasible: a non-exhaustive sampler found no plan.",
                          fontsize=7, va="center", ha="left", bbox=dict(fc="white", ec="none", alpha=.9, pad=3))
                axes0 = ax
            else:
                for c, col in enumerate(COLUMNS):
                    ax = box(side, r, c)
                    ax.set_xticks([]), ax.set_yticks([])
                    if col in entry["images"]:
                        ax.imshow(entry["images"][col])
                    for s_ in ax.spines.values():
                        s_.set(edgecolor="#bbbbbb" if st == "ok" else "#444444", linewidth=0.8 if st == "ok" else 2.2)
                    if st == "failed_after_plan":
                        ax.text(0.5, 0.97, "COMMANDED ONLY", transform=ax.transAxes, ha="center", va="top", fontsize=6,
                                weight="bold", bbox=dict(fc="#e6e6e6", ec="#777777", hatch="////", pad=1.2))
                    if c == 0:
                        axes0 = ax
                if st == "failed_after_plan":
                    chk = entry["end_cell_check"] or {}
                    fig.text((left + side * (len(COLUMNS) * pw + mid)) / W,
                             (H - head - r * (ph + gap) - ph - 0.04) / H,
                             "FAILED STEP — stored witness was executed in physics but NOT verified: "
                             f"{row.get('reason', '')}\nframes show the commanded waypoints (kinematic payload, would end in "
                             f"cell {chk.get('replay_payload_cell')}); the logged physics end cell was {chk.get('recorded_end_cell')}.",
                             fontsize=6.6, va="top", ha="left", color="#222222")
            dest = entry["dest"]
            tag = "target" if entry["object"] == "t0" else f"reloc {entry['index'] + 1}"
            axes0.set_ylabel(f"{tag}: {entry['object']}→{dest[0]},{dest[1]}"
                             + (f"\ng{entry.get('grasp_id')} · w {entry['witness'][:6]}" if entry["witness"] else ""),
                             fontsize=6.8)
    title = (f"V06 · {ex['kind'].replace('_', ' ')} · root {ex['label']} · candidate {ex['candidate'][:6]} "
             f"({short_seq(ex['sequence'])}, then t0→goal)")
    decorate(fig, rec, title, banner,
             "Kinematic replay of STORED witness joint waypoints (no re-planning, no physics), payload rigid between grasp "
             "and release; identical fixed world camera at both poses (the shelf moves with the pose, the robot base does "
             "not). Green sphere = target t0; orange sphere = object handled in that step. Gray hatch = failing step and its "
             "logged reason; UNKNOWN is not infeasible.")
    name = f"V06_frames_{ex['kind']}_{ex['label']}"
    return name, save(fig, out, name, formats=("png",))


def write_gif(ex, replays, out, name):
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return None
    frames = []
    seq = {p: [(e, c) for e in replays[p] for c in COLUMNS if c in e["images"]]
           + [(e, "last") for e in replays[p] if "last" in e["images"]] for p in (ex["p"], ex["q"])}
    n = max(len(v) for v in seq.values())
    for k in range(n):
        canvas = Image.new("RGB", (2 * FRAME_W + 10, FRAME_H + 22), "white")
        draw = ImageDraw.Draw(canvas)
        for side, p in enumerate((ex["p"], ex["q"])):
            items = seq[p]
            e, col = items[min(k, len(items) - 1)]
            canvas.paste(Image.fromarray(e["images"][col]), (side * (FRAME_W + 10), 22))
            held = " (held)" if k >= len(items) else ""
            label = "FAILED: last state" if col == "last" else f"{e['object']} {col}"
            draw.text((side * (FRAME_W + 10) + 4, 4), f"u/h {pose_label(p)}  {label}{held}", fill="black")
        frames.append(canvas)
    path = Path(out) / f"{name}.gif"
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=700, loop=0, optimize=True)
    return path.name


def render_examples(rec, examples, inputs, store, out, banner=None):
    out = Path(out)
    manifest = {"method": __doc__.strip().splitlines()[0], "camera": CAMERA, "frame_px": [FRAME_W, FRAME_H],
                "examples": []}
    items = []
    for ex in examples:
        root = json.loads((Path(inputs) / "roots" / f"{ex['root']}.json").read_text())
        rows, replays = {}, {}
        for pose in (ex["p"], ex["q"]):
            row = seed_rows(rec, ex["root"], pose, T5, ex["candidate"])[0]
            rows[pose] = row
            replays[pose] = replay_row(row, root, store, pose)
        name, files = example_figure(rec, ex, replays, rows, out, banner)
        gif = write_gif(ex, replays, out, name)
        if gif:
            files["gif"] = gif
        manifest["examples"].append({
            "kind": ex["kind"], "label": ex["label"], "candidate": ex["candidate"],
            "p": pose_label(ex["p"]), "q": pose_label(ex["q"]), "files": files,
            "rows": {pose_label(p): {"seed": rows[p]["seed"], "outcome": rows[p]["outcome"],
                                     "failed_step": rows[p].get("failed_step"), "reason": rows[p].get("reason"),
                                     "steps": [{k: v for k, v in e.items() if k != "images"} for e in replays[p]]}
                     for p in (ex["p"], ex["q"])}})
        items.append({"title": f"V06 witness frames · {ex['kind']} · {ex['label']}",
                      "desc": f"{pose_label(ex['p'])} vs {pose_label(ex['q'])}; stored-witness kinematic replay.",
                      "files": files, "label": ex["label"]})
    (out / "V06_frames_manifest.json").write_text(json.dumps(manifest, indent=1, default=str) + "\n")
    return items
