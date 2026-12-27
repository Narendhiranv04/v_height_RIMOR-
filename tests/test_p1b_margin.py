"""Choice by height margin, on made-up scores."""

import unittest

from vheight.p1b.margin import chosen, margin, pick
from vheight.p1b.margins import sequence, trajectory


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

    def test_rules_of_the_analysis(self):
        ok, bad = {"works": True, "why": None}, {"works": False, "why": "contact"}
        t = lambda *w: dict(zip(("-0.012", "-0.004", "0.004", "0.012"), w))
        row = lambda k, o, c, end: {"pair": k, "ordinary": o, "checked": c, "check": {"ended": end, "cpu_s": 1.}}
        rows = [row(0, t(ok, ok, bad, bad), t(ok, ok, ok, ok), "tolerant"), row(1, t(ok, ok, ok, bad), t(ok, ok, ok, bad), "tolerant as it was"),
                row(2, t(ok, ok, bad, bad), {}, "no other motion found"), row(3, t(ok, ok, ok, ok), t(ok, ok, ok, ok), "tolerant as it was")]
        r, curve, _ = trajectory(rows)
        self.assertEqual((r["ordinary_fail_within_8mm"], r["with_check_fail_within_8mm"], r["decision"]), (2, 1, "go on"))
        self.assertEqual([c["checked_works"] for c in curve], [4, 4, 3, 2])
        plans = lambda a, b: {"0": {"at_h": True, "sequence": {"0.01": a}}, "1": {"at_h": True, "sequence": {"0.01": b}}}
        s_rows = [{"candidates": 2, "chosen": {"first": 0, "wide": 1, "wider": 1}, "tried": plans(bad, ok), "margins": [[1, 0.0, 0], [1, .02, 2]]},
                  {"candidates": 1, "chosen": {"first": 0, "wide": 0, "wider": 0}, "tried": {}, "margins": [[1, 0.0, 0]]}, {"candidates": 0}]
        self.assertEqual(sequence(s_rows)["wide"]["difference"], .5)


class Checks(unittest.TestCase):
    def test_dense_keeps_the_waypoints(self):
        from vheight.p1b.checks import STEP, dense
        path = [[0, 0], [.01, -.02], [.01, -.02], [.011, 0]]
        d = dense(path)
        self.assertLessEqual(abs(d[1:] - d[:-1]).max(), STEP + 1e-12)
        self.assertTrue(all((abs(d - p).max(1) < 1e-12).any() for p in path))

    def test_overlap_takes_the_deepest_step(self):
        from vheight.p1b.margins import overlaps
        row = {"assumed": [[0.0, None]], "at": {"0.008": [[.5, ["ceiling", "geom:1"]], [2.0, ["floor_board", "left_finger_pad_2"]]], "0.004": [[.1, ["ceiling", "geom:1"]]]}}
        self.assertEqual({k: v for k, v in overlaps([row])[0].items() if k != "overlap_at_assumed_height_mm"},
                         {"overlap_mm": 2.0, "shelf_part": "floor_board", "offset_mm": 8.0, "finger_pad": True, "smallest_failing_offset_mm": 4.0})


if __name__ == "__main__":
    unittest.main()
