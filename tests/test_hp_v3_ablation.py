"""HP3-A without a simulator: sample, job order, exclusive times, tables; one small query on the compute host."""

import os
import unittest

from vheight.hp import ablation, runner
from vheight.hp.counts import EVERY, FREE, Counts
from vheight.hp.streams import METHODS


def old_rows():
    rows = []
    for i in range(60):
        for h in (.3, .6):
            for m in ("M3", "M4"):
                solved = i % 10 != 9 or m == "M3" and i == 9
                rows.append({"role": "method", "what": m, "root_id": f"r{i:02}", "h": h, "third": 0, "solved": solved,
                             "stratum": "upstream" if i % 3 else "random", "relocations": i % 4 if solved else None})
    return rows


def run(method, at, sequence, first=("t0-first",)):
    plan = {"cpu_s": at - .5, "confirmed_cpu_s": at, "guidance_cpu_s": 1., "relocations": len(sequence), "duration_s": 9.,
            "sequence": sequence}
    candidates = [{"source": "sweep", "sequence": list(first), "start_cpu_s": .1},
                  {"source": "sweep", "sequence": sequence, "start_cpu_s": 1.},
                  {"source": "random", "sequence": [], "start_cpu_s": at + 1}]
    costs = {"first": {"parts": {"guidance.chain": {"cpu_s": at - 1, "calls": 3}, "executor.chain": {"cpu_s": 1., "calls": 1}},
                       "guidance": {"questions": 5}}, "end": {}, "overhead_s": .01 * at}
    return {"what": method, "class": FREE, "solved": True, "incumbents": [plan], "candidates": candidates, "cpu_s": at,
            "costs": costs, "stratum": "random", "moves": len(sequence)}


class SampleTests(unittest.TestCase):
    def test_shares(self):
        found = ablation.shares({"a": 50, "b": 30, "c": 1, "d": 19}, 20)
        self.assertEqual(sum(found.values()), 20)
        self.assertEqual(found["c"], 1)
        self.assertEqual(found["a"], 10)
        self.assertEqual(ablation.shares({"a": 2, "b": 3}, 5), {"a": 2, "b": 3})
        with self.assertRaises(ValueError):
            ablation.shares({"a": 2, "b": 3}, 6)

    def test_draw_is_fixed_stratified_and_leaves_unsolved_pairs_out(self):
        rows = old_rows()
        pairs = ablation.draw(rows, 40)
        self.assertEqual(pairs, ablation.draw(rows[::-1], 40))
        self.assertEqual(len({(p["root_id"], p["h"]) for p in pairs}), 40)
        never = {f"r{i:02}" for i in range(19, 60, 10)}
        self.assertFalse(never & {p["root_id"] for p in pairs})
        self.assertEqual({p["moves"] for p in pairs}, {0, 1, 2, 3})
        self.assertNotEqual(pairs, ablation.draw(rows, 40, seed=1))

    def test_every_pair_runs_every_method_in_shuffled_order(self):
        units = ablation.units(ablation.draw(old_rows(), 40), ablation.LADDER)
        orders = [tuple(j["what"] for j in unit) for unit in units]
        self.assertTrue(all(sorted(o) == sorted(ablation.LADDER) for o in orders))
        self.assertGreater(len(set(orders)), 20)
        self.assertTrue(set(ablation.LADDER) <= set(METHODS))
        self.assertTrue(all(j["ceiling_relaxed"] and j["budget_s"] == runner.BUDGET for u in units for j in u))


class CountTests(unittest.TestCase):
    def test_time_is_exclusive_and_survives_errors(self):
        clock = [0.]

        def spend(seconds, call=None):
            clock[0] += seconds
            return call and call()

        counts = Counts(now=lambda: clock[0])
        inner = counts.timed(lambda: spend(2), "chain")

        def broken():
            spend(3)
            raise KeyError
        fails = counts.timed(broken, "carry_route", "executor")
        counts.timed(lambda: spend(1, inner), "lookups", "guidance")()
        with self.assertRaises(KeyError):
            fails()
        spend(5)
        parts = counts.snapshot()["parts"]
        self.assertEqual({k: v["cpu_s"] for k, v in parts.items()},
                         {"other.other": 5, "guidance.lookups": 1, "guidance.chain": 2, "executor.carry_route": 3})
        self.assertFalse(counts.stack)

    def test_leaf_calls_are_all_counted_and_some_timed(self):
        clock = [0.]

        def check(q):
            clock[0] += 1
            return q
        counts = Counts(now=lambda: clock[0])
        leaf = counts.leaf(check, "static")
        self.assertEqual([leaf(k) for k in range(10 * EVERY)], list(range(10 * EVERY)))
        part = counts.snapshot()["parts"]["other.other"]
        self.assertEqual((part["static"], part["static_s"], part["cpu_s"]), (10 * EVERY,) * 3)


class TableTests(unittest.TestCase):
    def test_tables(self):
        rows, plan = [], [["o1", [1, 2]]]
        for i in range(4):
            for m, at in (("M4", 20.), ("M4c", 10.)):
                first = ("other",) if m == "M4c" and i == 0 else ("t0-first",)
                rows.append({**run(m, at, plan, first), "root_id": f"r{i}", "h": .3})
        rows.append({**run("M4", 5., plan), "root_id": "r9", "h": .3})           # not run by both
        found = ablation.tables(rows, ("M4", "M4c"))
        top = {r["method"]: r for r in found["ablation_ladder"] if r["group"] == "all"}
        self.assertEqual((top["M4c"]["pairs"], top["M4c"]["solved_10"], top["M4"]["solved_10"]), (4, 4, 0))
        self.assertEqual((top["M4c"]["same_first_proposal"], top["M4c"]["same_first_plan"], top["M4c"]["proposals"]), (3, 4, 2))
        step = next(r for r in found["ablation_comparisons"] if r["group"] == "all")
        self.assertEqual((step["time_ratio"], step["saved_s"], step["faster"], step["won_10"]), (.5, 10, 4, 4))
        total = {(r["method"], r["part"]): r["cpu_s"] for r in found["ablation_costs"]}
        self.assertEqual(total["M4", "total"], 20)
        self.assertAlmostEqual(total["M4c", "counting_estimate"], .1)
        self.assertNotIn("r0", str(found))


@unittest.skipUnless(os.environ.get("RIMOR_TEACHER_SNAPSHOT"), "needs the pinned teacher snapshot")
class HostTests(unittest.TestCase):
    def test_counting_changes_no_result_and_leaves_no_trace(self):
        from vheight.hp import execute, hypo, motion, mounts, plan
        from vheight.hp.counts import counted
        from vheight.hv.bank import query_view
        from vheight.scene_adapter import BaseEnv, S
        from vheight.source import ROOTS, read_root
        view = min((query_view(read_root(r)) for r in ROOTS), key=lambda v: len(v["objects"]))
        owners = (motion.Motion, hypo.Guide, hypo.Hypothetical, plan.Executor, execute.Execution, BaseEnv, S.RRTConnect, S)
        before = [dict(vars(o)) for o in owners]

        def ask(method):
            with mounts.use("floor_cabinet"):
                return plan.solve(view, .45, 40., 0, method, ceiling_relaxed=True)
        for method in ("M4", "M4r", "M4c"):
            plain = ask(method)
            with counted() as counts:
                seen = ask(method)
            costs = counts.report()
            for key in ("solved", "sequence", "stop_reason", "duration_s"):
                self.assertEqual(plain[key], seen[key])
            self.assertEqual([c["sequence"] for c in plain["candidates"]], [c["sequence"] for c in seen["candidates"]])
            self.assertEqual(plain["trace"], seen["trace"])
            self.assertTrue(plain["solved"])
            first = costs["first"]["parts"]
            total = sum(p["cpu_s"] for p in first.values())
            self.assertAlmostEqual(total, seen["incumbents"][0]["confirmed_cpu_s"], delta=.3)
            for part in ("guidance.batched_ik", "executor.free_move", "executor.execution", "replay.execution", "replay.build"):
                self.assertGreater(first[part]["cpu_s"], 0, part)
            self.assertEqual(first["replay.execution"]["physics_steps"], first["executor.execution"]["physics_steps"])
            self.assertEqual("executor.batched_ik" in first, method == "M4")
        self.assertEqual(before, [dict(vars(o)) for o in owners])


if __name__ == "__main__":
    unittest.main()
