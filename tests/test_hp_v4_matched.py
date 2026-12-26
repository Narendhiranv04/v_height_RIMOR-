"""The matched kernels of rimor-hp-v4: batches change the time, never a verdict or an order."""

import os
import subprocess
import sys
from types import SimpleNamespace
import unittest

import numpy as np

from vheight.hp.obstruct import Hinting, Search
from vheight.hp.streams import CELL_TRIES, QUESTIONS

SNAPSHOT = os.environ.get("RIMOR_TEACHER_SNAPSHOT")


class PureTests(unittest.TestCase):
    def test_hints_are_the_remembered_answers(self):
        asked = []

        class Hypo:
            def relocation(self, name, cell, moved, arm, seed):
                asked.append((name, cell, dict(moved), arm, seed))
                return SimpleNamespace(ok=True, hint=(name, 1), arm=f"after {name}")

            def target(self, moved, seed):
                asked.append(("t0", dict(moved), seed))
                return SimpleNamespace(ok=True, hint=("t0", 2))

        stream = Hinting.__new__(Hinting)
        stream.hypo, stream.passes = Hypo(), 4
        self.assertEqual(stream._found([["a", [0, 1]], ["b", [2, 3]]]), [[("a", 1)], [("b", 1)], [("t0", 2)]])
        self.assertEqual(asked, [("a", (0, 1), {}, None, 4), ("b", (2, 3), {"a": (0, 1)}, "after a", 4),
                                 ("t0", {"a": (0, 1), "b": (2, 3)}, 4)])

    def test_limits_of_the_old_search_are_unchanged(self):
        self.assertEqual((Hinting.cell_tries, Hinting.questions, CELL_TRIES, QUESTIONS), (12, 60, 12, 60))


@unittest.skipUnless(SNAPSHOT, "needs the pinned teacher snapshot")
class HostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from vheight.hp.motion import warm
        from vheight.hv.bank import query_view
        from vheight.source import ROOTS, read_root
        warm()
        cls.views = [query_view(read_root(r)) for r in ROOTS]

    def layer(self, view, h):
        from vheight.hp import mounts
        from vheight.hp.hypo import quick_ik
        from vheight.hp.obstruct import Fields, Planned
        with mounts.use("floor_cabinet"):
            layer = Planned(view, h, ceiling_relaxed=True)
        quick_ik(layer.env)
        layer.fields = Fields(view, layer)
        return layer

    def guide(self, kind, view, h):
        from vheight.hp import mounts, obstruct
        layer = self.layer(view, h)
        with mounts.use("floor_cabinet"):
            return getattr(obstruct, kind)(view, h, None, 7, True, layer=layer)

    def test_same_answers_one_by_one_and_in_batches(self):
        """Every question of a fixed list: same verdict, same grasp and posture first, same failures."""
        yes = no = 0
        for view, h in zip(self.views[:3], (.2, .37, .6)):
            one, many, lazy = (self.guide(kind, view, h) for kind in ("FastNoWay", "FastAhead", "FastLazy"))
            names = [n for n in one.names if n != "t0"]
            taken = {tuple(c) for c in view["initial_cells"].values()} | {tuple(view["goal"])}
            free = [(r, c) for r in range(6) for c in range(6) if (r, c) not in taken]
            questions = [("t0", one.goal, {}, tuple(names[:k])) for k in range(len(names) + 1)]
            questions += [(n, c, {}, ()) for n in names[:4] for c in free[::5]]
            questions += [("t0", one.goal, {names[0]: c}, tuple(names[1:3])) for c in free[::4]]
            for name, cell, moved, gone in questions:
                answers = []
                for hypo in (one, many, lazy):
                    answers.append(hypo.target(moved, gone) if name == "t0" else hypo.relocation(name, cell, moved))
                a = answers[0]
                for b in answers[1:]:
                    self.assertEqual((a.ok, a.hint, a.unpickable, a.stages, a.objects), (b.ok, b.hint, b.unpickable, b.stages, b.objects))
                    if a.ok:
                        np.testing.assert_allclose(a.arm, b.arm, atol=1e-6)
                yes, no = yes + a.ok, no + (not a.ok)
            self.assertGreater(many.layer.counters.get("ahead", 0), 0)
            for hypo in (one, lazy):
                hypo.new_pass(1)
            a, b = one.target({}, names[:1], seed=1), lazy.target({}, names[:1], seed=1)
            self.assertEqual((a.ok, a.hint), (b.ok, b.hint))
        self.assertGreater(yes, 10)
        self.assertGreater(no, 10)

    def test_chain_one_by_one_is_the_chain_in_a_batch(self):
        """Same path, same reason to fail, same rows put aside as slow."""
        kinds, slow = set(), 0
        for view, h in zip(self.views[:2], (.2, .5)):
            f, g = (self.layer(view, h).fields for _ in range(2))
            grasps = f.grasps("t0")
            rows = [(q, grasps[i]["position"], [grasps[i]["position"] + d], grasps[i]["R"]) for i, kept in f.solve("t0").items()
                    for q in kept for d in (np.array([0, 0, .025]), -.13 * grasps[i]["approach"], np.array([.12, .05, 0]))]
            many, one = f.chains(rows), [g.chains.one(r) for r in rows]
            for row, a, b in zip(rows, many, one):
                self.assertEqual(a is None, b is None)
                if a is not None:
                    np.testing.assert_allclose(a, b, atol=1e-6)
                key = f.chains.key(*row)
                x, y = f.layer._arm_chains.get(key), g.layer._arm_chains.get(key)
                if isinstance(x, tuple):
                    kinds.add(x[0][0])
                    self.assertEqual(x[0][0], y[0][0])
            self.assertEqual(f.chains.slow, g.chains.slow)
            slow += len(f.chains.slow)
        self.assertGreaterEqual(len(kinds), 2)
        self.assertGreater(slow, 0)

    def test_fields_of_the_search_do_not_depend_on_the_batch(self):
        view, h = self.views[0], .45
        f, g = (self.layer(view, h).fields for _ in range(2))
        g.scalar, compared = True, 0
        for x in (f, g):
            x.entry = False
        where = dict(f.start)
        for name in ["t0", *[n for n in f.start if n != "t0"][:2]]:
            for cell in ((0, 0), (2, 5), (5, 3), f.goal):
                a, b = f.act(name, cell, where), g.act(name, cell, where)
                self.assertEqual([m.hint for m in a], [m.hint for m in b])
                for m, n in zip(a, b):
                    np.testing.assert_allclose(m.margin, n.margin, atol=1e-5)
                    compared += 1
        self.assertGreater(compared, 3)

    def test_shadow_of_a_batch_at_contact_distance(self):
        """Radii put exactly on the distance: the verdict may flip only by rounding (under a micrometre)."""
        f = self.layer(self.views[0], .4).fields
        picks = f.picks("t0")[:12]
        path, widths = [p.hover for p in picks], [p.grasp["open_width"] for p in picks]
        many = f.shadow(path, widths)
        one = np.concatenate([f.shadow([q], w) for q, w in zip(path, widths)])
        self.assertLess(np.abs(many - one).max(), 1e-6)

    def test_methods_run(self):
        from vheight.hp import mounts, plan
        with mounts.use("floor_cabinet"):
            for method in ("M6B", "M6H", "M6L", "M6V", "M6U", "M7S", "M7O", "M7P", "M7T"):
                result = plan.solve(self.views[0], .5, 60, 0, method, ceiling_relaxed=True)
                self.assertTrue(result["solved"], method)
                if method in ("M6H", "M6U"):
                    self.assertGreater(result["counters"].get("hints_used", 0) + result["counters"]["steps_from_cache"], 0)

    def test_other_setback_and_roof(self):
        """In a process of its own: cells, board, roof and robot stand where the two settings say, and a plan replays."""
        code = """
import numpy as np
from vheight.hp import mounts, plan
from vheight.hp.motion import Motion
from vheight.hp.planar import cell_xy
from vheight.hv.bank import query_view
from vheight.source import ROOTS, read_root
view = query_view(read_root(ROOTS[0]))
mounts.select("floor_cabinet")
layer = Motion(view, .4, ceiling_relaxed=True)
env, m = layer.env, layer.env.model
assert layer.mount == "floor_cabinet@C+0.050E0.500", layer.mount
for name, cell in view["initial_cells"].items():
    np.testing.assert_allclose(env.obj_pos(name)[:2], cell_xy(cell), atol=2e-4)
at = lambda name: (m.geom(name).pos, m.geom(name).size)
(board, half), (roof, thick) = at("floor_board"), at("ceiling")
np.testing.assert_allclose([board[2] + half[2], roof[2] - thick[2], board[0] - half[0]], [.4, .9, .42 + .05 - .265], atol=1e-6)
np.testing.assert_allclose(env.q_ready, env.q_ref)
r = plan.solve(view, .4, 60, 0, "M7S", ceiling_relaxed=True)
print("solved", r["solved"])
"""
        run = subprocess.run([sys.executable, "-W", "ignore", "-c", code], capture_output=True, text=True,
                             env={**os.environ, "VHEIGHT_SETBACK": "0.05", "VHEIGHT_ROOF": "0.5"})
        self.assertIn("solved True", run.stdout, run.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()
