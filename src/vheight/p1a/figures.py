"""Figures of `p1a-cheap-v1`, from its public tables.

    python -m vheight.p1a.figures --tables DIR --out DIR
"""

import argparse
from pathlib import Path

from ..hp.figures import GRID, INK, UNKNOWN, finish, legend, pyplot
from ..hp.figures2 import read

FULL = 93.72
PARTS = (("never solved", "Pairs without a plan", "#8a8a8a"), ("failed", "Candidates that failed", "#f47230"),
         ("choose", "Setting up and choosing", "#257de0"), ("good", "The candidate that worked, and its replay", "#00b894"))


def value(tables, out, plt):
    rows = [r for r in read(tables / "value_of_order.csv") if r["method"] == "M7X"]
    kept = []
    for r in rows:
        n, solved = int(r["pairs"]), int(r["solved"]) / int(r["pairs"])
        kept.append({"scenes": {"wide": "Ordinary", "hard": "Crowded"}[r["track"]], "pairs": n, "never solved": round(FULL * (1 - solved), 2), "failed": round(solved * float(r["failed_s"]), 2),
                     "choose": round(solved * float(r["between_tries_s"]), 2), "good": round(solved * (float(r["worked_s"]) + float(r["replay_s"])), 2)})
    fig, axis = plt.subplots(figsize=(9, 3.4))
    fig.subplots_adjust(left=.14, right=.97, top=.70, bottom=.27)
    for y, r in enumerate(kept):
        left = 0
        for key, label, colour in PARTS:
            axis.barh(y, r[key], .5, left=left, color=colour, edgecolor="white", lw=1.5, label=label if not y else None)
            if r[key] > .5:
                axis.text(left + r[key] / 2, y + .34, f"{r[key]:.1f}", ha="center", va="center", fontsize=9, color=INK)
            left += r[key]
    axis.set_yticks(range(len(kept)), [f"{r['scenes']}\nn = {r['pairs']}" for r in kept])
    axis.set_ylim(-.45, 1.6)
    axis.grid(axis="x", color=GRID, lw=.8)
    axis.set_xlabel("Mean CPU time per pair (s)")
    legend(fig, axis)
    finish(fig, plt, out, "value_of_order", "M7X: where it finds a plan, a better order of candidates could save only the orange part",
           ["A pair without a plan counts 93.72 s. " + UNKNOWN], kept, False)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tables", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    value(a.tables, a.out, pyplot())


if __name__ == "__main__":
    main()
