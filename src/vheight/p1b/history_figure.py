"""The one example where it matters how an arrangement was reached. Input is private, the figure has no name of a scene.

    python -m vheight.p1b.history_figure --bench BENCH.json.gz --root ROOT.json --out DIR
"""

import argparse
import json
from pathlib import Path

import numpy as np

from ..hp.figures import GRID, INK, SOFT, finish, pyplot
from ..hp.planar import PITCH, SIDE, cell_xy
from .history import load

OLD, NEW = "#f47230", "#00917a"


def draw(found, root, out, plt, number=0, other=2):
    from matplotlib.patches import Circle, Polygon
    x = found[number]
    a, b = x["histories"][0], x["histories"][other]
    shape = {o["id"]: (o["shape"], 1000 * o["size"]) for o in root["objects"]}
    where = {o: tuple(c) for o, c in root["initial_cells"].items()} | {o: tuple(c) for o, c in x["path"]}
    moved = [o for o, _ in x["path"]]
    centre = {o: 1000 * cell_xy(c) for o, c in where.items()}
    shift = np.median([np.subtract(a["at"][o], centre[o]) for o in where if o not in moved], axis=0)             # origin of the simulator
    at = [{o: np.subtract(h["at"][o], shift) for o in where} for h in (a, b)]
    target, (goal,) = where["t0"], [tuple(root["goal"])]
    flat = lambda p: (p[1], p[0])                                                                                # row up, column to the left: robot below

    def body(axis, o, p, **style):
        kind, size = shape[o]
        axis.add_patch(Circle(flat(p), size, **style) if kind != "box" else Polygon([flat(np.add(p, d)) for d in ((size, size), (size, -size), (-size, -size), (-size, size))], **style))

    fig, axes = plt.subplots(1, 2, figsize=(9.6, 5.3))
    fig.subplots_adjust(left=.02, right=.99, top=.84, bottom=.19, wspace=.02)
    step, low, high = 1000 * PITCH, 1000 * cell_xy((0, 0)) - 500 * PITCH, 1000 * cell_xy((SIDE - 1, SIDE - 1)) + 500 * PITCH
    for axis in axes:
        axis.set_axis_off(), axis.set_aspect("equal")
        for i in range(SIDE + 1):
            axis.plot([low[1], high[1]], [low[0] + i * step] * 2, color=GRID, lw=.8, zorder=0)
            axis.plot([low[1] + i * step] * 2, [low[0], high[0]], color=GRID, lw=.8, zorder=0)
    axis = axes[0]
    for o in where:
        body(axis, o, centre[o], fc="#257de0" if o == "t0" else "#8a8a8a" if o in moved else "#cfcfcf", ec="white", lw=.8, zorder=2)
    axis.add_patch(Circle(flat(1000 * cell_xy(goal)), shape["t0"][1], fc="none", ec="#257de0", lw=1.4, ls=(0, (3, 2)), zorder=3))
    t = 1000 * cell_xy(target)
    near = sorted((o for o in moved), key=lambda o: np.linalg.norm(centre[o] - t))[:2]
    box = np.array([min([t[k]] + [centre[o][k] for o in near]) - 36 for k in (0, 1)]), np.array([max([t[k]] + [centre[o][k] for o in near]) + 36 for k in (0, 1)])
    axis.plot([box[0][1], box[1][1], box[1][1], box[0][1], box[0][1]], [box[0][0], box[0][0], box[1][0], box[1][0], box[0][0]], color=INK, lw=1, zorder=4)
    axis.set_xlim(high[1] + 6, low[1] - 6), axis.set_ylim(low[0] - 6, high[0] + 6)
    axis.set_title("The arrangement after seven relocations", fontsize=10)
    axis = axes[1]
    body(axis, "t0", at[0]["t0"], fc="#257de0", ec="white", zorder=2)
    for o in near:
        axis.plot(*[[v] for v in flat(centre[o])], marker="+", ms=9, color=INK, zorder=5)
        for p, colour in zip(at, (OLD, NEW)):
            body(axis, o, p[o], fc="none", ec=colour, lw=2, zorder=3)
    axis.set_xlim(box[1][1], box[0][1]), axis.set_ylim(box[0][0], box[1][0])
    axis.set_title("Enlarged: where the two neighbours really stand", fontsize=10)
    share = [f"{sum(r['done'] for r in h['tries'])} of {len(h['tries'])}" for h in (a, b)]
    for k, (h, colour, text) in enumerate(((a, OLD, "hand directions of the search"), (b, NEW, "same order, other hand directions"))):
        fig.text(.02, .15 - .038 * k, "—", color=colour, fontsize=14, weight="bold", va="center")
        fig.text(.045, .15 - .038 * k, f"{text}: smallest gap beside the target {h['gap_next_mm']:.1f} mm, carry of the target succeeds in {share[k]} attempts", fontsize=8.8, color=INK, va="center")
    finish(fig, plt, out, "same_arrangement", f"One arrangement, two histories, shelf at {x['h']:.2f} m",
           ["From above, robot below. Blue: target and its goal. Dark grey: was moved. Cross: centre of the cell. A gap counts a box as the circle around it."],
           [{"object": o, "history": name, "from_centre_x_mm": round(float((p[o] - centre[o])[0]), 1), "from_centre_y_mm": round(float((p[o] - centre[o])[1]), 1)} for name, p in (("search", at[0]), ("other directions", at[1])) for o in moved], False)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for name in ("bench", "root", "out"):
        ap.add_argument("--" + name, type=Path, required=True)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    draw(load(a.bench), json.loads(a.root.read_text()), a.out, pyplot())


if __name__ == "__main__":
    main()
