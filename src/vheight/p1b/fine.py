"""Places midway between two cells. Everything that is indexed by a place gets 121 of them instead of 36, for one query.

The first 36 are the old cells with their old numbers, so starts and goals do not change. A place is still a pair (row, column),
now with halves. The pitch of 75 mm becomes 37.5 mm, which two objects of radius 12 to 20 mm can share only in part: the clearance
fields decide it, as before.
"""

from contextlib import contextmanager

import numpy as np

RES, EDGE = 16, 12                                  # grid points per pitch: even, so that halves are grid points. 56 mm beyond the outer cells


@contextmanager
def between(on=True):
    if not on:
        yield
        return
    from ..hp import obstruct, shadow
    from ..hp.planar import SIDE, cell_xy
    from ..scene_adapter import PoseEnv
    from . import grammar, joint, reverse
    cells = [*shadow.CELLS, *((r / 2, c / 2) for r in range(2 * SIDE - 1) for c in range(2 * SIDE - 1) if r % 2 or c % 2)]
    whole = lambda v: int(v) if v == int(v) else v
    cells = [(whole(r), whole(c)) for r, c in cells]
    new = {"CELLS": cells, "CENTRES": np.array([cell_xy(c) for c in cells]), "NUMBER": {c: k for k, c in enumerate(cells)}, "RES": RES, "EDGE": EDGE,
           "GRID": RES * (SIDE - 1) + 1 + 2 * EDGE, "NODE": [(EDGE + int(RES * r), EDGE + int(RES * c)) for r, c in cells]}
    before = []
    for module in (shadow, obstruct, joint, reverse, grammar):
        for name, value in new.items():
            if hasattr(module, name):
                before.append((module, name, getattr(module, name)))
                setattr(module, name, value)
    old = PoseEnv.cell_at

    def cell_at(self, xy):
        r, c = (float(v) for v in np.rint(2 * ((np.asarray(xy[:2], float) - self.cell_xy((0, 0))) / self.pitch)) / 2)
        return (whole(r), whole(c)) if 0 <= r < self.rows and 0 <= c < self.cols else None

    PoseEnv.cell_at = cell_at
    try:
        yield
    finally:
        PoseEnv.cell_at = old
        for module, name, value in before:
            setattr(module, name, value)
