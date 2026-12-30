"""Figures of ``p1b-guidance-v1``, from its tables only.

    python -m vheight.p1b.guidance_figures --tables DIR --out DIR
    python -m vheight.p1b.guidance_figures --example ROWS.jsonl --looks ATLAS.jsonl ... --roots DIR --out DIR      one pair, private input
"""

import argparse
import csv
import json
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
    finish(fig, plt, out, "by_sets", "The gain is largest where the height changes which objects have to leave", ["Groups from geometry alone: smallest sets of objects that have to leave, at 0.55 m and at the true height. Numbers: pairs."], lines, False)


def pick_example(looks, pairs):
    """The pair to draw, by a rule: other smallest sets, both of at most three objects and unique; true height solves, then the largest
    gain in relocations of JDT8 over JDN8 (no plan counts as nine), then fewest relocations, then the name."""
    from .final_result import best
    from .guidance_result import own
    found = []
    for x in looks:
        for h, v in zip(x["at"], x["looks"]):
            true, usual, r = v[own(x)], x["nominal"][own(x)], pairs.get((x["scene"], h))
            if r and len(true["sets"]) == len(usual["sets"]) == 1 and true["sets"] != usual["sets"] and max(true["needed"], usual["needed"]) <= 3 and best(r["JDT8"]) is not None:
                found.append((-(9 if best(r["JDN8"]) is None else best(r["JDN8"])) + best(r["JDT8"]), best(r["JDT8"]), x["scene"], h, true["sets"][0], usual["sets"][0], best(r["JDN8"])))
    return min(found) if found else None


def example(found, root, out, plt):
    from ..hp.planar import PITCH, SIDE
    _, k, _, h, true, usual, other = found
    where = {o: tuple(c) for o, c in root["initial_cells"].items()}
    names, shape = sorted(o for o in where if o != "t0"), {o["id"]: (o["shape"], o["size"] / PITCH) for o in root["objects"]}
    fig, axes = plt.subplots(1, 2, figsize=(8.2, 5.0))
    fig.subplots_adjust(left=.03, right=.97, top=.80, bottom=.13, wspace=.1)
    lines = []
    for axis, mask, title in zip(axes, (usual, true), ("Shelf at 0.55 m", f"The same shelf at {h:.2f} m")):
        axis.set_axis_off(), axis.set_aspect("equal")
        for i in range(SIDE + 1):
            axis.plot([-.5, SIDE - .5], [i - .5] * 2, color=GRID, lw=.8, zorder=0)
            axis.plot([i - .5] * 2, [-.5, SIDE - .5], color=GRID, lw=.8, zorder=0)
        for o, (r, c) in where.items():
            leaves = o != "t0" and mask >> names.index(o) & 1
            kind, size = shape[o]
            style = {"fc": "#257de0" if o == "t0" else "#f47230" if leaves else "#cfcfcf", "ec": "white", "lw": .8, "zorder": 2}
            axis.add_patch(plt.Circle((c, r), size, **style) if kind != "box" else plt.Rectangle((c - size, r - size), 2 * size, 2 * size, **style))
            lines.append({"shelf_m": .55 if mask is usual else h, "object": o, "row": r, "column": c, "has_to_leave": int(leaves)})
        axis.add_patch(plt.Circle(root["goal"][::-1], shape["t0"][1], fc="none", ec="#257de0", lw=1.4, ls=(0, (3, 2)), zorder=3))
        axis.set_xlim(SIDE - .4, -.6), axis.set_ylim(-.6, SIDE - .4)
        axis.set_title(f"{title}: {bin(mask).count('1')} must leave", fontsize=10)
    plan = lambda n: "no plan in time" if n is None else f"{n} relocation{'s' * (n != 1)}"
    finish(fig, plt, out, "same_layout", "One layout, two heights: other objects are in the way", [f"From above, robot below. Blue: target and its goal. Orange: smallest set that has to leave, for the sampled motions.",
           f"Executed at {h:.2f} m: search with the left picture: {plan(other)}. Search with the right picture: {plan(k)}."], lines, False)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    for name in ("tables", "example", "roots"):
        ap.add_argument("--" + name, type=Path)
    ap.add_argument("--looks", nargs="*", default=[])
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    plt = pyplot()
    if a.example:
        from .final_result import load
        found = pick_example([json.loads(line) for f in a.looks for line in open(f)], load([a.example]))
        if found:
            example(found, json.loads((a.roots / f"{found[2]}.json").read_text()), a.out, plt)
        return
    over_time(a.tables, a.out, plt)
    if (a.tables / "misled.csv").exists():
        by_sets(a.tables, a.out, plt)


if __name__ == "__main__":
    main()
