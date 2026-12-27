"""The closed-set bound on small made-up scenes."""

import unittest

try:
    import scipy  # noqa: F401
except ImportError:
    scipy = None

from vheight.hp.planar import fewest
from vheight.p1b.closure import Closure


def view(cells, goal, size=.03):
    return {"goal": goal, "initial_cells": cells, "objects": [{"id": n, "shape": "cylinder", "size": size, "height": .12} for n in cells]}


@unittest.skipUnless(scipy, "needs scipy")
class Bound(unittest.TestCase):
    def test_free_target_needs_nothing(self):
        self.assertEqual(Closure(view({"t0": [2, 2], "a": [5, 5]}, [0, 0])).bounds(3), (0, 0))

    def test_same_first_number_as_the_old_bound_and_never_below(self):
        import random
        for seed in range(12):
            rng = random.Random(seed)
            cells = rng.sample([[r, c] for r in range(6) for c in range(6)], 11)
            v = view(dict(zip(("t0", *"abcdefghi"), cells)), cells[10])
            plain, closed = Closure(v).bounds(3)
            self.assertEqual(plain, fewest(v, 3))
            self.assertGreaterEqual(closed, plain)

    def test_a_blocker_that_is_boxed_in_cannot_leave_first(self):
        around = {"abcdefgh"[k]: [2 + d[0], 2 + d[1]] for k, d in enumerate([(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)])}
        c = Closure(view({"t0": [5, 5], "z": [2, 2], **around}, [5, 0]))
        self.assertFalse(c.leaves("z", frozenset()))
        self.assertTrue(c.leaves("z", frozenset(around)))
        self.assertFalse(c.can_leave({"z"}))


if __name__ == "__main__":
    unittest.main()
