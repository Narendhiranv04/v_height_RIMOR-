"""Adapter-level IK parameter checks against the pinned teacher (compute host only).

Named to sort after test_p2_figures, which asserts MuJoCo is not yet imported in-process.
"""

import os
import unittest

SKIP = not os.environ.get("RIMOR_TEACHER_SNAPSHOT")


@unittest.skipIf(SKIP, "Needs the pinned teacher export and MuJoCo 3.16.0")
class AdapterIkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import numpy as np
        from vheight import ik
        from vheight import scene_adapter as sa
        from vheight.source import ROOTS, read_root

        cls.np, cls.ik, cls.sa = np, ik, sa
        root = read_root(ROOTS[0])
        cls.objects, cls.cells = root["objects"], root["initial_cells"]

    def build(self):
        return self.sa.build_at(self.objects, self.cells, (0., 0.))

    def grasp_targets(self, env):
        S = self.sa.S
        obj = env.objects[env.obj_id("t0")]
        obj["pos"] = env.obj_pos("t0")
        return [(g["position"], g["R"]) for g in S.grasp_poses(obj, env.table_z)][::4]

    def test_method_edit_round_trip(self):
        original, edited = self.sa.method_text("ik_candidates")
        self.assertEqual(original.count("default_rng(7)"), 1)
        restored = edited
        for old, new, count in reversed(self.ik.CANDIDATE_EDITS):
            self.assertEqual(restored.count(new), count)
            restored = restored.replace(new, old)
        self.assertEqual(restored, original)

    def test_default_matches_source_bit_for_bit(self):
        np = self.np
        adapted = self.build()
        source = self.sa.BINDING.build(self.objects, self.cells)
        self.assertEqual(adapted.n_branches, 4)
        self.assertEqual(source.n_branches, 4)
        self.assertEqual(adapted.ik_params, self.ik.DEFAULT)
        for p, R in self.grasp_targets(adapted):
            left = self.sa.BaseEnv.ik_candidates(source, p, R, source.q_ready)
            right = adapted.ik_candidates(p, R, adapted.q_ready)
            self.assertEqual(len(left), len(right))
            for a, b in zip(left, right):
                self.assertEqual(np.asarray(a).tobytes(), np.asarray(b).tobytes())

    def test_alternative_parameters_reach_the_environment(self):
        with self.ik.sampler(ik_seed=11, ik_limit=16, ik_branches=16, ik_random_seeds=63):
            env = self.build()
        self.assertEqual((env.ik_seed, env.ik_random_seeds, env.n_branches), (11, 63, 16))
        self.assertEqual(self.build().ik_params, self.ik.DEFAULT)
        counts = [len(env.ik_candidates(p, R, env.q_ready)) for p, R in self.grasp_targets(env)]
        self.assertTrue(all(c <= 16 for c in counts))


if __name__ == "__main__":
    unittest.main()
