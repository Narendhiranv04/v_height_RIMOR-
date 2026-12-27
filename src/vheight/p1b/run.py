"""The runner of Project 1B: the shared one, with the variants of this project as methods.

    python -m vheight.p1b.run run --methods S X P ... (options of vheight.hp.runner)
"""

import sys

from ..hp import runner
from .probe import VARIANTS, parts


def work(item, ctx):
    use, notes = parts(item["what"])
    row, trace = runner.work(item, ctx, VARIANTS[item["what"]], use=use)
    row["probe"] = notes()
    row["method"] = item["what"]
    return row, trace


if __name__ == "__main__":
    sys.exit(runner.main(function=work, methods=tuple(VARIANTS)))
