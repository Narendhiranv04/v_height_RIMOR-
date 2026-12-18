import unittest

from vheight.p2.gate import T1, T4, T5, gate_statistics, jaccard, root_statistics
from vheight.p2.protocol import POSES

FIRST, SECOND = POSES[:2]


def row(pose, seed, test, candidate=None, outcome="VERIFIED", **fields):
    return {"pose": pose, "seed": seed, "test": test, "candidate": candidate, "outcome": outcome,
            "wall_s": 42., "assurance": "VERIFIED_CONTACT_FREE", **fields}


class GateTests(unittest.TestCase):
    def test_positive_and_exhaustion_pair(self):
        rows = []
        for seed in range(3):
            for pose, k, verdict in ((FIRST, 1, "VERIFIED"), (SECOND, 2, "DOMAIN_EXHAUSTED")):
                rows += [row(pose, seed, T1), row(pose, seed, T4, verified_K=k),
                         row(pose, seed, T5, "short", verdict),
                         row(pose, seed, T5, "long", "VERIFIED")]
        stats = gate_statistics({"root": rows}, {"root": {"short": 1, "long": 2}})
        self.assertEqual(stats["root_counts"], {"a": 1, "b": 1, "c": 1})
        self.assertEqual(stats["pair_counts"], {"a": 1, "b": 1, "c": 1})
        self.assertEqual(stats["median_t4_seed0_wall_s"], 42.)
        self.assertEqual(stats["adjacent"], {"mean": .5, "n": 1})
        self.assertEqual(stats["noise"], {"mean": 1., "n": 6})
        rows[-2]["outcome"] = "UNKNOWN"
        stats = gate_statistics({"root": rows}, {"root": {"short": 1, "long": 2}})
        self.assertEqual(stats["root_counts"], {"a": 0, "b": 0, "c": 1})

    def test_seed_union_threshold_and_contact_filter(self):
        rows = [row(p, s, T1) for p in (FIRST, SECOND) for s in range(3)]
        for p in (FIRST, SECOND):
            for s in range(3):
                for candidate in ("x", "y"):
                    expected = (p == FIRST and s == 1 and candidate == "x"
                                or p == SECOND and s == 2 and candidate == "y")
                    rows.append(row(p, s, T5, candidate, "VERIFIED" if expected else "UNKNOWN"))
        rows[-1]["assurance"] = "VERIFIED_WITH_CONTACT"
        baseline = root_statistics(rows, {"x": 1, "y": 1})
        filtered = root_statistics(rows, {"x": 1, "y": 1}, contact_free=True)
        self.assertEqual(baseline["v"][FIRST], {"x"})
        self.assertEqual(baseline["v"][SECOND], {"y"})
        self.assertEqual(len(baseline["criteria"]["c"]), 1)
        self.assertEqual(filtered["criteria"]["c"], [])
        self.assertEqual(jaccard(set(), set()), 1.)

    def test_t1_and_missing_seed_do_not_form_a_pair(self):
        rows = [row(FIRST, 0, T1)]
        for seed in range(3):
            for pose, chosen in ((FIRST, "x"), (SECOND, "y")):
                for candidate in ("x", "y"):
                    rows.append(row(pose, seed, T5, candidate,
                                    "VERIFIED" if candidate == chosen else "UNKNOWN"))
        summary = root_statistics(rows, {"x": 1, "y": 1})
        self.assertEqual(summary["criteria"]["c"], [])
        self.assertEqual(summary["distances"]["adjacent"], [0.])
        partial = root_statistics(rows[:-1], {"x": 1, "y": 1})
        self.assertEqual(partial["distances"]["adjacent"], [])
