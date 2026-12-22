"""Continuous replay: stage names and drift locally; the real replay on the compute host."""

from contextlib import nullcontext
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from vheight.hv import config, continuity
from vheight.hv.config import CF, VERIFIED

HOST = bool(os.environ.get("RIMOR_TEACHER_SNAPSHOT"))
CFG = config.load(Path(__file__).parents[1] / "configs" / "height_verification_v1.yaml")


class StageTests(unittest.TestCase):
    def step(self, **changes):
        return {"ok": False, "status": "EXECUTION_NOT_VERIFIED", "displaced": [], "end_cell": [5, 5],
                "z_err": 0.0, **changes}

    def test_target_stages(self):
        goal = (5, 5)
        self.assertIsNone(continuity.y_stage(self.step(ok=True), goal))
        self.assertEqual(continuity.y_stage(self.step(displaced=["o00"]), goal), "Y:DISPLACEMENT")
        self.assertEqual(continuity.y_stage(self.step(end_cell=[5, 4]), goal), "Y:GOAL")
        self.assertEqual(continuity.y_stage(self.step(end_cell=None, displaced=["o00"]), goal), "Y:GOAL")
        self.assertEqual(continuity.y_stage(self.step(z_err=0.05), goal), "Y:GOAL")
        self.assertEqual(continuity.y_stage(self.step(status="GRASP_FAILED:x"), goal), "Y:GRASP")
        self.assertEqual(continuity.y_stage(self.step(status="no feasible side grasp"), goal), "Y:PLAN")
        self.assertEqual(continuity.x_stage({"x": 0, "phase": "connector"}), "X:connector")
        self.assertIsNone(continuity.x_stage({"x": 1, "phase": None}))

    def test_mismatch_stage(self):
        def case(outcome, stage=None):
            return {"outcome": outcome, "stage": stage}
        self.assertTrue(continuity.compare(case(CF), case(CF))["agree"])
        self.assertEqual(continuity.compare(case(CF), case("Y_FAIL", "Y:PLAN")),
                         {"agree": False, "agree_verified": False, "mismatch_stage": "Y:PLAN"})
        self.assertEqual(continuity.compare(case(CF), case(VERIFIED[1])),
                         {"agree": False, "agree_verified": True, "mismatch_stage": "CONTACT"})
        self.assertEqual(continuity.compare(case("Y_FAIL", "Y:GRASP"), case(CF))["mismatch_stage"], "Y:GRASP")

    def test_drift(self):
        a = {"objects": {"o": {"pos": [0.003, 0.004, 0.1], "quat": [1, 0, 0, 0]}}}
        b = {"objects": {"o": {"pos": [0.0, 0.0, 0.101], "quat": [-1, 0, 0, 0]}}}
        got = continuity.drift(a, b)["o"]
        self.assertAlmostEqual(got["xy_mm"], 5.0)
        self.assertAlmostEqual(got["z_mm"], -1.0)
        self.assertAlmostEqual(got["rotation_deg"], 0.0)

    def test_no_reset(self):
        class Env:
            def reset(self):
                return "reset"
            reset_all = teleport = reset

        env = Env()
        with continuity.no_reset(env):
            for name in ("reset", "reset_all", "teleport"):
                with self.assertRaises(AssertionError):
                    getattr(env, name)()
        self.assertEqual(env.reset(), "reset")


@unittest.skipUnless(HOST, "Needs the pinned teacher export and MuJoCo 3.16.0")
class HostTests(unittest.TestCase):
    def test_x_is_the_evaluated_x_and_y_runs_in_the_same_environment(self):
        from vheight.hv.trial import record_hash, run_trial
        from vheight.source import ROOTS, read_root

        for name in ROOTS:
            root = read_root(name)
            sequence = next((b["sequence"] for b in root["labels"]["B"] if b["role"] == "minimal"), [])
            if sequence:
                break
        job = {"scene_hash": "test", "h_cm": 0.0, "sequence": sequence, "rrt_seed": 0,
               "plan_hash": config.plan_hash(sequence), "ik": config.ik_params(CFG, "default", 7)}
        with tempfile.TemporaryDirectory() as store:
            with mock.patch.object(continuity, "modified_check", lambda name: nullcontext()):
                row = continuity.run(job, root, {"store": Path(store)})
            reference = run_trial(root, "test", sequence, 0.0, job["ik"], 0, None, Path(store))
        self.assertEqual(row["xy_sha256"], record_hash(reference["xy"]))
        self.assertEqual(row["reset"]["outcome"], reference["outcome"])
        self.assertEqual(row["reset_all_branches"]["y_bit"], reference["y_bit"])  # stubbed check: plain Y
        self.assertTrue(row["reset_ready"]["at_ready"])
        self.assertEqual(set(row["drift"]), set(root["initial_cells"]))
        if row["x_bit"] == 1:
            self.assertIn(row["y_bit"], (0, 1))
            self.assertLess(row["arm_error_rad"], 0.02)


if __name__ == "__main__":
    unittest.main()
