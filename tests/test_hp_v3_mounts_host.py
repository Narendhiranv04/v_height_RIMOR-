"""The study mounts and the shortcuts of the mounting study on the real models. Compute host only."""

import os
import unittest

import numpy as np

SNAPSHOT = os.environ.get("RIMOR_TEACHER_SNAPSHOT")


@unittest.skipUnless(SNAPSHOT, "needs the pinned teacher snapshot")
class HostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from vheight.hp.motion import warm
        from vheight.hv.bank import query_view
        from vheight.source import ROOTS, read_root
        warm()
        cls.view = min((query_view(read_root(r)) for r in ROOTS), key=lambda v: abs(len(v["objects"]) - 5))

    def layer(self, h, mount, **options):
        from vheight.hp import mounts
        from vheight.hp.motion import Motion
        with mounts.use(mount):
            return Motion(self.view, h, allow_untested=True, **options)

    def test_variants_lack_their_parts_and_nothing_else(self):
        from vheight.hp import mounts
        from vheight.hp.views import extents
        for h in (.2, .55, .68):
            full = self.layer(h, mounts.FLOOR).env
            for name, gone in mounts.VARIANTS.items():
                layer = self.layer(h, name)
                self.assertEqual((layer.mount, layer.start["outcome"]), (name, "VERIFIED"))
                for a, b in ((layer.env.model, full.model), (layer.env.static_ck.m, full.static_ck.m)):
                    self.assertEqual(extents(a), {k: v for k, v in extents(b).items() if k not in gone})

    def test_filtered_contacts_are_those_of_the_variant(self):
        from vheight.hp import mounts
        rng = np.random.default_rng(0)
        for h in (.2, .47, .68):
            full, seen = self.layer(h, mounts.FLOOR).env, set()
            poses = full.q_home + rng.normal(scale=.7, size=(300, 7))
            for name, gone in mounts.VARIANTS.items():
                env = self.layer(h, name).env
                for q in poses:
                    hits = full._static_hits(q)
                    seen.update(hits)
                    self.assertEqual([x for x in hits if x not in gone], env._static_hits(q))
            self.assertLessEqual({"base", "floor_board"}, seen)

    def test_verdicts_are_those_of_the_motion_layer(self):
        """Realisations through the shared path against the source chains in the variant itself."""
        from vheight.hp import mount_study as study, mounts
        from vheight.hp.motion import RETREATS, Failure
        from vheight.scene_adapter import S
        total = 0
        for h, mount, ceiling in ((.305, mounts.FLOOR, True), (.305, "wall_board", False), (.68, "wall_board", False)):
            records = study.motions(self.view, h)["records"]
            good = {(r["grasp"], r["branch"]) for r in records
                    if "branch" in r and study.verdict(r, study.absent(mount, ceiling)) is None}
            layer = self.layer(h, mount, ceiling_relaxed=not ceiling)
            env, count = layer.env, 0
            env._focus("t0")
            goal = env.cell_xy(tuple(self.view["goal"]))
            for gid, kept in layer.solutions("t0").items():
                grasp = layer.grasps("t0")[gid]
                at, axis, lift = grasp["position"], grasp["approach"], np.array([0, 0, S.CARRY_LIFT])
                put = np.array([*goal, at[2]])
                for q in kept:
                    try:
                        layer.arm_chain("approach", q, at, [at - axis * S.PRE_DIST], grasp)
                        q = layer.arm_chain("lift", q, at, [at + lift], grasp)[1][-1]
                        q = layer.arm_chain("carry", q, at + lift, [put + lift], grasp)[1][-1]
                        q = layer.arm_chain("lower", q, put + lift, [put], grasp)[1][-1]
                    except Failure:
                        continue
                    for d in RETREATS:
                        try:
                            layer.arm_chain("retreat", q, put, [put - axis * (d or S.PRE_DIST)], grasp)
                            count += 1
                            break
                        except Failure:
                            continue
            self.assertEqual(count, len(good))
            total += count
        self.assertGreater(total, 0)

    def test_shortcuts_do_not_change_the_sets(self):
        from vheight.hp import mount_study as study, mounts
        keep = lambda r: (r["least"], r["sets"])
        for h in (.305, .62):
            short = study.mountings(self.view, h, False)
            for row in short:
                self.assertEqual(keep(row), keep(study.clearing(self.view, h, row["mount"], False)))
            self.assertEqual(keep(short[0]), keep(study.clearing(self.view, h, mounts.FLOOR, False, prune=False)))


if __name__ == "__main__":
    unittest.main()
