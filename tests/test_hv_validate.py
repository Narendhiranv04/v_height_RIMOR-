"""Hand-computed cases for the independent recount (HV-6). No MuJoCo, no analysis code."""

import copy
import json
from pathlib import Path
import unittest

import numpy as np

from vheight.hv import config, validate as v

CFG = config.load(Path(__file__).parents[1] / "configs" / "height_verification_v1.yaml")
CFG["statistics"]["bootstrap"]["resamples"] = 400
A1, A0 = v.A1, v.A0
TARGETS = ((-12.5, 0), (0.0, 1), (12.5, 2))


def scene(name, length, tier=A1, n_plans=3, cell=None):
    """One panel row and its bank (None for a direct scene). Plans have ``length`` moves."""
    item = {"scene_hash": name, "root_id": name, "tier": tier, "L": length, "sub_B": False, "stratum_rank": 0,
            "cell_key": cell or name, "leak_cell_in_v34_train": False}
    plans = [{"slot": i, "sequence": [[f"o{j}", [i, j]] for j in range(length)]} for i in range(n_plans)]
    for plan in plans:
        plan["plan_hash"] = v.plan_id(plan["sequence"])
    return item, {"scene_hash": name, "tier": tier, "plans": plans} if length else None


def trial(item, h, ok, budget="default", ik=7, rrt=0, sequence=(), modified=None, **extra):
    outcome = ok if isinstance(ok, str) else v.CF if ok else "Y_FAIL"
    bits = {"UNKNOWN": (None, None), "X_FAIL": (0, 1), "Y_FAIL": (1, 0)}.get(outcome, (1, 1))
    return {"kind": "trial", "exp": "A", "tier": item["tier"], "scene_hash": item["scene_hash"], "h_cm": h,
            "sequence": list(sequence), "plan_hash": v.plan_id(sequence), "budget": budget,
            "ik": config.ik_params(CFG, budget, ik), "rrt_seed": rrt, "grasp_order": None, "modified": modified,
            "outcome": outcome, "x_bit": bits[0], "y_bit": bits[1], "key": repr((item["scene_hash"], h, budget,
            ik, rrt, v.plan_id(sequence), modified)), **extra}


def bank_rows(item, bank, table):
    """table[plan][height] = string of three digits, one per seed pair; '?' = UNKNOWN."""
    return [trial(item, h, "UNKNOWN" if x == "?" else int(x), ik=s, rrt=r, sequence=plan["sequence"])
            for plan, wins in zip(bank["plans"], table) for (h, i) in TARGETS
            for x, (s, r) in zip(wins[i], CFG["experiment_C"]["seed_pairs"])]


def study(scenes, rows):
    return v.Study(CFG, [i for i, _ in scenes], [b for _, b in scenes if b], rows)


class Chosen(unittest.TestCase):
    def cube(self, *plans):
        return [[[int(x) for x in cell] for cell in plan] for plan in plans]

    def test_perfect_crossover(self):
        # A passes low and mid, B mid and high. Per height: A, A (tie), B, always right. Fixed: A (tie), 2/3.
        s = self.cube(("111", "111", "000"), ("000", "111", "111"))
        got = v.held_out(s, [("a", 1), ("b", 1)])
        self.assertAlmostEqual(got["P2"], 1 / 3)
        self.assertAlmostEqual(got["P2_pooled"], 1 / 3)
        # low 1 - (1 + 0)/2, mid 1 - (1 + 1)/2, high 1 - (0 + 0)/2, over three heights
        self.assertAlmostEqual(got["P2_matched"], 0.5)
        self.assertAlmostEqual(got["fixed_minus_original"], 0)
        gap, common, apart = v.coverage(s, 2)
        self.assertAlmostEqual(gap, 1 / 3)
        self.assertEqual((common, apart), (0, 1))

    def test_ties_only_matter_for_the_plain_choice(self):
        # Fold 3 trains on seeds 1 and 2, where A and B tie low; A wins the hash tie and then fails.
        s = self.cube(("110", "000", "000"), ("111", "111", "111"))
        got = v.held_out(s, [("a", 1), ("b", 1)])
        self.assertAlmostEqual(got["P2"], -1 / 9)
        self.assertAlmostEqual(got["P2_pooled"], 0)
        self.assertAlmostEqual(got["P2_matched"], 0)      # fold 3: -1 + 1/2 + 1/2
        self.assertAlmostEqual(got["fixed_minus_original"], 7 / 9)

    def test_shorter_plan_wins_ties_before_hash(self):
        s = self.cube(("111",) * 3, ("111",) * 3)
        self.assertEqual(v.choices(s, [0, 1], [("a", 2), ("b", 1)])["fixed"], 1)

    def test_test_seed_is_not_used(self):
        s = self.cube(("001",) * 3, ("110",) * 3)
        self.assertEqual(v.choices(s, [0, 1], [("a", 1), ("b", 1)])["fixed"], 1)

    def test_three_of_three(self):
        s = self.cube(("110",) * 3, ("111", "000", "000"))
        self.assertEqual(v.coverage(s, 2)[1:], (1, 0))
        self.assertEqual(v.coverage(s, 3)[1:], (0, 0))


class Rows(unittest.TestCase):
    def setUp(self):
        self.item, _ = scene("s", 0)

    def test_rerun_replaces_only_unknown(self):
        rows = [trial(self.item, 0.0, "UNKNOWN"), trial(self.item, 0.0, 1)]
        cells, notes = v.resolve(rows)
        self.assertEqual([r["outcome"] for r in cells.values()], [v.CF])
        self.assertEqual((notes["unknown_replaced"], notes["unknown_final"]), (1, 0))

    def test_conflicting_rows_stay_open(self):
        cells, notes = v.resolve([trial(self.item, 0.0, 0), trial(self.item, 0.0, 1)])
        self.assertEqual(list(cells.values()), [None])
        self.assertEqual(notes["decided_conflicts"], 1)

    def test_identical_repeat_is_one_cell(self):
        cells, notes = v.resolve([trial(self.item, 0.0, 1)] * 2)
        self.assertEqual((len(cells), notes["decided_conflicts"], notes["repeated_rows"]), (1, 0, 1))
        self.assertIsNotNone(next(iter(cells.values())))

    def test_stored_rows_are_ignored(self):
        cells, notes = v.resolve([trial(self.item, 0.0, 1, reused_from={"log": "main"})])
        self.assertEqual((cells, notes["stored_rows_ignored"]), ({}, 1))

    def test_bits_must_match_the_outcome(self):
        good, bad = trial(self.item, 0.0, 1), {**trial(self.item, 0.0, "X_FAIL"), "outcome": "Y_FAIL"}
        self.assertEqual((v.inconsistent(good), v.inconsistent(bad)), (False, True))

    def test_plan_hash_agrees_with_the_harness(self):
        sequence = [["o1", (2, 3)], ["o0", [0, 5]]]
        self.assertEqual(v.plan_id(sequence), config.plan_hash(sequence))

    def test_policy_success_counts_only_finished_attempts(self):
        row = {"base_cpu_s": 10.0, "attempts": [{"outcome": "Y_FAIL", "cpu_end_s": 8.0},
                                               {"outcome": v.VWC, "cpu_end_s": 15.0},
                                               {"outcome": v.CF, "cpu_end_s": 20.0}]}
        self.assertEqual([v.policy_success(row, m, (v.CF,)) for m in (1, 2, 4)], [0, 1, 1])
        self.assertEqual([v.policy_success(row, m, (v.CF, v.VWC)) for m in (1, 1.5)], [0, 1])

    def test_a_crashed_attempt_leaves_the_policy_undecided_until_a_witness(self):
        row = {"base_cpu_s": 10.0, "attempts": [{"outcome": "UNKNOWN", "cpu_end_s": 12.0},
                                               {"outcome": v.CF, "cpu_end_s": 35.0}]}
        self.assertEqual([v.policy_success(row, m, (v.CF,)) for m in (1, 2, 4)], [0, None, 1])


class Weighted(unittest.TestCase):
    def rows(self, item, wins):
        """wins = {(budget, h): (seed 7, seed 11)}"""
        return [trial(item, h, x, budget, ik) for (budget, h), pair in wins.items() for ik, x in zip((7, 11), pair)]

    def build(self, unknown=False):
        scenes = [scene("a", 0), scene("b", 0), scene("c", 1)]
        d, k, lo, hi = "default", "ikB4", -12.5, 12.5
        rows = self.rows(scenes[0][0], {(d, lo): (0, 0), (d, hi): (1, 1), (k, lo): (1, 0), (k, hi): (1, 1)})
        rows += self.rows(scenes[1][0], {(d, lo): (1, 1), (d, hi): (1, 1), (k, lo): (1, 1), (k, hi): (1, 1)})
        first = scenes[2][1]["plans"][0]["sequence"]
        for budget, h, ik, x in ((d, lo, 7, 0), (d, lo, 11, 0), (d, hi, 7, 1), (d, hi, 11, 0), (k, lo, 7, 0),
                                 (k, lo, 11, "UNKNOWN" if unknown else 1), (k, hi, 7, 0), (k, hi, 11, 1)):
            rows.append(trial(scenes[2][0], h, x, budget, ik, sequence=first))
        s = study(scenes, rows)
        return v.summarise(s, v.measures(s, A1, "CF", None), A1)

    def test_gap_is_stratum_weighted(self):
        got = self.build()
        w0, w1 = 94 / 130, 36 / 130           # only L0 and L1 are present; their A1 frequencies are 94 and 36
        self.assertAlmostEqual(got["P1_default"]["estimate"], w0 * (1 + 0) / 2 + w1 * 0.5)
        self.assertAlmostEqual(got["P1"]["estimate"], w0 * (0.5 + 0) / 2 + w1 * 0)
        self.assertAlmostEqual(got["P1_reduction"]["estimate"], w0 * 0.25 + w1 * 0.5)
        self.assertAlmostEqual(got["A.gain.ikB4_minus_default.h-12.5"]["estimate"], w0 * 0.25 + w1 * 0.5)
        self.assertAlmostEqual(got["margin.route1"]["estimate"], (w0 * .5 + w1 * .5) / 2 - w0 * .25)
        self.assertAlmostEqual(got["route1.share_left"]["estimate"], w0 * .25 / (w0 * .5 + w1 * .5))
        self.assertEqual(got["P1"]["denominator"], 3)

    def test_open_cell_is_bounded(self):
        got = self.build(unknown=True)
        w1 = 36 / 130
        self.assertEqual(got["P1"]["unknown_cells"], 1)
        self.assertAlmostEqual(got["P1"]["bound_hi"] - got["P1"]["bound_lo"], w1 * 0.5)
        self.assertAlmostEqual(got["P1"]["bound_hi"], got["P1"]["estimate"])       # counted as a failure low
        self.assertLessEqual(got["P1"]["outer_lo95"], got["P1"]["lo95"])
        self.assertAlmostEqual(got["P1"]["outer_hi95"], got["P1"]["hi95"])

    def test_interval_matches_the_stratified_normal_formula(self):
        items = [scene(f"s{i}", i % 2)[0] for i in range(200)]
        sample = v.Sample(items, {0: 3, 1: 1}, 4000, 1)
        values = {i["scene_hash"]: (float(n % 4 < 2), 0, 1, 0, 1) for n, i in enumerate(items)}
        got = sample.summary(values)
        # each stratum has 100 scenes, half of them 1: se = sqrt(.25/100 * (.75^2 + .25^2))
        half = 1.96 * np.sqrt(.25 / 100 * (.75 ** 2 + .25 ** 2))
        self.assertAlmostEqual(got["estimate"], 0.5)
        self.assertAlmostEqual(got["hi95"] - got["lo95"], 2 * half, delta=0.01)
        self.assertLess(got["lo98"], got["lo95"])

    def test_cluster_resamples_move_together(self):
        items = [scene(f"s{i}", 0, cell="same" if i < 5 else None)[0] for i in range(10)]
        weight = v.Sample(items, {0: 1}, 50, 1, cluster=True).boot
        self.assertTrue(np.allclose(weight[:, :5], weight[:, :1]))
        self.assertTrue(np.allclose(weight.sum(1), 1))


class Crossing(unittest.TestCase):
    CROSS = (("111", "111", "000"), ("000", "111", "011"), ("000", "111", "111"))

    def test_largest_contrast_wins(self):
        item, bank = scene("s", 1)
        s = study([(item, bank)], bank_rows(item, bank, self.CROSS))
        found = v.crossover_of(s, "s")
        plans = [p["plan_hash"] for p in bank["plans"]]
        self.assertEqual((found["A"], found["B"], found["contrast"]), (plans[0], plans[2], 6))

    def test_open_cell_disqualifies_the_plan(self):
        item, bank = scene("s", 1)
        table = (*self.CROSS[:2], ("000", "11?", "111"))
        found = v.crossover_of(study([(item, bank)], bank_rows(item, bank, table)), "s")
        self.assertEqual((found["B"], found["contrast"]), (bank["plans"][1]["plan_hash"], 5))

    def test_one_plan_failing_is_no_crossover(self):
        item, bank = scene("s", 1)
        s = study([(item, bank)], bank_rows(item, bank, (("111",) * 3, ("000", "111", "111"), ("000",) * 3)))
        self.assertIsNone(v.crossover_of(s, "s"))

    def test_selection_order_is_the_panel_hash(self):
        scenes = [scene(f"s{i}", 1, A0 if i % 2 else A1) for i in range(6)]
        s = study(scenes, [r for i, b in scenes for r in bank_rows(i, b, self.CROSS)])
        got = [x["scene"] for x in v.crossover_scenes(s)]
        self.assertEqual(got, sorted((f"s{i}" for i in range(6)), key=lambda n: config.sha(config.PREFIX + n)))

    def confirmed(self, a_low, a_high, b_low, b_high):
        item, bank = scene("s", 1)
        pairs = CFG["experiment_C"]["confirm"]["seed_pairs"]
        rows = [trial(item, h, "UNKNOWN" if x == "?" else int(x), "ikB4", s, r, bank["plans"][p]["sequence"])
                for p, h, wins in ((0, -12.5, a_low), (0, 12.5, a_high), (2, -12.5, b_low), (2, 12.5, b_high))
                for x, (s, r) in zip(wins, pairs)]
        s = study([(item, bank)], rows)
        plans = [p["plan_hash"] for p in bank["plans"]]
        return v.confirmation(s, {"scene": "s", "A": plans[0], "B": plans[2]})

    def test_confirmation_rules(self):
        self.assertEqual(self.confirmed("11", "00", "00", "11"),
                         {"reverses": True, "strict": True, "directional": True})
        self.assertEqual(self.confirmed("11", "01", "01", "11"),
                         {"reverses": True, "strict": False, "directional": True})
        # B does not change: no reversal, but A - B still falls from 1 to -1
        self.assertEqual(self.confirmed("11", "00", "01", "01"),
                         {"reverses": False, "strict": False, "directional": True})
        self.assertIsNone(self.confirmed("1?", "00", "00", "11"))


class Rules(unittest.TestCase):
    def table(self, **values):
        """name=(estimate, lo95, hi95); the 98.33% interval is 1 pp wider on both sides."""
        return {k.replace("__", "."): {"estimate": e, "lo95": lo, "hi95": hi, "lo98": lo - .01, "hi98": hi + .01}
                for k, (e, lo, hi) in values.items()}

    def route1(self, left):
        table = self.table(P1_default=(.20, .10, .30), P1_reduction=(.12, .02, .2), P1=left)
        table["margin.route1"] = {"estimate": .10 - left[0]}
        table["A.gain.ikB4_minus_default.h-12.5"] = {"estimate": .1, "lo95": .02, "hi95": .2, "lo98": .01, "hi98": .3}
        return table

    def test_search(self):
        got = v.verdicts(self.route1((.08, 0, .16)), {}, None, "95")
        self.assertTrue(got["VERDICT.search_explains_most"])
        self.assertFalse(got["route1.closes"])
        self.assertTrue(v.verdicts(self.route1((.01, -.02, .04)), {}, None, "95")["VERDICT.search_closes_gap"])
        self.assertFalse(v.verdicts(self.route1((.01, -.02, .045)), {}, None, "98")["route1.closes"])
        self.assertFalse(v.verdicts(self.route1((.10, .02, .18)), {}, None, "95")["route1.explains_most"])

    def test_outer_verdict_must_hold_for_every_filling(self):
        table = {"fixed_minus_original": {"lo95": .01, "outer_lo95": -.01}, "P2_pooled": {
            "hi95": .04, "outer_hi95": .04, "lo95": -.04, "outer_lo95": -.05, "estimate": 0., "bound_lo": -.01}}
        key = "VERDICT.better_common_plan_suffices"
        self.assertEqual([v.verdicts(table, {}, None, "95", outer)[key] for outer in (False, True)], [True, False])

    def test_signal_and_benefit(self):
        table = self.table(P2_matched=(.05, .01, .1), P2_pooled=(.06, .01, .11))
        got = v.verdicts(table, {}, True, "95")
        self.assertTrue(got["VERDICT.ranking_depends_on_height"] and got["VERDICT.height_aware_selection"])
        got = v.verdicts(table, {}, False, "95")
        self.assertFalse(got["VERDICT.ranking_depends_on_height"] or got["VERDICT.height_aware_selection"])
        self.assertTrue(got["WORDING.interaction_not_confirmed"])
        self.assertIsNone(v.verdicts(table, {}, None, "95")["VERDICT.ranking_depends_on_height"])
        table["P2_pooled"]["estimate"] = .049
        self.assertFalse(v.verdicts(table, {}, True, "95")["VERDICT.height_aware_selection"])

    def test_common_plan_ignores_matched(self):
        table = self.table(P2_matched=(.05, .01, .1), P2_pooled=(.0, -.04, .04), fixed_minus_original=(.1, .05, .2))
        self.assertTrue(v.verdicts(table, {}, False, "95")["VERDICT.better_common_plan_suffices"])

    def test_switching_needs_all_three(self):
        table = self.table(P3=(.1, .02, .2))
        table["D.S1-strongestR.x4.mean"] = {"estimate": .05, "lo95": .01, "hi95": .1, "lo98": 0., "hi98": .1}
        same = {"D.S1-strongestR.x4.mean": {"estimate": .001}}
        other = {"D.S1-strongestR.x4.mean": {"estimate": -.001}}
        key = "VERDICT.switching_has_value"
        self.assertEqual([v.verdicts(table, a0, None, "95")[key] for a0 in (same, other, {})], [True, False, None])
        self.assertFalse(v.verdicts(table, same, None, "98")[key])

    def test_reversal_count(self):
        scenes = [scene(f"s{i:02d}", 1) for i in range(12)]
        rows = [r for i, b in scenes for r in bank_rows(i, b, Crossing.CROSS)]
        s = study(scenes, rows)
        chosen = v.crossover_scenes(s)
        jobs, extra = [], []
        for n, x in enumerate(chosen):
            item, bank = next(p for p in scenes if p[0]["scene_hash"] == x["scene"])
            for p in "AB":
                plan = next(q for q in bank["plans"] if q["plan_hash"] == x[p])["sequence"]
                for h, _ in TARGETS:
                    for ik, rrt in CFG["experiment_C"]["confirm"]["seed_pairs"]:
                        ok = (p == "A") == (h < 0) if n < 4 else 1
                        extra.append(trial(item, h, int(ok), "ikB4", ik, rrt, plan))
        jobs = copy.deepcopy(extra)
        for wins, expected in ((4, 1), (3, 0)):       # one third of 12 is 4
            if wins == 3:
                last = {x["scene"] for x in chosen[3:4]}
                extra = [trial(next(p[0] for p in scenes if p[0]["scene_hash"] == r["scene_hash"]), r["h_cm"], 1,
                               "ikB4", r["ik"]["ik_seed"], r["rrt_seed"], r["sequence"])
                         if r["scene_hash"] in last else r for r in extra]
            out = {(r["name"], r["tier"], r["note"]): r for r in v.recount(
                CFG, [i for i, _ in scenes], [b for _, b in scenes], rows + extra, confirm=jobs)}
            self.assertEqual(out["confirm.manifest_differs", "", ""]["numerator"], 0)
            self.assertEqual(out["confirm.reverses", "both", ""]["numerator"], wins)
            self.assertEqual(out["signal.reversals_enough", "A1", "level 95"]["estimate"], expected)


class Comparison(unittest.TestCase):
    def test_equal_different_and_drifting_numbers(self):
        blank = dict.fromkeys(v.COLUMNS, "")
        rate = {**blank, "tier": "B_V34_TRAIN_VAL", "endpoint": "CF", "subset": "all", "resample": "scene",
                "name": "A.rate.default.ik7rrt0.h-12.5", "numerator": "1", "denominator": "4", "estimate": "0.25",
                "lo95": "0.0", "hi95": "0.5", "lo98": "0.0", "hi98": "0.75"}
        lead = {**blank, "tier": "B_V34_TRAIN_VAL", "name": "strongest_R", "note": "R1_seeds"}
        theirs = {"tier": "B", "endpoint": "CF", "h_cm": "-12.5", "budget": "default", "ik_seed": "7", "rrt_seed": "0",
                  "estimate": "25", "lo95": "0", "hi95": "60", "lo98": "0", "hi98": "75"}
        for estimate, state in (("25", "same"), ("26", "DIFFERS")):
            rows, _ = v.compare([rate, lead], {"A_rates": [{**theirs, "estimate": estimate}]})
            status = {r["field"]: r["status"] for r in rows}
            self.assertEqual((status["estimate"], status["lo95"], status["hi95"]), (state, "same", "CHECK_INTERVAL"))


class Design(unittest.TestCase):
    def test_counts_per_scene(self):
        scenes = [scene("a", 0), scene("b", 1, n_plans=6)]
        scenes[1][0]["sub_B"] = True
        got = {k: len(x) for k, x in v.design(CFG, [i for i, _ in scenes], {"b": scenes[1][1]}).items()}
        # A: 7 x 2 x 2 + 3 x 2 x 2 = 40 per scene. F: 9 per scene, 4 more for a B root. C: 6 x 3 x 3. D: 3 x 5.
        self.assertEqual(got, {("A", A1): 80, ("F", A1): 22, ("C", A1): 54, ("D", A1): 15})


if __name__ == "__main__":
    unittest.main()
