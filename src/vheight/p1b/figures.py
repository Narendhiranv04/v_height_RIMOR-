"""Figures of Project 1B, from its public tables.

    python -m vheight.p1b.figures --tables DIR --out DIR
"""

import argparse
from pathlib import Path

from ..hp.figures import GRID, INK, UNKNOWN, finish, legend, pyplot
from ..hp.figures2 import percent, read


def offsets(tables, out, plt):
    rows = read(tables / "trajectory_by_offset.csv")
    n, x = int(rows[0]["pairs"]), [float(r["offset_mm"]) for r in rows]
    x.insert(len(x) // 2, 0.0)
    fig, axis = plt.subplots(figsize=(8.6, 4.4))
    fig.subplots_adjust(left=.10, right=.97, top=.76, bottom=.21)
    for key, label, colour, marker in (("checked_works", "chosen with a check at ±10 mm", "#257de0", "o"), ("ordinary_works", "ordinary plan", "#e8641c", "s")):
        y = [int(r[key]) / n for r in rows]
        y.insert(len(y) // 2, 1.0)
        axis.plot(x, y, color=colour, marker=marker, ms=8, mec="white", mew=1.2, lw=2, label=label)
        axis.annotate(f"{y[-1]:.0%}", (x[-1], y[-1]), (7, 0), textcoords="offset points", va="center", fontsize=9, color=INK)
    for v in (-10, 10):
        axis.axvline(v, color=GRID, lw=1.2, ls=(0, (4, 3)))
    axis.set_xlim(-13, 13.8)
    percent(axis)
    axis.set_ylim(.5, 1.03)
    axis.set_xticks([-12, -8, -4, 0, 4, 8, 12])
    axis.set_xlabel("The shelf is this much higher than the plan assumes (mm)")
    axis.set_ylabel(f"Plans that still work (of {n})")
    axis.grid(axis="y", color=GRID, lw=.8)
    legend(fig, axis)
    finish(fig, plt, out, "height_error", "The same joint trajectory with the shelf a few millimetres off",
           ["The vertical axis begins at 50%. Dashed: heights used by the check. Where no tolerant plan was found, the ordinary one counts."], rows, False)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tables", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    offsets(a.tables, a.out, pyplot())


if __name__ == "__main__":
    main()
