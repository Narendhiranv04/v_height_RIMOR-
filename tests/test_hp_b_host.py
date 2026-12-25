"""Hypothetical scenes, caches and whole queries. Compute host only."""

import json
import os
import unittest

import numpy as np

SNAPSHOT = os.environ.get("RIMOR_TEACHER_SNAPSHOT")


class SplitOnly:
    """The plain motion layer's object check on a guide's environment."""

    def __init__(self, guide):
        from vheight.hp.motion import Motion
        self.env, self._arm_chains, self._chains = guide.env, {}, {}
        self._world = lambda: Motion._world(self)
        self._in_the_way = lambda *a: Motion._in_the_way(self, *a)
        self.arm_chain = lambda *a: Motion.arm_chain(self, *a)


@unittest.skipUnless(SNAPSHOT, "needs the pinned teacher snapshot")
class HostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from vheight.hp.motion import warm
        from vheight.hv.bank import query_view
        from vheight.source import ROOTS, read_root
        warm()
        views = [query_view(read_root(r)) for r in ROOTS]
        cls.view = max(views, key=lambda v: len(v["objects"]))

    def hypo(self, h=.5):
        from vheight.hp.hypo import Hypothetical
        return Hypothetical(self.view, h)

    def poses(self, env, n=150):
        """Arm poses around the shelf: the IK solutions are where hits happen."""
        rng = np.random.default_rng(0)
        return [env.q_ready + rng.normal(scale=.5, size=7) for _ in range(n)]

    def test_removed_object_changes_no_check(self):
        from vheight.hp.hypo import placement
        from vheight.hp.motion import Motion
        hypo = self.hypo()
        env, gone = hypo.env, next(n for n in hypo.names if n != "t0")
        qs = self.poses(env) + [q for n in hypo.names for kept in hypo.layer.solutions(n).values() for q in kept]
        hypo.put(placement(hypo.names))
        full = [(env._static_hits(q), env._object_hits(q, every=True)) for q in qs]
        self.assertTrue(any(gone in hits for _, hits in full))
        hypo.put(placement(hypo.names, removed=[gone]))
        for q, (static, hits) in zip(qs, full):
            self.assertEqual(env._static_hits(q), static)
            self.assertEqual(env._object_hits(q, every=True), [n for n in hits if n != gone])
        self.assertIsNone(env.cell_of(gone))
        # the carry route equals that of an environment built without the object
        less = {**self.view, "objects": [o for o in self.view["objects"] if o["id"] != gone],
                "initial_cells": {k: v for k, v in self.view["initial_cells"].items() if k != gone}}
        other, seen = Motion(less, .5), 0
        env._focus("t0"), other.env._focus("t0")
        for gid, grasp in hypo.layer.grasps("t0").items():
            result = []
            for layer in (hypo.layer, other):
                try:
                    result.append(np.array(layer._route("t0", tuple(self.view["goal"]), grasp, 0, 50)))
                except Exception as error:
                    result.append(str(error))
            self.assertIs(type(result[0]), type(result[1]))
            if isinstance(result[0], np.ndarray):
                np.testing.assert_allclose(*result, atol=1e-4)
                seen += 1
            else:
                self.assertEqual(*result)
        self.assertGreater(seen, 0)

    def test_all_back_equals_a_fresh_motion(self):
        from vheight.hp.hypo import CARRY_ITERS, FREE_ITERS, Guide, placement
        from vheight.hp.motion import Motion
        hypo = self.hypo()
        others = [n for n in hypo.names if n != "t0"]
        cell = next((r, c) for r in range(6) for c in range(6)
                    if [r, c] not in [self.view["goal"], *self.view["initial_cells"].values()])
        hypo.target(removed=others)
        hypo.relocation(others[0], cell, {}, hypo.arm + .1)
        hypo.put(placement(hypo.names))
        fresh = Motion(self.view, .5, carry_iters=CARRY_ITERS, free_iters=FREE_ITERS)

        def told(answer):
            """Bit-exact cartesian segments and the grasps that failed. The guide leaves its free moves
            unsmoothed and names one object per failure instead of all."""
            plan, failures = answer
            paths = plan and [np.array(s["q"]).tolist() for s in plan["segments"] if s["kind"] == "cart"]
            return paths, plan and (plan["grasp_id"], plan["branch"]), [(f["grasp"], f["branch"]) for f in failures if f["stage"] != "free_move"]

        again = Guide(self.view, .5, carry_iters=CARRY_ITERS, free_iters=FREE_ITERS)
        for name, goal in (("t0", tuple(self.view["goal"])), (others[0], cell)):
            answer = told(hypo.layer.plan(name, goal))
            self.assertEqual(answer, told(again.plan(name, goal)))
            if hypo.layer.sure:
                with hypo.layer._quick():
                    self.assertEqual(answer, told(fresh.plan(name, goal)))

    def test_reused_plans_agree_with_planning(self):
        """A plan kept from another placement is only used where the layer would plan too."""
        from vheight.hp.hypo import placement
        hypo, goal = self.hypo(.55), tuple(self.view["goal"])
        others = [n for n in hypo.names if n != "t0"]
        taken = [goal, *map(tuple, self.view["initial_cells"].values())]
        cells = [(r, c) for r in range(6) for c in range(6) if (r, c) not in taken]
        self.assertTrue(hypo.target(removed=others).ok)
        for cell in cells[::3]:
            hypo.target({others[0]: cell}, others[1:])
        self.assertGreater(hypo.counters["plans_reused"], 0)
        reused = [k for k, a in hypo.answers.items() if a.sure and k[1] == "t0"]
        for where, *_ in reused[:6]:
            hypo.put(where)
            hypo.layer.carry_iters, hypo.layer.free_iters = 1000, 1000
            self.assertIsNotNone(hypo.layer.plan("t0", goal)[0])

    def test_quick_ik_is_the_source(self):
        from vheight.hp.hypo import quick_ik
        from vheight.hp.motion import Motion
        layer = Motion(self.view, .5)
        env, results = layer.env, []
        grasps, rng = layer.grasps("t0"), np.random.default_rng(0)
        starts = [env.q_home + rng.normal(scale=.5, size=7) for _ in grasps]
        for _ in range(2):
            results.append([env.ik(g["position"], g["R"], q, iters=60, tol=2e-4) for g, q in zip(grasps.values(), starts)])
            quick_ik(env)
        self.assertIn("ik", vars(env))
        np.testing.assert_array_equal(*results)

    def test_guide_agrees_with_source(self):
        """Chains split into arm and objects: verdict and path of the source chain."""
        from vheight.hp.hypo import Guide, placement
        from vheight.hp.motion import Failure, Motion
        guide = Guide(self.view, .5)
        others = [n for n in guide.names if n != "t0"]
        cell = next((r, c) for r in range(1, 6) for c in range(6)
                    if [r, c] not in [self.view["goal"], *self.view["initial_cells"].values()])
        seen = set()
        for where in (placement(guide.names), placement(guide.names, removed=others[:1]),
                      placement(guide.names, {others[0]: cell}, others[1:2])):
            guide.put(where)
            guide.env._focus("t0")
            for gid, kept in guide.solutions("t0").items():
                grasp = guide.grasps("t0")[gid]
                guide.env._check_width = grasp["open_width"]
                for q in kept[:3]:
                    ask = "approach", q, grasp["position"], [grasp["position"] - grasp["approach"] * .13], grasp
                    result = []
                    source = lambda _, q, at, points, g: guide.env.chain(q, at, points, g["R"])
                    split = lambda *a: Motion._chain(SplitOnly(guide), *a)
                    for chain in (guide._chain, split, source):
                        try:
                            result.append(np.array(chain(*ask)).tolist())
                        except (Failure, RuntimeError):
                            result.append("fails")
                    self.assertEqual(result[0], result[1])
                    self.assertEqual(result[0], result[2])
                    seen.add(result[0] == "fails")
        self.assertEqual(seen, {True, False})

    def test_questions_leave_the_execution_environment_alone(self):
        from vheight.hp.motion import Motion
        from vheight.hv.geometry import fingerprint
        layer, hypo = Motion(self.view, .5), self.hypo()
        before = fingerprint(layer.env)
        hypo.target(removed=[n for n in hypo.names if n != "t0"])
        hypo.target_conflicts()
        self.assertEqual(fingerprint(layer.env), before)

    def test_more_solutions_keeps_branches(self):
        from vheight.hp.hypo import more_solutions
        layer = self.hypo().layer
        before = {g: [q.copy() for q in kept] for g, kept in layer.solutions("t0").items()}
        more_solutions(layer, "t0", 1007)
        for g, kept in before.items():
            for a, b in zip(kept, layer.solutions("t0")[g]):
                np.testing.assert_allclose(a, b, atol=1e-3)

    def test_query(self):
        from vheight.hp.execute import replay
        from vheight.hp.plan import solve
        runs = [solve(self.view, .55, 40, 0, method) for method in ("M4", "M3", "M4")]
        n = min(len(r["candidates"]) for r in runs)
        self.assertEqual(*([c["sequence"] for c in r["candidates"]][:n] for r in runs[:2]))
        self.assertEqual(*([c["sequence"] for c in r["candidates"]][:n] for r in runs[::2]))
        for r in runs:
            if r["solved"]:
                self.assertTrue(replay(self.view, .55, json.loads(json.dumps(r["trace"])))["valid"])
                self.assertLessEqual(r["first_solution_cpu_s"], 40)
            else:
                self.assertEqual(r["failure"]["evidence"], "UNKNOWN")


if __name__ == "__main__":
    unittest.main()
