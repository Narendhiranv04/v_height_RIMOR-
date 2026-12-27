"""Analysis of `p1a-cheap-v1` on made-up numbers."""

import json
from pathlib import Path
import tempfile
import unittest

from vheight.p1a import cheap


class Order(unittest.TestCase):
    def test_interval_resamples_scenes(self):
        m, low, high = cheap.interval([1, 1, 0, 0], ["a", "a", "b", "b"])
        self.assertEqual((m, low, high), (.5, 0, 1))

    def test_order_of_plans(self):
        def row(root, method, moves, first=True, stratum="affected"):
            inc = [{"relocations": moves, "duration_s": 10. * moves, "sequence": [["a", [0, 0]]] * moves, "cpu_s": 5., "confirmed_cpu_s": 6., "guidance_cpu_s": 1., "source": "x", "replay_cpu_s": 1.}]
            return {"root_id": root, "h": .3, "stratum": stratum, "method": method, "solved": True, "class": "VERIFIED_CONTACT_FREE", "sequence": inc[0]["sequence"], "incumbents": inc, "budget_s": 93.72,
                    "candidates": [{"solved": first}]}
        with tempfile.TemporaryDirectory() as d:
            put = lambda name, rows: (Path(d) / name).write_text("".join(json.dumps(r) + "\n" for r in rows)) and str(Path(d) / name)
            old = [row(s, m, n) for s in "abcd" for m, n in (("R4", 2), ("M7X", 1))]
            new = [row("a", m, n) for m, n in (("R4", 2), ("M7X", 1), ("R4f", 1), ("R4k", 1))]
            rows, check = cheap.order(new, old)
            self.assertEqual(rows[0]["more_relocations"], .75)              # a is repaired, b to d are as before
            self.assertEqual(check["repeated_same_plan"], 2)


if __name__ == "__main__":
    unittest.main()
