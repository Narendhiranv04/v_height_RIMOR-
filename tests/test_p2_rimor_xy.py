"""Synthetic protocol and comparison tests. No simulator or frozen roots needed."""

from copy import deepcopy
from hashlib import sha256
import inspect
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from vheight.p2.protocol import NOMINAL, canonical
from vheight.p2 import rimor_xy
from vheight.p2.rimor_xy import compare, endpoint, nominal_acceptance, plot_key, view3d


class RimorXYTests(unittest.TestCase):
    def test_view3d_is_pure_root_function(self):
        root = {
            "objects": [{"id": "b1", "shape": "box", "size": 0.03, "height": 0.08},
                        {"id": "t0", "shape": "cylinder", "size": 0.02, "height": 0.10}],
            "initial_cells": {"t0": [0, 0], "b1": [2, 3]},
            "goal": [5, 5],
        }
        untouched = deepcopy(root)
        expected = view3d(root)
        digest = sha256(canonical(expected).encode()).hexdigest()
        self.assertEqual(list(inspect.signature(view3d).parameters), ["rec"])
        self.assertEqual(expected["ids"], ["b1", "t0"])
        self.assertEqual(expected["cells0"], [15, 0])
        self.assertEqual(expected["goal_cell"], 35)
        self.assertEqual(expected["tid"], 1)
        self.assertEqual(len(expected["cell_xy"]), 36)
        expected["q_ref"][0] = 0
        self.assertEqual(root, untouched)
        for pose in [(-0.1, -0.1), NOMINAL, (0.1, 0.1)]:
            reconstructed = json.loads(json.dumps({**root, "pose": pose}))
            self.assertEqual(sha256(canonical(view3d(reconstructed)).encode()).hexdigest(), digest)

    def test_endpoint_preserves_target_and_original_cells(self):
        root = {"initial_cells": {"t0": [0, 0], "b1": [1, 1], "b2": [2, 2]}}
        self.assertEqual(endpoint(root, [["b1", [5, 5]]]),
                         {"t0": (0, 0), "b1": (5, 5), "b2": (2, 2)})
        self.assertEqual(root["initial_cells"]["b1"], [1, 1])

    def test_nominal_acceptance_compares_documented_failure_phase(self):
        decision = {"decision": "REPAIR", "label": "K3-b", "outcome": "FAIL_X",
                    "phase": "connector"}
        roots = {"sample": ({}, decision)}
        rows = {("sample", NOMINAL, 0): {"xy_status": "FAIL_X", "x": {"phase": "relocation:1"}}}
        self.assertFalse(nominal_acceptance(roots, rows)[0]["match"])
        del decision["phase"]
        self.assertTrue(nominal_acceptance(roots, rows)[0]["match"])
        self.assertFalse(nominal_acceptance(roots, {})[0]["match"])

    def test_comparison_uses_any_seed_and_teacher_upper_bound(self):
        roots = {
            "a": ({}, {"label": "K1-a", "decision": "REPAIR", "sequence": [["b", [0, 0]]]}),
            "b": ({}, {"label": "K0-a", "decision": "NOOP", "sequence": []}),
            "c": ({}, {"label": "NONE-a", "decision": "ABSTAIN", "sequence": []}),
        }

        def row(rid, test, seed, **fields):
            return {"root_id": rid, "pose": list(NOMINAL), "seed": seed, "test": test,
                    "outcome": "VERIFIED", **fields}

        teacher = [
            row("a", "T4_teacher", 0, verified_K=3),
            row("a", "T4_teacher", 2, verified_K=2),
            row("a", "T5_candidate_matrix", 0, candidate="same"),
            row("a", "T5_candidate_matrix", 1, candidate="same"),
            row("b", "T3_direct", 2),
            row("c", "T5_candidate_matrix", 1, candidate="alternate"),
        ]
        runs = {("a", NOMINAL, 0): {"outcome": "UNKNOWN", "xy_status": "FAIL_X"},
                ("a", NOMINAL, 1): {"outcome": "VERIFIED", "xy_status": "SUCCESS"}}
        result = {(r["root"], r["u_m"], r["h_m"]): r for r in compare(roots, runs, teacher)}
        repair = result[("K1-a", *NOMINAL)]
        self.assertEqual(repair["any_seed_success"], "yes")
        self.assertEqual(repair["seed_0_success"], "no")
        self.assertEqual(repair["seed_2_success"], "not run")
        self.assertEqual(repair["teacher_T4_K_upper_bound"], 2)
        self.assertEqual(repair["teacher_T5_V"], '["same"]')
        self.assertEqual(repair["comparison"], "shorter than best-found")
        self.assertEqual(result[("K0-a", *NOMINAL)]["comparison"], "supported at p")
        self.assertEqual(result["K0-a", 0.1, 0.1]["comparison"], "unsupported (UNKNOWN)")
        self.assertEqual(result[("NONE-a", *NOMINAL)]["comparison"], "contradicted at p")
        self.assertEqual(result["NONE-a", 0.1, 0.1]["comparison"], "not contradicted")

    def test_teacher_comparison_waits_for_full_matrix(self):
        with TemporaryDirectory() as tmp, patch.object(rimor_xy, "POSES", (NOMINAL,)), \
                patch.object(rimor_xy, "SEEDS", (0,)):
            directory = Path(tmp)
            (directory / "candidates.json").write_text(
                json.dumps({"a": {"candidates": [{"candidate": "c"}]}}))
            base = {"root_id": "a", "pose": NOMINAL, "seed": 0,
                    "source_commit": rimor_xy.SOURCE_COMMIT, "outcome": "UNKNOWN",
                    "input_hashes": {"manifest": rimor_xy.MANIFEST_SHA,
                                     "rimor_sealed": rimor_xy.SEALED_SHA}}
            t3 = {**base, "test": "T3_direct", "candidate": None}
            t4 = {**base, "test": "T4_teacher", "candidate": None}
            t5 = {**base, "test": "T5_candidate_matrix", "candidate": "c"}
            path = directory / "a_pose0_seed0.jsonl"
            path.write_text("\n".join(map(canonical, [t3, t4])) + "\n")
            self.assertIsNone(rimor_xy.pilot_records(directory, {"a": None}))
            with path.open("a") as handle:
                handle.write(canonical(t5) + "\n")
            self.assertEqual(len(rimor_xy.pilot_records(directory, {"a": None})), 3)

    def test_tables_report_codes_assurance_phases_and_pose_denominators(self):
        decisions = [{"root_id": "a", "label": "K1-a", "decision": "REPAIR", "sequence": [1]},
                     {"root_id": "b", "label": "K0-a", "decision": "NOOP", "sequence": []},
                     {"root_id": "c", "label": "NONE-a", "decision": "ABSTAIN", "sequence": []}]

        def run(outcome, xy, x_phase=None, y_phase=None, **fields):
            return {"outcome": outcome, "xy_status": xy,
                    "x": {"x": 0 if xy == "FAIL_X" else 1, "phase": x_phase, "status": "s"},
                    "y": {"y": 0 if xy == "FAIL_Y" else 1, "phase": y_phase, "status": "t"},
                    **fields}

        runs = {("a", NOMINAL, 0): run("VERIFIED", "SUCCESS", assurance="VERIFIED_CONTACT_FREE",
                                       max_penetration_mm=0.),
                ("a", NOMINAL, 1): run("VERIFIED", "SUCCESS", assurance="VERIFIED_WITH_CONTACT",
                                       max_penetration_mm=1.25),
                ("a", NOMINAL, 2): run("UNKNOWN", "FAIL_X", "connector"),
                ("b", NOMINAL, 0): run("UNKNOWN", "FAIL_Y", y_phase="target")}
        with patch.object(rimor_xy, "POSES", (NOMINAL,)):
            text = "\n".join(rimor_xy.tables(decisions, runs))
        self.assertIn("| K1-a | REPAIR | 1 | CF VC UX |", text)
        self.assertIn("| K0-a | NOOP | 0 | UY – – |", text)
        self.assertNotIn("NONE-a", text)
        self.assertIn("| K1-a | 3 | 2 | 1 | 1 | 1.250 |", text)
        self.assertIn("| All | 4 | 2 | 1 | 1 | 1.250 |", text)
        self.assertIn("| X connector | s | UNKNOWN | 1 |", text)
        self.assertIn("| Y target | t | UNKNOWN | 1 |", text)
        self.assertIn("| Total | | | 2 |", text)
        self.assertIn("| (+0, +0) | 2/4 | 2/3 | 0/1 | 1/4 | 1/2 |", text)

    def test_plot_distinguishes_unknown_and_finite_domain_rejection(self):
        self.assertEqual(plot_key("REPAIR", {"outcome": "UNKNOWN", "xy_status": "FAIL_X"}), "UX")
        self.assertEqual(plot_key("REPAIR", {"outcome": "UNKNOWN", "xy_status": "UNKNOWN"}), "U")
        self.assertEqual(plot_key("REPAIR", {"outcome": "DOMAIN_EXHAUSTED",
                                            "xy_status": "FAIL_X"}), "DX")
        self.assertEqual(plot_key("ABSTAIN", None), "A")


if __name__ == "__main__":
    unittest.main()
