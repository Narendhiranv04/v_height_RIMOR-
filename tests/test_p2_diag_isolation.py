import unittest

from vheight.p2 import diag_isolation as d1
from vheight.p2.gate import T1, T5
from vheight.p2.protocol import POSES

P, Q = POSES[0], POSES[4]
ROOT = {"objects": [{"id": "t0", "height": .15}, {"id": "o00", "height": .10},
                    {"id": "o01", "height": .20}],
        "initial_cells": {"t0": [2, 2], "o00": [1, 1], "o01": [3, 3]}, "goal": [0, 5, 0]}


def row(pose, seed, test, candidate=None, outcome="VERIFIED", **fields):
    return {"pose": pose, "seed": seed, "test": test, "candidate": candidate, "outcome": outcome,
            "wall_s": 1., "assurance": "VERIFIED_CONTACT_FREE", **fields}


def failed(sequence, index, reasons=None, reason="no feasible side grasp"):
    steps = [{"object": o, "dest": c, "end_cell": c, "ok": True} for o, c in sequence[:index]]
    obj, dest = (("t0", [0, 5, 0]) if index == len(sequence) else sequence[index])
    step = {"object": obj, "dest": dest, "ok": False,
            "raw_grasp_reasons": reasons or {"0": "the arm / hand would hit o00 near [0 0 0]",
                                             "1": "grasp pose [0 0 0] is out of reach (or the"}}
    if reason.startswith("EXECUTION"):
        step["end_cell"] = [9, 9]
    return {"sequence": sequence, "steps": steps + [step], "reason": reason,
            "failed_step": "target" if index == len(sequence) else index}


class HelperTests(unittest.TestCase):
    def test_reason_classes(self):
        cases = {
            "out of reach at [0.1 0.2 0.3]": "OUT_OF_REACH",
            "the arm / hand would hit the arm_ceiling near [0 0 0]": "STRUCTURE_HIT",
            "the arm / hand would hit o01, o02 near [0 0 0]": "OBJECT_HIT",
            "grasp pose [0 0 0] is out of reach (or the arm would hit the structure ther": "GRASP_POSE_OUT_OF_REACH",
            "the hand (closing axis 45 deg) would overlap a neighbour at the goal": "CARRY_OVERLAP",
            "free move: RRT-Connect found no joint-space route": "FREE_MOVE_NO_ROUTE",
            "RRT-Connect: goal configuration is in collision": "CARRY_RRT_ENDPOINT",
            "something new": "OTHER",
        }
        for text, expected in cases.items():
            self.assertEqual(d1.reason_class(text), expected, text)

    def test_pair_type(self):
        self.assertEqual(d1.pair_type((-.1, 0.), (.1, 0.)), "lateral-only")
        self.assertEqual(d1.pair_type((0., -.1), (0., .1)), "height-only")
        self.assertEqual(d1.pair_type((-.1, -.1), (0., 0.)), "diagonal")

    def test_source_cell_follows_earlier_moves(self):
        steps = [("o00", (4, 4)), ("o01", (0, 0)), ("o00", (5, 5))]
        self.assertEqual(d1.source_cell(ROOT, steps, 1), (3, 3))
        self.assertEqual(d1.source_cell(ROOT, steps, 2), (4, 4))

    def test_failing_step_relocation_and_target(self):
        seq = [["o00", [4, 4]], ["o01", [0, 0]]]
        info = d1.failing_step(ROOT, {"outcome": "UNKNOWN", **failed(seq, 1)})
        self.assertEqual((info["kind"], info["object"], info["source"], info["dest"]),
                         ("QUERY_NO_GRASP", "o01", [3, 3], [0, 0]))
        self.assertEqual(info["grasp_reason_classes"], {"OBJECT_HIT": 1, "GRASP_POSE_OUT_OF_REACH": 1})
        info = d1.failing_step(ROOT, {"outcome": "UNKNOWN", **failed(seq, 2)})
        self.assertTrue(info["target"])
        self.assertEqual((info["object"], info["source"], info["dest"]), ("t0", [2, 2], [0, 5]))
        info = d1.failing_step(ROOT, {"outcome": "UNKNOWN",
                                      **failed(seq, 0, reason="EXECUTION_NOT_VERIFIED:end=(1, 1)")})
        self.assertEqual(info["kind"], "EXECUTION_NOT_VERIFIED")
        self.assertEqual(d1.failing_step(ROOT, {"outcome": "UNKNOWN", "reason": "ADMIN_WALL"})["kind"],
                         "NO_STEP_RECORD")
        broken = failed(seq, 1)
        broken["steps"][-1]["object"] = "o00"
        with self.assertRaises(ValueError):
            d1.failing_step(ROOT, {"outcome": "UNKNOWN", **broken})

    def test_isolated_root_keeps_only_object(self):
        sub = d1.isolated(ROOT, "o00", (4, 4))
        self.assertEqual([o["id"] for o in sub["objects"]], ["o00"])
        self.assertEqual(sub["initial_cells"], {"o00": [4, 4]})
        self.assertEqual(sub["goal"], ROOT["goal"])


class PlanTests(unittest.TestCase):
    def setUp(self):
        seq_a, seq_b = [["o00", [4, 4]]], [["o01", [0, 0]]]
        self.frozen = {"r": {"candidates": [{"candidate": "a", "sequence": seq_a},
                                            {"candidate": "b", "sequence": seq_b}]}}
        rows = []
        for seed in range(3):
            for pose in (P, Q):
                rows.append(row(pose, seed, T1))
                rows.append(row(pose, seed, "T4_teacher", verified_K=1, labels={"B": [{"role": "minimal", "y": 1, "assurance": "VERIFIED_CONTACT_FREE"}]}))
            rows.append(row(P, seed, T5, "a"))
            rows.append(row(Q, seed, T5, "b"))
            rows.append(row(P, seed, T5, "b", "UNKNOWN", **failed(seq_b, 1)))
            rows.append(row(Q, seed, T5, "a", "UNKNOWN", **failed(seq_a, 0)))
        self.rows = {"r": rows}

    def test_plan_symmetric_difference(self):
        instances, actions = d1.plan(self.rows, self.frozen, {"r": ROOT})
        self.assertEqual(len(instances), 2)
        self.assertEqual({(i["candidate"], tuple(i["failing_at"])) for i in instances},
                         {("a", Q), ("b", P)})
        self.assertEqual(len(actions), 2)
        relocation = next(a for a in actions if not a["target"])
        self.assertEqual((relocation["object"], relocation["source"], relocation["dest"],
                          tuple(relocation["pose"])), ("o00", [1, 1], [4, 4], Q))
        self.assertTrue(relocation["ceiling_lowered_in_isolation"])
        self.assertEqual(instances[0]["pair_type"], "diagonal")

    def test_classify_and_report(self):
        instances, actions = d1.plan(self.rows, self.frozen, {"r": ROOT})
        relocation = next(a for a in actions if not a["target"])
        target = next(a for a in actions if a["target"])
        fail = [{"key": relocation["key"], "seed": s, "outcome": "UNKNOWN"} for s in range(3)]
        t1 = {("r", P): [row(P, s, T1) for s in range(3)], ("r", Q): [row(Q, s, T1) for s in range(3)]}
        self.assertEqual(d1.classify_action(relocation, fail, []), "ISOLATED_FAIL")
        self.assertEqual(d1.classify_action(relocation, fail[:2], []), "UNRESOLVED")
        wall = fail[:2] + [{"key": relocation["key"], "seed": 2, "outcome": "UNKNOWN",
                            "reason": "ADMIN_WALL"}]
        self.assertEqual(d1.classify_action(relocation, wall, []), "UNRESOLVED")
        ok = fail[:2] + [{"key": relocation["key"], "seed": 2, "outcome": "VERIFIED"}]
        self.assertEqual(d1.classify_action(relocation, ok, []), "ISOLATED_OK")
        self.assertEqual(d1.classify_action(target, [], t1["r", P]), "ISOLATED_OK")
        result = d1.report(instances, actions, fail, t1, {"r": "K1-a"})
        self.assertEqual(result["diagnostic"], d1.LABEL)
        self.assertEqual(result["overall"]["actions"], {"ISOLATED_FAIL": 1, "ISOLATED_OK": 1})
        self.assertEqual(result["per_root"]["K1-a"]["instances"],
                         {"ISOLATED_FAIL": 1, "ISOLATED_OK": 1})
        self.assertEqual(result["failing_step_role"], {"relocation": 1, "target": 1})
        self.assertEqual(result["relocation_only"]["actions"], {"ISOLATED_FAIL": 1})
        self.assertEqual(result["relocation_only"]["seeds_verified_per_action"], {"0": 1})
        self.assertEqual(result["pair_type_role_verdict"],
                         {"diagonal|relocation|ISOLATED_FAIL": 1, "diagonal|target|ISOLATED_OK": 1})

    def test_gate_check_breakdown(self):
        result = d1.gate_check(self.rows, self.frozen)
        root = result["primary"]["roots"]["r"]
        self.assertEqual(root["c_pairs"], {"lateral-only": 0, "height-only": 0, "diagonal": 1})
        self.assertEqual(root["t1_eligible"], sorted([P, Q]))
        self.assertEqual(result["primary"]["root_counts"]["c"], 1)


if __name__ == "__main__":
    unittest.main()
