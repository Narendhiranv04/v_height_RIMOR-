"""Figures of `rimor-hp-v2`, drawn only from the tables of ``metrics2``.

    python -m vheight.hp.figures2 --tables DIR --out DIR [--title-note "arm ceiling off"]

``height_recovery``: solved share and mean capped time by shelf height. ``budget_curve``: solved share against CPU
time. PNG and SVG, with the plotted numbers beside them as CSV.
"""

import argparse
import csv
from pathlib import Path

from .figures import AXIS, CHECKPOINTS, GRID, SOFT, UNKNOWN, finish, legend, pyplot

STYLE = {"M6": ("M6, new method", "#a13d9e", "D"), "M4": ("M4, guided at given height", "#257de0", "o"),
         "M3R": ("M3-R, 0.55 m plus reach check", "#009e7a", "^"), "M3": ("M3, guided at 0.55 m", "#e8641c", "s")}


def read(path):
    with open(path) as handle:
        return list(csv.DictReader(handle))


def percent(axis):
    axis.set_ylim(0, 1.03)
    axis.set_yticks([0, .25, .5, .75, 1], ["0%", "25%", "50%", "75%", "100%"])


def height_recovery(tables, out, plt, note):
    rows = [r for r in read(tables / "heights.csv") if r["method"] in STYLE]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.6))
    fig.subplots_adjust(left=.07, right=.98, top=.76, bottom=.25, wspace=.16)
    for axis, title in zip(axes, ("Pairs solved within 93.72 CPU s", "Mean CPU time to the first verified plan (s)")):
        axis.set_title(title)
        axis.grid(axis="y", color=GRID, lw=.8)
        axis.set_xlabel("Shelf height (m), number of pairs")
    bins = list(dict.fromkeys((r["from_m"], r["to_m"], r["pairs"]) for r in rows))
    names = ["0.55\nexactly" if float(a) < .55 < float(b) and float(b) - float(a) < .001 else
             f"{round(float(a), 2):g} to\n{round(float(b), 2):g}" for a, b, _ in bins]
    for k, (method, (label, colour, marker)) in enumerate(STYLE.items()):
        part = [r for r in rows if r["method"] == method]
        at = [bins.index((r["from_m"], r["to_m"], r["pairs"])) + .06 * (k - 1.5) for r in part]
        for axis, values in zip(axes, ([int(r["solved"]) / int(r["pairs"]) for r in part],
                                       [float(r["capped_mean_s"]) for r in part])):
            axis.plot(at, values, color=colour, marker=marker, ms=7, mec="white", mew=1.2, lw=2, label=label)
    for axis in axes:
        axis.set_xticks(range(len(bins)), [f"{n}\nn = {b[2]}" for n, b in zip(names, bins)])
    percent(axes[0])
    axes[1].set_ylim(0, None)
    legend(fig, axes[0])
    finish(fig, plt, out, "height_recovery", f"Recovery and planning time by shelf height ({note})",
           ["A pair without a plan counts 93.72 s in the right panel. " + UNKNOWN,
            "Marks are shifted sideways a little so that equal values stay visible."], rows, False)


def budget_curve(tables, out, plt, note):
    rows = [r for r in read(tables / "budget_curve.csv") if r["method"] in STYLE]
    panels = [(s, t) for s, t in (("all", "All valid pairs"), ("W", "Pairs with an offline witness")) if
              any(r["set"] == s and int(r["pairs"]) for r in rows)]
    fig, axes = plt.subplots(1, len(panels), figsize=(5 * len(panels), 4.4), sharey=True, squeeze=False)
    fig.subplots_adjust(left=.07, right=.98, top=.76, bottom=.2, wspace=.08)
    for axis, (name, title) in zip(axes[0], panels):
        for c in CHECKPOINTS:
            axis.axvline(c, color=AXIS, lw=1.2, ls=(0, (6, 4)), zorder=1)
            axis.text(c - 1, .02, f"{c:g} s", ha="right", va="bottom", fontsize=7.5, color=SOFT)
        for k, (method, (label, colour, marker)) in enumerate(STYLE.items()):
            part = [r for r in rows if r["set"] == name and r["method"] == method]
            axis.plot([float(r["cpu_s"]) for r in part], [int(r["solved"]) / int(r["pairs"]) for r in part], color=colour,
                      drawstyle="steps-post", lw=2, marker=marker, ms=6, mec="white", mew=1, markevery=(3 + 2 * k, 9), label=label)
        axis.grid(axis="y", color=GRID, lw=.8)
        axis.set_xlim(0, 97)
        axis.set_xlabel("CPU time of one solve (s)")
        axis.set_title(f"{title}, n = {part[0]['pairs']}")
    percent(axes[0][0])
    axes[0][0].set_ylabel("Pairs solved")
    legend(fig, axes[0][0])
    finish(fig, plt, out, "budget_curve", f"Pairs solved against CPU time ({note})",
           ["A pair counts from the time a replay from scratch confirmed its first contact-free plan. Read every 2 s. " + UNKNOWN],
           rows, False)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tables", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--title-note", default="arm ceiling off")
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    plt = pyplot()
    height_recovery(args.tables, args.out, plt, args.title_note)
    budget_curve(args.tables, args.out, plt, args.title_note)


if __name__ == "__main__":
    main()
