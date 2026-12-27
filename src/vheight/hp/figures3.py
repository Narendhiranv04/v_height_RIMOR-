"""Figures of `rimor-hp-v3`. Every figure comes from tables or raw study rows and has its numbers beside it as CSV.

    python -m vheight.hp.figures3 results --main DIR --deep DIR --low DIR --ceiling DIR
                                         --fair-main DIR --fair-deep DIR --clean-low DIR --out DIR    (tables of metrics3)
    python -m vheight.hp.figures3 mechanism --tracks FILE ... --out DIR                 (private rows of tracks)
"""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path

from .figures import AXIS, GRID, INK, SOFT, UNKNOWN, finish, legend, pyplot
from .figures2 import percent, read

STYLE = {"M7": ("M7, search over clearance fields", "#257de0", "o"), "M6F": ("M6F, v2 planner on the same fast geometry", "#e8641c", "s"),
         "M6": ("M6, v2 planner", "#a13d9e", "D"),
         # never in one figure with the two above
         "M7X": ("M7X, bare search over clearance fields", "#257de0", "o"), "M6G": ("M6G, strongest baseline", "#e8641c", "s")}
BUDGETS = (5.0, 10.0, 15.0, 23.43, 46.86, 93.72)
GUIDES = {"M4": ("Contact and reach at the true height", "#009e7a", "-", "o"), "M3": ("Contact and reach at 0.55 m", "#009e7a", (0, (4, 2)), "o"),
          # the same without the free-move check
          "M4X": ("Contact and reach at the true height", "#009e7a", "-", "o"), "M3X": ("Contact and reach at 0.55 m", "#009e7a", (0, (4, 2)), "o"),
          "M4H": ("Reach only, at the true height", "#b8860b", "-", "s"), "M3H": ("Reach only, at 0.55 m", "#b8860b", (0, (4, 2)), "s")}


def bins_of(rows):
    bins = list(dict.fromkeys((r["from_m"], r["to_m"], r["pairs"]) for r in rows))
    names = ["0.55\nexactly" if float(b) - float(a) < .001 else f"{round(float(a), 2):g} to\n{round(float(b), 2):g}" for a, b, _ in bins]
    return bins, [f"{n}\nn = {b[2]}" for n, b in zip(names, bins)]


def by_height(tables, out, plt, name, title, notes):
    rows = [r for r in read(tables / "heights.csv") if r["method"] in STYLE]
    bins, ticks = bins_of(rows)
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.6))
    fig.subplots_adjust(left=.07, right=.98, top=.76, bottom=.27, wspace=.16)
    order = [m for m in STYLE if any(r["method"] == m for r in rows)]
    for k, m in enumerate(order):
        label, colour, marker = STYLE[m]
        part = [r for r in rows if r["method"] == m]
        at = [bins.index((r["from_m"], r["to_m"], r["pairs"])) + .08 * (k - (len(order) - 1) / 2) for r in part]
        share = [int(r["solved"]) / int(r["pairs"]) for r in part]
        axes[0].vlines(at, [float(r["low95"] or s) for r, s in zip(part, share)], [float(r["high95"] or s) for r, s in zip(part, share)],
                       color=colour, lw=1, alpha=.55)
        for axis, values in zip(axes, (share, [float(r["capped_mean_s"]) for r in part])):
            axis.plot(at, values, color=colour, marker=marker, ms=7, mec="white", mew=1.2, lw=2, label=label)
    for axis, head in zip(axes, ("Pairs solved within 93.72 CPU s", "Mean CPU time to the first verified plan (s)")):
        axis.set_title(head)
        axis.grid(axis="y", color=GRID, lw=.8)
        axis.set_xticks(range(len(bins)), ticks)
        axis.set_xlabel("Shelf height (m), number of pairs")
    percent(axes[0])
    axes[1].set_ylim(0, None)
    legend(fig, axes[0])
    finish(fig, plt, out, name, title, notes + ["A pair without a plan counts 93.72 s in the right panel. Thin lines: 95%, scenes resampled."], rows, False)


def budgets(panels, out, plt, name, heading):
    """``panels``: [(tables folder, title)], solved share against CPU time on a logarithmic axis."""
    fig, axes = plt.subplots(1, len(panels), figsize=(5.2 * len(panels), 4.6), sharey=True, squeeze=False)
    fig.subplots_adjust(left=.07, right=.98, top=.76, bottom=.2, wspace=.08)
    kept = []
    for axis, (folder, title) in zip(axes[0], panels):
        rows = [r for r in read(folder / "budget_curve.csv") if r["method"] in STYLE and r["set"] == "all"]
        kept += [{"panel": title, **r} for r in rows]
        for m, (label, colour, _) in STYLE.items():
            part = [r for r in rows if r["method"] == m]
            if part:
                axis.plot([float(r["cpu_s"]) for r in part], [int(r["solved"]) / int(r["pairs"]) for r in part], color=colour, lw=2,
                          drawstyle="steps-post", label=label)
        axis.set_xscale("log")
        axis.set_xlim(2, 100)
        axis.set_xticks(BUDGETS, [f"{b:g}" for b in BUDGETS])
        axis.minorticks_off()
        axis.grid(axis="both", color=GRID, lw=.8)
        axis.set_xlabel("CPU time of one solve (s, logarithmic)")
        axis.set_title(f"{title}, n = {rows[0]['pairs']}")
    percent(axes[0][0])
    axes[0][0].set_ylabel("Pairs solved")
    legend(fig, max(axes[0], key=lambda axis: len(axis.get_lines())))
    finish(fig, plt, out, name, heading,
           ["A pair counts from the time a replay from scratch confirmed its first contact-free plan. " + UNKNOWN], kept, False)


def by_difficulty(panels, out, plt):
    """Mean capped time by the fewest relocations that any of the compared methods found."""
    fig, axes = plt.subplots(1, len(panels), figsize=(10, 4.6), sharey=True)
    fig.subplots_adjust(left=.07, right=.98, top=.76, bottom=.24, wspace=.08)
    kept = []
    for axis, (folder, title) in zip(axes, panels):
        rows = [r for r in read(folder / "difficulty.csv") if r["method"] in STYLE and r["by"] == "fewest_known" and r["value"] != "none"]
        kept += [{"panel": title, **r} for r in rows]
        for m, (label, colour, marker) in STYLE.items():
            part = [r for r in rows if r["method"] == m]
            if part:
                axis.plot([int(r["value"]) for r in part], [float(r["capped_mean_s"]) for r in part], color=colour, marker=marker, ms=7,
                          mec="white", mew=1.2, lw=2, label=label)
        count = {int(r["value"]): r["pairs"] for r in rows}
        axis.set_xticks(list(count), [f"{k}\nn = {n}" for k, n in count.items()])
        axis.set_xlabel("Fewest relocations found by any compared method, number of pairs")
        axis.set_title(title)
        axis.grid(axis="y", color=GRID, lw=.8)
    axes[0].set_ylim(0, max(float(r["capped_mean_s"]) for r in kept) * 1.06)
    axes[0].set_ylabel("Mean CPU time to the first verified plan (s)")
    legend(fig, axes[0])
    finish(fig, plt, out, "by_difficulty", "Planning time by the number of objects that must move",
           ["Post hoc and descriptive. Pairs that no compared method solved are left out. A pair that one method misses counts 93.72 s for it. " + UNKNOWN], kept, False)


def guidance_study(tables, out, plt, name="guidance_study", note=""):
    """The 2 x 2 study: solve rate by budget, and the effects at each budget."""
    solved = {(r["method"]): r for r in read(tables / "summary.csv") if r["set"] == "all" and r["group"] == "all"}
    rows = [r for r in read(tables / "factorial.csv") if r["group"] == "all" and r["measure"].startswith("solved_")]
    fig, axes = plt.subplots(1, 2, figsize=(10.4, 5))
    fig.subplots_adjust(left=.07, right=.98, top=.72, bottom=.18, wspace=.2)
    at = range(len(BUDGETS))
    shown = [m for m in GUIDES if m in solved]
    for k, m in enumerate(shown):
        label, colour, style, marker = GUIDES[m]
        r = solved[m]
        axes[0].plot([x + .05 * (k - 1.5) for x in at], [int(r[f"solved_{b}"]) / int(r["pairs"]) for b in BUDGETS], color=colour, ls=style,
                     marker=marker, ms=6.5, mec="white", mew=1, lw=2, label=label)
    percent(axes[0])
    axes[0].set_title(f"Pairs solved, n = {solved[shown[0]]['pairs']}")
    shown = (("height, with contact (D - C)", "True height, with contact", "#009e7a", "o"), ("height, no contact (B - A)", "True height, reach only", "#b8860b", "s"),
             ("interaction (D - C) - (B - A)", "Interaction: the difference", INK, "D"))
    for k, (effect, label, colour, marker) in enumerate(shown):
        part = [next(r for r in rows if r["effect"] == effect and r["measure"] == f"solved_{b}") for b in BUDGETS]
        x = [i + .16 * (k - 1) for i in at]
        axes[1].vlines(x, [100 * float(r["low95"]) for r in part], [100 * float(r["high95"]) for r in part], color=colour, lw=1.6)
        axes[1].plot(x, [100 * float(r["value"]) for r in part], ls="", marker=marker, ms=7, color=colour, mec="white", mew=1, label=label)
    axes[1].axhline(0, color=AXIS, lw=1)
    axes[1].set_title("What planning at the true height adds (percentage points)")
    for axis in axes:
        axis.set_xticks(at, [f"{b:g}" for b in BUDGETS])
        axis.set_xlabel("CPU budget (s)")
        axis.grid(axis="y", color=GRID, lw=.8)
    handles = [a.get_legend_handles_labels() for a in axes]
    fig.legend(*handles[0], loc="upper left", bbox_to_anchor=(.005, .925), ncol=2, frameon=False, fontsize=8.5)
    fig.legend(*handles[1], loc="upper left", bbox_to_anchor=(.545, .925), ncol=2, frameon=False, fontsize=8.5)
    finish(fig, plt, out, name, "Low shelves: does contact with objects at the true height matter beyond reach?",
           ["Shelves below 0.47 m. The same planner, grasps, executor and budget; only what the guidance knows differs. " + note, "Bars: 95%, scenes resampled. " + UNKNOWN],
           rows, False)


# ----------------------------------------------------------------------------------------- mechanism

SIZES = {0: "#dbe9fb", 1: "#b3d0f5", 2: "#7fb0ec", 3: "#4a8fe0", 4: "#2467b8", 5: "#12427d"}
WHY = {"works": ("works", "#257de0"), "floor_board": ("shelf board", "#c98a00"), "self": ("arm with itself", "#7a4fd0"),
       "other": ("cabinet, step, back wall, roof", "#00917a"), "reach": ("reach, or no smooth continuation", "#a9afb8")}


def why(reason):
    name = reason[1]
    return "floor_board" if "floor" in name or "board" in name else "self" if name == "arm with itself" else \
        "reach" if name in ("reach", "branch jump", "no IK solution") else "other"


def mechanism(files, out, plt):
    scenes = [json.loads(line) for p in files for line in Path(p).read_text().splitlines()]
    levels = scenes[0]["levels"]
    sizes = [Counter("none" if s["smallest"][k] is None else min(s["smallest"][k], 5) for s in scenes) for k in range(len(levels))]
    state = []
    for k in range(len(levels)):
        c = Counter()
        for s in scenes:
            for t in s["tracks"]:
                c["works" if str(k) in t["margin"] else why(t["reason"][str(k)]) if str(k) in t["reason"] else "reach"] += 1
        state.append(c)
    fig, axes = plt.subplots(1, 3, figsize=(14.5, 5.4), gridspec_kw={"width_ratios": [1, 1, .62]})
    fig.subplots_adjust(left=.045, right=.985, top=.66, bottom=.17, wspace=.42)
    step = levels[1] - levels[0]
    base = [0.0] * len(levels)
    for size, colour in SIZES.items():
        part = [100 * c[size] / len(scenes) for c in sizes]
        axes[0].bar(levels, part, step, bottom=base, color=colour, ec="white", lw=.3, label=f"{size}" + ("+" * (size == 5)))
        base = [a + b for a, b in zip(base, part)]
    axes[0].set_title("Fewest objects in the way of the target\n(share of scenes)")
    axes[0].legend(title="objects", ncol=6, frameon=False, fontsize=8, title_fontsize=8, loc="upper left", bbox_to_anchor=(-.02, 1.4), columnspacing=1, handlelength=1)
    base, total = [0.0] * len(levels), [sum(c.values()) for c in state]
    for key, (label, colour) in WHY.items():
        part = [100 * c[key] / n for c, n in zip(state, total)]
        axes[1].bar(levels, part, step, bottom=base, color=colour, ec="white", lw=.3, label=label)
        base = [a + b for a, b in zip(base, part)]
    axes[1].set_title("What ends an arm posture\n(share of tracked postures, no objects)")
    axes[1].legend(ncol=2, frameon=False, fontsize=8, loc="upper left", bbox_to_anchor=(-.02, 1.4), columnspacing=1, handlelength=1)
    for axis in axes[:2]:
        axis.set_xlabel("Shelf height (m)")
        axis.set_ylim(0, 100)
        axis.set_yticks([0, 50, 100], ["0%", "50%", "100%"])
        axis.set_xlim(levels[0] - step / 2, levels[-1] + step / 2)
    changes = Counter((c["cause"], "more" if c["to"] is None or c["from"] is not None and c["to"] > c["from"] else "fewer") for s in scenes for c in s["changes"])
    labels = {"posture": "a posture\nbegins or\nstops to work", "crossing": "a posture\ncomes nearer\nto an object"}
    for y, cause in enumerate(labels):
        left = 0
        for way, colour in (("more", "#2467b8"), ("fewer", "#7fb0ec")):
            n = changes[cause, way]
            axes[2].barh(y, n, .5, left=left, color=colour, ec="white", lw=1.5, label=f"{way} objects, going up" if not y else None)
            if n:
                axes[2].text(left + n / 2, y, str(n), ha="center", va="center", color="white" if way == "more" else INK, fontsize=9)
            left += n
    axes[2].set_yticks(range(2), labels.values())
    axes[2].invert_yaxis()
    axes[2].grid(axis="x", color=GRID, lw=.8)
    axes[2].set_xlabel("Changes of the smallest number")
    axes[2].set_title("Why the number changes")
    axes[2].legend(frameon=False, fontsize=8, loc="upper left", bbox_to_anchor=(-.02, 1.33))
    rows = [{"h": h, "scenes": len(scenes), **{f"objects_{k}": c[k] for k in (*SIZES, "none")}, "postures": n, **{f"posture_{k}": d[k] for k in WHY}}
            for h, c, n, d in zip(levels, sizes, total, state)]
    finish(fig, plt, out, "mechanism", f"How the shelf height changes what must move ({len(scenes)} old scenes, one height per cm)",
           ["Every grasp and IK posture of the target's straight transfer, followed continuously through the heights. Found postures only: a missing one is not a proof."],
           rows, False)
    with (out / "mechanism_changes.csv").open("w", newline="") as handle:
        w = csv.writer(handle)
        w.writerow(["cause", "going_up", "changes"])
        w.writerows([*k, n] for k, n in sorted(changes.items()))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("part", choices=("results", "mechanism"))
    for name in ("main", "deep", "low", "ceiling", "fair-main", "fair-deep", "clean-low"):
        ap.add_argument("--" + name, type=Path)
    ap.add_argument("--tracks", nargs="+")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    plt = pyplot()
    if args.part == "mechanism":
        return mechanism(args.tracks, args.out, plt)
    budgets([(args.main, "Up to 3 relocations"), (args.deep, "Difficult scenes, up to 5"), (args.ceiling, "Arm ceiling on, up to 3")], args.out, plt,
            "solved_planned", "Planned tests: pairs solved against CPU time")
    budgets([(args.fair_main, "Up to 3 relocations"), (args.fair_deep, "Difficult scenes, up to 5")], args.out, plt, "solved_against_cpu",
            "Pairs solved against CPU time, against the strongest baseline")
    by_height(args.fair_main, args.out, plt, "by_height_main", "Up to three relocations: recovery and planning time by shelf height", [UNKNOWN])
    by_height(args.fair_deep, args.out, plt, "by_height_deep", "Difficult scenes, up to five relocations: recovery and planning time by shelf height", [UNKNOWN])
    by_difficulty([(args.fair_main, "Up to 3 relocations"), (args.fair_deep, "Difficult scenes, up to 5")], args.out, plt)
    guidance_study(args.low, args.out, plt, "guidance_planned", "The guides with contact also check free moves. ")
    guidance_study(args.clean_low, args.out, plt, note="No guide checks free moves. ")


if __name__ == "__main__":
    main()
