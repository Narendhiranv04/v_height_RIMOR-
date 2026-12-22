"""Plan bank: legality, identity, determinism and no label leakage (no MuJoCo)."""

import copy
from itertools import permutations
import unittest

from vheight.hv import bank
from vheight.hv.config import plan_hash

LEAKY = ("parking", "labels", "roles", "verified_K", "intended_blockers", "observed", "spec",
         "alt_parking", "greedy_blockers", "mechanism_pools", "teacher_calls")


def root(n=4):
    names = [f"o{i:02d}" for i in range(n)]
    cells = {"t0": [3, 3], **{name: [2, i] for i, name in enumerate(names)}}
    objects = [{"id": name, "shape": "box", "size": 0.014, "height": 0.1 + i / 100, "color": "red"}
               for i, name in enumerate(["t0"] + names)]
    return {"ids": {"root_id": "root-1", "parent_family_id": "f"}, "objects": objects,
            "initial_cells": cells, "goal": [5, 5], "parking": {names[0]: [[0, 0]]},
            "labels": {"B": [{"role": "minimal", "sequence": []}]}, "roles": {names[0]: "blocker"},
            "verified_K": 1, "intended_blockers": names[:1], "observed": "1", "spec": {"K": 1},
            "alt_parking": {}, "greedy_blockers": [], "mechanism_pools": {}, "teacher_calls": {}}


TWO = [["o00", [0, 0]], ["o01", [0, 1]]]
THREE = TWO + [["o02", [0, 2]]]
OFFERS = {"o00": [[0, 0], [1, 1], [5, 5], [3, 3]], "o01": [[0, 1], [1, 2]], "o02": [[1, 3]], "o03": [[1, 4]]}


class BankTests(unittest.TestCase):
    def test_categories_in_slot_order(self):
        result = bank.build(root(), TWO, OFFERS)
        self.assertEqual([p["category"] for p in result["plans"]], ["original", *bank.CATEGORIES])
        original, destination, order, other, shorter, longer = [p["sequence"] for p in result["plans"]]
        self.assertEqual(original, TWO)
        self.assertEqual([o for o, _ in destination], ["o00", "o01"])
        self.assertEqual(sum(a != b for a, b in zip(destination, TWO)), 1)
        self.assertEqual(order, TWO[::-1])
        self.assertEqual(len(other), 2)
        self.assertEqual(len({o for o, _ in other} & {"o02", "o03"}), 1)
        self.assertLess(len(shorter), 2)
        self.assertEqual(len(longer), 3)
        self.assertEqual([m for m in longer if m in TWO], TWO)

    def test_all_plans_legal_distinct_and_traced(self):
        for sequence in (TWO[:1], TWO, THREE):
            result = bank.build(root(), sequence, OFFERS)
            view = bank.query_view(root())
            self.assertEqual(len({p["plan_hash"] for p in result["plans"]}), len(result["plans"]))
            self.assertLessEqual(len(result["plans"]), 6)
            for plan in result["plans"]:
                self.assertEqual(bank.violations(view, plan["sequence"]), [])
                self.assertEqual([s["object"] for s in plan["legality"]], [o for o, _ in plan["sequence"]])

    def test_unavailable_categories_are_filled(self):
        one = bank.build(root(), TWO[:1], OFFERS)
        self.assertEqual(one["unavailable"], ["order"])
        three = bank.build(root(), THREE, OFFERS)
        self.assertEqual(three["unavailable"], ["longer"])
        self.assertTrue(three["plans"][5]["category"].startswith("fill:"))
        self.assertEqual(bank.build(root(1), TWO[:1], {})["unavailable"], ["order", "object", "longer"])

    def test_proposals_come_before_fallback(self):
        result = bank.build(root(), TWO, OFFERS)
        by_name = {p["category"]: p for p in result["plans"]}
        self.assertEqual(by_name["destination"]["destination_source"], "proposal")
        self.assertIn(by_name["destination"]["edit"]["to"], ([1, 1], [1, 2]))
        empty = bank.build(root(), TWO, {})
        self.assertEqual({p["destination_source"] for p in empty["plans"][1:]}, {None, "fallback"})

    def test_labels_cannot_influence_the_bank(self):
        full, bare, poisoned = root(), root(), root()
        for name in LEAKY:
            del bare[name]
            poisoned[name] = {"o00": [[1, 1]], "seq": THREE, "K": 3}
        self.assertEqual(bank.build(full, TWO, OFFERS), bank.build(bare, TWO, OFFERS))
        self.assertEqual(bank.build(full, TWO, OFFERS), bank.build(poisoned, TWO, OFFERS))
        self.assertEqual(set(bank.query_view(full)), {"ids", "objects", "initial_cells", "goal"})
        self.assertEqual(set(bank.query_view(full)["ids"]), {"root_id"})

    def test_deterministic_and_input_untouched(self):
        source, offers = root(), {k: v[::-1] for k, v in reversed(OFFERS.items())}
        before = copy.deepcopy(source)
        self.assertEqual(bank.build(source, TWO, OFFERS), bank.build(source, TWO, offers))
        self.assertEqual(source, before)

    def test_grammar_and_trace(self):
        view = bank.query_view(root())
        cases = {"length": THREE + [["o03", [0, 3]]], "object_twice": [["o00", [0, 0]], ["o00", [0, 1]]],
                 "target_moved": [["t0", [0, 0]]], "shared_destination": [["o00", [0, 0]], ["o01", [0, 0]]],
                 "initially_occupied": [["o00", [2, 1]]], "goal_cell": [["o00", [5, 5]]],
                 "not_support_cell": [["o00", [6, 0]]], "unknown_object": [["o09", [0, 0]]]}
        for rule, sequence in cases.items():
            self.assertIn(rule, bank.violations(view, sequence))
            self.assertFalse(bank.legal(view, sequence))
        # A cell vacated by an earlier step is still illegal under the initial-scene grammar.
        self.assertFalse(bank.legal(view, [["o01", [0, 0]], ["o00", [2, 1]]]))
        self.assertTrue(bank.legal(view, []))
        with self.assertRaises(ValueError):
            bank.trace(view, [["o00", [2, 1]]])
        with self.assertRaises(ValueError):
            bank.build(root(), [], OFFERS)

    def test_every_neighbour_is_one_edit(self):
        found = bank.neighbourhood(bank.query_view(root()), THREE, OFFERS)
        self.assertEqual(len(found["order"]), len(list(permutations(range(3)))) - 1)
        self.assertEqual(len(found["shorter"]), 7)
        self.assertEqual(len(found["longer"]), 0)

    def test_plan_hash_is_stable(self):
        self.assertEqual(plan_hash([]), "4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945")
        self.assertEqual(plan_hash([("o00", (0, 1))]), plan_hash([["o00", [0, 1]]]))
        self.assertNotEqual(plan_hash(TWO), plan_hash(TWO[::-1]))


if __name__ == "__main__":
    unittest.main()
