"""The second computation (`p1b.audit`) against the first one and against small cases with a known answer. No simulator."""

import gzip
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from vheight.p1b import audit, final_result as F


def run(root, method, *plans, h=.2, stop="budget", cpu=93.72):
    """``plans``: (verified at, relocations, robot seconds)."""
    inc = [{"relocations": k, "confirmed_cpu_s": t, "cpu_s": t - 1, "duration_s": s, "sequence": [[f"o{i}", [i % 6, 0]] for i in range(k)]} for t, k, s in plans]
    return {"root_id": root, "h": h, "n_objects": 9, "method": method, "seed": 0, "budget_s": 93.72, "max_moves": 8, "incumbents": inc, "solved": bool(inc), "cpu_s": cpu, "stop_reason": stop, "candidates": [], "counters": {}}


class Audit(unittest.TestCase):
    def test_example_of_the_assignment(self):
        n, plan = audit.chosen(run("a", "X", (20, 5, 90), (95, 3, 60)))
        self.assertEqual((n, plan["relocations"], plan["duration_s"]), (0, 5, 90))
        self.assertIsNone(audit.chosen(run("a", "X", (95, 3, 60))))
        self.assertEqual(audit.chosen(run("a", "X", (93.72, 0, 60)))[1]["relocations"], 0)

    def test_agrees_with_the_tables(self):
        rng, rows = np.random.default_rng(0), []
        for root in range(20):
            for h in (.2, .6):
                for m in "NO":
                    t, k, plans = rng.uniform(5, 60), int(rng.integers(3, 8)), []
                    while rng.random() < .7 and k >= 0:
                        plans.append((t, k, float(rng.uniform(40, 100))))
                        t, k = t + rng.uniform(5, 50), k - int(rng.integers(1, 3))
                    rows.append(run(str(root), m, *plans, h=h))
        self.assertEqual(audit.check(rows), [])
        one = audit.pair(rows, "N", "O")
        pairs = {}
        for r in rows:
            pairs.setdefault((r["root_id"], r["h"]), {})[r["method"]] = r
        two = F.compare(F.Sample(pairs, pairs), "N", "O")
        self.assertGreater(one["late_shorter_N"] + one["late_only_N"], 0)
        for a, b in (("solved_new", "solved_new"), ("solved_old", "solved_old"), ("only_new", "won"), ("only_old", "lost"), ("shorter", "shorter"), ("equal", "equal"), ("longer", "longer"),
                     ("robot_s_new_minus_old", "robot_s_new_minus_old_both"), ("relocations_new_minus_old", "relocations_new_minus_old_both")):
            self.assertAlmostEqual(one[a], two[b], msg=a)
        for a, b in (("coverage_points", ("points", "points_low", "points_high")), ("better_minus_worse_points", ("better_minus_worse", "better_low", "better_high"))):
            self.assertAlmostEqual(one[a][0], two[b[0]], delta=.011)
            np.testing.assert_allclose(one[a], [two[x] for x in b], atol=2.6)

    def test_faults_in_the_rows_are_found(self):
        good = run("a", "X", (20, 5, 90))
        self.assertEqual(len(audit.check([good, good])), 1)
        self.assertEqual(len(audit.check([run("a", "X", (20, 4, 90), (30, 4, 80))])), 1)
        self.assertEqual(len(audit.check([{**good, "budget_s": 60}])), 1)
        self.assertEqual(len(audit.check([good], {"b": 9})), 1)

    def test_placements_are_matched_to_the_plan_that_counts(self):
        def trace(plan, folder, name):
            at = lambda c, back: [.42 + .075 * (c[0] - 2.5) - back, .075 * (c[1] - 2.5), 0]
            moves = [*plan["sequence"], ["t0", [5, 3]]]
            steps = [{"op": "ready"}] + [{"op": "move", "object": o, "dest": c, "azimuth": 0., "after": {"objects": {x: at(y, .004) for x, y in moves}}} for o, c in moves]
            Path(folder, name).write_bytes(gzip.compress(json.dumps({"steps": steps}).encode()))
        with tempfile.TemporaryDirectory() as d:
            a, b = run("a", "X", (20, 2, 90)), run("b", "X", (20, 5, 90), (95, 3, 60))
            for r, name in ((a, "a.gz"), (b, "b.gz")):
                trace(r["incumbents"][-1], d, name)
                r["trace_file"] = name
            count, out = audit.places([a, b, run("c", "X")], d, "X")
        self.assertEqual((count["put_downs_counts_other"], count["put_downs_late_instead_of_timely_other"], count["put_downs_lost_other"], count["put_downs_wanted_other"]), (2, 3, 5, 7))
        self.assertEqual((count["runs_without_trace"], count["trace_used_twice"]), (1, 0))
        self.assertAlmostEqual(out[0]["along_mm"], 4)              # the hand comes from +x, the object ends 4 mm further along the approach


if __name__ == "__main__":
    unittest.main()
