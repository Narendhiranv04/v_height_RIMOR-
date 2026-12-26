"""Side views of the compiled shelf, robot and planner-only arm ceiling. Simulation host only, offscreen EGL.

    python -m vheight.hp.views --root ROOT.json --heights 0.2 0.305 0.55 0.68 --out PREFIX

One row per mount (``--mounts``, default the two of the studies), one column per height: PREFIX.png, and PREFIX.json with the vertical extents of every shelf
part as compiled in the simulated model and in the planner's static checker. The arm ceiling is drawn from the
checker (translucent red); the simulated model does not contain it.
"""

import argparse
import json
from pathlib import Path

import numpy as np

from . import mounts

PARTS = ("base", "floor_board", "back_wall", "ceiling", "front_step", "arm_ceiling")
SIZE = 560, 620


def extents(model):
    """{part: [bottom, top]} of the named shelf boxes, metres above the world floor."""
    found = {}
    for g in range(model.ngeom):
        name = model.geom(g).name
        if name in PARTS:
            z, half = float(model.geom_pos[g][2]), float(model.geom_size[g][2])
            found[name] = [round(z - half, 4), round(z + half, 4)]
    return found


def side_view(layer):
    """Orthographic view along +y: robot on the left, shelf on the right."""
    import mujoco as mj
    env, model = layer.env, layer.env.model
    data = mj.MjData(model)
    data.qpos[:] = env.data.qpos
    mj.mj_forward(model, data)
    room = [i for i in range(model.ngeom) if model.geom(i).name.startswith(("room_wall_", "skirt_"))]
    model.geom_group[room] = 5
    options, camera = mj.MjvOption(), mj.MjvCamera()
    options.geomgroup[3] = options.geomgroup[5] = 0
    model.vis.global_.orthographic, model.vis.global_.fovy = 1, 1.5          # height of the picture in metres
    camera.type = mj.mjtCamera.mjCAMERA_FREE
    camera.lookat[:], camera.distance = (0.27, 0, 0.62), 3
    camera.azimuth, camera.elevation = 90, 0
    renderer = mj.Renderer(model, width=SIZE[0], height=SIZE[1], max_geom=2000)
    renderer.update_scene(data, camera, options)
    checker = env.static_ck.m
    for g in range(checker.ngeom):
        if checker.geom(g).name == "arm_ceiling":
            shape = renderer.scene.geoms[renderer.scene.ngeom]
            mj.mjv_initGeom(shape, mj.mjtGeom.mjGEOM_BOX, checker.geom_size[g], checker.geom_pos[g],
                            np.eye(3).ravel(), np.array([.9, .1, .1, .35], np.float32))
            renderer.scene.ngeom += 1
    picture = renderer.render().copy()
    renderer.close()
    return picture


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", required=True)
    ap.add_argument("--heights", type=float, nargs="+", default=[0.2, 0.305, 0.55, 0.68])
    ap.add_argument("--mounts", nargs="+", type=mounts.check, default=list(mounts.MOUNTS))
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    from ..hv.bank import query_view
    from .film import font
    from .motion import Motion
    from PIL import Image, ImageDraw
    view, rows, label = query_view(json.loads(Path(args.root).read_text())), [], 34
    page = Image.new("RGB", (SIZE[0] * len(args.heights), (SIZE[1] + label) * len(args.mounts)), "white")
    for r, mount in enumerate(args.mounts):
        with mounts.use(mount):
            for c, h in enumerate(args.heights):
                layer = Motion(view, h, allow_untested=True)
                at = c * SIZE[0], r * (SIZE[1] + label)
                page.paste(Image.fromarray(side_view(layer)), (at[0], at[1] + label))
                ImageDraw.Draw(page).text((at[0] + 8, at[1] + 8), f"{mount}, shelf floor at {h:g} m", fill="#191919",
                                          font=font(17))
                rows.append({"mount": mount, "h": h, "start": layer.start["outcome"],
                             "simulated": extents(layer.env.model), "checker": extents(layer.env.static_ck.m)})
    page.save(f"{args.out}.png")
    Path(f"{args.out}.json").write_text(json.dumps(rows, indent=1) + "\n")


if __name__ == "__main__":
    main()
