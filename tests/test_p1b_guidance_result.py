import unittest

import numpy as np

from vheight.p1b import guidance_result as g
from vheight.p1b.final_result import Sample


def row(k, at=10., method="JDT8", n=9):
    plans = [] if k is None else [{"confirmed_cpu_s": at, "cpu_s": at - 1, "relocations": k, "duration_s": 50., "checks": 5}]
    return {"method": method, "incumbents": plans, "n_objects": n, "seed": 0}


def study(cells):
    """cells: {(scene, h): (K of JDT8, JDN8, JXT8, JXN8)}"""
    return {k: {m: row(x, method=m) for m, x in zip(g.ARMS, v)} for k, v in cells.items()}


class Scores(unittest.TestCase):
    def setUp(self):
        self.pairs = study({("a", .2): (2, 3, 2, 2), ("a", .5): (3, 3, 3, 3), ("b", .2): (4, None, None, None), ("b", .5): (None, 5, 5, 5)})
        self.sample = Sample(self.pairs, self.pairs, draws=200)

    def test_no_plan_is_the_worst_plan(self):
        self.assertEqual(list(g.scores(self.sample, "JDT8", "JDN8")), [1, 0, 1, -1])
        self.assertEqual(list(g.scores(self.sample, "JXT8", "JXN8")), [0, 0, 0, 0])

    def test_late_plans_do_not_count(self):
        self.pairs["a", .2]["JDT8"] = row(1, at=95.)
        self.assertEqual(g.scores(self.sample, "JDT8", "JDN8")[0], -1)
        self.assertEqual(g.lengths(self.sample)[0]["no plan"], 2)

    def test_difference_of_differences(self):
        d = g.interaction(self.sample)
        self.assertEqual(d["better_minus_worse"], 25.)
        self.assertEqual(d["solved"], 0.)

    def test_rule(self):
        line = {"better_minus_worse": 6., "better_low": 1., "better_high": 11., "points_low": -1.}
        self.assertIn("matters", g.verdict(line))
        self.assertEqual(g.verdict({**line, "points_low": -3.}), "undecided")
        self.assertEqual(g.verdict({**line, "better_low": -1.}), "undecided")
        self.assertEqual(g.verdict({**line, "better_minus_worse": 1., "better_low": -2., "better_high": 4.}), "not usefully")


class Sets(unittest.TestCase):
    def test_misled_pairs(self):
        look = lambda n, *s: [{"needed": n, "sets": list(s)}]
        looks = [{"scene": "a", "at": [.2, .5], "looks": [look(1, 1), look(1, 2)], "nominal": look(1, 2)}, {"scene": "b", "at": [.2, .5], "looks": [look(None), look(None)], "nominal": look(2, 3)},
                 {"scene": "c", "at": [.2, .5], "looks": [look(None), look(1, 1)], "nominal": look(None)}]
        pairs = study({("a", .2): (1, 2, 1, 1), ("a", .5): (1, 1, 1, 1), ("b", .2): (1, None, 1, 1), ("b", .5): (2, 2, 1, 1), ("c", .2): (1, 1, 1, 1), ("c", .5): (2, 1, 1, 1)})
        out = g.misled(looks, pairs, draws=100)
        self.assertEqual((out["other_sets_pairs"], out["other_sets_better"], out["other_sets_worse"], out["common_set_pairs"], out["left_out"]), (4, 2, 1, 1, 1))

    def test_sets_and_relocations(self):
        look = lambda n, *s: [{"needed": n, "sets": list(s)}]
        looks = [{"scene": s, "at": [.2, .5], "looks": [look(1, 1), look(1 + i, 2)]} for i, s in enumerate("abc")] + [{"scene": "z", "at": [.2, .5], "looks": [look(1, 1), look(1, 1)]}]
        pairs = study({(s, h): (1 + (h > .3) * i,) * 4 for i, s in enumerate("abc") for h in (.2, .5)})
        out = g.sets_and_relocations(looks, pairs)
        self.assertEqual((out["scenes"], out["same_direction"], out["opposite"], out["left_out"]), (3, 2, 0, "not run:1"))
        self.assertTrue(np.isclose(out["rank_correlation"], 1.))


if __name__ == "__main__":
    unittest.main()
