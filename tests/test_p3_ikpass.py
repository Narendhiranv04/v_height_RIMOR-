"""P3-E2 IK robustness pass job selection (no MuJoCo)."""

import unittest

from vheight.p3 import ikpass, sweep


def row(scene, u, h, outcome, part="A", seed=0, robust=False):
    return {"job_key": sweep.job_key(scene, (u, h), seed, 7), "scene_hash": scene,
            "placement_cm": [u, h], "seed": seed, "part": part, "outcome": outcome,
            "robust": robust, "cpu_s": 10.0}


class IKPassTests(unittest.TestCase):
    def test_selection_and_variants(self):
        rows = [row("a", 0.0, -10.0, "X_FAIL"), row("a", 0.0, -7.5, "VERIFIED_WITH_CONTACT"),
                row("a", 0.0, -12.5, "ABSTAIN"), row("a", 0.0, -5.0, "X_FAIL"),
                row("a", 2.5, 0.0, "X_FAIL"), row("a", 0.0, -10.0, "X_FAIL", part="B", seed=1),
                row("b", 0.0, 0.0, "Y_FAIL", robust=True), row("c", 0.0, 0.0, "Y_FAIL"),
                row("b", 0.0, -12.5, "VERIFIED_CONTACT_FREE", robust=True)]
        jobs = ikpass.build(rows)
        got = sorted((j["scene_hash"], j["placement_cm"][1], j["part"], j["variant"]) for j in jobs)
        self.assertEqual(got, [("a", -10.0, "IK_LOW", "ikB4"), ("a", -7.5, "IK_LOW", "ik11"),
                               ("b", -12.5, "IK_LOW", "ik11"), ("b", 0.0, "IK_NOM", "ikB4")])
        b4 = next(j for j in jobs if j["variant"] == "ikB4")
        self.assertEqual((b4["ik_seed"], b4["ik"]), (7, ikpass.IKB4))
        keys = {sweep.key_of(j) for j in jobs}
        self.assertEqual(len(keys), 4)
        self.assertFalse(keys & {r["job_key"] for r in rows if r["outcome"] == "X_FAIL"
                                 and r["placement_cm"] == [0.0, -10.0]})  # ikB4 key differs

    def test_repro_rows_reuse_default_key(self):
        rows = [row(s, 0.0, -10.0, "X_FAIL") for s in "abcdef"]
        jobs = ikpass.build(rows, repro=2)
        repro = [j for j in jobs if j["variant"] == "ik7_repro"]
        self.assertEqual(len(repro), 2)
        self.assertTrue(all(sweep.key_of(j) == j["ref_job_key"] for j in repro))
        self.assertEqual(ikpass.summary(jobs)["jobs"], 8)


if __name__ == "__main__":
    unittest.main()
