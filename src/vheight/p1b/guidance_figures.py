"""Figures of ``p1b-guidance-v1``, from its tables only.

    python -m vheight.p1b.guidance_figures --tables DIR --out DIR
"""

import argparse
import csv
from pathlib import Path

from ..hp.figures import GRID, INK, SOFT, finish, pyplot

TRUE, USUAL = "#257de0", "#f47230"                              # colour: what the search knows, in every figure of the project
PLANNERS = (("JD8", "JDT8", "JDN8"), ("JXC8", "JXT8", "JXN8"))
read = lambda path: list(csv.DictReader(path.open()))


def over_time(tables, out, plt):
    rows = read(tables / "curve.csv")
    n = read(tables / "tests.csv")[0]["pairs"]
    fig, axes = plt.subplots(1, 2, figsize=(9.4, 4.0), sharey=True)
    fig.subplots_adjust(left=.07, right=.98, top=.80, bottom=.21, wspace=.08)
    for axis, (name, *arms) in zip(axes, PLANNERS):
        for m, colour, text, down in zip(arms, (TRUE, USUAL), ("true height in the search", "0.55 m in the search"), (-1, 1)):
            x, y = zip(*((float(r["cpu_s"]), float(r["solved_pct"])) for r in rows if r["method"] == m))
            axis.step(x, y, where="post", color=colour, lw=2)
            k = next(i for i, t in enumerate(x) if t >= 46)
            axis.annotate(text, (x[k], y[k]), (0, 9 if down < 0 else -16), textcoords="offset points", ha="center", va="bottom" if down < 0 else "top", fontsize=9, color=INK)
            axis.annotate(f"{y[-1]:.0f}%", (x[-1], y[-1]), (3, 0), textcoords="offset points", va="center", fontsize=9, color=INK)
        axis.set(xlim=(0, 100), ylim=(0, 100), xlabel="CPU seconds, replay included")
        axis.set_title(f"Planner {name}", fontsize=10)
        axis.set_yticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
        axis.grid(axis="y", color=GRID, lw=.8)
    axes[0].set_ylabel("Pairs with a verified plan")
    finish(fig, plt, out, "over_time", "What the true height in the search gives", [f"{n} pairs of new scenes. Every arm executes and checks at the true height. A pair without a plan is unknown, not infeasible."], rows, False)


def by_sets(tables, out, plt):
    """Better and worse in the two groups of pairs: the picture at 0.55 m names other objects, or a common smallest set."""
    rows = [r for r in read(tables / "misled.csv") if r["heights"] == "all" and r["new"] in ("JDT8", "JXT8") and r["old"] in ("JDN8", "JXN8", "JXT8")]
    names = {("JDT8", "JDN8"): "JD8: true height\nagainst 0.55 m", ("JXT8", "JXN8"): "JXC8: true height\nagainst 0.55 m", ("JDT8", "JXT8"): "Control: JD8 against\nJXC8, both true height"}
    rows = sorted((r for r in rows if (r["new"], r["old"]) in names), key=lambda r: list(names).index((r["new"], r["old"])))
    fig, axis = plt.subplots(figsize=(8.4, 4.3))
    fig.subplots_adjust(left=.27, right=.97, top=.83, bottom=.2)
    lines, y = [], 0.
    for r in rows:
        for group, text in (("other_sets", "other objects have to leave"), ("common_set", "a common smallest set")):
            n = int(r[f"{group}_pairs"])
            up, down = (100 * int(r[f"{group}_{k}"]) / max(n, 1) for k in ("better", "worse"))
            right, left = ("#8a8a8a", "#c2c2c2") if r["old"] == "JXT8" else (TRUE, USUAL)
            axis.barh(y, up, .62, color=right)
            axis.barh(y, -down, .62, color=left)
            axis.text(up + 1, y, f"{r[f'{group}_better']}", va="center", fontsize=9, color=INK)
            axis.text(-down - 1, y, f"{r[f'{group}_worse']}", va="center", ha="right", fontsize=9, color=INK)
            axis.text(-.02, y, f"{text} ({n})", transform=axis.get_yaxis_transform(), ha="right", va="center", fontsize=8.6, color=INK)
            lines.append({"new": r["new"], "old": r["old"], "group": group, "pairs": n, "better": r[f"{group}_better"], "worse": r[f"{group}_worse"]})
            y -= .78
        axis.text(.995, y + 1.56, names[r["new"], r["old"]], transform=axis.get_yaxis_transform(), ha="right", va="center", fontsize=8.6, color=SOFT)
        y -= .5
    axis.axvline(0, color=SOFT, lw=1)
    top = max(100 * int(r[f"{g}_better"]) / max(int(r[f"{g}_pairs"]), 1) for r in rows for g in ("other_sets", "common_set"))
    axis.set(yticks=[], xlim=(-28, max(top + 26, 40)), xlabel="Share of the group, percent. Right: the first one has the better plan. Left: the second one")
    axis.grid(axis="x", color=GRID, lw=.8)
    axis.spines["left"].set_visible(False)
    finish(fig, plt, out, "by_sets", "The height matters where it changes which objects have to leave", ["Groups from geometry alone: smallest sets of objects that have to leave, at 0.55 m and at the true height. Numbers: pairs."], lines, False)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for name in ("tables", "out"):
        ap.add_argument("--" + name, type=Path, required=True)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    plt = pyplot()
    over_time(a.tables, a.out, plt)
    if (a.tables / "misled.csv").exists():
        by_sets(a.tables, a.out, plt)


if __name__ == "__main__":
    main()
