"""Figures of `p1b-final-v1`, from the tables of ``final_result``.

    python -m vheight.p1b.final_figures --tables DIR --out DIR
"""

import argparse
from pathlib import Path

from ..hp.figures import GRID, INK, SOFT, finish, legend, pyplot
from ..hp.figures2 import percent, read
from .figures import apart

# colour belongs to the method in every figure
STYLE = {"JD8": ("JD8, also asks for new ways around", "#6a4ce2"), "JA8": ("JA8, restart with one relocation less", "#00917a"), "JV8": ("JV8, stops at the first plan", "#257de0"),
         "XL8": ("XL8, sets then orders then places", "#f47230"), "JXA8": ("JXA8, JV8, then XL8 until the end", "#b23a8a"), "PS8": ("PS8, PDDLStream", "#7a5a00")}
TRUE, FIXED = ("search at the true height", "#257de0"), ("search at 0.55 m", "#f47230")


def over_time(tables, out, plt, name="curve_main"):
    """Plans at all, and plans of at most three relocations, against all-in time."""
    rows = read(tables / f"{name}.csv")
    methods = [m for m in STYLE if any(r["method"] == m for r in rows)]
    fig, axes = plt.subplots(1, 2, figsize=(10.6, 4.6), sharex=True)
    fig.subplots_adjust(left=.065, right=.985, top=.74, bottom=.17, wspace=.22)
    for axis, key, title in ((axes[0], "within_8", "Any verified plan"), (axes[1], "within_3", "At most three relocations")):
        ends = []
        for m in methods:
            of = [r for r in rows if r["method"] == m]
            y = [int(r[key]) / int(r["pairs"]) for r in of]
            axis.plot([float(r["t_s"]) for r in of], y, color=STYLE[m][1], lw=2, solid_capstyle="round", label=STYLE[m][0] if key == "within_8" else None)
            ends.append(y[-1])
        top = max(ends)
        for m, at, end in zip(methods, apart([e / max(top, 1e-9) for e in ends], .055), ends):
            axis.annotate(f"{end:.0%} {m}", (93.72, end), (96, at * top), va="center", fontsize=8.5, color=INK, annotation_clip=False, arrowprops={"arrowstyle": "-", "color": STYLE[m][1], "lw": .8, "relpos": (0, .5)})
        percent(axis)
        axis.set_ylim(0, min(1.02, top * 1.12))
        axis.set_xlim(0, 113)
        axis.set_xticks([0, 20, 40, 60, 80])
        axis.set_title(title)
        axis.set_xlabel("CPU seconds, verification included")
        axis.grid(axis="y", color=GRID, lw=.8)
    n = int(rows[0]["pairs"])
    axes[0].set_ylabel(f"Pairs (of {n})")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper left", bbox_to_anchor=(.005, 1 - .38 / fig.get_figheight()), ncol=3, frameon=False, fontsize=9, handlelength=1.8, columnspacing=1.6)
    finish(fig, plt, out, "over_time", "Coverage and quality against time, new crowded scenes", ["A pair without a plan is unknown, not infeasible. The two panels have their own vertical scales."], rows, False)


def height_and_density(tables, out, plt):
    rows = read(tables / "summary_height.csv")
    bands, densities = ("low", "reference", "nominal", "high"), ("9-10", "11-12")
    fig, axes = plt.subplots(1, 2, figsize=(10.0, 4.4), sharey=True)
    fig.subplots_adjust(left=.07, right=.985, top=.74, bottom=.20, wspace=.06)
    shown = []
    for axis, d in zip(axes, densities):
        for k, (m, (label, colour)) in enumerate((("JVT8", TRUE), ("JVN8", FIXED))):
            of = [next(r for r in rows if r["group"] == f"{b} shelf, {d} others" and r["method"] == m) for b in bands]
            y = [int(r["solved_93.72s"]) / int(r["pairs"]) for r in of]
            at = [i + (k - .5) * .36 for i in range(4)]
            axis.bar(at, y, .33, color=colour, label=label)
            for u, v in zip(at, y):
                axis.annotate(f"{v:.0%}", (u, v), (0, 3), textcoords="offset points", ha="center", fontsize=9, color=INK)
            shown += of
        axis.set_xticks(range(4))
        axis.set_xticklabels(["low\n0.15–0.30 m", "reference\n0.30–0.47 m", "nominal\n0.47–0.63 m", "high\n0.63–0.68 m"])
        axis.set_title(f"{d.replace('-', '–')} other objects, {of[0]['pairs']} pairs per band", pad=14)
        axis.grid(axis="y", color=GRID, lw=.8)
        axis.set_ylim(0, 1.1)
    percent(axes[0])
    axes[0].set_ylabel("Pairs with a verified plan")
    legend(fig, axes[0])
    finish(fig, plt, out, "height_and_density", "What the true shelf height is worth in the search", ["Same search, same samples. The executor always has the true height. The fixed height is right only near 0.55 m."], shown, False)


def lengths(tables, out, plt):
    rows = {r["method"]: r for r in read(tables / "lengths_main.csv")}
    parts = (("0–1", (0, 1), "#dbe9fb", INK), ("2–3", (2, 3), "#7fb0ec", INK), ("4–5", (4, 5), "#2a78d6", "white"), ("6–8", (6, 7, 8), "#0d366b", "white"), ("no plan", None, "#d0d0d0", INK))
    methods = [m for m in STYLE if m in rows]
    fig, axis = plt.subplots(figsize=(9.0, 1.7 + .42 * len(methods)))
    h = fig.get_figheight()
    fig.subplots_adjust(left=.33, right=.98, top=1 - .85 / h, bottom=.62 / h)
    for y, m in enumerate(methods):
        left = 0
        for label, ks, colour, ink in parts:
            v = int(rows[m]["none"]) if ks is None else sum(int(rows[m][f"K={k}"]) for k in ks)
            axis.barh(-y, v, .7, left=left, color=colour, ec="white", lw=1.5, label=label if y == 0 else None)
            if v > 4:
                axis.annotate(str(v), (left + v / 2, -y), ha="center", va="center", fontsize=9, color=ink)
            left += v
    axis.set_yticks([-k for k in range(len(methods))])
    axis.set_yticklabels([STYLE[m][0] for m in methods])
    axis.set_xlim(0, left)
    axis.set_xlabel("Pairs, by the relocations of the best plan after 93.72 CPU s")
    axis.tick_params(axis="y", colors=INK)
    fig.legend(*axis.get_legend_handles_labels(), loc="upper left", bbox_to_anchor=(.005, 1 - .36 / h), ncol=5, frameon=False, fontsize=9, handlelength=1.2)
    finish(fig, plt, out, "lengths", "How many objects the plans move", [""], list(rows.values()), False)


def transfer(tables, out, plt):
    """Solved pairs per condition. One panel per condition, the same methods."""
    rows = read(tables / "transfer.csv")
    conditions, methods = list(dict.fromkeys(r["condition"] for r in rows)), [m for m in ("JD8", "JA8", "JV8", "XL8", "PS8") if any(r["method"] == m for r in rows)]
    fig, axis = plt.subplots(figsize=(10.0, 4.4))
    fig.subplots_adjust(left=.07, right=.985, top=.76, bottom=.20)
    for i, c in enumerate(conditions):
        here = [m for m in methods if any(r["condition"] == c and r["method"] == m for r in rows)]
        for k, m in enumerate(here):
            r = next(r for r in rows if r["condition"] == c and r["method"] == m)
            y, x = int(r["solved_93.72s"]) / int(r["pairs"]), i + (k - (len(here) - 1) / 2) * .17
            axis.bar(x, y, .15, color=STYLE[m][1])
            axis.annotate(f"{y:.0%}", (x, y), (0, 3), textcoords="offset points", ha="center", fontsize=8, color=INK)
    for m in methods:
        axis.bar(0, 0, color=STYLE[m][1], label=STYLE[m][0].split(",")[0] + "," + STYLE[m][0].split(",")[1])
    axis.set_xticks(range(len(conditions)))
    axis.set_xticklabels([f"{c}\n{next(r['pairs'] for r in rows if r['condition'] == c)} pairs" for c in conditions], color=INK)
    percent(axis)
    axis.set_ylim(0, 1.1)
    axis.set_ylabel("Pairs with a verified plan")
    axis.grid(axis="y", color=GRID, lw=.8)
    fig.legend(*axis.get_legend_handles_labels(), loc="upper left", bbox_to_anchor=(.005, 1 - .36 / 4.4), ncol=3, frameon=False, fontsize=8.5, handlelength=1.2)
    finish(fig, plt, out, "transfer", "Another shelf, another arm, another family of scenes", ["Low roof and Panda arm: the scenes and heights of \"same shelf\", one thing changed. The held-out family comes from the upstream generator."], rows, False)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tables", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    plt = pyplot()
    for name, draw in (("curve_main", over_time), ("summary_height", height_and_density), ("lengths_main", lengths), ("transfer", transfer)):
        if (a.tables / f"{name}.csv").exists():
            draw(a.tables, a.out, plt)


if __name__ == "__main__":
    main()
