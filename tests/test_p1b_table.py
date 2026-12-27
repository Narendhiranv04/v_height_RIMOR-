"""Analysis of `p1b-table-v1` on made-up rows."""

import unittest

from vheight.p1b import table


def row(group, method, at=None, end=None, n=0, stop="budget"):
    clocks = lambda v: dict(zip(table.CLOCKS, v)) if v else None
    return {"root_id": f"{group}{n}", "h": .3, "stratum": group, "method": method, "solved": at is not None, "stop_reason": "first_plan" if at else stop,
            "probe": {"clocks_at_first_plan": clocks(at), "clocks_at_the_end": clocks(end or at or (188, 95, 70))}}


class Table(unittest.TestCase):
    def test_one_run_on_three_clocks(self):
        late = row("failed", "P", (120, 90, 60))
        self.assertIsNone(table.found(late, "charged"))
        self.assertEqual(table.found(late, "table"), 90)
        self.assertTrue(table.open_(row("failed", "P"), "kernels"))
        self.assertFalse(table.open_(row("failed", "P"), "table"))
        self.assertTrue(table.open_(row("failed", "P", end=(188, 80, 60)), "table"))

    def test_rule(self):
        def pairs(gained, lost, n=52):
            out = []
            for i in range(n):
                out.append({"S": row("failed", "S", n=i), "X": row("failed", "X", n=i), "P": row("failed", "P", (100, 90, 50) if i < gained else None, n=i)})
                out.append({"S": row("matched", "S", (9, 9, 9), n=i), "X": row("matched", "X", (9, 8, 7), n=i), "P": row("matched", "P", None if i < lost else (9, 8, 7), n=i)})
            return out
        self.assertEqual(table.decision(pairs(13, 2))["decision"], "continue")
        self.assertEqual(table.decision(pairs(12, 0))["decision"], "stop")
        self.assertEqual(table.decision(pairs(20, 3))["decision"], "stop")
        self.assertIn("inconclusive", table.decision(pairs(20, 0, 30))["decision"])
        self.assertEqual(table.decision(pairs(13, 2))["slow_postures_paid"], 0)

    def test_mcnemar(self):
        self.assertAlmostEqual(table.mcnemar(5, 0), .0625)
        self.assertEqual(table.mcnemar(0, 0), 1)


if __name__ == "__main__":
    unittest.main()
