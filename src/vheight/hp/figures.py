"""Figures of `rimor-hp-v1`, drawn only from the tables of ``metrics``.

    python -m vheight.hp.figures --tables tables.json --out DIR

``recovery_by_height``, ``rescues`` and ``solved_against_cpu``, each as PNG and SVG with the plotted
numbers beside it as CSV. A pair without a plan is unknown and is described as such, never as infeasible.
"""

import argparse
import csv
import json
from pathlib import Path

INK, SOFT, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
# colour and marker belong to the method in every figure
STYLE = {"M4": ("Planned at given height", "#257de0", "o"), "M3": ("Planned at 0.55 m", "#f47230", "s"),
         "M2": ("Six-plan bank", "#00b894", "^"), "M1": ("Original sequence", "#f2a600", "D")}
PANELS = {"all": "All valid pairs", "W": "Pairs with a known plan"}
KNOWN = ("Known plan: found by the offline sources, the original sequence or the six-plan bank; "
         "plans of the other two methods do not count as evidence.")
UNKNOWN = "A pair without a plan is unknown, not infeasible."
CHECKPOINTS = (23.43, 46.86, 93.72)


def pyplot():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 9, "axes.edgecolor": AXIS, "axes.labelcolor": SOFT, "xtick.color": SOFT,
                         "ytick.color": SOFT, "text.color": INK, "axes.titlesize": 10, "axes.titlelocation": "left",
                         "axes.spines.top": False, "axes.spines.right": False, "axes.axisbelow": True,
                         "xtick.major.size": 0, "ytick.major.size": 0, "svg.hashsalt": "rimor-hp-v1"})
    return plt


def is_development(tables):
    return any(r["group"] == "stratum:development" for r in tables["flow"])


def finish(fig, plt, out, name, title, notes, rows, development):
    height = fig.get_figheight()
    fig.text(.01, 1 - .12 / height, title, ha="left", va="top", fontsize=12, weight="bold")
    if development:
        fig.text(.99, 1 - .14 / height, "DEVELOPMENT DATA", ha="right", va="top", fontsize=8, color=SOFT, weight="bold")
    fig.text(.01, .08 / height, "\n".join(notes), ha="left", va="bottom", fontsize=7.5, color=SOFT)
    for suffix in ("png", "svg"):
        fig.savefig(out / f"{name}.{suffix}", dpi=160, facecolor="white",
                    metadata={"Date": None} if suffix == "svg" else None)
    plt.close(fig)
    with (out / f"{name}.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def legend(fig, axis):
    handles, labels = axis.get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper left", bbox_to_anchor=(.005, 1 - .38 / fig.get_figheight()), ncol=4,
               frameon=False, fontsize=9, handlelength=1.8, columnspacing=1.6)


def two_panels(plt):
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.4), sharey=True)
    fig.subplots_adjust(left=.07, right=.98, top=.76, bottom=.25, wspace=.08)
    for axis in axes:
        axis.set_ylim(-.03, 1.04)
        axis.set_yticks([0, .25, .5, .75, 1], ["0%", "25%", "50%", "75%", "100%"])
        axis.grid(axis="y", color=GRID, lw=.8)
    axes[0].set_ylabel("Pairs solved")
    return fig, axes


def recovery(tables, out, plt):
    rows = [r for r in tables["height_bins"] if r["set"] in PANELS]
    fig, axes = two_panels(plt)
    for axis, (name, title) in zip(axes, PANELS.items()):
        ticks = {}
        for method, (label, colour, marker) in STYLE.items():
            part = [r for r in rows if r["set"] == name and r["method"] == method]
            ticks = {(r["from_m"] + r["to_m"]) / 2: f"{r['from_m']:.3f} to\n{r['to_m']:.3f}\nn = {r['n']}" for r in part}
            shift = .004 * (list(STYLE).index(method) - 1.5)       # equal rates stay visible
            part = [r for r in part if r["n"]]                    # no pairs, no mark
            axis.plot([(r["from_m"] + r["to_m"]) / 2 + shift for r in part], [r["k"] / r["n"] for r in part],
                      color=colour, marker=marker, ms=7, mec="white", mew=1.2, lw=2, label=label)
        axis.set_xticks(list(ticks), list(ticks.values()))
        axis.set_title(title)
        axis.set_xlabel("Shelf height (m), number of pairs in the bin")
    legend(fig, axes[0])
    finish(fig, plt, out, "recovery_by_height", "Pairs solved within 93.72 CPU s, by shelf height",
           [KNOWN, UNKNOWN + " Marks are shifted sideways a little so that equal rates stay visible."], rows,
           is_development(tables))


def rescue(tables, out, plt):
    rows = tables["rescues"]
    names = {"same sequence": "Same sequence,\nnew motion", "other destination or order": "Same objects, other\ncells or order",
             "subset": "Fewer of the\nsame objects", "other or additional object": "Another or an\nadditional object"}
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.6), sharey=True, sharex=True)
    fig.subplots_adjust(left=.15, right=.97, top=.76, bottom=.2, wspace=.08)
    most = max([r["count"] for r in rows] + [1])
    for axis, old in zip(axes, ("M1", "M2")):
        part = [r for r in rows if r["baseline"] == old]
        axis.barh(range(4), [r["count"] for r in part], height=.5, color=STYLE["M4"][1])
        for k, r in enumerate(part):
            axis.text(r["count"] + most * .02, k, str(r["count"]), va="center", color=INK)
        axis.set_yticks(range(4), [names[r["class"]] for r in part])
        axis.set_xlim(0, most * 1.12)
        axis.xaxis.get_major_locator().set_params(integer=True)
        axis.set_xlabel("Pairs")
        axis.set_title(f"Missed by “{STYLE[old][0]}”: {part[0]['rescued']} pairs")
    axes[0].invert_yaxis()
    finish(fig, plt, out, "rescues", "What the plan changed where planning at the given height solved a pair that a baseline missed",
           ["Compared with the original sequence. All valid pairs, 93.72 CPU s. " + UNKNOWN], rows, is_development(tables))


def solved_against_cpu(tables, out, plt):
    rows = [r for r in tables["cumulative"] if r["set"] in PANELS]
    fig, axes = two_panels(plt)
    for axis, (name, title) in zip(axes, PANELS.items()):
        n = next(r["n"] for r in rows if r["set"] == name)
        for c in CHECKPOINTS:
            axis.axvline(c, color=SOFT, lw=1.2, ls=(0, (6, 4)), zorder=1)
            axis.text(c - 1, 1.03, f"{c:g} s", ha="right", va="top", fontsize=7.5, color=SOFT)
        for method, (label, colour, marker) in STYLE.items():
            part = [r for r in rows if r["set"] == name and r["method"] == method and r["n"]]
            axis.plot([r["cpu_s"] for r in part], [r["k"] / r["n"] for r in part], drawstyle="steps-post", color=colour,
                      lw=2, marker=marker, ms=6, mec="white", mew=1, markevery=(4 + list(STYLE).index(method) * 2, 9),
                      label=label)
        axis.set_xlim(0, 97)
        axis.set_xlabel("CPU time of one solve (s)")
        axis.set_title(f"{title}, n = {n}")
    legend(fig, axes[0])
    finish(fig, plt, out, "solved_against_cpu", "Pairs solved against CPU time",
           ["A pair counts from the time its first contact-free plan was confirmed by a replay. Read every 2 s.",
            KNOWN + " " + UNKNOWN], rows, is_development(tables))


def draw(tables, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    plt = pyplot()
    for figure in (recovery, rescue, solved_against_cpu):
        figure(tables, out, plt)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tables", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    draw(json.loads(args.tables.read_text()), args.out)


if __name__ == "__main__":
    main()
