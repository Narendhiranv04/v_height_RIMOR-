"""Figures of ``p1b-resolution-v1``, from its tables only.

    python -m vheight.p1b.resolution_figures --tables DIR --out DIR
    python -m vheight.p1b.resolution_figures --example EXAMPLE.json --roots DIR --name NAME --out DIR      one layout, private input
"""

import argparse
import csv
import json
from pathlib import Path

from ..hp.figures import GRID, INK, SOFT, finish, pyplot

EXACT, FIVE, FIXED = "#257de0", "#1baf7a", "#f47230"             # what the search knows: true height and 0.55 m as in every figure of the project
LONGER, NONE_ = "#f6b38f", "#b8430f"                             # one hue, darker = worse
SHORT = {"fixed": "0.55 m for every shelf", "three": "3 levels", "five": "5 levels", "nine": "9 levels"}
read = lambda path: list(csv.DictReader(path.open()))
num = lambda r, k: float(r[k])


def quality(tables, out, plt):
    """Loss against the exact height with 95% limits, for quality and for solved scenes."""
    rows = read(tables / "primary_and_conditions.csv")
    names = {f"{k} against exact, scenes with all conditions": v for k, v in SHORT.items()}
    rows = [r for r in rows if r["contrast"] in names or "PRIMARY" in r["contrast"]]
    rows.sort(key=lambda r: ("PRIMARY" in r["contrast"], -num(r, "mean_error_cm")))
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 3.9), sharey=True)
    fig.subplots_adjust(left=.27, right=.985, top=.78, bottom=.27, wspace=.07)
    lines = []
    for axis, key, title, margin in zip(axes, ("loss", "solved_loss"), ("Better plan, or a plan at all", "Solved scenes only"), (5, 2.5)):
        for y, r in enumerate(rows[::-1]):
            main = "PRIMARY" in r["contrast"]
            axis.plot([num(r, f"{key}_low"), num(r, f"{key}_high")], [y, y], color=EXACT if main else "#8a8a8a", lw=2.4 if main else 1.8, solid_capstyle="round")
            axis.plot(num(r, f"{key}_points"), y, "o", ms=9 if main else 7.5, color=EXACT if main else "#8a8a8a", mec="white", mew=1.4)
            if axis is axes[0]:
                axis.text(-.02, y, f"{'5 levels, all scenes' if main else names[r['contrast']]}\n{num(r, 'mean_error_cm'):.1f} cm off, {r['scenes']} scenes", transform=axis.get_yaxis_transform(), ha="right", va="center", fontsize=8.6, color=INK, weight="bold" if main else "normal", linespacing=1.25)
            lines.append({"contrast": r["contrast"], "measure": key, "scenes": r["scenes"], "points": r[f"{key}_points"], "low": r[f"{key}_low"], "high": r[f"{key}_high"], "margin": margin})
        axis.axvline(0, color=SOFT, lw=1)
        axis.axvline(margin, color=INK, lw=1, ls=(0, (4, 3)))
        axis.annotate(f"margin {margin:g}", (margin, len(rows) - .5), (3, -1), textcoords="offset points", fontsize=8, color=INK, va="top")
        axis.set_title(title, fontsize=10)
        axis.set(yticks=[], ylim=(-.6, len(rows) - .4), xlabel="Scenes lost minus won, percentage points")
        axis.grid(axis="x", color=GRID, lw=.8)
        axis.spines["left"].set_visible(False)
    finish(fig, plt, out, "quality", "What a coarser height costs", ["Against the search with the exact height, same scene. Lines: two-sided 95% limits (score method). The decision uses one-sided limits and only the blue row.", "Every plan is executed and checked at the exact height."], lines, False)


def over_time(tables, out, plt):
    """Left: scenes with a plan. Right: net loss, with the best plan found so far."""
    curve, times = read(tables / "curve.csv"), read(tables / "over_time.csv")
    fig, (a, b) = plt.subplots(1, 2, figsize=(9.8, 4.1))
    fig.subplots_adjust(left=.065, right=.98, top=.80, bottom=.22, wspace=.36)
    ends = []
    for name, colour, text in (("exact", EXACT, "exact"), ("five", FIVE, "5 levels"), ("fixed", FIXED, "0.55 m")):
        x, y = zip(*((num(r, "cpu_s"), num(r, "solved_pct")) for r in curve if r["condition"] == name))
        a.step(x, y, where="post", color=colour, lw=2, label=text)
        ends.append((y[-1], text))
    ends.sort()
    for i in range(1, len(ends)):
        ends[i] = (max(ends[i][0], ends[i - 1][0] + 5.5), ends[i][1])
    value = {t: [num(r, "solved_pct") for r in curve if r["condition"] == n][-1] for n, t in (("exact", "exact"), ("five", "5 levels"), ("fixed", "0.55 m"))}
    for y, text in ends:
        a.annotate(f"{text} {value[text]:.0f}%", (94, y), (3, 0), textcoords="offset points", va="center", fontsize=8.6, color=INK, annotation_clip=False)
    a.set(xlim=(0, 94), ylim=(0, 103), xlabel="CPU seconds, checks included", ylabel="Scenes with a verified plan")
    a.set_yticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
    a.set_title("Solved so far, scenes with all conditions", fontsize=10)
    lines = [{"panel": "solved_pct", "condition": r["condition"], "cpu_s": r["cpu_s"], "value": r["solved_pct"], "low": "", "high": ""} for r in curve]
    for k, (name, colour, text) in enumerate((("fixed", FIXED, "0.55 m"), ("five, all scenes", FIVE, "5 levels, all scenes"))):
        some = [r for r in times if r["condition"] == name]
        x = [num(r, "by_s") + 1.2 * (k - .5) for r in some]
        for u, r in zip(x, some):
            b.plot([u, u], [num(r, "loss_low"), num(r, "loss_high")], color=colour, lw=1.6)
            lines.append({"panel": "net loss", "condition": name, "cpu_s": r["by_s"], "value": r["loss_points"], "low": r["loss_low"], "high": r["loss_high"]})
        b.plot(x, [num(r, "loss_points") for r in some], "o-", color=colour, lw=2, ms=7.5, mec="white", mew=1.3, label=text)
    b.axhline(0, color=SOFT, lw=1)
    b.set(xlim=(4, 99), xlabel="CPU seconds, checks included", ylabel="Lost minus won, points")
    b.set_title("Net loss against the exact height", fontsize=10)
    b.legend(frameon=False, fontsize=8.6, loc="best")
    for axis in (a, b):
        axis.grid(axis="y", color=GRID, lw=.8)
    finish(fig, plt, out, "over_time", "How the difference develops with time", ["Best verified plan at each time. A scene without a plan is unknown, not infeasible. Right: two-sided 95% limits."], lines, False)


def errors(tables, out, plt):
    """Left: net loss against the size of the height error, all runs. Right: five levels band by band, and the mirrored error."""
    rows = [r for r in read(tables / "by_error.csv") if r["sign"] == "both"]
    fig, (a, b) = plt.subplots(1, 2, figsize=(10.2, 4.0))
    fig.subplots_adjust(left=.07, right=.985, top=.80, bottom=.25, wspace=.66)
    lines = []
    for r in rows:
        x = num(r, "mean_error_cm")
        a.plot([x, x], [num(r, "low"), num(r, "high")], color=EXACT, lw=2)
        a.plot(x, num(r, "loss_points"), "o", ms=8.5, color=EXACT, mec="white", mew=1.4)
        a.annotate(f"{num(r, 'loss_points'):+.0f}", (x, num(r, "high")), (0, 4), textcoords="offset points", ha="center", va="bottom", fontsize=8.6, color=INK)
        lines.append({"panel": "size of the error", "group": f"{r['error_cm_above']} to {r['error_cm_up_to']} cm", "scenes": r["scenes"], "points": r["loss_points"], "low": r["low"], "high": r["high"]})
    a.axhline(0, color=SOFT, lw=1)
    a.set(xlim=(0, max(num(r, "mean_error_cm") for r in rows) + 4), xlabel="Error of the height, cm (mean of the group)", ylabel="Lost minus won, points")
    a.margins(y=.12)
    a.set_title("By size of the error, all wrong heights", fontsize=10)
    a.grid(axis="y", color=GRID, lw=.8)
    bands = {"low shelf": "0.15 to 0.30 m", "reference shelf": "0.30 to 0.47 m", "nominal shelf": "0.47 to 0.63 m", "high shelf": "0.63 to 0.68 m, assumed above"}
    some = [(bands[r["group"]], r, EXACT) for k in bands for r in read(tables / "by_group.csv") if r["condition"] == "five" and r["group"] == k]
    if (tables / "mirror.csv").exists():
        some += [("same shelves, assumed below\n(added later)", r, "#8a8a8a") for r in read(tables / "mirror.csv") if "below the shelf" in r["group"]]
    for y, (text, r, colour) in enumerate(some[::-1]):
        b.plot([num(r, "loss_low"), num(r, "loss_high")], [y, y], color=colour, lw=2)
        b.plot(num(r, "loss_points"), y, "o", ms=8.5, color=colour, mec="white", mew=1.4)
        b.text(-.02, y, text, transform=b.get_yaxis_transform(), ha="right", va="center", fontsize=8.8, color=INK)
        b.annotate(f"{r['exact_better']} : {r['assumed_better']}", (num(r, "loss_high"), y), (6, 0), textcoords="offset points", va="center", fontsize=8.6, color=INK)
        lines.append({"panel": "five levels by height", "group": text.replace("\n", " "), "scenes": r["scenes"], "points": r["loss_points"], "low": r["loss_low"], "high": r["loss_high"]})
    b.axvline(0, color=SOFT, lw=1)
    b.set(yticks=[], ylim=(-.6, len(some) - .4), xlabel="Lost minus won, points")
    b.set_xlim(b.get_xlim()[0], b.get_xlim()[1] + 6)
    b.set_title("Five levels, by real height of the shelf", fontsize=10)
    b.grid(axis="x", color=GRID, lw=.8)
    b.spines["left"].set_visible(False)
    finish(fig, plt, out, "errors", "The loss depends on the size of the error and on where the shelf is", ["Left: runs of all coarse conditions and of ± 8 cm, whole scenes drawn again for the 95% limits. Groups hold different scenes and heights: a description, not a curve of one scene.", "Right: 64 scenes per line, scenes lost : won beside the limits."], lines, False)


def both(tables, out, plt):
    """How the runs with a wrong picture ended against the exact one, for the two kinds of error."""
    rows = [r for r in read(tables / "both_errors_one_by_one.csv") if r["group"] in ("triple", "crossed") and num(r, "by_s") > 90]
    names = {("triple", "careful"): "assumed too high", ("triple", "bold"): "assumed too low", ("crossed", "careful"): "assumed too low", ("crossed", "bold"): "assumed too high"}
    fig, axis = plt.subplots(figsize=(8.8, 4.1))
    fig.subplots_adjust(left=.3, right=.97, top=.76, bottom=.2)
    y, lines, seen = 0., [], set()
    for group in ("triple", "crossed"):
        some = [r for r in rows if r["group"] == group]
        if not some:
            continue
        axis.text(-.44, y + .62, "Set grows with the height: both errors at one real height" if group == "triple" else "Set shrinks with the height: direction and sign swapped", transform=axis.get_yaxis_transform(), fontsize=8.8, color=SOFT, va="center")
        for r in some:
            n, longer, lost = int(r["runs"]), int(r["longer_plans"]), int(r["exact_better"])
            parts = (("better than exact", int(r["exact_worse"]), EXACT), ("same number, or both none", n - lost - int(r["exact_worse"]), "#d5d5d5"), ("longer plan", longer, LONGER), ("no plan, exact has one", lost - longer, NONE_))
            left = 0.
            for text, k, colour in parts:
                axis.barh(y, 100 * k / n, .62, left=left, color=colour, edgecolor="white", lw=1.6, label=None if text in seen else text)
                seen.add(text)
                if k:
                    axis.text(left + 50 * k / n, y, k, ha="center", va="center", fontsize=8.8, color="white" if colour in (NONE_, EXACT) else INK)
                left += 100 * k / n
                lines.append({"group": group, "error": r["error"], "runs": n, "outcome": text, "count": k})
            axis.text(-.02, y, f"too {r['error']}, {names[group, r['error']]}", transform=axis.get_yaxis_transform(), ha="right", va="center", fontsize=9, color=INK)
            y -= .85
        y -= .75
    axis.set(yticks=[], xlim=(0, 100), ylim=(y + .9, 1.0), xlabel="Runs, percent")
    axis.spines["left"].set_visible(False)
    fig.legend(*axis.get_legend_handles_labels(), loc="upper left", bbox_to_anchor=(.005, .915), ncol=4, frameon=False, fontsize=8.8, handlelength=1.2, columnspacing=1.5)
    finish(fig, plt, out, "both_errors", "A picture that is too careful and one that is too bold", ["Against the search with the exact height, same scene, real height and seed. Too careful: more objects seem to have to leave. Too bold: fewer."], lines, False)


def example(x, root, out, name, plt):
    """``x``: {title, notes, maps: [{title, objects: [ids that have to leave], below}]}, one layout seen from above for several heights."""
    from ..hp.planar import PITCH, SIDE
    where, shape = {o: tuple(c) for o, c in root["initial_cells"].items()}, {o["id"]: (o["shape"], o["size"] / PITCH) for o in root["objects"]}
    fig, axes = plt.subplots(1, len(x["maps"]), figsize=(3.5 * len(x["maps"]), 4.75))
    fig.subplots_adjust(left=.02, right=.98, top=.83, bottom=.19, wspace=.08)
    lines = []
    for axis, m in zip(axes, x["maps"]):
        axis.set_axis_off(), axis.set_aspect("equal")
        for i in range(SIDE + 1):
            axis.plot([-.5, SIDE - .5], [i - .5] * 2, color=GRID, lw=.8, zorder=0)
            axis.plot([i - .5] * 2, [-.5, SIDE - .5], color=GRID, lw=.8, zorder=0)
        for i, (o, (r, c)) in enumerate(sorted(where.items())):
            kind, size = shape[o]
            style = {"fc": EXACT if o == "t0" else FIXED if o in m["objects"] else "#cfcfcf", "ec": "white", "lw": .8, "zorder": 2}
            axis.add_patch(plt.Circle((c, r), size, **style) if kind != "box" else plt.Rectangle((c - size, r - size), 2 * size, 2 * size, **style))
            lines.append({"map": m["title"], "object": "target" if o == "t0" else f"object {i}", "row": r, "column": c, "has_to_leave": int(o in m["objects"])})
        axis.add_patch(plt.Circle(root["goal"][::-1], shape["t0"][1], fc="none", ec=EXACT, lw=1.4, ls=(0, (3, 2)), zorder=3))
        axis.set_xlim(SIDE - .4, -.6), axis.set_ylim(-.6, SIDE - .4)
        axis.set_title(m["title"], fontsize=9.6)
        axis.text(.5, -.03, m["below"], transform=axis.transAxes, ha="center", va="top", fontsize=9, color=INK, linespacing=1.35)
    finish(fig, plt, out, name, x["title"], x["notes"], lines, False)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    for name in ("tables", "example", "roots"):
        ap.add_argument("--" + name, type=Path)
    ap.add_argument("--name", default="example")
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    plt = pyplot()
    if a.example:
        x = json.loads(a.example.read_text())
        example(x, json.loads((a.roots / f"{x['scene']}.json").read_text()), a.out, a.name, plt)
        return
    quality(a.tables, a.out, plt), over_time(a.tables, a.out, plt), errors(a.tables, a.out, plt)
    if (a.tables / "both_errors_one_by_one.csv").exists():
        both(a.tables, a.out, plt)


if __name__ == "__main__":
    main()
