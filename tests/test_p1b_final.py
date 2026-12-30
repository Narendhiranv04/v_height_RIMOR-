"""Evaluation of `p1b-final-v1`: times with replay, repeated runs, heights by band. No simulator."""

from collections import Counter
import unittest

import numpy as np

from vheight.p1b import final_freeze, final_result as F


def timed(*plans, **k):
    """``plans``: (verified at, relocations, robot seconds), as in the audit."""
    r = row(*[(n, t) for t, n, _ in plans], **k)
    for i, (_, _, s) in zip(r["incumbents"], plans):
        i["duration_s"] = float(s)
    r["duration_s"] = float(plans[-1][2]) if plans else None            # a stored row describes its last plan
    return r


def row(*plans, cpu=None, root="a", h=.2, n=9, method="X", solved=None):
    """``plans``: (relocations, verified at)."""
    inc = [{"relocations": k, "confirmed_cpu_s": t, "cpu_s": t - 1, "duration_s": 50.0} for k, t in plans]
    return {"root_id": root, "h": h, "n_objects": n, "method": method, "seed": 0, "incumbents": inc, "solved": bool(plans) if solved is None else solved, "first_solution_cpu_s": plans[0][1] - 1 if plans else None,
            "cpu_s": cpu if cpu is not None else (plans[-1][1] if plans else 60.0), "duration_s": 50.0 if plans else None, "candidates": [], "counters": {}, "stop_reason": "budget"}


class OneRun(unittest.TestCase):
    def test_a_plan_counts_only_from_its_replay_on(self):
        r = row((5, 12.0), (4, 41.0), (3, 95.0))
        self.assertEqual([F.best(r, t) for t in F.TIMES], [None, None, 5, 5, 4])
        self.assertEqual(F.first(r), 12.0)
        self.assertEqual((F.within(r, 5, 40), F.within(r, 3)), (1.0, 0.0))

    def test_best_never_grows_with_time(self):
        r = row((5, 12.0), (4, 41.0), (3, 80.0))
        lengths = [F.best(r, t) or 99 for t in np.linspace(1, 93, 200)]
        self.assertEqual(lengths, sorted(lengths, reverse=True))

    def test_no_plan_costs_the_whole_time_even_if_the_run_ended_early(self):
        self.assertEqual(F.first(row(cpu=42.0)), F.BUDGET)

    def test_repeated_runs_pay_one_after_another(self):
        r = F.repeated([row((5, 10.0), cpu=10.0), row(cpu=60.0), row((4, 20.0), cpu=20.0)])
        self.assertEqual([(i["relocations"], i["confirmed_cpu_s"]) for i in r["incumbents"]], [(5, 10.0), (4, 90.0)])
        self.assertFalse(r["enough"])                                    # 90 s: more seeds would fit

    def test_split_starts_the_second_method_when_the_first_is_out_of_time(self):
        late, second = row((3, 50.0), cpu=50.0), row((6, 30.0), cpu=30.0)
        self.assertEqual(F.first(F.split(late, second)), F.BUDGET / 2 + 30.0)
        self.assertEqual(F.first(F.split(row(cpu=20.0), second)), 50.0)     # the first ended by itself
        self.assertEqual(F.best(F.split(row((3, 20.0)), second)), 3)

    def test_second_method_in_the_time_that_is_left(self):
        r = F.then(row((5, 10.0), cpu=11.0), row((5, 4.0), (3, 60.0), cpu=60.0))
        self.assertEqual([(i["relocations"], i["confirmed_cpu_s"]) for i in r["incumbents"]], [(5, 10.0), (3, 71.0)])
        self.assertEqual(F.best(F.then(row(cpu=50.0), row((2, 50.0), cpu=50.0))), None)      # out of time


class PlanThatCounts(unittest.TestCase):
    """Relocations, robot time and trace of a run belong to one plan that was verified in time (audit of 2026-12-30)."""

    def both(self, r, t=F.BUDGET):
        return F.best(r, t), F.robot_s(r, t), F.stored_trace(r, t)

    def test_a_late_shorter_plan_gives_neither_its_length_nor_its_motion(self):
        r = timed((20, 5, 90), (95, 3, 60))
        self.assertEqual(self.both(r), (5, 90.0, "late plan stored"))
        self.assertEqual(self.both(r, 96), (3, 60.0, "in time"))
        line = F.describe([r], "X", "all")
        self.assertEqual((line["relocations"], line["robot_s"], line["late_plan_stored"], line["only_a_late_plan"]), (5.0, 90.0, 1, 0))
        k = ("a", .2)
        self.assertEqual(F.compare(F.Sample({k: {"N": r, "O": timed((20, 5, 90))}}, [k]), "N", "O")["robot_s_new_minus_old_both"], 0.0)

    def test_only_a_late_plan_is_no_plan(self):
        r = timed((95, 3, 60))
        self.assertEqual((self.both(r), F.first(r)), ((None, None, "none"), F.BUDGET))
        line = F.describe([r], "X", "all")
        self.assertEqual((line["only_a_late_plan"], line["budget_without_plan"], line["old_endpoint_solved"], line["robot_s"]), (1, 1, 0, None))
        r["incumbents"][0]["cpu_s"] = 93.0                                # found in time, verified late: only the old endpoint counts it
        self.assertEqual((F.old_solved(r), F.best(r)), (True, None))

    def test_exactly_on_time_counts(self):
        self.assertEqual(self.both(timed((F.BUDGET, 4, 70))), (4, 70.0, "in time"))
        self.assertEqual(self.both(timed((np.nextafter(F.BUDGET, 100), 4, 70))), (None, None, "none"))

    def test_zero_relocations_is_a_plan(self):
        r = timed((5, 0, 20))
        self.assertEqual((self.both(r), F.within(r, 3)), ((0, 20.0, "in time"), 1.0))

    def test_no_solution(self):
        self.assertEqual((self.both(timed()), F.first(timed())), ((None, None, "none"), F.BUDGET))

    def test_equal_relocations_take_the_shorter_motion_in_time(self):
        self.assertEqual(self.both(timed((10, 4, 80), (30, 4, 70), (95, 4, 50))), (4, 70.0, "late plan stored"))
        self.assertEqual(F.first(timed((10, 4, 80), (30, 4, 70))), 10)

    def test_composed_policies_carry_the_motion_of_the_plan_that_counts(self):
        a, b = timed((10, 5, 90), cpu=20.0), timed((60, 4, 75), (80, 2, 40), cpu=80.0)
        self.assertEqual((F.best(F.then(a, b)), F.robot_s(F.then(a, b))), (4, 75.0))                # 80 s, and 100 s is late
        self.assertEqual(F.robot_s(F.split(a, b)), 90.0)
        self.assertEqual((F.best(F.split(timed(cpu=60.0), b)), F.robot_s(F.split(timed(cpu=20.0), b))), (None, 75.0))
        self.assertEqual(F.robot_s(F.repeated([a, b])), 75.0)

    def test_composed_policies_report_no_measurement_of_one_part(self):
        a = timed((10, 5, 90), cpu=20.0)
        a["peak_rss_kib"] = 9999
        line = F.describe([F.then(a, a)], "X", "all")
        self.assertIsNone(line["peak_rss_mb"])
        self.assertIsNone(line["motion_checks"])


class CommandLine(unittest.TestCase):
    """Exit status and files of ``p1b.cli`` for a plan verified in time and for one verified late. The planner is a stub."""

    def run_cli(self, result):
        import contextlib, io, json, tempfile
        from pathlib import Path
        from unittest import mock
        from vheight.hp import mounts, plan
        from vheight.p1b import arms, cli, grammar
        seen = {}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(cli, "read_view", return_value={}), mock.patch.object(arms, "select"), \
                mock.patch.object(mounts, "select"), mock.patch.object(grammar, "parts"), mock.patch.object(cli, "describe", return_value=""), \
                mock.patch.object(plan, "solve", side_effect=lambda *a, **k: seen.update(k) or dict(result)), contextlib.redirect_stdout(io.StringIO()) as out:
            code = cli.main(["--scene", "x", "--height", ".4", "--trace", d + "/t.json", "--json", d + "/r.json"])
            trace = json.loads(Path(d, "t.json").read_text()) if Path(d, "t.json").exists() else None
            stored = json.loads(Path(d, "r.json").read_text())
        self.assertIs(seen["in_time"], True)
        self.assertNotIn("trace", stored)
        return code, trace, out.getvalue()

    def test_status_and_trace(self):
        r = timed((20, 5, 90), (95, 3, 60))
        code, trace, text = self.run_cli({**r, "cpu_s": 95.0, "solved": True, "relocations": 5, "trace": {"steps": "of the timely plan"}})
        self.assertEqual((code, trace), (0, {"steps": "of the timely plan"}))
        self.assertEqual(text.count("too late, not used"), 1)
        self.assertIn("returned after 95.0 CPU s", text)
        code, trace, _ = self.run_cli({**timed((95, 3, 60)), "cpu_s": 95.0, "solved": False, "trace": None})
        self.assertEqual((code, trace), (1, None))


class Changes(unittest.TestCase):
    def test_a_height_without_a_set_is_no_change_of_a_number(self):
        from vheight.p1b.atlas import changes
        x = lambda n, *sets: {"needed": n, "sets": list(sets)}
        heights, seeds = changes([{"looks": [[x(2, 3), x(2, 3)], [x(3, 7), x(3, 7)]]}, {"looks": [[x(1, 1), x(1, 1)], [x(None), x(2, 5)]]}])
        self.assertEqual((heights["comparisons"], heights["a_set_on_both_sides"], heights["missing_on_one_side"], heights["size_differs"]), (4, 3, 1, 3))
        self.assertEqual((seeds["comparisons"], seeds["a_set_on_both_sides"], seeds["missing_on_one_side"], seeds["size_differs"]), (4, 3, 1, 0))
        self.assertEqual((heights["scenes_size_differs"], heights["scenes_no_common_smallest_set"], seeds["scenes_size_differs"]), (2, 2, 0))

    def test_sizes_above_the_largest_set_asked_for_are_one_class(self):
        from vheight.p1b.atlas import MOST, changes
        x = lambda n: {"needed": n, "sets": [1]}
        heights, _ = changes([{"looks": [[x(MOST + 2), x(MOST)], [x(MOST + 4), x(MOST + 3)]]}])
        self.assertEqual((heights["size_differs"], heights["mean_abs_difference"], heights["scenes_size_differs"]), (1, .5, 1))


class Comparison(unittest.TestCase):
    def test_no_plan_is_worse_than_any_plan(self):
        pairs = {("a", .2): {"N": row((5, 9.0)), "O": row()}, ("b", .3): {"N": row((2, 9.0)), "O": row((3, 9.0))}, ("c", .6): {"N": row((4, 9.0)), "O": row((3, 9.0))},
                 ("d", .6): {"N": row((4, 9.0)), "O": row((4, 9.0))}}
        out = F.compare(F.Sample(pairs, pairs), "N", "O")
        self.assertEqual((out["won"], out["lost"], out["shorter"], out["equal"], out["longer"]), (1, 0, 1, 1, 1))
        self.assertEqual(out["better_minus_worse"], 25.0)
        self.assertEqual(out["points"], 25.0)

    def test_equal_effort_stops_both_at_the_thriftier_run(self):
        a, b = row((4, 10.0), (2, 50.0)), row((4, 10.0), (3, 30.0))
        for r, checks, total in ((a, (10, 90), 100), (b, (10, 60), 80)):
            r["counters"] = {"work": {"transfers_tested": total}}
            for i, n in zip(r["incumbents"], checks):
                i["checks"] = n
        p = {("a", .2): {"N": a, "O": b}}
        self.assertEqual(F.equal_effort(F.Sample(p, p), "N", "O")["better_minus_worse"], -100.0)      # the plan with 2 came after 80 checks

    def test_intervals_resample_scenes(self):
        """Ten heights of one scene are one observation: the interval cannot be narrower than with one."""
        one = {(s, .2): {"N": row((1, 5.0)) if s == "a" else row(), "O": row()} for s in "ab"}
        ten = {(s, .2 + k / 100): v for (s, _), v in one.items() for k in range(10)}
        a, b = [F.compare(F.Sample(p, p), "N", "O") for p in (one, ten)]
        self.assertEqual((a["points_low"], a["points_high"]), (b["points_low"], b["points_high"]))


class Heights(unittest.TestCase):
    def test_bands_are_balanced_and_the_draw_is_fixed(self):
        seen = Counter()
        for rank in range(12):
            hs = final_freeze.draw("crowded", f"scene{rank}", rank)
            self.assertEqual(hs, final_freeze.draw("crowded", f"scene{rank}", rank))
            bands = [next(b for b, (lo, hi) in final_freeze.BANDS.items() if lo <= h <= hi) for h in hs]
            self.assertEqual(tuple(bands), final_freeze.TWO[rank % 6])
            seen.update(bands)
        self.assertEqual(set(seen.values()), {6})

    def test_held_scenes_are_asked_at_the_height_they_were_built_for(self):
        for rank in range(5):
            first, other = final_freeze.draw("held", f"s{rank}", rank)
            self.assertEqual(first, .55)
            self.assertFalse(.47 < other < .63)


if __name__ == "__main__":
    unittest.main()
