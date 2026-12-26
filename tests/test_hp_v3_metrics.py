"""Frozen input and tables of the third planning study on made-up rows. No MuJoCo."""

import unittest

from test_hp_v2_metrics import SCENES, row
from vheight.hp import freeze2, freeze3
from vheight.hp import metrics3 as M
from vheight.hp.metrics2 import compare, load


def full(*args, layer=None, **options):
    made = row(*args, **options)
    made.update(process_cpu_s=1., peak_rss_kib=1024)
    made["counters"].update(replay_cpu_s=0., layer=layer or {"ik": 4})
    return made


class MetricTests(unittest.TestCase):
    def pairs(self, found):
        """``found``: {(root, h): {method: plans}}"""
        rows = [full(r, h, m, plans) for (r, h), runs in found.items() for m, plans in runs.items()]
        return load(SCENES, rows, sorted({r["what"] for r in rows}))[0]

    def test_interaction(self):
        yes, no = [(10., 1, 9.)], []
        both = {"M3H": no, "M4H": no, "M3": no, "M4": yes}               # only contact at the true height helps
        reach = {"M3H": no, "M4H": yes, "M3": no, "M4": yes}             # the height helps, contact does not matter
        pairs = self.pairs({("a", .2): both, ("a", .6): reach, ("b", .2): both, ("b", .6): reach})
        rows = {(r["effect"], r["measure"]): r["value"] for r in M.factorial(pairs) if r["group"] == "all"}
        self.assertAlmostEqual(rows["interaction (D - C) - (B - A)", "solved_93.72"], .5)
        self.assertAlmostEqual(rows["height, with contact (D - C)", "solved_93.72"], 1)
        self.assertAlmostEqual(rows["height, no contact (B - A)", "solved_93.72"], .5)
        self.assertAlmostEqual(rows["contact at the true height (D - B)", "better_plan"], .5)
        self.assertAlmostEqual(rows["interaction (D - C) - (B - A)", "solved_5.0"], 0)

    def test_quality_uses_pairs_that_both_solve(self):
        pairs = self.pairs({("a", .2): {"M7": [(4., 1, 9.)], "M6F": [(8., 2, 9.), (9., 1, 6.)]},
                            ("a", .6): {"M7": [(4., 1, 9.)], "M6F": []},
                            ("b", .2): {"M7": [(4., 1, 9.)], "M6F": [(8., 2, 9.)]},
                            ("b", .6): {"M7": [], "M6F": [(8., 2, 9.)]}})
        r = next(r for r in M.quality(pairs, [("M7", "M6F")]) if r["group"] == "all")
        self.assertEqual((r["pairs"], r["fewer"], r["more"]), (2, 1, 0))
        self.assertAlmostEqual(r["moves_ratio"], 1 / 1.5)
        self.assertAlmostEqual(r["first_s_ratio"], .5)
        p = {(r["method"], r["factor"]): r["share"] for r in M.profile(pairs, ["M7", "M6F"])}
        self.assertEqual((p["M7", 1], p["M6F", 1], p["M6F", 2]), (.75, .25, .75))
        c = compare(pairs, ["M7", "M6F"], [("M7", "M6F")], M.BUDGETS)[0]
        self.assertEqual((c["wins_5.0"], c["losses_5.0"], c["wins_93.72"], c["losses_93.72"]), (3, 0, 1, 1))
        self.assertEqual(M.costs(pairs, ["M7"])[0]["layer.ik"], 4)
        pairs[-1]["runs"]["M7"].update(stop_reason="proved_none", cpu_s=2.)
        self.assertEqual(M.decided(pairs[-1]["runs"]["M7"]), 2.)
        self.assertEqual(M.capped(pairs[-1]["runs"]["M7"]), 93.72)
        self.assertEqual(M.answers(pairs, [("M7", "M6F")])[0]["proved_none_new"], 1)
        self.assertEqual({r["pairs"] for r in M.moved(pairs, [("M7", "M6F")])}, {1})


class FreezeTests(unittest.TestCase):
    def test_tracks_share_heights(self):
        for k in range(200):
            main, low, other = (freeze3.draw(t, f"s{k}", k) for t in ("main", "low", "ceiling"))
            self.assertEqual(low, [h for h in main[:3] if h < .47])
            self.assertGreaterEqual(len(low), 1)
            self.assertTrue(.305 <= other[0] <= .68)
            self.assertNotEqual(main[:3], freeze2.draw("main", f"s{k}", k)[:3])
        entries = [{"stratum": "dense", "n": k} for k in range(40)] + [{"stratum": "random", "n": 0}]
        self.assertEqual([len(freeze3.keep(entries)), freeze3.keep(entries)[-1]["stratum"]], [29, "random"])


if __name__ == "__main__":
    unittest.main()
