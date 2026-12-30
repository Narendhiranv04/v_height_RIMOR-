"""Evaluation of `p1b-final-v1`: times with replay, repeated runs, heights by band. No simulator."""

from collections import Counter
import unittest

import numpy as np

from vheight.p1b import final_freeze, final_result as F


def row(*plans, cpu=None, root="a", h=.2, n=9, method="X", solved=None):
    """``plans``: (relocations, verified at)."""
    inc = [{"relocations": k, "confirmed_cpu_s": t, "cpu_s": t - 1} for k, t in plans]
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
