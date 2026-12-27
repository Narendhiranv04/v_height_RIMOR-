"""The runner of Project 1A: the shared one, with the variants of protocol `p1a-cheap-v1` as methods.

    python -m vheight.p1a.run run --methods R4f R4 M7X ... (options of vheight.hp.runner)

    R4f     R4 with the fewest relocations first, then RIMOR's score. The change under test in Experiment A
    R4k     M7X whose first sufficient set gives the number of relocations; RIMOR's own proposals with no more of them first
    noop    only the plan that moves nothing, tried once
    R0x, R0bx, R0sx, R0hx    only the best plan of R0, R0b, R0s, R0h that moves something, tried once

``noop`` and the x variants give both sides of the decision "nothing has to move", so that a threshold for it can be judged
without running it. The learned methods need the private module ``vheight.p1a.learned``.
"""

import sys

from ..hp import plan, runner

OWN = {"R4f": "R4", "R4k": "R4", "noop": "R0", "R0x": "R0", "R0bx": "R0b", "R0sx": "R0s", "R0hx": "R0h"}
METHODS = (*OWN, "R0", "R0b", "R0s", "R0h", "R4", "R4h", "R3l", "M7X")


def work(item, ctx):
    what, use = item["what"], plan.parts()
    if what in OWN:
        from . import learned
        use.rimor = learned.maker(what)
    row, trace = runner.work(item, ctx, OWN.get(what, what), use=use)
    row["method"] = what
    return row, trace


if __name__ == "__main__":
    sys.exit(runner.main(function=work, methods=METHODS))
