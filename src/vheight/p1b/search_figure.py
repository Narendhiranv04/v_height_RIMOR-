"""Diagram of the search of JD8 as it is in the code: what is one state, where histories are merged, where the height is read.

    python -m vheight.p1b.search_figure --out docs/p1b/figures
"""

import argparse
from pathlib import Path

from ..hp.figures import INK, SOFT, pyplot

SEARCH, EXECUTOR, MERGE = "#257de0", "#00917a", "#f47230"
BOXES = {                                                                     # name: (x, y, width, height, colour, title, lines)
    "start": (.2, 5.6, 3.1, 1.0, SEARCH, "Scene, height h, budget", ("new IK starts at h in every round", "most = 8 relocations")),
    "ways": (.2, 3.8, 3.1, 1.25, SEARCH, "Ways of the target", ("straight, and around the smallest", "sets of objects that open the plane;", "clearance of the arm to every cell")),
    "pop": (4.1, 5.6, 3.5, 1.0, SEARCH, "Take the best step (o to cell c)", ("key = moves made + κ(arrangement)", "steps that were put off come last")),
    "merge": (4.1, 3.9, 3.5, 1.2, MERGE, "Arrangement reached before?", ("by a path as short: dropped (M1)", "refused there before: closed for the", "round, for every order (M2, M3)")),
    "step": (4.1, 2.35, 3.5, 1.0, SEARCH, "Arm motion for the step", ("put off: first ask for a way around what", "still has to go; none: out this round")),
    "next": (4.1, .75, 3.5, 1.05, SEARCH, "Next steps, bound κ at h", ("moves + κ > limit: dropped, or put off if", "only the cell c shuts the known ways")),
    "run": (8.4, 4.0, 3.5, 1.35, EXECUTOR, "Execute the whole sequence", ("a motion for every step from the real", "state, 10 mm margin; what was carried", "out is kept and used again (M4)")),
    "check": (8.4, 2.35, 3.5, 1.0, EXECUTOR, "Second run of the checker", ("no contact, target at its goal; the plan", "counts from the moment this has ended")),
    "best": (8.4, .75, 3.5, 1.05, SEARCH, "Best plan", ("most = its relocations − 1, until the time", "is up. No plan at all: unknown")),
}
ARROWS = (("start", "ways", ""), ("pop", "merge", ""), ("merge", "step", "new"), ("step", "next", "arm can do it"), ("run", "check", "no contact"), ("check", "best", "valid"))


def draw(plt):
    from matplotlib.patches import FancyBboxPatch
    fig, ax = plt.subplots(figsize=(12, 7.2))
    small = {"fontsize": 9, "color": INK}
    for x, y, w, h, colour, title, lines in BOXES.values():
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=.08", fc="white", ec=colour, lw=1.8))
        ax.text(x + .12, y + h - .11, title, va="top", fontsize=10, weight="bold", color=INK)
        ax.text(x + .12, y + h - .41, "\n".join(lines), va="top", linespacing=1.35, **small)

    def line(*points):
        """Right-angled line with an arrow head at its end."""
        ax.plot(*zip(*points[:-1]), color=SOFT, lw=1.4)
        ax.annotate("", points[-1], points[-2], arrowprops={"arrowstyle": "-|>", "color": SOFT, "lw": 1.4, "shrinkA": 0, "shrinkB": 0})

    for a, b, text in ARROWS:
        (x, y, w, *_), (_, v, _, q, *_) = BOXES[a], BOXES[b]
        line((x + w / 2, y), (x + w / 2, v + q))
        ax.text(x + w / 2 + .1, (y + v + q) / 2, text, va="center", **small)
    line((3.3, 4.6), (3.6, 4.6), (3.6, 6.2), (4.1, 6.2))
    line((4.1, 1.3), (3.8, 1.3), (3.8, 5.85), (4.1, 5.85))
    ax.text(3.72, 2.55, "back into the queue", rotation=90, ha="right", va="center", **small)
    line((7.6, 2.85), (7.85, 2.85), (7.85, 5.05), (8.4, 5.05))
    ax.text(7.93, 3.3, "target\nfree", ha="left", va="center", **small)
    line((8.4, 4.25), (7.6, 4.25))
    ax.text(8.0, 4.17, "refused", ha="center", va="top", bbox={"fc": "white", "ec": "none", "pad": 1}, **small)
    line((10.15, .75), (10.15, .4), (.05, .4), (.05, 6.1), (.2, 6.1))
    ax.text(5.85, .2, "next round: new samples, everything that was closed is open again", ha="center", va="center", **small)
    for k, (colour, text) in enumerate(((SEARCH, "search: arm at h, moved objects within 3 mm of cells (M5)"), (EXECUTOR, "executor: height h, real places of the objects"), (MERGE, "histories are merged here"))):
        x = (.2, 5.35, 9.55)[k]
        ax.add_patch(FancyBboxPatch((x, 7.0), .2, .16, boxstyle="round,pad=0,rounding_size=.03", fc="white", ec=colour, lw=1.8))
        ax.text(x + .3, 7.08, text, va="center", **small)
    ax.set(xlim=(-.05, 12), ylim=(.05, 7.25))
    ax.axis("off")
    return fig


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    fig = draw(pyplot())
    for kind in ("png", "svg"):
        fig.savefig(a.out / f"search.{kind}", dpi=170, bbox_inches="tight", metadata={"Date": None} if kind == "svg" else None)


if __name__ == "__main__":
    main()
