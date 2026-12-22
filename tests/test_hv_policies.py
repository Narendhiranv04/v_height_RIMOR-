"""Policy schedules, CPU accounting and hook isolation. The last class needs the compute host."""

from contextlib import contextmanager, nullcontext
from itertools import islice
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

from vheight import ik
from vheight.hv import config, policies, trial
from vheight.p3.sweep import classify_row

CFG = config.load(Path(__file__).parents[1] / "configs" / "height_verification_v1.yaml")
PLANS = [{"slot": i, "sequence": s, "plan_hash": config.plan_hash(s)}
         for i, s in enumerate(([["o00", [0, 0]]], [["o00", [0, 1]]], []))]
HOST = bool(os.environ.get("RIMOR_TEACHER_SNAPSHOT"))


def burn(seconds):
    end = time.process_time() + seconds
    while time.process_time() < end:
        pass


def attempts(policy, n=None):
    return list(islice(policies.schedule(policy, PLANS, CFG, "root"), n))


class ScheduleTests(unittest.TestCase):
    def test_common_first_attempt(self):
        first = [attempts(p, 1)[0] for p in policies.POLICIES]
        self.assertTrue(all(f == first[0] for f in first))
        self.assertEqual((first[0]["slot"], first[0]["ik"], first[0]["rrt_seed"], first[0]["grasp_order"]),
                         (0, ik.DEFAULT, 0, None))

    def test_retry_policies(self):
        r1, r2, r3 = attempts("R1_seeds"), attempts("R2_strong"), attempts("R3_strong_order", 10)
        self.assertEqual([(a["ik"]["ik_seed"], a["rrt_seed"]) for a in r1],
                         [tuple(p) for p in CFG["experiment_D"]["seed_cycle"]])
        self.assertEqual({a["budget"] for a in r1}, {"default"})
        self.assertEqual([a["budget"] for a in r2], ["default"] + ["ikB4"] * 7)
        self.assertEqual({a["slot"] for a in r1 + r2 + r3}, {0})
        self.assertEqual(len({a["grasp_order"] for a in r3}), 10)
        self.assertEqual((r3[8]["ik"]["ik_seed"], r3[8]["rrt_seed"]), (7, 0))

    def test_switch_policies(self):
        s1, s2 = attempts("S1_switch"), attempts("S2_switch_strong")
        self.assertEqual([(a["slot"], a["rrt_seed"]) for a in s1[:6]],
                         [(0, 0), (1, 0), (2, 0), (0, 1), (1, 1), (2, 1)])
        self.assertEqual([(a["slot"], a["rrt_seed"]) for a in s2], [(a["slot"], a["rrt_seed"]) for a in s1])
        self.assertEqual({a["budget"] for a in s1}, {"default"})
        self.assertEqual({a["budget"] for a in s2[1:]}, {"ikB4"})

    def test_no_deterministic_repeat(self):
        for policy in policies.POLICIES:
            seen = [(a["plan_hash"], str(a["ik"]), a["rrt_seed"], a["grasp_order"])
                    for a in attempts(policy, 40)]
            self.assertEqual(len(set(seen)), len(seen))


class BudgetTests(unittest.TestCase):
    def run_fake(self, script, base=0.1, guard=nullcontext):
        """script: list of (cpu seconds, outcome)."""
        def evaluate(spec):
            seconds, outcome = script[spec["rrt_seed"]]
            burn(seconds)
            return {"outcome": outcome}
        specs = [{"rrt_seed": i} for i in range(len(script))]
        return policies.run_schedule(specs, evaluate, 4 * base, base, [1, 2, 4], guard)

    def test_budget_multiples_come_from_completed_attempts(self):
        row = self.run_fake([(0.06, "X_FAIL"), (0.08, config.VERIFIED[1]), (0.12, config.CF), (0, "X_FAIL")])
        self.assertEqual((row["stop"], row["n_attempts"], row["outcome"]), ("CF_FOUND", 3, config.CF))
        self.assertEqual(row["cf_within"], {"1": False, "2": False, "4": True})
        self.assertEqual(row["verified_within"], {"1": False, "2": True, "4": True})
        self.assertAlmostEqual(row["first_cf_cpu_s"], 0.26, delta=0.03)
        starts = [a["cpu_start_s"] for a in row["attempts"]]
        ends = [a["cpu_end_s"] for a in row["attempts"]]
        self.assertTrue(all(b >= a for a, b in zip(ends, starts[1:])))

    def test_truncated_attempt_is_charged_and_never_a_success(self):
        row = self.run_fake([(0.3, "X_FAIL"), (30, config.CF)])
        self.assertEqual((row["stop"], row["outcome"]), ("BUDGET", "NO_WITNESS_IN_BUDGET"))
        self.assertEqual(row["attempts"][-1]["outcome"], policies.TRUNCATED)
        self.assertAlmostEqual(row["used_cpu_s"], 0.4, delta=0.06)
        self.assertIsNone(row["first_cf_cpu_s"])
        self.assertEqual(signal.getitimer(signal.ITIMER_PROF), (0.0, 0.0))

    def test_sleep_is_not_charged_as_cpu(self):
        budget = policies.CpuBudget(1.0)
        time.sleep(0.2)
        self.assertLess(budget.used(), 0.05)
        self.assertGreater(budget.elapsed(), 0.19)

    def test_child_cpu_is_charged(self):
        budget = policies.CpuBudget(1.0)
        subprocess.run([sys.executable, "-c", "import time\nwhile time.process_time() < 0.3: pass"], check=True)
        self.assertGreater(budget.used(), 0.25)

    def test_planner_handlers_cannot_swallow_the_timer(self):
        def evaluate(_):
            while True:
                try:
                    burn(0.01)
                except (RuntimeError, ValueError, Exception):
                    pass
        row = policies.run_schedule([{}], evaluate, 0.1, 0.025, [1, 2, 4], nullcontext)
        self.assertEqual(row["attempts"][0]["outcome"], policies.TRUNCATED)

    def test_swallowed_interrupt_fires_again(self):
        hits = []

        def evaluate(_):
            while True:
                try:
                    burn(0.01)
                except BaseException:
                    hits.append(1)
                    if len(hits) > 1:
                        raise
        row = policies.run_schedule([{}], evaluate, 0.05, 0.0125, [1, 2, 4], nullcontext)
        self.assertEqual((row["attempts"][0]["outcome"], len(hits)), (policies.TRUNCATED, 2))

    def test_wall_alarm_still_works_inside_the_cpu_timer(self):
        class Wall(Exception):
            pass

        def expire(*_):
            raise Wall

        budget, old = policies.CpuBudget(30), signal.signal(signal.SIGALRM, expire)
        try:
            with self.assertRaises(Wall), budget.armed():
                signal.setitimer(signal.ITIMER_REAL, 0.1)
                time.sleep(5)
        finally:
            signal.signal(signal.SIGALRM, old)

    def test_exception_is_recorded_and_the_schedule_continues(self):
        def evaluate(spec):
            if spec["n"] == 0:
                raise KeyError("x")
            return {"outcome": config.CF}
        row = policies.run_schedule([{"n": 0}, {"n": 1}], evaluate, 1, .25, [1, 2, 4], nullcontext)
        self.assertEqual([a["outcome"] for a in row["attempts"]], ["UNKNOWN", config.CF])

    def test_schedule_end_is_kept_apart_from_budget_end(self):
        row = self.run_fake([(0, "X_FAIL"), (0, "Y_FAIL")])
        self.assertEqual((row["stop"], row["truncated_attempts"]), ("SCHEDULE_EXHAUSTED", 0))


class StateTests(unittest.TestCase):
    def test_guard_restores_everything_after_an_interruption(self):
        class Owner:
            def inherited(self):
                return 1

        class Child(Owner):
            pass

        module = types.SimpleNamespace(f="source")
        points = [(module, "f"), (Child, "inherited")]
        before = ik.current()
        alarm = signal.getsignal(signal.SIGALRM)

        def evaluate(_):
            module.f = "patched"
            Child.inherited = lambda self: 2
            ik._install({**ik.DEFAULT, "ik_seed": 99})
            signal.signal(signal.SIGALRM, lambda *_: None)
            signal.alarm(100)
            burn(5)

        row = policies.run_schedule([{}], evaluate, 0.05, 0.0125, [1, 2, 4], lambda: trial.guard(points))
        self.assertEqual(row["attempts"][0]["outcome"], policies.TRUNCATED)
        self.assertEqual((module.f, Child().inherited(), "inherited" in vars(Child)), ("source", 1, False))
        self.assertEqual(ik.current(), before)
        self.assertEqual((signal.getsignal(signal.SIGALRM), signal.alarm(0)), (alarm, 0))

    def test_grasp_permutation_keeps_ids_and_is_seeded(self):
        grasps = [{"id": i, "azimuth_deg": 22.5 * i} for i in range(32)]
        a, b = trial.permute(grasps, 1, "t0"), trial.permute(grasps[::-1], 1, "t0")
        self.assertEqual(a, b)
        self.assertEqual(sorted(g["id"] for g in a), list(range(32)))
        self.assertNotEqual([g["id"] for g in a], list(range(32)))
        self.assertNotEqual(a, trial.permute(grasps, 2, "t0"))
        self.assertTrue(all(g is grasps[g["id"]] for g in a))

    def test_modified_checks_are_lazy_and_passed_whole(self):
        name, seen = "vheight.hv.geometry", []

        @contextmanager
        def modified(part):
            seen.append("+" + part)
            yield
            seen.append("-" + part)

        import vheight.hv
        with mock.patch.dict(sys.modules, {name: None}), mock.patch.dict(vars(vheight.hv)):
            vars(vheight.hv).pop("geometry", None)  # any import of hv.geometry now fails
            with trial.modified_check(None):
                pass
            with self.assertRaises(ImportError):
                trial.modified_check("all_branches")
        stub = types.ModuleType(name)
        stub.modified = modified
        with mock.patch.dict(sys.modules, {name: stub}), \
                mock.patch.object(vheight.hv, "geometry", stub, create=True):
            with trial.modified_check("all_branches+ceiling_relaxed"):
                self.assertEqual(seen, ["+all_branches+ceiling_relaxed"])
            self.assertEqual(seen[1:], ["-all_branches+ceiling_relaxed"])
        for bad in ("b+a", "a+a", "", "a+"):
            with self.assertRaises(ValueError):
                trial.modified_check(bad)

    def test_xy_precedence(self):
        ok = {"outcome": "VERIFIED"}

        def xy(x, y):
            return {"x": {"x": x, "phase": "relocation:0", "outcome": "UNKNOWN", "status": "s"},
                    "y": {"y": y, "phase": "target", "outcome": "UNKNOWN", "status": "s"}, "assurance": config.CF}
        got = {(x, y): classify_row(ok, "REPAIR", xy(x, y))["outcome"] for x in (0, 1, None) for y in (0, 1, None)}
        self.assertEqual([got[0, y] for y in (0, 1, None)], ["X_FAIL"] * 3)
        self.assertEqual([got[1, y] for y in (0, 1, None)], ["Y_FAIL", config.CF, "UNKNOWN"])
        self.assertEqual(got[None, 1], "UNKNOWN")
        self.assertEqual(classify_row({"outcome": "INVALID_START"}, "REPAIR", {})["outcome"], "INVALID_START")

    def test_failure_classes(self):
        fail = {"outcome": "X_FAIL", "x_fail": {"phase": "relocation:1", "step": "1"}}
        ok, cap, none = {"planned": True}, {"planned": False, "rrt_carry_cap": 1}, {"planned": False}
        self.assertEqual(trial.failure_class(fail, [ok, cap, ok]), "RRT_CAP_REACHED")
        self.assertEqual(trial.failure_class(fail, [ok, none, ok]), "CANDIDATES_EXHAUSTED")
        self.assertEqual(trial.failure_class(fail, [ok, ok, none]), "EXECUTION")
        self.assertEqual(trial.failure_class({"outcome": "Y_FAIL", "y_fail": {"phase": "target"}}, [ok, none]),
                         "CANDIDATES_EXHAUSTED")
        self.assertEqual(trial.failure_class({"outcome": "X_FAIL", "x_fail": {"phase": "connector", "step": None}},
                                             [ok]), "CONNECTOR")


@unittest.skipUnless(HOST, "Needs the pinned teacher export and MuJoCo 3.16.0")
class HostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from vheight.source import ROOTS, read_root

        cls.root = read_root(ROOTS[0])
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.store = Path(cls.tmp.name)

    def trial(self, h=0.0, budget="default", seed=7, rrt=0, order=None, sequence=()):
        return trial.run_trial(self.root, "test", list(sequence), h, config.ik_params(CFG, budget, seed),
                               rrt, order, self.store)

    def test_direct_plan_matches_the_unwrapped_evaluator(self):
        from vheight.p2.rimor_xy import evaluate

        plain = evaluate(self.root, {"root_id": self.root["ids"]["root_id"], "label": "test",
                                     "decision": "NOOP", "sequence": []}, (0.0, 0.0), 0, self.store)
        first = self.trial()
        self.assertEqual(trial.record_hash(first["xy"]), trial.record_hash(plain))
        self.assertEqual((first["decision"], first["x_bit"]), ("NOOP", 1))
        self.assertTrue(first["ready"]["y_query"]["at_ready"])
        self.assertEqual(first["ready"]["first_action"], first["ready"]["y_query"])
        self.trial(h=-12.5, budget="ikB4", seed=11, rrt=2, order=4)
        self.assertEqual(trial.record_hash(self.trial()["xy"]), trial.record_hash(plain))

    def test_grasp_order_changes_order_only(self):
        result = self.trial(order=4)
        self.assertEqual(sorted(result["grasp_order_used"]["t0"]), list(range(32)))
        tried = [int(g) for g in result["xy"]["y"]["steps"][0]["raw_grasp_reasons"]]
        self.assertEqual(set(tried), set(result["grasp_order_used"]["t0"][:len(tried)]))
        self.assertIsNone(self.trial()["grasp_order_used"])

    def test_interrupted_attempt_leaves_no_trace(self):
        reference = trial.record_hash(self.trial()["xy"])
        points = [(o, n, vars(o).get(n)) for o, n in trial.hook_points()]
        spec = {"sequence": [], "grasp_order": 3}
        row = policies.run_schedule([spec], lambda s: self.trial(budget="ikB4", seed=17, order=3), 1.5,
                                    0.375, [1, 2, 4], trial.guard)
        self.assertEqual(row["attempts"][0]["outcome"], policies.TRUNCATED)
        self.assertLess(row["used_cpu_s"], 1.8)
        self.assertTrue(all(vars(o).get(n) is v for o, n, v in points))
        self.assertEqual(ik.current(), ik.DEFAULT)
        self.assertEqual(trial.record_hash(self.trial()["xy"]), reference)


if __name__ == "__main__":
    unittest.main()
