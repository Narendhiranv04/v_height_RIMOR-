"""HV-3 checks. Pure tests run anywhere; tests against the pinned teacher run on the compute host.

``VHEIGHT_HV_INPUTS`` (directory with scenes.jsonl, decisions/, roots/) adds equivalence checks on
real non-evaluation scenes.
"""

import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
import unittest.mock

import numpy as np

from vheight.hv import geometry as g
from vheight.hv import refmap

SKIP = not os.environ.get("RIMOR_TEACHER_SNAPSHOT")
INPUTS = os.environ.get("VHEIGHT_HV_INPUTS")
CONFIG = Path(__file__).parents[1] / "configs" / "height_verification_v1.yaml"
DEFAULT = {"ik_seed": 7, "ik_random_seeds": 12, "ik_limit": 4, "ik_branches": 4}
IKB4 = {"ik_seed": 7, "ik_random_seeds": 63, "ik_limit": 16, "ik_branches": 16}
ROOT = {"objects": [{"id": "t0", "height": 0.12}, {"id": "o00", "height": 0.17}, {"id": "o01", "height": 0.1}],
        "initial_cells": {"t0": [3, 2], "o00": [2, 2], "o01": [1, 1]}, "goal": [4, 4]}
MOVES = [["o00", [0, 0]], ["o01", [5, 5]]]


def start(index, value, converged=True, names=()):
    return {"start": index, "q": np.full(7, float(value)), "converged": converged, "names": list(names),
            "contacts": [[n, "link3", -1.0] for n in names]}


class PureTests(unittest.TestCase):
    def test_import_does_not_load_mujoco(self):
        code = "import sys, vheight.hv.geometry, vheight.hv.refmap; assert 'mujoco' not in sys.modules"
        env = {**os.environ, "PYTHONPATH": str(Path(g.__file__).parents[2])}
        subprocess.run([sys.executable, "-c", code], check=True, env=env)

    def test_kept_starts_follow_source_rules(self):
        rows = [start(0, 1), start(1, 1.001), start(2, 9, converged=False), start(3, 3, names=["ceiling"]),
                start(4, 0), start(5, 2)]
        small = {"ik_random_seeds": 0, "ik_limit": 2, "ik_branches": 2}
        self.assertEqual(g.kept_starts(rows, small, np.zeros(7)), ([4, 0], 5))
        large = {"ik_random_seeds": 1, "ik_limit": 16, "ik_branches": 16}
        self.assertEqual(g.kept_starts(rows, large, np.zeros(7)), ([4, 0, 5], 6))

    def test_verdict_stopping_rules(self):
        def fail(reason, reach=False):
            return {"first_fail": ["x", "y"], "reason": reason, "reach_error": reach}
        ok = {"first_fail": None}
        p = np.zeros(3)
        verdict = g.source_verdict(p, [3, 5], {3: fail("IK jumps"), 5: ok}, 4, False)
        self.assertEqual((verdict["feasible"], verdict["branch"], verdict["start"]), (True, 1, 5))
        self.assertFalse(g.source_verdict(p, [3, 5], {3: fail("overlap", True), 5: ok}, 4, False)["feasible"])
        blocked = {3: fail("out of reach at 0"), 5: ok}
        self.assertTrue(g.source_verdict(p, [3, 5], blocked, 4, False)["feasible"])
        self.assertFalse(g.source_verdict(p, [3, 5], blocked, 4, True)["feasible"])
        self.assertIn("grasp pose", g.source_verdict(p, [], {}, 4, False)["reason"])
        self.assertEqual(g.source_verdict(p, [3], {3: fail("first")}, 4, False)["reason"], "first")

    def test_mechanism_separates_convergence_from_structure(self):
        none = [start(0, 1, converged=False)]
        self.assertEqual(g.mechanism(none, [], {}, DEFAULT, 1)["class"], "ik_not_converged")
        hit = [start(0, 1, names=["arm_ceiling"]), start(1, 2, names=["arm_ceiling", "floor_board"])]
        found = g.mechanism(hit, [], {}, DEFAULT, 2)
        self.assertEqual(found["class"], "ik_converged_structure_hit")
        self.assertTrue(found["slab_only_solution"])
        self.assertFalse(g.mechanism(hit[1:], [], {}, DEFAULT, 1)["slab_only_solution"])

    def test_probe_states(self):
        self.assertEqual(g.probe_action(ROOT, MOVES, "target_planned_endpoint")[2],
                         {"t0": (3, 2), "o00": (0, 0), "o01": (5, 5)})
        self.assertEqual(g.probe_action(ROOT, MOVES, "first_relocation")[:2], ("o00", (0, 0)))
        name, cell, cells, state = g.probe_action(ROOT, MOVES, g.RECONSTRUCTED, 1)
        self.assertEqual((name, cell, state), ("o01", (5, 5), "reconstructed"))
        self.assertEqual(cells, {"t0": (3, 2), "o00": (0, 0), "o01": (1, 1)})
        for prefix in (None, 0, 2):
            with self.assertRaises(ValueError):
                g.probe_action(ROOT, MOVES, g.RECONSTRUCTED, prefix)
        with self.assertRaises(ValueError):
            g.probe_action(ROOT, [], "first_relocation")

    def test_budgets_must_share_the_seed(self):
        with self.assertRaises(ValueError):
            g.check_budgets({"a": DEFAULT, "b": {**IKB4, "ik_seed": 11}})

    def panel(self):
        config = {"hash_prefix": "rimor-height-v1|", "ik_budgets": {
                      "default": {k: v for k, v in DEFAULT.items() if k != "ik_seed"},
                      "ikB4": {k: v for k, v in IKB4.items() if k != "ik_seed"}},
                  "source_tier_executed": {"A1": {"0": 3, "2": 3}},
                  "experiment_B": {"roots": {"tier": "A1", "counts": {"0": 1, "2": 2}}, "heights_cm": [-5.0, 0.0],
                                   "probes": list(g.PROBES), "budgets": ["default", "ikB4"],
                                   "modified_checks": list(g.MODIFIED)}}
        scenes, decisions = [], {}
        for n, seq in enumerate(([], [], [], *[[[1, 0], [2, 35]]] * 3)):
            scenes.append({"tier": "A1", "root_id": f"r{n}", "scene_hash": f"s{n}"})
            decisions[f"s{n}"] = {"decision": "REPAIR" if seq else "NOOP", "seq": seq}
        scenes.append({"tier": "A1", "root_id": "r9", "scene_hash": "s9"})
        decisions["s9"] = {"decision": "ABSTAIN", "seq": None}
        return config, scenes, decisions

    def test_panel_jobs(self):
        config, scenes, decisions = self.panel()
        jobs, skipped = g.build_panel_jobs(config, scenes, decisions, lambda scene: ROOT)
        probes = [j for j in jobs if j["kind"] == "probe"]
        for field in ("execute", "verify"):         # flagged pairs are flagged at every height
            flagged = {}
            for job in probes:
                if job[field]:
                    flagged.setdefault((job["scene_hash"], job["probe"]), set()).add(job["h_cm"])
            self.assertTrue(flagged and all(h == {-5.0, 0.0} for h in flagged.values()))
        # 3 scenes x 2 heights x 3 checks x 4 probes, less two redundant probes for the direct plan
        later = [j for j in probes if j["probe"] == g.RECONSTRUCTED]
        self.assertEqual((len(probes) - len(later), len(skipped)), (72 - 12, 12))
        self.assertEqual(len(later), 2 * 1 * 2 * 2)     # repair scenes x later moves x heights x checks
        self.assertEqual({(j["prefix"], j["modified"]) for j in later}, {(1, None), (1, "ceiling_relaxed")})
        self.assertEqual(jobs, probes)
        self.assertEqual({j["modified"] for j in jobs}, set(g.TRACED))
        self.assertTrue(all("all_branches" in j["rules"] for j in jobs))
        self.assertEqual(len({j["key"] for j in jobs}), len(jobs))
        self.assertTrue(all(j["modified"] is None for j in probes if j["execute"] or j["verify"]))
        from vheight.hv.runner import merge
        self.assertEqual(len(merge([jobs])[0]), len(jobs))      # the shared runner accepts every key
        reversed_jobs, _ = g.build_panel_jobs(config, scenes[::-1], decisions, lambda scene: ROOT)
        self.assertEqual([j["key"] for j in reversed_jobs], [j["key"] for j in jobs])
        config["source_tier_executed"]["A1"]["2"] = 4
        with self.assertRaises(ValueError):
            g.build_panel_jobs(config, scenes, decisions, lambda scene: ROOT)

    def test_config_matches_module(self):
        try:
            config = g.load_config(CONFIG)
        except ImportError:
            self.skipTest("PyYAML is not installed")
        self.assertEqual(tuple(config["experiment_B"]["probes"]), g.PROBES)
        self.assertEqual(tuple(config["experiment_B"]["modified_checks"]), g.MODIFIED)
        self.assertEqual(g.full_budgets(config), refmap.BUDGETS)

    def test_overlap(self):
        ok, no = "reachable", "ik_not_converged"
        table = {-5.0: {"a": ok, "b": no, "c": no}, 0.0: {"a": ok, "b": ok, "c": no}, 5.0: {"a": no, "b": ok, "c": ok}}
        result = refmap.overlap(table)
        self.assertEqual(result["against_nominal"][5.0],
                         {"total": 2, "kept": 1, "lost": 1, "gained": 1, "jaccard_nominal": 0.3333})
        self.assertEqual(result["low_vs_high"][5.0], {"both": 0, "low_only": 1, "high_only": 2, "jaccard": 0.0})
        self.assertEqual(refmap.lost_mechanisms(table)[-5.0], {no: 1})

    def test_reference_jobs(self):
        jobs = refmap.jobs()
        self.assertEqual((len(jobs), len({j["key"] for j in jobs})), (66, 66))


def model_bytes(model):
    import mujoco
    buffer = np.empty(mujoco.mj_sizeModel(model), np.uint8)
    mujoco.mj_saveModel(model, None, buffer)
    return buffer.tobytes()


@unittest.skipIf(SKIP, "Needs the pinned teacher export and MuJoCo 3.16.0")
class TeacherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from vheight import ik, scene_adapter
        from vheight.p2.teacher import build_env
        from vheight.source import ROOTS, read_root
        cls.ik, cls.sa, cls.build = ik, scene_adapter, staticmethod(build_env)
        cls.root = read_root(ROOTS[1])
        cls.pose = (0.0, -0.125)

    def test_isolation_keeps_ceiling_and_drops_columns(self):
        full = self.build(self.root, self.pose)
        short = min(self.root["objects"], key=lambda o: o["height"])["id"]
        env, _ = g.isolated_env(self.root, short, self.pose)
        self.assertEqual(g.slab_geometry(env), g.slab_geometry(full))
        self.assertEqual(model_bytes(env.static_ck.m), model_bytes(full.static_ck.m))
        columns = [env.model.geom(i).name for i in range(env.model.ngeom) if env.model.geom(i).name.endswith("_col")]
        self.assertEqual(columns, [short + "_col"])
        self.assertEqual(len(env._col_ids), 1)
        from vheight.p2.diag_isolation import isolated
        plain = self.build(isolated(self.root, short, self.root["initial_cells"][short]), self.pose)
        self.assertNotEqual(g.slab_geometry(plain), g.slab_geometry(full))      # the default would lower it

    def methods(self):
        return dict(vars(self.sa.PoseEnv))

    def test_modified_checks_change_only_their_own_rule(self):
        S, cls = self.sa.S, self.sa.PoseEnv
        reference = self.build(self.root, self.pose)
        before = model_bytes(reference.static_ck.m), model_bytes(reference.model)
        untouched = self.methods()
        geoms = lambda env: {env.static_ck.m.geom(i).name: env.static_ck.m.geom_margin[i]
                             for i in range(env.static_ck.m.ngeom) if env.static_ck.m.geom(i).name}
        changed = {"all_branches": {"plan_pick_place"}, "ceiling_relaxed": {"_build_static_ck"},
                   "finger_preshape_static": {"_build_static_ck"}}
        for name in (*g.MODIFIED, "all_branches+ceiling_relaxed", "+".join(g.MODIFIED)):
            parts = name.split("+")
            with g.modified(name):
                self.assertEqual(g.active(), tuple(parts))
                now = self.methods()
                self.assertEqual({k for k in now if now[k] is not untouched.get(k)},
                                 set().union(*(changed[p] for p in parts)))
                env = self.build(self.root, self.pose)
                self.assertTrue(S.ARM_CEILING)
            self.assertEqual(self.methods(), untouched)
            self.assertEqual(g.active(), ())
            self.assertEqual(model_bytes(env.model), before[1])                  # physics model, columns included
            self.assertEqual((env.static_ck.margin, env.static_ck.self_margin),
                             (reference.static_ck.margin, reference.static_ck.self_margin))
            if "ceiling_relaxed" in parts:
                expected = geoms(reference)
                del expected["arm_ceiling"]
                self.assertEqual(geoms(env), expected)
                self.assertIn("ceiling", expected)
            else:
                self.assertEqual(model_bytes(env.static_ck.m), before[0])
            self.assertEqual("_colliding" in vars(env.static_ck), "finger_preshape_static" in parts)
        again = self.build(self.root, self.pose)
        self.assertEqual((model_bytes(again.static_ck.m), model_bytes(again.model)), before)
        self.assertIs(cls.plan_pick_place, S.XArm7TableEnv.plan_pick_place)

    def test_modified_checks_nest_and_restore_after_errors(self):
        untouched = self.methods()
        with self.assertRaises(KeyError), g.modified("all_branches+ceiling_relaxed"):
            with g.modified("ceiling_relaxed"), g.modified("all_branches"):
                self.assertIsNone(g.slab_geometry(self.build(self.root, self.pose)))
            self.assertEqual(g.active(), ("all_branches", "ceiling_relaxed"))
            self.assertIsNone(g.slab_geometry(self.build(self.root, self.pose)))
            raise KeyError
        self.assertEqual(self.methods(), untouched)
        self.assertIsNotNone(g.slab_geometry(self.build(self.root, self.pose)))
        with g.modified(None):
            self.assertEqual(self.methods(), untouched)
        for bad in ("no_ceiling_at_all", "ceiling_relaxed+ceiling_relaxed", "ceiling_relaxed+"):
            with self.assertRaises(ValueError), g.modified(bad):
                pass

    def test_changed_source_is_refused(self):
        g.check_pinned()
        for method in ("plan_pick_place", "_build_static_ck"):
            with unittest.mock.patch.dict(g.PINNED, {method: "0" * 16}):
                with self.assertRaises(RuntimeError), g.modified("ceiling_relaxed"):
                    pass
        self.assertEqual(g.active(), ())

    def test_relaxed_slab_keeps_the_real_ceiling(self):
        """At a configuration touching both, only the slab disappears from the contact list."""
        reference = self.build(self.root, self.pose)
        with g.modified("ceiling_relaxed"):
            relaxed = self.build(self.root, self.pose)
        rng, touched = np.random.default_rng(0), set()
        for _ in range(3000):
            q = rng.uniform(reference.jrange[:, 0], reference.jrange[:, 1])
            full, less = reference._static_hits(q), relaxed._static_hits(q)
            self.assertEqual([n for n in full if n != "arm_ceiling"], less)
            touched.update(full)
        self.assertLessEqual({"arm_ceiling", "ceiling", "floor_board", "itself"}, touched)

    def test_all_branches_rule(self):
        """Same calls as the source, but a path out of reach moves on to the next branch."""
        env = self.build(self.root, (0.0, 0.0))
        S = self.sa.S
        obj = dict(env.objects[0], pos=env.obj_pos(0))
        grasp = S.grasp_poses(obj, env.table_z)[0]
        cases = {"out of reach at x": (RuntimeError, 1, 4), "IK jumps": (RuntimeError, 4, 4),
                 "overlap": (S.ReachError, 1, 1)}
        for text, (kind, source, every) in cases.items():
            for name, expected in ((None, source), ("all_branches", every)):
                tried = []

                def approach(g_, q0, seed, branch):
                    tried.append(branch)
                    raise kind(text)

                env._plan_approach = approach
                try:
                    with g.modified(name):
                        plan = env.plan_pick_place(0, (4, 4), grasp, q_start=env.q_ready)
                finally:
                    del env._plan_approach
                self.assertEqual((len(tried), plan["reason"]), (expected, text))

    def test_preshape_check_moves_only_the_fingers(self):
        with g.modified("finger_preshape_static"):
            env = self.build(self.root, self.pose)
        address = g.finger_addresses(env.static_ck)
        default = env.static_ck.m.qpos0[address]
        env._static_hits(env.q_ready)
        np.testing.assert_array_equal(env.static_ck.d.qpos[address], default)
        env._check_width = 0.04
        env._static_hits(env.q_ready)
        np.testing.assert_array_equal(env.static_ck.d.qpos[address], env._finger_q(0.04))
        self.assertGreater(np.max(np.abs(env._finger_q(0.04) - default)), 0.05)

    def test_mirrored_solvers_match_bit_for_bit(self):
        env = self.build(self.root, (0.0, 0.0))
        S = self.sa.S
        obj = dict(env.objects[0], pos=env.obj_pos(0))
        env._focus(0)
        rng = np.random.default_rng(1)
        for grasp in S.grasp_poses(obj, env.table_z)[::5]:
            p, R = grasp["position"], grasp["R"]
            for q in rng.uniform(env.jrange[:, 0], env.jrange[:, 1], (6, 7)):
                self.assertEqual(env.ik(p, R, q, iters=250, tol=1e-5).tobytes(),
                                 g.ik_variant(env, p, R, q, 250, 1e-5).tobytes())
            self.assertEqual(env.ik(p, R, env.q_ready, iters=60, tol=2e-4).tobytes(),
                             g.ik_variant(env, p, R, env.q_ready, 60, 2e-4).tobytes())
            starts = g.trace_starts(env, p, R, 63, 7, grasp["open_width"])
            for budget in (DEFAULT, IKB4):
                g.use_budget(env, budget)
                source = env.ik_candidates(p, R, env.q_ready)
                kept, _ = g.kept_starts(starts, budget, env.q_ready)
                self.assertEqual([q.tobytes() for q in source], [starts[k]["q"].tobytes() for k in kept])

    def test_state_is_restored_after_planning_and_execution(self):
        env = self.build(self.root, (0.0, 0.0))
        A, S = self.sa.A, self.sa.S
        A.settle(env, self.root["initial_cells"])
        env.objects[0]["pos"] = env.obj_pos(0)
        snapshot = g.Snapshot(env)
        qpos, qvel = env.data.qpos.tobytes(), env.data.qvel.tobytes()
        poses = [env.obj_pos(i).tobytes() for i in range(len(env.objects))]
        steps = self.root["labels"]["B"][0]["steps"][0]
        plan, _ = A.query(env, steps["object"], tuple(steps["dest"]))
        self.assertTrue(env._ikc)
        if plan is not None:
            env.run_plan(plan)
        env.step(50)
        self.assertNotEqual(g.fingerprint(env), snapshot.fingerprint)
        snapshot.restore(env)
        self.assertEqual((env.data.qpos.tobytes(), env.data.qvel.tobytes()), (qpos, qvel))
        self.assertEqual([env.obj_pos(i).tobytes() for i in range(len(env.objects))], poses)
        self.assertEqual((env._ikc, g.fingerprint(env)), ({}, snapshot.fingerprint))
        second, _ = A.query(env, steps["object"], tuple(steps["dest"]))
        if plan is not None:
            self.assertEqual(g.path_bytes(g.plan_segments(plan)), g.path_bytes(g.plan_segments(second)))

    def test_probe_equals_source_planner_in_a_fresh_environment(self):
        """All 32 grasps against plan_pick_place in environments built by the ordinary path."""
        job = {"probe": "target_original_clutter", "h_cm": -12.5, "sequence": [], "modified": None,
               "budgets": {"default": DEFAULT, "ikB4": IKB4}, "scene_hash": "x"}
        result = g.run(job, self.root)
        self.assertEqual(result["n_grasps"], 32)
        self.assertEqual(sorted(r["grasp_id"] for r in result["grasps"]), list(range(32)))
        S = self.sa.S
        for key, budget in job["budgets"].items():
            with self.ik.sampler(**budget):
                env = self.build(self.root, self.pose)
            self.sa.A.settle(env, self.root["initial_cells"])
            env.objects[env.obj_id("t0")]["pos"] = env.obj_pos("t0")
            q0 = env.q_now()
            for grasp, record in zip(S.grasp_poses(env.objects[env.obj_id("t0")], env.table_z), result["grasps"]):
                plan = env.plan_pick_place("t0", tuple(self.root["goal"]), grasp, q_start=q0)
                verdict = record["verdicts"][key]
                self.assertEqual((plan["feasible"], plan["reason"]), (verdict["feasible"], verdict["reason"]))


@unittest.skipIf(SKIP or not INPUTS, "Needs the teacher export and VHEIGHT_HV_INPUTS")
class RealSceneTests(unittest.TestCase):
    def test_equivalence_on_training_scenes(self):
        scenes, decisions, roots = g.load_inputs(INPUTS)
        config = json.loads(Path(os.environ["VHEIGHT_HV_CONFIG"]).read_text())
        chosen = g.panel_scenes(config, scenes, decisions, "B_V34_TRAIN_VAL", {1: 1})
        for _, scene in chosen:
            root = roots(scene)
            sequence = g.sequence_of(root, decisions[scene["scene_hash"]])
            for h, probe in ((-7.5, "first_relocation"), (7.5, "target_planned_endpoint")):
                job = {"probe": probe, "h_cm": h, "sequence": sequence, "modified": None, "verify": "full",
                       "budgets": g.full_budgets(config), "scene_hash": scene["scene_hash"]}
                result = g.run(job, root)
                for entry in (*result["verified"].values(), *result["verified_all_branches"].values()):
                    self.assertTrue(entry["query_equal"])
                    self.assertEqual((entry["compared"], entry["mismatches"]), (32, []))


if __name__ == "__main__":
    unittest.main()
