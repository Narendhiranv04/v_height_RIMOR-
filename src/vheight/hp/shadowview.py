"""Top views of what stops the arm: the shadow of the target's transfer at several shelf heights.

    python -m vheight.hp.shadowview --root ROOT.json --heights 0.2 0.4 0.6 --out PREFIX

At each height the motion with the smallest set of stopping objects (straight carry). The line below says what the
posture of the first height would do there. Grey: everything the arm sweeps, seen from above, from
the approach to the retreat. Dark: the swept hand and carried object, which are the same at every height. An object whose
centre lies nearer to the shadow than its radius plus the margin stops the motion.
Drawn from the compiled model; the figure names no scene. PNG, SVG and a CSV of the counts.
"""

import argparse
import csv
import json
import math
from pathlib import Path

import numpy as np

from . import heights, mounts
from .critical import layer_at
from .figures import INK, SOFT, pyplot
from .motion import warm
from .planar import BANDS, PITCH, SIDE, TARGET, X0, cell_xy, half_widths
from .shadow import CELLS
from .tracks import Scene

ARM, HAND, STOPS, FREE_, GOAL = "#c9ced6", "#6f7a8a", "#d03b3b", "#ffffff", "#257de0"


def hulls(fields, path, width):
    """Convex outlines of every arm part at every pose, seen from above; parts below the board are left out."""
    from scipy.spatial import ConvexHull
    shadow, found = fields.shadow, []
    p, R = shadow.poses(path, width)
    for k in range(len(path)):
        for g, points in enumerate(shadow.points):
            world = (R[k, g] @ points).T + p[k, g]
            if world[:, 2].max() < shadow.board:
                continue
            flat = world[:, :2]
            found.append(flat[ConvexHull(flat).vertices])
    return found


def hand_outline(fields, azimuth, xy):
    a = math.radians(azimuth)
    along, across = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
    return [np.array([xy + u * along + v * across for u, v in ((lo, -e), (hi, -e), (hi, e), (lo, e))])
            for (lo, hi), e in zip(BANDS, half_widths(fields.planar.width(TARGET, azimuth)))]


def draw(axis, view, fields, move, title):
    from matplotlib.patches import Circle, Polygon, Rectangle
    # the plot looks from the robot into the shelf: depth x upwards, robot's left (+y) to the left
    turn = lambda points: np.stack([-np.asarray(points)[..., 1], np.asarray(points)[..., 0]], -1)
    stops = fields.blockers(move.margin, {o: c for o, c in fields.start.items() if o != TARGET})
    axis.add_patch(Rectangle((-.385, .155), .77, .53, fc="#f6efe0", ec="none", zorder=0))
    path = [*move.pick.path, *move.path]
    for hull in hulls(fields, path[::3], move.pick.grasp["open_width"]):
        axis.add_patch(Polygon(turn(hull), fc=ARM, ec=ARM, lw=.5, zorder=1))
    for a, b in zip(move.route, move.route[1:]):
        for t in np.linspace(0, 1, 25):
            for part in hand_outline(fields, move.pick.grasp["azimuth_deg"], a + (b - a) * t):
                axis.add_patch(Polygon(turn(part), fc=HAND, ec=HAND, lw=.5, zorder=2))
    for cell in CELLS:
        x, y = turn(cell_xy(cell))
        axis.add_patch(Rectangle((x - PITCH / 2, y - PITCH / 2), PITCH, PITCH, fc="none", ec="#d8d2c4", lw=.6, zorder=3))
    for o, c in fields.start.items():
        x, y = turn(cell_xy(CELLS[c]))
        kind = STOPS if o in stops else GOAL if o == TARGET else FREE_
        axis.add_patch(Circle((x, y), fields.radius[o], fc=kind, ec=INK, lw=.9, zorder=4))
        if o in stops:
            axis.text(x, y, "×", ha="center", va="center", color="white", fontsize=10, weight="bold", zorder=5)
    x, y = turn(cell_xy(fields.goal))
    axis.add_patch(Circle((x, y), fields.radius[TARGET], fc="none", ec=GOAL, lw=1.6, ls=(0, (2, 1.5)), zorder=5))
    axis.plot([0], [0], marker="o", ms=5, color=INK, zorder=5)
    axis.set_xlim(-.46, .62), axis.set_ylim(-.24, .72)
    axis.set_aspect("equal"), axis.axis("off")
    axis.set_title(title + (f"\n{len(stops)} object{'s' * (len(stops) != 1)} in the way" if stops else "\nnothing in the way"),
                   fontsize=9.5)
    return stops


def main(argv=None):
    from ..hv.bank import query_view
    from matplotlib.patches import Patch
    from matplotlib.lines import Line2D
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", required=True)
    ap.add_argument("--heights", type=float, nargs="+", default=[.2, .4, .6])
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    mounts.select(mounts.FLOOR)
    warm()
    view, plt = query_view(json.loads(Path(args.root).read_text())), pyplot()
    fig, axes = plt.subplots(1, len(args.heights), figsize=(3.7 * len(args.heights), 5), squeeze=False)
    fig.subplots_adjust(left=.02, right=.98, top=.7, bottom=.2, wspace=.05)
    rows, first = [], None
    low, high = min(args.heights), max(args.heights)
    s = Scene(view, np.unique(np.round([*np.arange(low, high + .005, .01), *args.heights], 4)))
    s.sample()
    s.evaluate()
    at = {h: int(np.abs(s.levels - h).argmin()) for h in args.heights}
    for j, h in enumerate(args.heights):
        k = at[h]
        f, sets = s.fields[k], s.sets(k)

        def move_of(i):
            t = s.tracks[i]
            g = f.grasps(TARGET)[t["grasp"]]
            pick = f._pick([(g, i, t["q"][k])], TARGET)[0]
            return f.moves([(pick, [f._grasp_xy(TARGET), cell_xy(f.goal)])], f.goal)[0]

        lasting = lambda i: sum(at[x] in s.tracks[i]["margin"] for x in args.heights)
        if sets:
            i = min(sets, key=lambda i: (len(sets[i]), -lasting(i), i))
            stops = draw(axes[0][j], view, f, move_of(i), f"h = {h:g} m, best motion")
            rows.append({"row": "best at this height", "h": h, "objects_in_the_way": len(stops)})
            first = i if first is None else first
        else:
            axes[0][j].axis("off")
        if j == 0 or first is None:
            continue
        if first in sets:
            rows.append({"row": "posture of the first height", "h": h, "objects_in_the_way": len(sets[first])})
            note = f"The posture of {args.heights[0]:g} m still works here:\n{len(sets[first])} objects in the way."
        else:
            stage, body = s.tracks[first]["reason"].get(k, ("grasp", "no IK solution"))
            rows.append({"row": "posture of the first height", "h": h, "objects_in_the_way": None})
            note = f"The posture of {args.heights[0]:g} m fails here ({stage}):\n" + \
                {"floor board": "the arm meets the shelf board."}.get(body.replace("_", " "), body.replace("_", " ") + ".")
        axes[0][j].text(.5, -.02, note, ha="center", va="top", transform=axes[0][j].transAxes, color=SOFT, fontsize=9)
    fig.text(.02, .975, "What the target's transfer sweeps, seen from above", fontsize=12, weight="bold", va="top")
    fig.legend(handles=[Patch(fc=ARM, label="arm, whole motion"), Patch(fc=HAND, label="hand and carried object (for one grasp the same at all heights)"),
                        Line2D([], [], marker="o", ls="", mfc=GOAL, mec=INK, ms=8, label="target"),
                        Line2D([], [], marker="o", ls="", mfc="none", mec=GOAL, mew=1.6, ms=8, label="its goal"),
                        Line2D([], [], marker="X", ls="", mfc=STOPS, mec=INK, ms=8, label="stops the motion"),
                        Line2D([], [], marker="o", ls="", mfc=FREE_, mec=INK, ms=8, label="does not"),
                        Line2D([], [], marker="o", ls="", color=INK, ms=5, label="robot axis")],
               loc="upper left", bbox_to_anchor=(.012, .92), ncol=4, frameon=False, fontsize=8.5)
    fig.text(.02, .02, "Straight carries. The best motion is the best of the sampled grasps and postures. A posture that stops working is not a proof\n"
             "that the task is impossible at that height.", fontsize=7.5, color=SOFT)
    for suffix in ("png", "svg"):
        fig.savefig(f"{args.out}.{suffix}", dpi=160, facecolor="white", metadata={"Date": None} if suffix == "svg" else None)
    with open(f"{args.out}.csv", "w", newline="") as handle:
        writer = csv.DictWriter(handle, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
