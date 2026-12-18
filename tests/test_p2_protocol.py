import unittest

from vheight.p2.protocol import POSES, candidates, classify, decode_rimor, deterministic


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        ids = ["o2", "t0", "o0", "o1", "o3", "o4", "o5", "o6"]
        self.root = {
            "ids": {"root_id": "synthetic"},
            "spec": {"K": 3},
            "verified_K": 2,
            "objects": [{"id": obj} for obj in ids],
            "roles": {obj: "intended_blocker" for obj in ids if obj != "t0"},
            "parking": {obj: [[i // 6, i % 6], [5, 5]]
                        for i, obj in enumerate(ids) if obj != "t0"},
            "intended_blockers": ["o0", "o1", "o2", "o3", "o4", "o5", "o6"],
            "labels": {"B": [{"role": "minimal", "sequence": [["o0", [5, 4]]]}]},
        }

    def test_grid(self):
        self.assertEqual(len(POSES), 9)
        self.assertEqual(set(POSES), {(u, h) for u in (-.1, 0, .1) for h in (-.1, 0, .1)})
        self.assertEqual(POSES[4], (0, 0))

    def test_candidates(self):
        frozen = candidates(self.root, [[0, 35]])
        self.assertEqual(frozen, candidates(self.root, [[0, 35]]))
        self.assertEqual(frozen["domain_size"], 159)
        self.assertEqual(frozen["coverage"], "sampled")
        self.assertEqual(len(frozen["candidates"]), 40)
        required = {role: c["sequence"] for c in frozen["candidates"] for role in c["roles"]}
        self.assertEqual(required, {"no_op": [], "minimal": [["o0", [5, 4]]],
                                    "rimor": [["o2", [5, 5]]]})
        self.root["verified_K"] = 0
        self.assertEqual(candidates(self.root)["coverage"], "enumerated")

    def test_decode(self):
        self.assertEqual(decode_rimor(self.root, [[2, 13], [0, 35]]),
                         [["o0", [2, 1]], ["o2", [5, 5]]])
        with self.assertRaises(ValueError):
            decode_rimor(self.root, [[-1, 13]])
        with self.assertRaises(ValueError):
            decode_rimor(self.root, [[0, 36]])

    def test_classifier(self):
        deterministic_reasons = [
            "goal cell (1, 0, 0) is occupied by o00",
            "the hand (closing axis -45 deg) would overlap a neighbour at the start",
            "the hand (closing axis 90 deg) would overlap a neighbour at the goal",
        ]
        unresolved = [
            "out of reach at [0. 0. 0.]",
            "the arm / hand would hit the back_wall near [0. 0. 0.]",
            "the arm / hand would hit o00 near [0. 0. 0.]",
            "IK jumps branch near [0. 0. 0.]",
            "no sideways route for t0 to cell (1, 1, 0): other objects block it",
            "RRT-Connect: start configuration is in collision",
            "RRT-Connect: goal configuration is in collision",
            "free move: RRT-Connect: start configuration is in collision",
            "free move: RRT-Connect: goal configuration is in collision",
            "free move: RRT-Connect found no joint-space route",
            "hover pose [0. 0. 0.] is out of reach",
            "grasp pose [0. 0. 0.] is out of reach (or the arm would hit the structure there)",
            "GRASP_FAILED:t0 did not come up with the gripper",
            "EXECUTION_NOT_VERIFIED:end=(0, 0) z_err=0.020 displaced=[]",
            "ADMIN_WALL",
        ]
        for reason in deterministic_reasons:
            with self.subTest(reason=reason):
                self.assertTrue(deterministic(reason))
                self.assertEqual(classify({"grasp_reasons": dict.fromkeys(range(32), reason)}),
                                 "DOMAIN_EXHAUSTED")
        for reason in unresolved:
            with self.subTest(reason=reason):
                self.assertFalse(deterministic(reason))
                reasons = dict.fromkeys(range(32), deterministic_reasons[0])
                reasons[0] = reason
                self.assertEqual(classify({"negative_kind": "CERTIFIED", "grasp_reasons": reasons}),
                                 "UNKNOWN")
        self.assertEqual(classify({"grasp_reasons": {0: deterministic_reasons[0]}}), "UNKNOWN")
        self.assertEqual(classify({"y": 1}), "VERIFIED")
