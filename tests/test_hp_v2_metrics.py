"""Tables of the second planning study on made-up rows. No MuJoCo."""

import unittest

from vheight.hp import metrics2 as M
from vheight.hp.metrics import FREE


def row(root, h, what, found=(), role="method", stop="budget"):
    """``found``: [(CPU seconds, relocations, duration), ...] of the confirmed plans."""
    return {"root_id": root, "h": h, "role": role, "what": what, "solved": bool(found), "class": FREE if found else None,
            "stop_reason": stop, "cpu_s": 93.72, "candidates": [{"start_cpu_s": 1., "end_cpu_s": 3., "solved": False}],
            "counters": {"guidance_cpu_s": 5.},
            "incumbents": [{"confirmed_cpu_s": t, "cpu_s": t, "relocations": k, "duration_s": d, "guidance_cpu_s": 1.,
                            "replay_cpu_s": .5} for t, k, d in found]}


SCENES = [{"root_id": r, "stratum": s, "requested_class": None, "heights": [.2, .6]} for r, s in (("a", "random"), ("b", "upstream"))]
ROWS = [row("a", .2, "M4", [(30., 2, 20.), (60., 1, 15.)]), row("a", .2, "M6", [(10., 1, 15.)]),
        row("a", .6, "M4"), row("a", .6, "M6", [(50., 0, 5.)]),
        row("b", .2, "M4", [(20., 0, 5.)]), row("b", .2, "M6"),
        row("b", .6, "M4", stop="INVALID_START"), row("b", .6, "M6", stop="INVALID_START"),
        row("a", .2, "constructive", [(9., 1, 9.)], role="witness")]


class TableTests(unittest.TestCase):
    def setUp(self):
        self.tables = M.tables(SCENES, ROWS, ["M4", "M6"])

    def one(self, table, **wanted):
        found = [r for r in self.tables[table] if all(r[k] == v for k, v in wanted.items())]
        self.assertEqual(len(found), 1)
        return found[0]

    def test_flow_keeps_every_drawn_pair(self):
        self.assertEqual(self.tables["flow"][0], {"drawn": 4, "invalid_start": 1, "not_run": 0, "crashed_jobs": 0,
                                                  "compared": 3, "with_offline_witness": 1, "some_plan_known": 3})

    def test_failures_count_with_the_full_budget(self):
        r = self.one("summary", set="all", group="all", method="M4")
        self.assertAlmostEqual(r["capped_mean_s"], (30 + 93.72 + 20) / 3)
        self.assertEqual((r["solved_23.43"], r["solved_93.72"], r["within_0_moves"], r["within_1_moves"]), (1, 2, 1, 2))

    def test_paired_comparison(self):
        r = self.one("comparisons", set="all", group="all", new="M6", old="M4")
        self.assertEqual((r["wins_93.72"], r["losses_93.72"], r["ties_93.72"], r["both_solved"]), (1, 1, 1, 1))
        self.assertAlmostEqual(r["time_ratio"], (10 + 50 + 93.72) / (30 + 93.72 + 20))
        self.assertEqual((r["faster"], r["slower"], r["fewer_moves"], r["more_moves"]), (2, 1, 0, 0))   # best plan, not the first
        self.assertEqual((r["better_plan"], r["worse_plan"]), (1, 1))
        self.assertEqual(M.order(row("a", .2, "x", [(9., 1, 9.)]), row("a", .2, "y", [(5., 2, 3.)])), 1)
        self.assertEqual(self.one("comparisons", set="W", group="all", new="M6", old="M4")["pairs"], 1)

    def test_groups_by_height(self):
        self.assertEqual(self.one("summary", set="all", group="low", method="M6")["pairs"], 2)
        self.assertEqual(self.one("summary", set="all", group="high", method="M6")["pairs"], 1)

    def test_repeated_or_foreign_rows_are_refused(self):
        with self.assertRaises(ValueError):
            M.tables(SCENES, ROWS + ROWS[:1], ["M4", "M6"])
        with self.assertRaises(ValueError):
            M.tables(SCENES[:1], ROWS, ["M4", "M6"])

    def test_no_scene_id_in_any_table(self):
        self.assertFalse({"root_id", "scene"} & {k for rows in self.tables.values() for r in rows for k in r})


if __name__ == "__main__":
    unittest.main()
