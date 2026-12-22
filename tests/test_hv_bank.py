"""Plan bank: legality, identity, determinism and no label leakage (no MuJoCo)."""

import copy
from itertools import permutations
from pathlib import Path
import unittest

from vheight.hv import bank, config, jobs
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


class SelectionTests(unittest.TestCase):
    """Crossover selection matches rows by job identity, whichever arm logged them (PA19)."""
    CFG = config.load(Path(__file__).parents[1] / "configs" / "height_verification_v1.yaml")

    def setUp(self):
        self.item = {"scene_hash": "s", "root_id": "r", "tier": "A1_HELDOUT_EVAL", "L": 1, "decision": "REPAIR",
                     "panel_hash": "p", "sub_B": False}
        self.noop = {**self.item, "scene_hash": "n", "decision": "NOOP", "L": 0}
        sequences = [[["o00", [0, i]]] for i in range(3)]
        self.banks = {"s": {"scene_hash": "s", "plans": [{"slot": i, "sequence": s, "plan_hash": plan_hash(s)}
                                                         for i, s in enumerate(sequences)]}}
        self.hash = [plan_hash(s) for s in sequences]
        hits = {0: (3, 1, 0), 1: (0, 2, 3), 2: (3, 3, 3)}
        self.rows, seen = [], {}
        for job in jobs.exp_C([self.item], self.banks, self.CFG):
            rank = seen[job["slot"], job["h_cm"]] = seen.get((job["slot"], job["h_cm"]), 0) + 1
            good = rank <= hits[job["slot"]][(-12.5, 0., 12.5).index(job["h_cm"])]
            self.rows.append({**job, "outcome": config.CF if good else "Y_FAIL", "x_bit": 1, "y_bit": int(good)})

    def pick(self, rows):
        table = jobs.success_table(rows, [self.item, self.noop], self.banks, self.CFG)
        return [(f["A"], f["B"]) for f in jobs.crossovers(table, {"s": "r"}, self.CFG)], table

    def test_row_logged_by_experiment_A(self):
        want = [(self.hash[0], self.hash[1])]
        self.assertEqual(self.pick(self.rows)[0], want)
        shared = {j["key"] for j in jobs.exp_A([self.item], {"s": self.banks["s"]["plans"][0]["sequence"]}, self.CFG)}
        moved = [{**r, "exp": "A"} if r["key"] in shared else r for r in self.rows]
        self.assertEqual(sum(r["exp"] == "A" for r in moved), 3)              # (7, 0) at the three heights
        self.assertEqual(self.pick(moved)[0], want)
        self.assertEqual(self.pick([r for r in moved if r["exp"] == "C"])[0], [])

    def test_other_trials_are_ignored(self):
        first = self.rows[0]
        others = [{**first, "exp": "F", "modified": "all_branches"}, {**first, "grasp_order": 3}, {**first, "h_cm": 5.},
                  {**first, "ik": {**first["ik"], "ik_branches": 99}}, {**first, "scene_hash": "n"},
                  {**first, "rrt_seed": 9}, {**first, "kind": "continuity"}]
        others = [{**r, "outcome": "UNKNOWN"} for r in others]
        self.assertEqual(self.pick(others)[1], {})
        self.assertEqual(self.pick(self.rows + others)[0], self.pick(self.rows)[0])

    def test_unknown_missing_or_conflicting_cell_disqualifies(self):
        heights, n = [-12.5, 0., 12.5], 3
        spot = next(i for i, r in enumerate(self.rows) if r["slot"] == 0 and r["h_cm"] == 12.5)      # already a failure
        lost = {**self.rows[spot], "outcome": "UNKNOWN", "x_bit": None, "y_bit": None}
        rest = self.rows[:spot] + self.rows[spot + 1:]
        twin = {**self.rows[spot], "outcome": config.CF, "y_bit": 1}
        for rows in (rest, rest + [lost], self.rows + [twin], [twin] + self.rows, self.rows + [twin, self.rows[spot]]):
            found, table = self.pick(rows)
            self.assertEqual(found, [])
            self.assertIsNone(jobs.rates(table["s"], self.hash[0], heights, n))
        self.assertEqual(len(self.pick(self.rows + self.rows)[0]), 1)          # an identical copy is harmless
        for rows in (self.rows + [lost], [lost] + self.rows):                  # a decided rerun replaces an UNKNOWN row
            self.assertEqual(self.pick(rows)[0], self.pick(self.rows)[0])
        other = {**self.rows[spot], "xy": {"x": {"witnesses": ["w"]}, "y": {"witnesses": []}}}
        self.assertEqual(self.pick(self.rows + [other])[0], [])                # same outcome, other witnesses
        stable = next(i for i, r in enumerate(self.rows) if r["slot"] == 2)
        table = self.pick(self.rows[:stable] + [{**self.rows[stable], "outcome": "UNKNOWN"}] + self.rows[stable + 1:])[1]
        self.assertEqual(jobs.controls(table, [{"scene_hash": "s"}], set(), [self.item], self.CFG)[0]["plan"], None)
        table = self.pick(self.rows)[1]
        self.assertEqual(jobs.controls(table, [{"scene_hash": "s"}], set(), [self.item], self.CFG)[0]["plan"], self.hash[2])


if __name__ == "__main__":
    unittest.main()
