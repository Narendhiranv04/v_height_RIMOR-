"""The offline height table: slack of a move, choice of the height, what it does not see."""

import unittest

import numpy as np

from vheight.p1a.heightmap import AZIMUTHS, CELLS, FAR, HEIGHTS, NONE, SIZES, XY, HeightMap, radius


def view(sizes=(0.015, 0.015, 0.02)):
    names = ["a", "b", "t0"]
    return {"objects": [{"id": n, "shape": "cylinder", "size": s, "height": 0.12} for n, s in zip(names, sizes)],
            "initial_cells": {"a": [0, 0], "b": [2, 2], "t0": [5, 5]}, "goal": [0, 5]}


class Slack(unittest.TestCase):
    def setUp(self):
        self.table = np.full((len(HEIGHTS), len(SIZES), CELLS, len(AZIMUTHS), CELLS), NONE, np.float32)
        self.table[:, :, :, 3] = FAR                                     # one direction works everywhere
        self.nothing = lambda o, a, b: np.full((len(AZIMUTHS), CELLS), FAR)

    def test_no_posture_and_no_obstacle(self):
        m = HeightMap(self.table, view(), 0.3, self.nothing)
        still = np.array([[0, 14, 35]])
        self.assertAlmostEqual(float(m.slack(0, 0, 1, still, 0 * still)[0]), FAR - 0.02, places=6)      # the thickest other object
        self.table[:, :, 1] = NONE                                       # nothing reaches cell 1
        self.assertEqual(float(HeightMap(self.table, view(), 0.3, self.nothing).slack(0, 0, 1, still, 0 * still)[0]), NONE)

    def test_the_height_picks_the_table(self):
        self.table[0, :, :, 3, 14] = 0.01                                # on the lowest shelf the arm passes close to cell 14
        still = np.array([[0, 14, 35], [0, 20, 35]])
        low = HeightMap(self.table, view(), 0.16, self.nothing).slack(0, 0, 1, still, 0 * still)
        high = HeightMap(self.table, view(), 0.55, self.nothing).slack(0, 0, 1, still, 0 * still)
        self.assertAlmostEqual(float(low[0]), 0.01 - 0.015, places=6)      # object b stands there
        self.assertGreater(low[1], 0)                                    # it stands elsewhere
        self.assertGreater(high[0], 0)

    def test_the_moved_object_is_no_obstacle_and_room_counts(self):
        hand = lambda o, a, b: np.where(np.arange(CELLS) == 0, 0.0, FAR) * np.ones((len(AZIMUTHS), 1))
        m = HeightMap(self.table, view(), 0.3, hand)
        still = np.array([[0, 14, 35]])
        self.assertGreater(m.slack(0, 0, 1, still, 0 * still)[0], 0)
        self.assertLess(m.slack(1, 14, 1, still, 0 * still)[0], 0)
        a, b = (float(m.slack(1, 14, 1, still, e * np.ones_like(still, float))[0]) for e in (0.0, 0.003))
        self.assertAlmostEqual(a - b, 0.003, places=6)

    def test_constants(self):
        self.assertAlmostEqual(radius({"shape": "box", "size": 0.01}), 0.01414, places=4)
        np.testing.assert_allclose(XY[7] - XY[0], [0.075, 0.075])


if __name__ == "__main__":
    unittest.main()
