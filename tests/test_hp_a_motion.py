"""Height input, clock, motion layer and execution. Simulation parts run on the compute host only."""

import json
import math
import os
from pathlib import Path
import unittest

import numpy as np

from vheight.hp import clock, execute, heights, motion

SNAPSHOT = os.environ.get("RIMOR_TEACHER_SNAPSHOT")
HEIGHTS = (0.425, 0.55, 0.675)


class HeightTests(unittest.TestCase):
    def test_pose(self):
        self.assertEqual(heights.pose(0.55), (0.0, 0.0))
        self.assertAlmostEqual(heights.pose(0.6)[1], 0.05)
        self.assertAlmostEqual(heights.pose(0.5)[1], -0.05)
        self.assertAlmostEqual(heights.pose(0.51234567)[1], -0.03765433)

    def test_rejections(self):
        for bad in (55.0, 12.5, -12.5, 5, 0.0, -0.05, 2.5, math.nan, math.inf):
            for untested in (False, True):
                with self.assertRaises(ValueError, msg=bad):
                    heights.pose(bad, allow_untested=untested)
        for bad in ("0.55", None, True, [0.55]):
            with self.assertRaises(TypeError):
                heights.pose(bad)
        outside = heights.REGION[1] + 0.01
        with self.assertRaises(ValueError):
            heights.pose(outside)
        self.assertAlmostEqual(heights.pose(outside, allow_untested=True)[1], outside - 0.55)


class ClockTests(unittest.TestCase):
    def test_deadline(self):
        timer = clock.Clock(0.02)
        self.assertGreater(timer.left(), 0)
        with self.assertRaises(clock.Deadline):
            while True:
                timer.check()
        self.assertGreaterEqual(timer.spent(), 0.02)
        clock.Clock().check()
        self.assertFalse(issubclass(clock.Deadline, (RuntimeError, ValueError)))
        with self.assertRaises(ValueError):
            clock.Clock(0)


class PureTests(unittest.TestCase):
    def view(self):
        return {"ids": {"root_id": "r"}, "goal": [3, 3], "initial_cells": {"t0": [1, 1], "o00": [2, 2]},
                "objects": [{"id": n, "shape": "cylinder", "size": .015, "height": .15, "color": "red"}
                            for n in ("t0", "o00")]}

    def test_view_has_no_labels(self):
        motion.check_view(self.view())
        for key in ("parking", "roles", "verified_K", "construction"):
            with self.assertRaises(ValueError):
                motion.check_view({**self.view(), key: 1})
        view = self.view()
        view["objects"][1]["role"] = "intended_blocker"
        with self.assertRaises(ValueError):
            motion.check_view(view)

    def test_chain_errors(self):
        kind = motion.classify_chain
        self.assertEqual(kind("out of reach at [0.1 0.2 0.3]"), ("reach", []))
        self.assertEqual(kind("the arm / hand would hit the back_wall, itself near [1 2 3]"), ("structure", []))
        self.assertEqual(kind("the arm / hand would hit o01, o00, o01 near [1 2 3]"), ("object", ["o00", "o01"]))
        self.assertEqual(kind("IK jumps branch near [1 2 3]"), ("jump", []))
        with self.assertRaises(RuntimeError):
            kind("something else")

    def test_starts_are_nested(self):
        home, p = np.arange(7) / 10, np.array([.4, .1, .6])
        few, many = (motion.ik_starts(home, home + 1, p, n, 7) for n in (12, 63))
        np.testing.assert_array_equal(few, many[:17])
        self.assertAlmostEqual(many[2, 0], math.atan2(.1, .4))

    def trace(self, steps):
        body = {"rule": execute.RULE, "h": .55, "ceiling_relaxed": False, "steps": steps, "class": execute.FREE,
                "view_sha256": execute.view_hash(self.view())}
        return {**body, "sha256": execute.trace_hash(body)}

    def test_static_refusals(self):
        def move(name, cell):
            return {"op": "move", "object": name, "dest": cell}
        view, good = self.view(), self.trace([move("o00", [5, 5]), move("t0", [3, 3])])
        self.assertEqual(execute.static_problems(view, .55, good), [])
        self.assertEqual(execute.static_problems(view, .55, json.loads(json.dumps(good))), [])
        self.assertIn("height", execute.static_problems(view, .56, good))
        self.assertIn("trace_hash", execute.static_problems(view, .56, {**good, "h": .56}))
        for steps, problem in (([move("t0", [3, 3]), move("o00", [5, 5])], "target_not_last"),
                               ([move("o00", [3, 3]), move("t0", [3, 3])], "grammar:goal_cell"),
                               ([move("o00", [5, 5]), move("o00", [5, 4]), move("t0", [3, 3])], "grammar:object_twice")):
            self.assertIn(problem, execute.static_problems(view, .55, self.trace(steps)))
        self.assertIn("grammar:length", execute.static_problems(view, .55, good, max_moves=0))
        other = self.view()
        other["goal"] = [3, 4]
        self.assertIn("view", execute.static_problems(other, .55, good))

    def test_contact_class(self):
        empty = {"groups": {"robot_shelf": {"pairs": [], "max_penetration_mm": 0.}}}
        touch = {"groups": {"robot_shelf": {"pairs": [{"geoms": ("a", "b")}], "max_penetration_mm": 0.}}}
        self.assertTrue(execute.contact_free([empty]))
        self.assertFalse(execute.contact_free([empty, touch]))


@unittest.skipUnless(SNAPSHOT, "needs the pinned teacher snapshot")
class HostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from vheight.hv.bank import query_view
        from vheight.source import ROOTS, read_root
        cls.root = read_root(ROOTS[0])
        cls.view = query_view(cls.root)
        cls.solved = None

    def alone(self):
        """The target without obstacles: solvable at every test height."""
        return {**self.view, "objects": [o for o in self.view["objects"] if o["id"] == "t0"],
                "initial_cells": {"t0": self.view["initial_cells"]["t0"]}}

    def two(self):
        """The target and one relocation, so that a run has two moves and a ready move."""
        name = next(o["id"] for o in self.view["objects"] if o["id"] != "t0")
        goal = self.view["goal"]
        cells = {"t0": self.view["initial_cells"]["t0"], name: self.view["initial_cells"][name]}
        free = [[r, c] for r in range(1, 5) for c in (0, 5) if [r, c] not in [goal, *cells.values()]]
        return {**self.view, "objects": [o for o in self.view["objects"] if o["id"] in cells],
                "initial_cells": cells}, name, free

    def test_height_moves_shelf_and_objects_only(self):
        layers = [motion.Motion(self.view, h) for h in HEIGHTS]
        nominal = layers[1].env
        for h, layer in zip(HEIGHTS, layers):
            env, dz = layer.env, h - .55
            self.assertAlmostEqual(env.levels[0]["z"], h, places=12)
            np.testing.assert_array_equal(env.q_ready, nominal.q_ready)
            self.assertLess(np.abs(env.q_now() - env.q_ready).max(), 1e-6)
            base = env.model.body("link_base").id
            np.testing.assert_array_equal(env.model.body_pos[base], nominal.model.body_pos[base])
            for name in env.obj_index:
                np.testing.assert_allclose(env.obj_pos(name) - nominal.obj_pos(name), [0, 0, dz], atol=2e-5)
                self.assertEqual(env.cell_of(name), nominal.cell_of(name))

    def test_batched_kinematics(self):
        import mujoco
        layer = motion.Motion(self.alone(), .55)
        env, d = layer.env, layer.env.ik_data
        q = np.random.default_rng(0).uniform(env.jrange[:, 0], env.jrange[:, 1], (50, 7))
        p, R, J = layer.kinematics(q)
        for k in range(len(q)):
            d.qpos[:] = env.data.qpos
            d.qpos[env.qadr] = q[k]
            mujoco.mj_kinematics(env.model, d)
            mujoco.mj_comPos(env.model, d)
            jp, jr = np.zeros((3, env.model.nv)), np.zeros((3, env.model.nv))
            mujoco.mj_jacSite(env.model, d, jp, jr, env.site_id)
            np.testing.assert_allclose(p[k], d.site_xpos[env.site_id], atol=1e-12)
            np.testing.assert_allclose(R[k].ravel(), d.site_xmat[env.site_id], atol=1e-12)
            np.testing.assert_allclose(J[k], np.vstack([jp, jr])[:, env.dadr], atol=1e-12)

    def test_solutions_are_valid_and_distinct(self):
        for h in HEIGHTS:
            layer = motion.Motion(self.view, h)
            grasps, found = layer.grasps("t0"), layer.solutions("t0")
            self.assertEqual(sorted(found), list(range(32)))
            self.assertTrue(any(found.values()))
            for gid, kept in found.items():
                for i, q in enumerate(kept):
                    ep, er = layer.env.pose_error(q, grasps[gid]["position"], grasps[gid]["R"])
                    self.assertTrue(ep < 1e-3 and er < 1e-2)
                    self.assertFalse(layer.env._static_hits(q))
                    self.assertTrue(all(np.linalg.norm(q - other) > .05 for other in kept[:i]))

    def test_plan_equals_source_for_the_same_solution(self):
        """Stage order differs from plan_pick_place; the resulting joint paths must not."""
        from vheight.scene_adapter import S
        layer = motion.Motion(self.alone(), .55)
        env = layer.env
        plan, _ = layer.plan("t0", self.view["goal"])
        q0 = env.q_now()
        grasp = next(g for g in S.grasp_poses(env.objects[0], env.table_z) if g["id"] == plan["grasp_id"])
        chosen = layer.solutions("t0")[plan["grasp_id"]][plan["branch"]]
        env.ik_candidates = lambda *_, **__: [chosen]
        source = env.plan_pick_place("t0", tuple(self.view["goal"]), grasp, q_start=q0, seed=0)
        self.assertTrue(source["feasible"], source["reason"])
        self.assertEqual([s["phase"] for s in source["segments"]], [s["phase"] for s in plan["segments"]])
        for a, b in zip(source["segments"], plan["segments"]):
            np.testing.assert_array_equal(np.asarray(a.get("q", a.get("grip")), float),
                                          np.asarray(b.get("q", b.get("grip")), float))

    def test_failures_name_stage_kind_and_objects(self):
        layer = motion.Motion(self.view, .55)
        names, seen = set(layer.env.obj_index), 0
        for name in names:
            for cell in ([5, 0], [0, 5], list(self.view["goal"])):
                _, failures = layer.plan(name, cell, first=True)
                for f in failures:
                    self.assertIn(f["stage"], motion.STAGES)
                    self.assertIn(f["kind"], motion.KINDS)
                    self.assertLessEqual(set(f["objects"]), names)
                    if f["kind"] == "object" or f["reason"].endswith(("at the start", "at the goal")):
                        self.assertTrue(f["objects"], f)
                    seen += 1
        self.assertGreater(seen, 0)
        self.assertIsNone(layer.env._check_width)

    def run_two(self, h=.55):
        view, name, free = self.two()
        layer = motion.Motion(view, h)
        run = execute.Execution(layer)
        for cell in free:
            plan, _ = layer.plan(name, cell)
            if plan:
                break
        self.assertTrue(run.do(plan)["ok"])
        path = layer.free_to_ready()
        self.assertIsNotNone(path)
        self.assertTrue(run.ready(path)["ok"])
        return view, layer, run

    def test_save_load_is_bit_exact(self):
        _, layer, run = self.run_two()
        token, key = run.save(), run.state_key()
        ends = []
        for _ in range(2):
            plan, _ = layer.plan("t0", self.view["goal"])
            run.do(plan)
            ends.append((run.state_key(), run.trace()["sha256"], run.summary()))
            run.load(token)
            self.assertEqual(run.state_key(), key)
            self.assertIsNone(run.summary()["class"])
        self.assertEqual(*ends)

    def test_replay_and_tampering(self):
        view, layer, run = self.run_two(.6)
        plan, _ = layer.plan("t0", view["goal"])
        run.do(plan)
        summary, trace = run.summary(), json.loads(json.dumps(run.trace()))
        self.assertIn(summary["class"], (execute.FREE, execute.CONTACT))
        result = execute.replay(view, .6, trace)
        self.assertTrue(result["valid"], result["problems"])
        self.assertEqual(result["class"], summary["class"])
        self.assertEqual(result["max_deviation"], 0.0)

        def tampered(change, h=.6, rehash=True):
            copy = json.loads(json.dumps(trace))
            change(copy)
            if rehash:
                copy["sha256"] = execute.trace_hash(copy)
            return execute.replay(view, h, copy)

        def bend(copy):
            copy["steps"][0]["segments"][5]["q"][3][1] += .3

        def height(copy):
            copy["h"] = .61

        def order(copy):
            copy["steps"][0], copy["steps"][1] = copy["steps"][1], copy["steps"][0]

        for change, h in ((bend, .6), (height, .61), (order, .6)):
            for rehash in (False, True):
                self.assertFalse(tampered(change, h, rehash)["valid"], change.__name__)
        self.assertFalse(execute.replay(view, .55, trace)["valid"])

    def test_contact_removes_the_class(self):
        view, layer, run = self.run_two()
        plan, _ = layer.plan("t0", view["goal"])
        run.do(plan)
        self.assertEqual(run.summary()["class"], execute.FREE)
        event = json.loads(json.dumps(run.events[0]))
        event["groups"]["robot_shelf"]["pairs"] = [{"geoms": ["a", "b"], "max_penetration_mm": 0.}]
        run.events[0] = event
        self.assertEqual(run.summary()["class"], execute.CONTACT)

    def test_real_contact_is_seen(self):
        """Fingers sent into the shelf floor: the audit reports it and the run is not contact-free."""
        view, layer, run = self.run_two()
        env = layer.env
        plan, _ = layer.plan("t0", view["goal"])
        retreat = np.asarray(plan["segments"][-1]["q"], float)
        end = env.ik(env._fk(retreat[-1])[0] - np.array([0, 0, .12]),
                     layer.grasps("t0")[plan["grasp_id"]]["R"], retreat[-1], iters=250)
        plan["segments"][-1]["q"] = [*retreat, *(retreat[-1] + (end - retreat[-1]) * k / 20 for k in range(1, 21))]
        record = run.do(plan)
        self.assertFalse(record["contact_free"])
        self.assertNotEqual(run.summary()["class"], execute.FREE)

    def test_no_reset_during_a_run(self):
        view, layer, run = self.run_two()
        env, refused = layer.env, []
        plan, _ = layer.plan("t0", view["goal"])
        source = type(env).set_gripper

        def sneaky(open_):
            try:
                env.reset()
            except AssertionError:
                refused.append(True)
            source(env, open_)

        env.set_gripper = sneaky
        run.do(plan)
        self.assertTrue(refused)

    def test_deadline_leaves_motion(self):
        with self.assertRaises(clock.Deadline):
            motion.Motion(self.view, .55, clock.Clock(1e-6)).solutions("t0")


if __name__ == "__main__":
    unittest.main()
