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


NAMES = (("JV8", "JV8, search over arrangements", "#257de0"), ("M7X5", "M7X5, sets then orders then cells", "#f47230"), ("RSC8", "RSC8, backwards from the target", "#00b894"), ("XV8", "XV8, M7X with more relocations", "#f2a600"),
         ("M6G5", "M6G5, older planner", "#ee7fac"))


def apart(values, gap):
    """Label heights at least ``gap`` apart, in the order of the values."""
    order, out = sorted(range(len(values)), key=lambda k: values[k]), [0.0] * len(values)
    last = -1.0
    for k in order:
        last = out[k] = max(values[k], last + gap)
    over = max(out) - 1.0
    return [v - max(over, 0) for v in out]


def solved_in_time(tables, out, plt):
    rows, n = read(tables / "curve.csv"), int(read(tables / "summary.csv")[0]["pairs"])
    x = [0.0] + [float(r["cpu_s"]) for r in rows]
    fig, axis = plt.subplots(figsize=(8.6, 4.8))
    fig.subplots_adjust(left=.09, right=.66, top=.84, bottom=.18)
    ends = [int(rows[-1][m]) / n for m, *_ in NAMES]
    for (m, label, colour), at, end in zip(NAMES, apart(ends, .055), ends):
        axis.plot(x, [0.0] + [int(r[m]) / n for r in rows], color=colour, lw=2, solid_capstyle="round", label=label)
        axis.annotate(f"{end:.0%}  {label}", (x[-1], end), (102, at), textcoords="data", va="center", fontsize=9, color=INK, annotation_clip=False, arrowprops={"arrowstyle": "-", "color": colour, "lw": 1, "relpos": (0, .5)})
    percent(axis)
    axis.set_xlim(0, 94)
    axis.set_ylim(0, 1.0)
    axis.set_xlabel("CPU seconds, replay of the plan included")
    axis.set_ylabel(f"Pairs with a verified plan (of {n})")
    axis.grid(axis="y", color=GRID, lw=.8)
    finish(fig, plt, out, "solved_in_time", "New crowded scenes: solved pairs against planning time", ["One core per run. The number in a name is the largest number of relocations allowed."], rows, False)


def height_control(tables, out, plt):
    rows = [r for r in read(tables / "summary.csv") if r["group"].startswith("height") and r["method"] in ("JVS8", "JVN8")]
    bands = list(dict.fromkeys(r["group"] for r in rows))
    fig, axis = plt.subplots(figsize=(8.6, 4.4))
    fig.subplots_adjust(left=.10, right=.97, top=.76, bottom=.21)
    for k, (m, label, colour) in enumerate((("JVS8", "searches at the true height", "#257de0"), ("JVN8", "searches at 0.55 m", "#f47230"))):
        y = [next(float(r["solved_pct"]) / 100 for r in rows if r["group"] == b and r["method"] == m) for b in bands]
        at = [i + (k - .5) * .34 for i in range(len(bands))]
        axis.bar(at, y, .32, color=colour, label=label)
        for u, v in zip(at, y):
            axis.annotate(f"{v:.0%}", (u, v), (0, 3), textcoords="offset points", ha="center", fontsize=9, color=INK)
    percent(axis)
    axis.set_ylim(0, 1.08)
    axis.set_xticks(range(len(bands)))
    axis.set_xticklabels([f"{b.removeprefix('height ')} m\n{next(r['pairs'] for r in rows if r['group'] == b)} pairs" for b in bands])
    axis.set_xlabel("Shelf height")
    axis.set_ylabel("Pairs with a verified plan")
    axis.grid(axis="y", color=GRID, lw=.8)
    axis.set_axisbelow(True)
    legend(fig, axis)
    finish(fig, plt, out, "height_control", "The same search with the geometry of the true and of a fixed height", ["Both leave grasps and postures to the executor, which always works at the true height."], rows, False)


RELAXED = (("no_detour", "straight carries only"), ("base", "grammar of M7: 5 relocations"), ("twice", "+ one object twice"), ("vacated", "+ vacated cells"), ("both", "+ both"), ("half", "+ vacated, places between cells"),
           ("six", "6 relocations, vacated"), ("six_twice", "6, vacated, one object twice"), ("seven", "7 relocations, vacated"), ("ghosts", "5, placed objects vanish (no plan)"))


def relaxed(tables, out, plt):
    rows = {r["variant"]: r for r in read(tables / "relax.csv") if r["group"] == "failed"}
    n = int(rows["base"]["pairs"])
    fig, axis = plt.subplots(figsize=(8.6, 4.9))
    fig.subplots_adjust(left=.36, right=.95, top=.80, bottom=.17)
    for k, (v, label) in enumerate(RELAXED):
        found, late = int(rows[v]["found"]), int(rows[v]["time"])
        axis.barh(-k, found, .62, color="#6a4ce2" if v == "ghosts" else "#257de0", label="a sequence exists" if v == "base" else None)
        axis.barh(-k, late, .62, left=found + .25 * bool(found), color="#b9b9b9", label="time ran out" if v == "base" else None)
        axis.annotate(str(found), (found + late, -k), (6, 0), textcoords="offset points", va="center", fontsize=9, color=INK)
    axis.set_yticks([-k for k in range(len(RELAXED))])
    axis.set_yticklabels([label for _, label in RELAXED])
    axis.set_xlim(0, n)
    axis.set_xlabel(f"Pairs that M7S had failed (of {n}, opened scenes)")
    axis.grid(axis="x", color=GRID, lw=.8)
    axis.set_axisbelow(True)
    legend(fig, axis)
    finish(fig, plt, out, "relaxed", "What keeps failed pairs from having a sequence?", ["Sampled motions only, no executor. The rest had nothing left to try among the samples."], list(rows.values()), False)


def bound_by_height(tables, out, plt):
    rows = read(tables / "atlas_by_height.csv")
    fig, axis = plt.subplots(figsize=(8.6, 4.2))
    fig.subplots_adjust(left=.10, right=.95, top=.80, bottom=.21)
    x, y = [float(r["h_m"]) for r in rows], [float(r["mean"]) for r in rows]
    axis.plot(x, y, color="#257de0", marker="o", ms=8, mec="white", mew=1.2, lw=2)
    for k in (0, len(x) // 2, len(x) - 1):
        axis.annotate(f"{y[k]:.1f}", (x[k], y[k]), (0, 9), textcoords="offset points", ha="center", fontsize=9, color=INK)
    axis.set_ylim(0, max(y) * 1.25)
    axis.set_xlabel("Shelf height (m)")
    axis.set_ylabel("Objects that have to leave (mean)")
    axis.grid(axis="y", color=GRID, lw=.8)
    axis.set_axisbelow(True)
    finish(fig, plt, out, "bound_by_height", f"The same {rows[0]['scenes']} crowded scenes at nine shelf heights",
           ["Smallest closed set among the sampled motions of three rounds. Another seed gives the same number unless the text says otherwise."], rows, False)


def plan_view(row, view, out, plt):
    """The arrangement from above before every relocation, and the last one with the way open for the target. ``row``: a verified run."""
    from ..hp.planar import PITCH, SIDE
    where, size = {n: tuple(c) for n, c in view["initial_cells"].items()}, {o["id"]: o["size"] * (2 ** .5 if o["shape"] == "box" else 1.0) for o in view["objects"]}
    first, steps, n = dict(where), [(o, tuple(c)) for o, c in row["sequence"]], len(row["sequence"]) + 1
    columns = min(n, 5)
    lines = -(-n // columns)
    fig, axes = plt.subplots(lines, columns, figsize=(8.6, 1.0 + 1.95 * lines), squeeze=False)
    fig.subplots_adjust(left=.02, right=.98, top=1 - .72 / (1.0 + 1.95 * lines), bottom=.42 / (1.0 + 1.95 * lines), wspace=.08, hspace=.22)
    for k, axis in enumerate(axes.flat):
        axis.set_axis_off()
        if k >= n:
            continue
        axis.set_xlim(SIDE - .4, -.6), axis.set_ylim(-.6, SIDE - .4)
        axis.set_aspect("equal")
        for i in range(SIDE + 1):
            axis.plot([-.5, SIDE - .5], [i - .5] * 2, color=GRID, lw=.6, zorder=0)
            axis.plot([i - .5] * 2, [-.5, SIDE - .5], color=GRID, lw=.6, zorder=0)
        moving = steps[k] if k < len(steps) else ("t0", tuple(view["goal"]))
        for o, (r, c) in where.items():
            colour = "#257de0" if o == "t0" else "#f47230" if o == moving[0] else "#8a8a8a" if where[o] != first[o] else "#cfcfcf"
            axis.add_patch(plt.Circle((c, r), size[o] / PITCH, fc=colour, ec="white", lw=.8, zorder=2))
        (r0, c0), (r1, c1) = where[moving[0]], moving[1]
        axis.add_patch(plt.Circle((c1, r1), size[moving[0]] / PITCH, fc="none", ec=INK, lw=1, ls=(0, (2, 2)), zorder=3))
        axis.annotate("", (c1, r1), (c0, r0), arrowprops={"arrowstyle": "->", "color": INK, "lw": 1.2}, zorder=4)
        axis.set_title("target" if k == n - 1 else f"{k + 1}" + (" to a vacated cell" if moving[1] in first.values() else ""), fontsize=9, color=INK, pad=2)
        if k < len(steps):
            where[moving[0]] = moving[1]
    finish(fig, plt, out, "plan_view", f"A verified plan with {len(steps)} relocations, shelf at {row['h']:.2f} m",
           ["From above, robot below. Blue: target. Orange: moves next. Dark grey: was moved. Arrows show start and end, not the path."],
           [{"step": k + 1, "object": o, "row": c[0], "column": c[1]} for k, (o, c) in enumerate(steps)], False)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tables", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--plan", type=Path, nargs=2, help="a row (JSON) and its scene: private inputs, the figure shows no names")
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    plt = pyplot()
    if a.plan:
        import json
        from ..hv.bank import query_view
        plan_view(json.loads(a.plan[0].read_text()), query_view(json.loads(a.plan[1].read_text())), a.out, plt)
    for name, draw in (("trajectory_by_offset", offsets), ("curve", solved_in_time), ("curve", height_control), ("relax", relaxed), ("atlas_by_height", bound_by_height)):
        if (a.tables / f"{name}.csv").exists():
            draw(a.tables, a.out, plt)


if __name__ == "__main__":
    main()
