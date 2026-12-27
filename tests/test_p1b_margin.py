"""Choice by height margin, on made-up scores."""

import unittest

from vheight.p1b.margin import chosen, margin, pick


def s(size, *works):
    w = dict(zip((-.04, -.02, .02, .04), map(bool, works)))
    return {"sequence": [["a", [0, 0]]] * size, "works": w, "margin": margin(w)}


class Margin(unittest.TestCase):
    def test_both_sides_without_a_gap(self):
        self.assertEqual(margin({-.04: 1, -.02: 1, .02: 1, .04: 1}), .04)
        self.assertEqual(margin({-.04: 1, -.02: 1, .02: 1, .04: 0}), .02)
        self.assertEqual(margin({-.04: 1, -.02: 0, .02: 1, .04: 1}), 0)

    def test_first_wins_ties_and_extra_moves_must_buy_margin(self):
        same = [s(1, 0, 1, 1, 0), s(1, 0, 1, 1, 0), s(2, 0, 1, 1, 0)]
        self.assertEqual((pick(same), pick(same, 1)), (0, 0))
        better = [s(1, 0, 1, 1, 0), s(1, 1, 1, 1, 0), s(2, 1, 1, 1, 1)]
        self.assertEqual((pick(better), pick(better, 1)), (1, 2))

    def test_one_height_per_scene(self):
        r = lambda root, h, k=1, solved=True: {"root_id": root, "h": h, "method": "M7S", "solved": solved, "relocations": k}
        got = chosen([r("a", .3), r("a", .4), r("b", .3, 0), r("c", .16), r("d", .5), r("e", .5, solved=False)], 9)
        self.assertEqual(sorted(k for k, _ in got), ["a", "d"])


if __name__ == "__main__":
    unittest.main()
