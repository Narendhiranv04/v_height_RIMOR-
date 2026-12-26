"""Mount geometry, the reach probe and the shared cache on the real models. Compute host only."""

import os
import unittest

import numpy as np

SNAPSHOT = os.environ.get("RIMOR_TEACHER_SNAPSHOT")


def extents(model):
    found = {}
    for g in range(model.ngeom):
        name = model.geom(g).name
        if name in ("base", "floor_board", "back_wall", "ceiling", "front_step", "arm_ceiling"):
            z, half = model.geom_pos[g][2], model.geom_size[g][2]
            found[name] = (round(float(z - half), 4), round(float(z + half), 4))
    return found


@unittest.skipUnless(SNAPSHOT, "needs the pinned teacher snapshot")
class HostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from vheight.hp.motion import warm
        from vheight.hv.bank import query_view
        from vheight.source import ROOTS, read_root
        warm()
        cls.view = max((query_view(read_root(r)) for r in ROOTS), key=lambda v: len(v["objects"]))

    def layer(self, h, mount="floor_cabinet", **options):
        from vheight.hp import mounts
        from vheight.hp.motion import Motion
        with mounts.use(mount):
            return Motion(self.view, h, **options)

    def test_shelf_moves_and_cabinet_stands(self):
        base = extents(self.layer(.55).env.static_ck.m)
        for h in (.31, .47, .675):
            layer = self.layer(h)
            self.assertEqual(layer.start["outcome"], "VERIFIED")
            sim, check = extents(layer.env.model), extents(layer.env.static_ck.m)
            self.assertEqual({k: v for k, v in check.items() if k != "arm_ceiling"}, sim)       # one geometry everywhere
            self.assertEqual(check["front_step"], (0, .08))
            self.assertEqual(check["base"], (0, round(h - .03, 4)))
            for part in ("floor_board", "back_wall", "ceiling", "arm_ceiling"):
                np.testing.assert_allclose(np.subtract(check[part], base[part]), h - .55, atol=2e-4)

    def test_nominal_parity(self):
        from vheight.p2.teacher import model_hash
        for relaxed in (False, True):
            hashes = {model_hash(self.layer(.55, m, ceiling_relaxed=relaxed).env) for m in ("translated", "floor_cabinet")}
            self.assertEqual(len(hashes), 1)

    def test_relaxing_removes_only_the_arm_ceiling(self):
        full, less = (extents(self.layer(.4, ceiling_relaxed=r).env.static_ck.m) for r in (False, True))
        self.assertEqual(set(full) - set(less), {"arm_ceiling"})
        self.assertEqual({k: full[k] for k in less}, less)

    def test_replay_refuses_another_mount(self):
        from vheight.hp import mounts
        from vheight.hp.execute import static_problems, trace_hash, view_hash
        trace = {"rule": "hp-witness-1", "h": .4, "ceiling_relaxed": False, "view_sha256": view_hash(self.view),
                 "steps": [], "class": None, "mount": "floor_cabinet"}
        trace["sha256"] = trace_hash(trace)
        self.assertIn("mount", static_problems(self.view, .4, trace))
        with mounts.use("floor_cabinet"):
            self.assertNotIn("mount", static_problems(self.view, .4, trace))
            old = {k: v for k, v in trace.items() if k not in ("mount", "sha256")}
            self.assertIn("mount", static_problems(self.view, .4, {**old, "sha256": trace_hash(old)}))

    def test_probe_off_is_the_old_guidance(self):
        from vheight.hp.hypo import Hypothetical, Reached
        layer, target = self.layer(.35), []
        for guide in (Hypothetical(self.view, .55), Reached(self.view, .55, None, 7, layer=layer, probes=0)):
            answers = [guide.target(removed=[n] if n != "t0" else []) for n in guide.names]
            target.append([(a.ok, a.sure, None if a.arm is None else a.arm.tolist(), a.stages) for a in answers])
        self.assertEqual(*target)
        self.assertFalse(layer._solved)                                # and never touches the real height

    def test_probe_sees_no_other_object(self):
        """The probe must give the same verdict when the real layer holds the target alone."""
        from vheight.hp.hypo import Reached
        from vheight.hp.motion import Motion
        from vheight.hp import mounts
        alone = {**self.view, "objects": [o for o in self.view["objects"] if o["id"] == "t0"],
                 "initial_cells": {"t0": self.view["initial_cells"]["t0"]}}
        found = []
        with mounts.use("floor_cabinet"):
            for view in (self.view, alone):                   # without the arm ceiling: its height depends on the others
                layer = Motion(view, .35, ceiling_relaxed=True)
                guide = Reached(self.view, .55, None, 7, layer=layer)
                guide.probes = 6
                route = [layer.initial["t0"][:2], layer.env.cell_xy(self.view["goal"])]
                found.append({g: guide.reaches("t0", g, route) for g in layer.grasps("t0")})
        self.assertEqual(*found)
        self.assertTrue(any(v is not None for v in found[0].values()))

    def test_the_shortcuts_change_no_answer(self):
        """Shared caches, footprint first, remembered blockers: same yes, free-move verdict and arm pose."""
        from vheight.hp.hypo import Hypothetical, Shared
        from vheight.hp.plan import parts
        layer, found = self.layer(.4), []
        parts().tune(layer.env)
        cells = [(r, c) for r in range(6) for c in range(6)
                 if [r, c] not in [*map(list, self.view["initial_cells"].values()), list(self.view["goal"])]][::5]
        from vheight.hp import mounts
        with mounts.use("floor_cabinet"):
            for guide in (Hypothetical(self.view, .4), Shared(self.view, .4, None, 7, layer=layer)):
                names = [n for n in guide.names if n != "t0"]
                answers = [guide.target(removed=s) for s in [(), *((n,) for n in names), tuple(names[:2])]]
                answers += [guide.target(moved={names[0]: c}) for c in cells]
                answers += [guide.relocation(n, c) for n in names for c in cells]
                found.append([(a.ok, a.sure, None if a.arm is None else a.arm.tolist()) for a in answers])
        self.assertEqual(*found)
        self.assertTrue({a[0] for a in found[0]} == {True, False})

    def test_hand_clearance_only_ignores_the_arm(self):
        """M4H says yes wherever M4 does, never asks for arm-object contact, and still sees the hand's room."""
        from vheight.hp import mounts
        from vheight.hp.hypo import HandClear, Hypothetical
        found = []
        with mounts.use("floor_cabinet"):
            for kind in (Hypothetical, HandClear):
                guide = kind(self.view, .4, ceiling_relaxed=True)
                names = [n for n in guide.names if n != "t0"]
                found.append([guide.target(removed=s) for s in [(), *((n,) for n in names), names]])
        for full, hand in zip(*found):
            self.assertTrue(hand.ok or not full.ok)
            self.assertFalse(hand.objects and set(hand.stages) <= {"approach", "lift", "carry", "lower", "retreat"})
        self.assertFalse(found[1][0].ok)                      # this target needs a removal for the hand alone

    def test_a_layer_of_another_height_is_refused(self):
        from vheight.hp.hypo import Shared
        with self.assertRaises(RuntimeError):
            Shared(self.view, .4, None, 7, layer=self.layer(.41, "translated"))

    def test_smoothing_is_local(self):
        from vheight.hp.motion import smoothing_rounds
        from vheight.scene_adapter import S
        before = S.shortcut
        with smoothing_rounds(None):
            self.assertIs(S.shortcut, before)
        with smoothing_rounds(5):
            self.assertIsNot(S.shortcut, before)
        self.assertIs(S.shortcut, before)


if __name__ == "__main__":
    unittest.main()
