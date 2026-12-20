"""P3-E2 analysis: statistics and table builders on synthetic rows (no MuJoCo)."""

import random
import unittest

from vheight.p3 import analysis as an
from vheight.p3 import sweep


def make_row(scene, tier, placement, outcome, part="A", seed=0, robust=False, decision="REPAIR",
             failure=None, L=2, K="2"):
    return {"job_key": sweep.job_key(scene, placement, seed, 7), "scene_hash": scene, "tier": tier,
            "split": "S", "K": K, "category": "route", "n_objects": 4, "robust": robust,
            "part": part, "placement": list(placement), "seed": seed, "ik_seed": 7, "ik": {},
            "variant": None, "ref_job_key": None, "ik_record": None, "decision": decision,
            "decision_source": "X", "L": None if decision == "ABSTAIN" else L, "outcome": outcome,
            "x_bit": None, "y_bit": None, "v34_outcome": "SUCCESS" if outcome.startswith("VER") else "FAIL_X",
            "failure": failure, "grasps": [{"phase": "x", "step": 0, "tried": 3, "feasible": 1,
                                            "blocked": {"arm_ceiling": 2}, "ok": True,
                                            "status": "VERIFIED", "azimuth": 180.0}],
            "max_penetration_mm": 0.0, "cpu_s": 10.0}


def synthetic(n_per_tier=6, seed=1):
    rng = random.Random(seed)
    rows, index = [], {}
    for t, (tier, _, _) in enumerate(an.TIERS):
        for i in range(n_per_tier):
            scene = f"{t:02d}{i:062x}"
            abstain = i == 0
            robust = i % 2 == 1
            index[scene] = {"scene_hash": scene, "sealed": {"outcome": "SUCCESS"} if tier.startswith("A0") else None}
            for seed in ((0, 1, 2) if robust else (0,)):
                for p in an.PLACEMENTS:
                    if abstain:
                        out = "ABSTAIN"
                    else:
                        # Success near nominal, failures at |h| >= 10 (monotone by construction).
                        out = "X_FAIL" if abs(p[1]) >= 10 else rng.choice(an.VERIFIED)
                    fail = ({"side": "x", "phase": "relocation:0", "step": "0", "reason": "r",
                             "category": "no_grasp:ceiling", "evidence": "UNKNOWN"}
                            if out == "X_FAIL" else None)
                    rows.append(make_row(scene, tier, p, out, part="A" if seed == 0 else "B", seed=seed,
                                         robust=robust, decision="ABSTAIN" if abstain else "REPAIR",
                                         failure=fail))
    return rows, index


class StatTests(unittest.TestCase):
    def test_wilson(self):
        lo, hi = an.wilson(5, 10)
        self.assertAlmostEqual(lo, 0.2366, places=3)
        self.assertAlmostEqual(hi, 0.7634, places=3)
        self.assertEqual(an.wilson(0, 0), (None, None))
        self.assertEqual(an.wilson(0, 10)[0], 0.0)

    def test_mcnemar_exact(self):
        self.assertEqual(an.mcnemar_exact(0, 0), 1.0)
        self.assertAlmostEqual(an.mcnemar_exact(0, 5), 0.0625)
        self.assertAlmostEqual(an.mcnemar_exact(3, 3), 1.0)
        self.assertAlmostEqual(an.mcnemar_exact(1, 9), 2 * 11 / 1024)

    def test_fleiss_kappa(self):
        self.assertAlmostEqual(an.fleiss_kappa([[3, 0], [0, 3], [3, 0], [0, 3]]), 1.0)
        self.assertIsNone(an.fleiss_kappa([[3, 0], [3, 0]]))  # no variation: undefined
        # Wikipedia-style check: two categories, 3 raters.
        k = an.fleiss_kappa([[2, 1], [1, 2], [3, 0], [0, 3]])
        self.assertAlmostEqual(k, (2 / 3 - 0.5) / 0.5)

    def test_bootstrap_is_cluster_level_and_deterministic(self):
        vec = {"a": [1, 0, 1, 1], "b": [1, 1, 1, 1]}
        ci1, d1 = an.cluster_bootstrap(vec, "a", boot=200, seed=3)
        ci2, d2 = an.cluster_bootstrap(vec, "a", boot=200, seed=3)
        self.assertEqual((ci1, d1), (ci2, d2))
        self.assertEqual(ci1["b"], (1.0, 1.0))
        self.assertEqual(d1["a"], (0.0, 0.0))
        self.assertGreaterEqual(d1["b"][0], 0.0)

    def test_monotone(self):
        self.assertTrue(an.half_axis_monotone([True, True, False, False]))
        self.assertTrue(an.half_axis_monotone([False, False]))
        self.assertFalse(an.half_axis_monotone([True, False, True]))
        self.assertFalse(an.half_axis_monotone([False, True]))


class FailureTests(unittest.TestCase):
    def test_categories(self):
        row = {"outcome": "Y_FAIL", "y_fail": {"phase": "target", "reason": "no feasible side grasp",
                                               "evidence": "UNKNOWN"},
               "grasps": [{"phase": "y", "step": "target", "ok": False,
                           "blocked": {"grasp_pose_unreachable": 5, "object_collision": 3,
                                       "floor_board": 3}}]}
        info = an.failure_info(row)
        self.assertEqual((info["side"], info["step"], info["category"]),
                         ("y", "target", "no_grasp:collision"))
        row["grasps"][0]["blocked"] = {"grasp_pose_unreachable": 7, "object_collision": 3}
        self.assertEqual(an.failure_info(row)["category"], "no_grasp:ik_reach")
        x = {"outcome": "X_FAIL", "x_fail": {"phase": "relocation:1", "step": "1",
                                             "reason": "GRASP_FAILED:o01 did not come up", "evidence": "U"}}
        self.assertEqual(an.failure_info(x)["category"], "grasp_lost")
        self.assertEqual(an.failure_info(x)["reason"], "GRASP_FAILED")
        x["x_fail"] = {"phase": "connector", "step": None, "reason": "CONNECTOR_NO_PLAN"}
        self.assertEqual((an.failure_info(x)["step"], an.failure_info(x)["category"]),
                         ("connector", "connector_no_plan"))
        self.assertIsNone(an.failure_info({"outcome": "VERIFIED_CONTACT_FREE"}))


class TableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.index = synthetic()
        cls.tables = an.build_tables(cls.rows, cls.index, boot=50)

    def test_counts_reconcile(self):
        counts = self.tables["outcome_counts"]
        self.assertEqual(len(counts), len(an.TIERS) * 21)
        for r in counts:
            self.assertEqual(sum(r[c] for c in an.CLASSES), r["n_scenes"])
        total = sum(r[c] for r in counts for c in an.CLASSES)
        self.assertEqual(total, self.tables["meta"][0]["main_rows"])

    def test_curves_and_paired(self):
        curves = [r for r in self.tables["success_curves"] if r["tier"] == "A1_HELDOUT_EVAL"
                  and r["denominator"] == "non_abstain" and r["axis"] == "h"]
        by_h = {r["h_cm"]: r for r in curves}
        self.assertEqual(by_h[0.0]["verified"], 5)
        self.assertEqual(by_h[-12.5]["verified"], 0)
        allc = [r for r in self.tables["success_curves"] if r["tier"] == "A1_HELDOUT_EVAL"
                and r["denominator"] == "all_scenes" and r["axis"] == "h" and r["h_cm"] == 0.0]
        self.assertEqual(allc[0]["n"], 6)
        paired = {(r["tier"], r["u_cm"], r["h_cm"]): r for r in self.tables["paired_vs_nominal"]}
        p = paired[("A1_HELDOUT_EVAL", 0.0, -10.0)]
        self.assertEqual((p["success_to_fail"], p["fail_to_success"]), (5, 0))
        self.assertAlmostEqual(p["mcnemar_p"], 0.0625)
        sens = {r["tier"]: r for r in self.tables["sensitivity"]}["A1_HELDOUT_EVAL"]
        self.assertEqual((sens["n"], sens["any_change"], sens["monotone_all_half_axes"]), (5, 5, 5))
        self.assertEqual(sens["any_change_u_axis"], 0)

    def test_nominal_reference_and_seeds(self):
        ref = self.tables["nominal_reference"]
        self.assertEqual(sum(r["n"] for r in ref if r["agree"]), 5)
        seeds = {(r["u_cm"], r["h_cm"]): r for r in self.tables["seed_agreement"]}
        self.assertEqual(seeds[(0.0, -12.5)]["verified_agree_all3"], seeds[(0.0, -12.5)]["n"])
        self.assertEqual(seeds[(0.0, 0.0)]["n"], 3 * len(an.TIERS))

    def test_render_and_check(self):
        blocks = an.render(an.read_tables(self._written()))
        report = "# R\n\n" + "\n\n".join(f"<!-- BEGIN:{k} -->\nstale\n<!-- END:{k} -->" for k in blocks)
        problems, _ = an.check_report(report, blocks)
        self.assertEqual(len(problems), len(blocks))
        filled = an.fill_report(report, blocks)
        self.assertEqual(an.check_report(filled, blocks)[0], [])
        empty = "\n".join(f"<!-- BEGIN:{k} -->\n<!-- END:{k} -->" for k in blocks)
        self.assertEqual(an.check_report(an.fill_report(empty, blocks), blocks), ([], sorted(blocks)))
        self.assertIn("block x unknown", an.check_report(filled + "\n<!-- BEGIN:x -->\n1\n<!-- END:x -->",
                                                         blocks)[0])

    def _written(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        an.write_tables(self.tables, self._tmp.name)
        return self._tmp.name

    def test_ik_pass(self):
        main = an.main_rows(self.rows)
        ik_rows = []
        for row in main.values():
            if row["placement"] == [0.0, -10.0] and row["outcome"] != "ABSTAIN":
                variant = "ik11" if row["outcome"] in an.VERIFIED else "ikB4"
                ik_rows.append({**row, "part": "IK_LOW", "variant": variant, "ref_job_key": row["job_key"],
                                "outcome": "VERIFIED_CONTACT_FREE", "ik_record": {"ik_seed": 7}})
        tables = an.build_tables(self.rows, self.index, ik_rows, boot=20)
        allrow = next(r for r in tables["ik_pass"] if r["tier"] == "ALL" and r["group"] == "IK_LOW")
        robust = next(r for r in tables["ik_pass"] if r["group"] == "IK_LOW_ROBUST")
        self.assertEqual(robust["executed"], sum(1 for r in ik_rows if r["robust"]))
        self.assertEqual(allrow["verified_default"], 0)
        self.assertEqual(allrow["verified_ikB4_only"], allrow["executed"])
        self.assertEqual(tables["meta"][0]["ik_pass"]["rows_without_ik_record"], 0)
        self.assertIn("ik_pass", an.render(tables))


if __name__ == "__main__":
    unittest.main()
