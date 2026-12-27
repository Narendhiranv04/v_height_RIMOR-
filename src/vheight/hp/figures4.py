"""Figures of `rimor-hp-v4`, drawn only from its public tables. Every figure has its numbers beside it as CSV.

    python -m vheight.hp.figures4 --tables DIR --out DIR

``DIR`` holds one folder per track (``hard``, ``wide5``, ``low``, ``mechanism``, ...), written by ``metrics4`` and ``mechanism report``.
"""

import argparse
from pathlib import Path

from . import figures3
from .figures import AXIS, GRID, INK, UNKNOWN, finish, legend, pyplot
from .figures2 import percent, read

STYLE = {"M7S": ("M7S, search over blocking sets", "#257de0", "o"), "M6G": ("M6G, old search, same kernel", "#e8641c", "s"),
         "M6V": ("M6V, old search, tuned", "#a13d9e", "D")}
RIMOR = {"R4": ("R4, RIMOR extended to the height", "#009e7a", "o"), "M7X": ("M7X, geometry alone", "#257de0", "s"),
         "R2t": ("R2t, RIMOR behind a geometric filter", "#a13d9e", "D"), "R0": ("R0, RIMOR as frozen", "#e8641c", "^")}
FIRST = {"R0": "RIMOR as frozen", "R0b": "retrained, no height", "R0s": "retrained, height as a number", "R0h": "retrained, height and maps",
         "R1t": "geometry checks its candidates", "R2t": "geometry before the networks", "R4": "extension R4", "R4h": "R4, networks of R0h",
         "M7X": "geometry alone", "R4n": "R4, geometry of 0.55 m", "R4u": "R4, geometry of the true height"}
number = lambda v: None if v in ("", None) else float(v)


def savings(tables, out, plt):
    """Every scene of the primary comparison, sorted by what the new search saves."""
    rows = [r for r in read(tables / "hard" / "scenes.csv") if (r["new"], r["old"]) == ("M7S", "M6G")]
    values = [float(r["saving_s"]) for r in rows]
    fig, axis = plt.subplots(figsize=(10, 4.2))
    fig.subplots_adjust(left=.07, right=.98, top=.84, bottom=.2)
    axis.bar(range(1, len(rows) + 1), values, .82, color=["#257de0" if v > 0 else "#e8641c" for v in values])
    axis.axhline(0, color=AXIS, lw=1)
    axis.set_xlim(0, len(rows) + 1)
    axis.grid(axis="y", color=GRID, lw=.8)
    axis.set_xlabel(f"Scenes, sorted ({len(rows)})")
    axis.set_ylabel("Saved CPU time per solve (s)")
    faster, slower = sum(v > 0 for v in values), sum(v < 0 for v in values)
    axis.text(.99, .95, f"new search faster: {faster} scenes\nold search faster: {slower} scenes", transform=axis.transAxes, ha="right", va="top", fontsize=9, color=INK)
    finish(fig, plt, out, "savings_by_scene", "Crowded scenes: what the new search saves in each scene (M7S against M6G)",
           ["Mean over the heights of a scene. A pair without a plan counts 93.72 s. " + UNKNOWN], rows, False)


def relocations(tables, out, plt):
    panels = [(tables / "moves_wide" / "relocations.csv", "Ordinary scenes"), (tables / "moves_hard" / "relocations.csv", "Crowded scenes")]
    fig, axes = plt.subplots(1, 2, figsize=(9, 4.4), sharey=True)
    fig.subplots_adjust(left=.08, right=.98, top=.76, bottom=.2, wspace=.08)
    kept = []
    for axis, (path, title) in zip(axes, panels):
        rows = [r for r in read(path) if r["group"] == "all"]
        kept += [{"panel": title, **r} for r in rows]
        for k, r in enumerate(sorted(rows, key=lambda r: list(STYLE).index(r["method"]))):
            label, colour, marker = STYLE[r["method"]]
            share = [int(r[f"solved_{n}"]) / int(r["pairs"]) for n in (3, 5)]
            axis.plot([.03 * k, 1 + .03 * k], share, color=colour, marker=marker, ms=8, mec="white", mew=1.2, lw=2, label=label)
        axis.set_xlim(-.3, 1.3)
        axis.set_xticks([0, 1], ["up to 3\nrelocations", "up to 5\nrelocations"])
        axis.set_title(f"{title}, n = {rows[0]['pairs']}")
        axis.grid(axis="y", color=GRID, lw=.8)
    percent(axes[0])
    axes[0].set_ylabel("Pairs solved within 93.72 CPU s")
    legend(fig, axes[0])
    finish(fig, plt, out, "relocations", "What a fourth and fifth relocation add, same scenes and heights", [UNKNOWN], kept, False)


def low_shelves(tables, out, plt):
    """Direct saving and interaction, and the saving by whether the blocking sets of 0.55 m are right."""
    effects = [r for r in read(tables / "low" / "effects.csv") if r["measure"] == "capped s" and r["group"] == "all"]
    names = {"contact at the true height: D - B": "Add contact with\nobjects", "height with contact: D - C": "True height, not\n0.55 m",
             "interaction: (B - D) - (A - C)": "Interaction"}
    first = [(names[r["effect"]], -float(r["value"]), -float(r["high95"]), -float(r["low95"])) if "interaction" not in r["effect"] else
             (names[r["effect"]], float(r["value"]), float(r["low95"]), float(r["high95"])) for r in effects if r["effect"] in names]
    change = read(tables / "low" / "by_change.csv")
    label = {"right": "Sets of 0.55 m\nare right", "too large": "Sets of 0.55 m\nare too large", "wrong: frees the target no more": "Sets of 0.55 m\nno longer free it"}
    second = [(f"{label[r['sets_of_0.55_m']]}\nn = {r['pairs']}", float(r["C_minus_D_s"]), number(r["low95"]), number(r["high95"])) for r in change if r["sets_of_0.55_m"] in label]
    fig, axes = plt.subplots(1, 2, figsize=(10.4, 4.6))
    fig.subplots_adjust(left=.07, right=.98, top=.82, bottom=.27, wspace=.2)
    for axis, part, colour, title in ((axes[0], first, "#009e7a", "Seconds saved per solve"), (axes[1], second, "#257de0", "Seconds saved by the true height (C - D)")):
        for k, (_, v, low, high) in enumerate(part):
            if low is not None:
                axis.vlines(k, low, high, color=colour, lw=2)
            axis.plot([k], [v], "o", color=colour, ms=9, mec="white", mew=1.2)
            axis.text(k + .08, v, f"{v:.1f}", va="center", ha="left", fontsize=9, color=INK)
        axis.axhline(0, color=AXIS, lw=1)
        axis.set_xlim(-.5, len(part) - .3)
        axis.set_xticks(range(len(part)), [p[0] for p in part])
        axis.grid(axis="y", color=GRID, lw=.8)
        axis.set_title(title)
    finish(fig, plt, out, "low_shelves", "Shelves below 0.47 m: what the guidance gains from contact and from the true height",
           ["Mean capped CPU time to the first verified plan. Bars: 95%, scenes resampled. Right: groups from geometry alone, formed without any solve.", UNKNOWN],
           [{"panel": 1, "what": a.replace("\n", " "), "seconds": b, "low95": c, "high95": d} for a, b, c, d in first] +
           [{"panel": 2, "what": a.replace("\n", " "), "seconds": b, "low95": c, "high95": d} for a, b, c, d in second], False)


def transfer(tables, out, plt):
    """What becomes of a plan three centimetres higher or lower."""
    rows = [r for r in read(tables / "mechanism" / "transfer.csv") if r["plan_from"] in ("low", "high") and r["plan_from"] != r["tried_at"]]
    groups = [g for g in ("more objects above", "fewer objects above", "still") if any(r["windows"] == g for r in rows)]
    title = {"more objects above": "The smallest blocking\nset grows upward", "fewer objects above": "The smallest blocking\nset shrinks upward", "still": "No change\n(matched windows)"}
    fig, axis = plt.subplots(figsize=(8.6, 4.4))
    fig.subplots_adjust(left=.09, right=.98, top=.76, bottom=.2)
    for k, (source, label, colour) in enumerate((("low", "plan from below, tried 3 cm higher", "#257de0"), ("high", "plan from above, tried 3 cm lower", "#e8641c"))):
        for i, g in enumerate(groups):
            r = next(r for r in rows if r["windows"] == g and r["plan_from"] == source)
            share, x = int(r["works"]) / max(int(r["plans"]), 1), i + .19 * (2 * k - 1)
            axis.bar(x, share, .34, color=colour, label=None if i else label)
            axis.text(x, share + .015, f"{r['works']} of {r['plans']}", ha="center", va="bottom", fontsize=9, color=INK)
    percent(axis)
    axis.set_ylim(0, 1.1)
    axis.set_xticks(range(len(groups)), [title[g] for g in groups])
    axis.set_ylabel("Plans that still work")
    axis.grid(axis="y", color=GRID, lw=.8)
    legend(fig, axis)
    finish(fig, plt, out, "plan_transfer", "Does a plan survive a height change of 3 cm? (opened scenes)",
           ["Same objects, order and cells; motions planned anew within 20 CPU s and executed. A plan that fails is UNKNOWN there, not impossible."], rows, True)


def intervals(tables, out, plt):
    """One row per scene, one column per centimetre of shelf height: the fewest objects in the way."""
    rows = [r for r in read(tables / "intervals" / "map.csv") if r["sample"] == "new scenes"]
    scenes = {}
    for r in rows:
        scenes.setdefault(int(r["scene_number"]), []).append(r)
    size = lambda r: None if r["smallest"] == "" else int(r["smallest"])
    order = sorted(scenes.values(), key=lambda s: (sum(9 if size(r) is None else size(r) for r in s), len({r["family_piece"] for r in s})))
    fig, axis = plt.subplots(figsize=(9.4, 6))
    fig.subplots_adjust(left=.07, right=.98, top=.83, bottom=.14)
    for y, s in enumerate(order):
        for r in s:
            v = size(r)
            axis.barh(y, .01, .82, left=float(r["h"]) - .005, color="#d9d9d6" if v is None else figures3.SIZES[min(v, 5)], lw=0)
        for a, b in zip(s, s[1:]):
            if a["family_piece"] != b["family_piece"]:
                axis.vlines(float(b["h"]) - .005, y - .41, y + .41, color="white", lw=1.4)
    for v, colour in (*figures3.SIZES.items(), (None, "#d9d9d6")):
        if any(size(r) == v for r in rows):
            axis.barh(-9, 0, color=colour, label="no posture found" if v is None else f"{v}")
    axis.set_ylim(len(order) - .4, -.6)
    axis.set_yticks([])
    axis.set_ylabel(f"Scenes ({len(order)})")
    axis.set_xlim(.145, .685)
    axis.set_xlabel("Shelf height (m)")
    fig.legend(*axis.get_legend_handles_labels(), title="Fewest objects in the way of the target", loc="upper left", bbox_to_anchor=(.06, .94), ncol=7, frameon=False,
               fontsize=9, title_fontsize=9, columnspacing=1.2, handlelength=1.2, alignment="left")
    finish(fig, plt, out, "height_intervals", "Shelf height splits a scene into a few intervals",
           ["White lines: the minimal sets of blocking objects change. Straight carries of the target, found postures only, one height per cm."],
           [{k: r[k] for k in ("scene_number", "h", "smallest", "family_piece")} for r in rows], False)


def first_plans(tables, out, plt):
    """Share of queries whose first candidate works, all variants, and the control of the height."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8))
    fig.subplots_adjust(left=.21, right=.985, top=.84, bottom=.17, wspace=.72)
    kept = []
    for axis, folder, title in ((axes[0], "rimor_wide", "Ordinary scenes, all heights"), (axes[1], "rimor_low", "Same scenes, shelf below 0.47 m")):
        rows = sorted(read(tables / folder / "first_candidate.csv"), key=lambda r: list(FIRST).index(r["method"]))
        kept += [{"panel": title, **r} for r in rows]
        for k, r in enumerate(rows):
            colour = RIMOR.get(r["method"], (None, "#6b7785"))[1]
            axis.hlines(k, float(r["low95"]), float(r["high95"]), color=colour, lw=2)
            axis.plot([float(r["share"])], [k], "o", color=colour, ms=9, mec="white", mew=1.2)
            axis.text(float(r["high95"]) + .015, k, f"{float(r['share']):.0%}", va="center", ha="left", fontsize=9, color=INK)
        axis.set_yticks(range(len(rows)), [f"{FIRST[r['method']]}  ({r['method']})" for r in rows])
        axis.set_ylim(len(rows) - .5, -.5)
        axis.set_xlim(0, 1.1)
        axis.set_xticks([0, .25, .5, .75, 1], ["0%", "25%", "50%", "75%", "100%"])
        axis.grid(axis="x", color=GRID, lw=.8)
        axis.set_xlabel("Queries whose first plan works")
        axis.set_title(f"{title}, n = {rows[0]['pairs']}")
    finish(fig, plt, out, "rimor_first_plan", "Does the first plan work, without any second try?",
           ["Executed in simulation and replayed. Lines: 95%, scenes resampled."], kept, False)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tables", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    plt = pyplot()
    figures3.STYLE = STYLE
    have = lambda *names: all((args.tables / n).is_dir() for n in names)
    if have("hard", "wide5"):
        figures3.budgets([(args.tables / "wide5", "Ordinary scenes"), (args.tables / "hard", "Crowded scenes")], args.out, plt, "solved_against_cpu",
                         "Pairs solved against CPU time, up to five relocations")
        figures3.by_height(args.tables / "hard", args.out, plt, "by_height", "Crowded scenes: recovery and planning time by shelf height", [UNKNOWN])
        savings(args.tables, args.out, plt)
    if have("moves_hard", "moves_wide"):
        relocations(args.tables, args.out, plt)
    if have("low"):
        low_shelves(args.tables, args.out, plt)
    if have("rimor_wide", "rimor_hard"):
        figures3.STYLE = RIMOR
        figures3.budgets([(args.tables / "rimor_wide", "Ordinary scenes, up to 3 relocations"), (args.tables / "rimor_hard", "Crowded scenes, up to 5")], args.out, plt,
                         "rimor_solved_against_cpu", "RIMOR at a changing shelf height: pairs solved against CPU time")
    if have("rimor_wide", "rimor_low"):
        first_plans(args.tables, args.out, plt)
    if have("intervals"):
        intervals(args.tables, args.out, plt)
    if have("mechanism"):
        transfer(args.tables, args.out, plt)


if __name__ == "__main__":
    main()
