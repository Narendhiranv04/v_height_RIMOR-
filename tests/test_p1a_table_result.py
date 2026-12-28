import unittest

from vheight.p1a import table_result as t


def row(scene, h, arm, ok, solved=True):
    return {"root_id": scene, "h": h, "method": arm, "solved": solved, "first_solution_cpu_s": 5.0 if solved else None, "cpu_s": 7.0, "relocations": 1, "stratum": "random",
            "candidates": [{"sequence": [["a", [0, 1]]], "solved": ok}], "counters": {"guidance": {"cpu_s": 2.0, "learned_cpu_s": 1.0, "table_cpu_s": 0.5}, "replay_cpu_s": 1.0}}


class Result(unittest.TestCase):
    def test_second_try_of_the_same_sequence_counts(self):
        r = row("a", .3, "TB", False)
        r["candidates"].append({**r["candidates"][0], "solved": True})
        self.assertTrue(t.first(r))
        r["candidates"][1] = {"sequence": [], "solved": True}
        self.assertFalse(t.first(r))

    def test_only_complete_pairs_and_the_difference(self):
        rows = [row(s, h, a, a != "TA") for s in "abc" for h in (.2, .5) for a in t.ARMS] + [row("d", .2, "TB", True)]
        pairs = t.complete(rows)
        self.assertEqual(len(pairs), 6)
        result = {r["test"]: r for r in t.tests(pairs)}
        self.assertEqual((result["T1"]["first"], result["T1"]["passes"], result["T3"]["passes"]), (100.0, True, False))
        self.assertEqual(result["T2"]["pairs"], 3)

    def test_parts_add_up(self):
        self.assertEqual(sum(t.parts(row("a", .3, "TB", True)).values()), 7.0)


if __name__ == "__main__":
    unittest.main()
