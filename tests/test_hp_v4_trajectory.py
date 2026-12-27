"""``trajectory``: two methods pair by pair, on rows written by hand."""

import unittest

from vheight.hp import trajectory as T


def row(method, scene, steps, solved=True, source="sweep", at=10., objects=9, scored=None):
    plan = [[n, list(c)] for n, c in steps]
    candidates = [{"start_cpu_s": at - 2, "end_cpu_s": at - 1, "sequence": plan, "solved": solved, "source": source}]
    first = {"first": {"scored": scored}} if scored is not None else {}
    return {"method": method, "root_id": scene, "h": .4, "max_moves": 5, "stratum": "dense", "n_objects": objects, "solved": solved, "candidates": candidates,
            "class": "VERIFIED_CONTACT_FREE" if solved else "UNKNOWN",
            "first_solution_cpu_s": at if solved else None, "counters": {"stream": first, "guidance_cpu_s": 1., "steps_planned": 2},
            "incumbents": [{"cpu_s": at, "confirmed_cpu_s": at + 1, "guidance_cpu_s": 1., "relocations": len(plan), "duration_s": 20., "sequence": plan, "source": source}] if solved else []}


A, B = [("a", (0, 1)), ("b", (0, 2))], [("b", (0, 2)), ("a", (0, 1))]


class Trajectory(unittest.TestCase):
    def test_relation(self):
        plan = lambda s: [[n, list(c)] for n, c in s]
        for other, expected in ((A, "same plan"), (B, "other order"), ([("a", (0, 1)), ("b", (3, 2))], "other destinations"), (A[:1], "other set of objects")):
            self.assertEqual(T.relation(plan(A), plan(other)), expected)
        self.assertEqual(T.relation(None, plan(A)), "one has none")
        self.assertEqual(T.relation(None, None), "none")
        self.assertEqual(T.relation([], []), "same plan")              # the target alone is a plan

    def setUp(self):
        self.rows = [row("N", "s1", A, source="rimor", scored=5), row("O", "s1", A), row("N", "s2", B, at=20., scored=0), row("O", "s2", A, at=10.),
                     row("N", "s3", A, solved=False, source="random", scored=0), row("O", "s3", A, solved=False, source="random"), row("N", "s4", A)]
        self.pairs = T.pairs_of(self.rows, "N", "O")

    def test_only_complete_pairs(self):
        self.assertEqual([p["scene"] for p in self.pairs], ["s1", "s2", "s3"])

    def test_dose_counts_what_reached_the_executor(self):
        d = T.dose(self.pairs, "N")
        self.assertEqual((d["from_rimor"], d["from_obstruction_search"], d["unguided"], d["plans_from_rimor"], d["plans"]), (1, 1, 1, 1, 2))
        self.assertAlmostEqual(d["queries_in_which_networks_ranked"], 1 / 3)

    def test_a_shared_random_candidate_is_no_agreement(self):
        kinds = {r["relation"]: r["pairs"] for r in T.agreement(self.pairs, "N", "O") if r["what"] == "first candidate"}
        self.assertEqual(kinds, {"same plan": 1, "other order": 1, "both unguided": 1})

    def test_groups_add_up(self):
        table = {r["group"]: r for r in T.outcome(self.pairs, "N", "O")}
        self.assertEqual(table["all"]["pairs"], sum(table[g]["pairs"] for g in ("same first candidate", "other first candidate", "first candidate of both unguided")))
        self.assertGreater(table["other first candidate"]["ratio"], 1)
        quality = {r["what"]: r for r in T.plan_quality(self.pairs, "N", "O")}
        self.assertEqual((quality["time_s"]["pairs"], quality["time_s"]["more"], quality["relocations"]["equal"]), (2, 1, 2))

    def test_failures_and_headroom(self):
        self.pairs[2]["runs"]["N"]["candidates"][0]["object"] = "b"
        f = T.first_failures(self.pairs, "N")
        self.assertEqual((f["first_fails"], f["a_move_failed"], f["nothing_moved_but_target_blocked"], f["target_blocked_after_moves"]), (1, 1, 0, 0))
        self.pairs[0]["runs"]["O"].update({"incumbents": [], "class": "UNKNOWN"})
        h = T.headroom(self.pairs, "N", "O")
        self.assertEqual((h["only_new_solves"], h["of_these_by_rimor"], h["first_works_either"]), (1, 1, 2))
        self.assertLessEqual(h["mean_best_of_both_s"], min(h["mean_new_s"], h["mean_old_s"]))


if __name__ == "__main__":
    unittest.main()
