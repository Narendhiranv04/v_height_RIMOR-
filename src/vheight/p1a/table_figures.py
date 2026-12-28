"""Figure of `p1a-table-v1` from its public tables.

    python -m vheight.p1a.table_figures --tables DIR --out DIR
"""

import argparse
from pathlib import Path

from ..hp.figures import GRID, INK, finish, pyplot
from ..hp.figures2 import read

PANELS = (("layout upstream", "RIMOR's own generator"), ("layout random", "random, up to 8 others"), ("layout dense", "crowded, 9 to 12 others"))
ARMS = (("TA", "RIMOR", "#257de0"), ("TB", "RIMOR + table at the height", "#257de0"), ("TN", "RIMOR + table at 0.55 m", "#257de0"), ("TM", "RIMOR's scores + table,\ntable's destinations", "#257de0"),
        ("TD", "table's scores,\nRIMOR's destinations", "#00b894"), ("TG", "table alone", "#00b894"), ("M7X", "geometry online", "#f47230"))


def first_plans(tables, out, plt):
    rows = {(r["group"], r["arm"]): r for r in read(tables / "arms.csv")}
    fig, axes = plt.subplots(1, 3, figsize=(8.6, 4.6), sharey=True)
    fig.subplots_adjust(left=.25, right=.97, top=.80, bottom=.17, wspace=.12)
    for axis, (group, title) in zip(axes, PANELS):
        for k, (arm, _, colour) in enumerate(ARMS):
            v = float(rows[group, arm]["first_pct"]) / 100
            axis.barh(-k, v, .62, color=colour)
            axis.annotate(f"{v:.0%}", (v, -k), (4, 0), textcoords="offset points", va="center", fontsize=9, color=INK)
        axis.set_xlim(0, 1.18)
        axis.set_xticks([0, .5, 1], ["0%", "50%", "100%"])
        axis.set_title(f"{title}\n{rows[group, 'TA']['pairs']} pairs", fontsize=9.5, color=INK, loc="left")
        axis.grid(axis="x", color=GRID, lw=.8)
        axis.set_axisbelow(True)
    axes[0].set_yticks([-k for k in range(len(ARMS))], [label for _, label, _ in ARMS])
    finish(fig, plt, out, "first_plans", "The first proposed plan works", ["Blue: RIMOR's scores take part. Green: no learned score. Orange: motions computed during the search. Opened scenes."],
           [rows[g, a] for g, _ in PANELS for a, *_ in ARMS], False)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tables", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    first_plans(a.tables, a.out, pyplot())


if __name__ == "__main__":
    main()
