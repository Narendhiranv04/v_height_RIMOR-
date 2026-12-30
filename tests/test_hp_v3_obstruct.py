"""Clearance fields, routes on the grid and the search of M7. The host part needs the pinned models."""

from importlib.util import find_spec
import os
from types import SimpleNamespace
import unittest

import numpy as np

from vheight.hp.obstruct import PLACED, Fields, Search, shortest, slack
from vheight.hp.planar import AZIMUTHS, SLACK, Planar, Routes, cell_xy, fewest
from vheight.hp.shadow import CELLS, CENTRES, NUMBER

SNAPSHOT = os.environ.get("RIMOR_TEACHER_SNAPSHOT")


def scene(cells, goal=(4, 4)):
    objects = [{"id": n, "shape": "cylinder" if k % 2 else "box", "size": .015, "height": .1, "color": "red"}
               for k, n in enumerate(cells)]
    return {"objects": objects, "initial_cells": cells, "goal": goal, "ids": {}}


def plane(view):
    """``Fields`` without an arm: what it does in the table plane."""
    f = Fields.__new__(Fields)
    f.view, f.planar, f.goal = view, Planar(view), tuple(view["goal"])
    f.radius, f.start = f.planar.radius, {n: NUMBER[tuple(c)] for n, c in view["initial_cells"].items()}
    f.slack = slack(f.start)
    f._routes, f._templates, f._grasps, f.counters = {}, {}, {}, {"routes": 0}
    f.layer = SimpleNamespace(grasps=lambda n: {0: {"position": np.append(CENTRES[f.start[n]], .6)}})
    return f


class PlaneTests(unittest.TestCase):
    view = scene({"t0": (1, 2), "o00": (2, 2), "o01": (3, 3), "o02": (2, 4)})

    def test_shortest(self):
        free = np.ones((9, 9), bool)
        free[4, 1:] = False
        path = shortest(free, (0, 8), (8, 8))
        self.assertEqual((path[0], path[-1]), ((0, 8), (8, 8)))
        self.assertIn((4, 0), path)
        self.assertTrue(all(max(abs(a - c), abs(b - d)) == 1 for (a, b), (c, d) in zip(path, path[1:])))
        free[4, 0] = False
        self.assertIsNone(shortest(free, (0, 8), (8, 8)))

    def test_field_is_the_footprint_rule(self):
        f, rng = plane(self.view), np.random.default_rng(0)
        for azimuth in AZIMUTHS:
            at = cell_xy((2, 2)) + rng.uniform(-.2, .2, 2)
            field = f.hand("t0", azimuth, at)
            for other in ("o00", "o01"):
                expected = f.planar.blocks("t0", azimuth, CENTRES - at, other)
                np.testing.assert_array_equal(field < f.radius[other], expected)

    @unittest.skipUnless(find_spec("scipy"), "needs scipy")
    def test_routes_pass_the_footprint_rule(self):
        f, found, around = plane(self.view), 0, 0
        where = {o: c for o, c in f.start.items() if o != "t0"}
        connected = Routes(Planar(self.view, tol=SLACK))
        for azimuth in AZIMUTHS:
            for cell in ((4, 4), (5, 0), (0, 5), (5, 5)):
                route = f.route("t0", azimuth, cell, where)
                if route is None:
                    continue
                found, around = found + 1, around + (len(route) > 2)
                np.testing.assert_allclose([route[0], route[-1]], [cell_xy((1, 2)), cell_xy(cell)])
                self.assertFalse(f.obstructed(f.along("t0", azimuth, route), where))
                self.assertTrue(connected.connected("t0", cell, azimuth, {o: CELLS[c] for o, c in where.items()}))
        self.assertGreater(found, around)
        self.assertGreater(around, 0)

    def test_a_moved_object_needs_more_room(self):
        f = plane(self.view)
        margin = np.full(36, f.radius["o00"] + PLACED / 2)
        self.assertFalse(f.obstructed(margin, {"o00": f.start["o00"]}))
        self.assertTrue(f.obstructed(margin, {"o00": NUMBER[0, 0]}))
        self.assertEqual(f.blockers(np.zeros(36), {"o00": 3}), {"o00"})


@unittest.skipUnless(SNAPSHOT, "needs the pinned teacher snapshot")
class HostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from vheight.hp.motion import warm
        from vheight.hv.bank import query_view
        from vheight.source import ROOTS, read_root
        warm()
        cls.view = max((query_view(read_root(r)) for r in ROOTS), key=lambda v: len(v["objects"]))

    def fields(self, h):
        from vheight.hp import mounts
        from vheight.hp.obstruct import Planned
        with mounts.use("floor_cabinet"):
            layer = Planned(self.view, h, ceiling_relaxed=True)
        layer.fields = Fields(self.view, layer)
        return layer.fields

    def test_chains_are_the_source_chains(self):
        for h in (.3, .55):
            f = self.fields(h)
            f.chains.patient, env = True, f.env
            grasps = f.grasps("t0")
            rows = [(q, grasps[g]["position"], [grasps[g]["position"] - .13 * grasps[g]["approach"]], grasps[g]["R"])
                    for g, kept in f.solve("t0").items() for q in kept][:24]
            env.object_check = False
            for row, path in zip(rows, f.chains(rows)):
                try:
                    expected = env.chain(*row)
                except RuntimeError:
                    expected = None
                self.assertEqual(path is None, expected is None)
                if path is not None:
                    np.testing.assert_allclose(path, expected, atol=1e-6)
            env.object_check = True

    def test_shadow_is_the_source_contact_check(self):
        f = self.fields(.4)
        env, rng, wrong, asked = f.env, np.random.default_rng(1), [], 0
        env._focus("t0")
        for pick in f.picks("t0")[::3]:
            width = env._check_width = pick.grasp["open_width"]
            field = f.shadow([pick.hover, pick.lifted], width)
            for row, q in zip(field, (pick.hover, pick.lifted)):
                for name, c in zip([n for n in f.start if n != "t0"], rng.permutation(36)):
                    j = env.obj_id(name)
                    a = env.obj_qadr[j]
                    env.data.qpos[a:a + 2] = env.data.xpos[env.model.body(name).id][:2] = CENTRES[c]
                    asked += 1
                    short = float(row[c]) - f.radius[name] - .005
                    if (short < 0) != (name in env._object_hits(q)):
                        wrong.append(short)
        self.assertGreater(asked, 60)
        self.assertLess(len(wrong), .02 * asked + 1)
        self.assertLess(max(wrong, default=0), 3e-4)           # a missed contact is a matter of rounding

    def test_predicted_moves_hold(self):
        """Everything but the free move of a predicted realisation passes the source's checks in the real scene."""
        f = self.fields(.45)
        where = {o: c for o, c in f.start.items()}
        held = 0
        for name in [n for n in f.start if n != "t0"][:3]:
            for cell in [c for c in CELLS if NUMBER[c] not in where.values()][::6]:
                for move in f.act(name, cell, where):
                    f.layer.free_iters = f.layer.carry_iters = 0
                    _, failures = f.layer.plan(name, cell, [move.hint])
                    self.assertFalse([x for x in failures if x["stage"] != "free_move"])
                    held += 1
        self.assertGreater(held, 3)

    def test_hand_alone_bounds_the_whole_motion(self):
        """What stops the hand at the pick stops the pick, and a small question finds the small sets of a large one."""
        for h in (.2, .45, .65):
            f, g = self.fields(h), self.fields(h)
            others = {o: c for o, c in f.start.items() if o != "t0"}
            small, large = Search(self.view, f, 0).family(1), Search(self.view, g, 0).family(3)
            for pick in g.picks("t0"):
                self.assertLessEqual(g.blockers(g.at_pick("t0", pick.grasp["azimuth_deg"]), others), g.blockers(pick.margin, others))
            self.assertEqual({b for _, b in small if len(b) <= 1}, {b for _, b in large if len(b) <= 1})
            self.assertLessEqual(f.counters["moves"], g.counters["moves"])
            self.assertLessEqual(fewest(self.view), min(len(b) for _, b in large))

    def test_solves_and_replays(self):
        from vheight.hp import mounts
        from vheight.hp.plan import solve
        with mounts.use("floor_cabinet"):
            for method in ("M7", "M7X", "M6F", "M6G", "M4X", "M3X"):
                result = solve(self.view, .5, 60, method=method, ceiling_relaxed=True)
                self.assertTrue(result["solved"])
                self.assertEqual(result["class"], "VERIFIED_CONTACT_FREE")


if __name__ == "__main__":
    unittest.main()
