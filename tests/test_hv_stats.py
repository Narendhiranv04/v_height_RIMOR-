"""Known answers, leakage, bounds, blinding and verdict logic of the hv statistics (no simulation)."""

from collections import Counter
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import numpy as np

from vheight.hv import config, jobs, stats, stats_data as sd, stats_synth
from vheight.hv.stats_core import Boot, bounded, clean, linear, paired_counts
from vheight.hv.stats_motion import Modified, Motion
from vheight.hv.stats_plans import (CONTRASTS, Plans, choose, confirmation, coverage, crossing_scenes, height_null, held_out,
                                    priority, scene_contrasts, survival)
from vheight.hv.stats_policy import Policies
from vheight.hv.stats_verdict import judge

CFG = config.load(Path(__file__).parents[1] / "configs" / "height_verification_v1.yaml")
A1, A0 = "A1_HELDOUT_EVAL", "A0_SEALED_BENCH"
NAN = np.nan
NAMES = [n for n, _ in CONTRASTS]


def study(directory, sizes=None, resamples=200, edit=None, tiers=(A1,), **kwargs):
    """Synthetic study → (paths, data)."""
    sizes = sizes or {t: {0: 4, 1: 3, 2: 4, 3: 5} for t in tiers}
    paths = stats_synth.build(directory, CFG, sizes, tiers=tiers, **kwargs)
    if edit:
        edit(paths)
    return paths, load(paths, unblind=A0 in tiers)


def load(paths, **kwargs):
    return sd.load_inputs(CFG, paths["panel"], paths["bank"], paths["manifests"], paths["rows"], paths["reused"], **kwargs)


def rewrite(path, change):
    rows = [change(r) for r in config.read_jsonl(path)]
    config.write_jsonl(path, [r for r in rows if r is not None])


class Temporary(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name)


class CoreTests(unittest.TestCase):
    def test_stratum_weights(self):
        boot = Boot([0, 0, 1, 1, 1, 1], {0: 30., 1: 10., 2: 99.}, 1, resamples=50)
        value = linear((1., np.array([[1], [0], [1], [1], [1], [0]], float)))
        # 0.75 × 1/2 + 0.25 × 3/4, stratum 2 is absent and drops out of the weights
        self.assertAlmostEqual(boot.table([({}, value)])[0]["estimate"], 100 * (.75 * .5 + .25 * .75), 5)
        self.assertTrue(np.allclose(boot.weights.sum(1), 1))
        self.assertTrue(np.allclose(boot.weights[:, :2].sum(1), .75))

    def test_same_scene_moves_together(self):
        a = Boot([1, 1, 2, 2], {1: 1, 2: 1}, 5, resamples=40)
        b = Boot([0, 1, 1, 2, 2], {0: 1, 1: 1, 2: 1}, 5, resamples=40)
        self.assertTrue(np.allclose(b.weights[:, 1:] * 3 / 2, a.weights))

    def test_cluster_draws_whole_layouts(self):
        boot = Boot([1, 1, 1, 2, 2], {1: 1, 2: 1}, 3, resamples=300, clusters=["a", "a", "b", "c", "d"])
        self.assertTrue(np.allclose(boot.weights[:, 0], boot.weights[:, 1]))
        self.assertTrue(np.allclose(boot.weights[:, :3].sum(1), .5))
        self.assertAlmostEqual(boot.point.sum(), 1)

    def test_linear_bounds_enclose_every_completion(self):
        plus, minus = np.array([[1, NAN], [0, 1.]]), np.array([[NAN], [1.]])
        value = linear((1., plus), (-1., minus))
        self.assertEqual(value.unknown, 2)
        got = [(((1 + a) / 2 - b)) for a in (0, 1) for b in (0, 1)]
        self.assertEqual((value.low[0], value.high[0]), (min(got), max(got)))
        self.assertEqual(value.mid[0], .5)              # unknown = no witness on both sides
        self.assertEqual((value.low[1], value.mid[1], value.high[1]), (-.5, -.5, -.5))
        self.assertEqual((value.plus, value.minus), ((2, 4), (1, 2)))

    def test_unplanned_cells_are_not_failures(self):
        self.assertIsNone(linear((1., np.array([[1.], [np.inf]]))))

    def test_rounding_noise_is_not_positive(self):
        self.assertEqual(clean(1e-15), 0.)
        self.assertFalse(clean(-1e-15) < 0)

    def test_paired_counts(self):
        got = paired_counts(np.array([1, 1, 0, 0, NAN]), np.array([1, 0, 1, 0, 1]))
        self.assertEqual(got, {"gained": 1, "lost": 1, "both": 1, "neither": 1, "pairs_unknown": 1})

    def test_interval_coverage(self):
        """95% intervals of a paired, stratified difference cover the truth in 90–99% of 400 small studies."""
        rng, strata = np.random.default_rng(3), np.repeat([0, 1, 2, 3], (24, 12, 30, 54))
        weight = {0: 94, 1: 36, 2: 94, 3: 178}
        boot = Boot(strata, weight, 8, resamples=1000)
        p_high, p_low = np.array([.8, .7, .6, .5])[strata], np.array([.5, .5, .3, .3])[strata]
        share = np.array([weight[s] for s in range(4)]) / 402
        truth = 100 * share @ (np.array([.8, .7, .6, .5]) - np.array([.5, .5, .3, .3]))
        items = [({}, linear((1., rng.random((120, 1)) < p_high[:, None]), (-1., rng.random((120, 1)) < p_low[:, None])))
                 for _ in range(400)]
        rows = boot.table(items)
        cover = np.mean([r["lo95"] <= truth <= r["hi95"] for r in rows])
        self.assertTrue(.90 <= cover <= .99, cover)
        self.assertTrue(all(r["lo98"] <= r["lo95"] and r["hi98"] >= r["hi95"] for r in rows))


class ChoiceTests(unittest.TestCase):
    """S: scenes × plans × heights × seeds."""

    def setUp(self):
        self.exist, self.order = np.ones((1, 3), bool), np.array([[0, 1, 2]])

    def one(self, S, name):
        return scene_contrasts(np.asarray(S, float), self.exist, self.order)[0, NAMES.index(name)]

    def test_planted_interaction(self):
        S = np.zeros((1, 3, 3, 3))
        S[0, 1, 0], S[0, 2, 2], S[0, 0, 1] = 1, 1, 1          # each plan works at one height only
        self.assertAlmostEqual(self.one(S, "P2"), 1 - 1 / 3)
        self.assertAlmostEqual(self.one(S, "FIXED_MINUS_ORIGINAL"), 0)
        self.assertAlmostEqual(self.one(S, "P2_MATCHED"), 1)
        self.assertAlmostEqual(self.one(S, "IN_SAMPLE"), 2 / 3)

    def test_common_better_plan(self):
        S = np.zeros((1, 3, 3, 3))
        S[0, 2] = 1
        self.assertEqual([round(self.one(S, n), 9) for n in NAMES], [0, 1, 1, 0, 0, 0])

    def test_ties_shorter_then_hash(self):
        plans = [{"sequence": [1, 2], "plan_hash": "a"}, {"sequence": [1], "plan_hash": "z"},
                 {"sequence": [1], "plan_hash": "b"}]
        self.assertEqual(priority(plans), [2, 1, 0])
        train = np.ones((1, 3, 3, 2))
        got = choose(train, self.exist, np.array([priority(plans)]))
        self.assertEqual(got["fixed"][0, 0], 2)
        self.assertEqual(got["per_height"][0].tolist(), [2, 2, 2])
        self.assertEqual(choose(train, self.exist, np.array([[0, 2, 1]]))["alternative"][0, 0], 2)

    def test_absent_plans_are_never_chosen(self):
        exist = np.array([[True, False, False]])
        got = choose(np.zeros((1, 3, 3, 2)), exist, np.array([[0, 1, 2]]))
        self.assertTrue(all((v == 0).all() for v in got.values()))

    def test_held_out_outcomes_never_change_a_choice(self):
        """Every choice and the training part of every tie-break ignore the held-out seed."""
        rng = np.random.default_rng(0)
        S = (rng.random((40, 6, 3, 3)) < .5).astype(float)
        exist, order = np.ones((40, 6), bool), rng.permuted(np.tile(np.arange(6), (40, 1)), axis=1)
        seen = []
        real = choose

        def spy(train, *rest):
            seen.append(train.copy())
            return real(train, *rest)
        for k in range(3):
            changed = S.copy()
            changed[..., k] = 1 - changed[..., k]
            with mock.patch("vheight.hv.stats_plans.choose", spy):
                held_out(S, exist, order)
                held_out(changed, exist, order)
            self.assertTrue(np.array_equal(seen[k], seen[3 + k]))        # fold k trained on the same trials
            a, b = real(seen[k], exist, order), real(seen[3 + k], exist, order)
            self.assertTrue(all(np.array_equal(a[n], b[n]) for n in a))
            self.assertFalse(np.array_equal(seen[(k + 1) % 3], seen[3 + (k + 1) % 3]))
            seen.clear()

    def test_null_and_interaction(self):
        """No height interaction: P2 is not positive and the matched contrast is centred on 0."""
        rng = np.random.default_rng(1)
        n, exist, order = 4000, np.ones((4000, 6), bool), np.tile(np.arange(6), (4000, 1))
        p = np.repeat(rng.random((n, 6, 1, 1)), 3, 2)
        null = scene_contrasts((rng.random((n, 6, 3, 3)) < p).astype(float), exist, order).mean(0)
        self.assertLess(null[0], 0)                       # two against six training trials: biased low
        self.assertLess(abs(null[NAMES.index("P2_MATCHED")]), .012)
        self.assertGreater(null[NAMES.index("IN_SAMPLE")], .02)     # the in-sample gap is positive under the null
        q = rng.random((n, 6, 3, 1))
        real = scene_contrasts((rng.random((n, 6, 3, 3)) < q).astype(float), exist, order).mean(0)
        self.assertGreater(real[0], .05)
        self.assertGreater(real[NAMES.index("P2_MATCHED")], .1)

    def test_bounds_by_enumeration(self):
        rng = np.random.default_rng(2)
        S = (rng.random((5, 3, 3, 3)) < .5).astype(float)
        S[1, 0, 0, 0] = S[1, 2, 1, 2] = NAN
        S[3] = NAN
        exist, order = np.ones((5, 3), bool), np.tile([0, 1, 2], (5, 1))
        value = bounded(lambda X, i: scene_contrasts(X, exist[i], order[i]), S)[0]
        got = []
        for a in (0, 1):
            for b in (0, 1):
                X = S[1:2].copy()
                X[0, 0, 0, 0], X[0, 2, 1, 2] = a, b
                got.append(scene_contrasts(X, exist[:1], order[:1])[0, 0])
        self.assertAlmostEqual(value.low[1], min(got))
        self.assertAlmostEqual(value.high[1], max(got))
        self.assertEqual((value.low[3], value.high[3]), (-1, 1))
        self.assertEqual(value.low[0], value.high[0])

    def test_coverage_and_crossing(self):
        S = np.zeros((4, 3, 3, 3))
        S[0, 1] = 1                                         # one plan everywhere
        S[1, 0, 0, :2] = S[1, 0, 1] = S[1, 2, 2] = 1        # 2/3 low, only height-specific
        S[2, 0, 0] = 1
        S[3, 0, 0] = S[3, 1, 2] = 1                         # strict crossing, nothing at nominal
        exist = np.ones((4, 3), bool)
        self.assertEqual(coverage(S, exist, 2).tolist(), ["common plan", "only height-specific plans"] +
                         ["a height without a plan"] * 2)
        self.assertEqual(coverage(S, exist, 3)[1], "a height without a plan")
        self.assertEqual(crossing_scenes(S, exist).tolist(), [False, True, False, True])
        self.assertEqual(crossing_scenes(S, exist, True).tolist(), [False, False, False, True])

    def test_permutation_null(self):
        rng, exist = np.random.default_rng(4), np.ones((60, 6), bool)
        S = (rng.random((60, 6, 3, 3)) < rng.random((60, 6, 1, 1))).astype(float)
        seen, null = height_null(S, exist, 1, 300)
        self.assertTrue(np.percentile(null[:, 0], .5) <= seen[0] <= np.percentile(null[:, 0], 99.5))
        S[:, 0], S[:, 1] = 0, 0
        S[:30, 0, 0] = S[:30, 1, 2] = 1
        seen, null = height_null(S, exist, 1, 300)
        self.assertGreater(seen[1], null[:, 1].max())
        same = np.repeat(S[:, :, :1], 3, 2)                 # nothing varies with height: nothing to permute
        self.assertTrue((height_null(same, exist, 1, 20)[1][:, :2] == 0).all())

    def test_survival(self):
        good = {"A": np.array([[1, 1], [0, 1], [0, 0]]), "B": np.array([[0, 0], [1, 0], [1, 1]])}
        self.assertEqual(survival(good), (True, True))
        good["A"] = np.array([[1, 0], [0, 1], [0, 0]])
        self.assertEqual(survival(good), (False, True))
        self.assertEqual(survival({"A": good["B"], "B": good["A"]}), (False, False))


class StudyTests(Temporary):
    def test_reuse_and_new_counted_once(self):
        paths, data = study(self.path / "a")
        rows, problems = sd.reconcile(data)
        by = {r["experiment"]: r for r in rows}
        self.assertEqual(problems, [])
        self.assertTrue(all(r["new"] + r["reused"] == r["jobs"] for r in rows if r["experiment"] in "ACDF"))
        self.assertEqual(by["A"]["reused"], 16 * 7)
        self.assertEqual(by["C"]["reused"], 12 * 3)            # the same keys as in A, each counted once per manifest
        self.assertEqual(by["C"]["shared_with_other_experiment"], 36)
        self.assertEqual({r["status"] for r in rows}, {"OK"})

    def test_reconciliation_finds_every_problem(self):
        state = Counter()

        def damage(row):
            if row["exp"] == "A" and row["kind"] == "trial" and state["n"] < 3:
                state["n"] += 1
                if state["n"] == 1:
                    return None
                if state["n"] == 2:
                    return {**row, "outcome": "UNKNOWN", "failure_class": "ADMIN_WALL"}
                state["copy"] = row
            return row
        paths, _ = study(self.path / "a")
        rewrite(paths["rows"][0], damage)
        with open(paths["rows"][0], "a") as handle:
            handle.write(json.dumps({**state["copy"], "outcome": "INVALID_START"}) + "\n")
            handle.write(json.dumps({**state["copy"], "key": "stray"}) + "\n")
        data = load(paths)
        rows, problems = sd.reconcile(data)
        a = next(r for r in rows if r["experiment"] == "A")
        self.assertEqual((a["missing"], a["duplicate"], a["conflicting"], a["unknown_by_class"], a["status"]),
                         (1, 1, 1, "ADMIN_WALL=1", "CHECK"))
        self.assertEqual({p["problem"] for p in problems},
                         {"missing", "duplicate", "conflicting", "unknown:ADMIN_WALL", "no_manifest_job"})
        # the missing, the unknown and the contradictory cell are all bounded, none is dropped
        motion = Motion(data, A1, stats.Booter(data, A1, 50))
        total = [r for r in motion.rates() if r["endpoint"] == "CF" and isinstance(r["ik_seed"], int)]
        self.assertEqual(sum(r["unknown_cells"] for r in total), 3)
        self.assertTrue(all(r["plus_n"] == 16 for r in total))

    def test_new_row_beside_reused_row_is_a_duplicate(self):
        paths, _ = study(self.path / "a", confirm=False)
        row = config.read_jsonl(paths["reused"][0])[0]
        with open(paths["rows"][0], "a") as handle:
            handle.write(json.dumps({**row, "reused_from": None}) + "\n")
        rows, _ = sd.reconcile(load(paths))
        self.assertEqual(next(r for r in rows if r["experiment"] == "A")["duplicate"], 1)

    def test_shared_key_run_once_under_one_experiment(self):
        """If the main sweep is rerun, slot 0 of C is only logged as an A row; C must still find it."""
        paths, before = study(self.path / "a", confirm=False)
        rerun = {}
        for path in paths["reused"]:
            for row in config.read_jsonl(path):
                rerun.setdefault(row["key"], {**row, "reused_from": None, "exp": "A"})
        for path in paths["manifests"]:
            rewrite(path, lambda j: {k: v for k, v in j.items() if k != "reuse"})
        with open(paths["rows"][0], "a") as handle:
            handle.writelines(json.dumps(r) + "\n" for r in rerun.values())
        after = load({**paths, "reused": []})
        S = [Plans(d, A1, stats.Booter(d, A1, 20), 1).S["CF"] for d in (before, after)]
        self.assertTrue(np.array_equal(*S))
        self.assertEqual({r["status"] for r in sd.reconcile(after)[0]}, {"OK"})

    def test_motion_known_answer(self):
        """CF exactly at h ≥ 0 by default and everywhere under ikB4: default gap 100 pp, residual 0."""
        class Flat(stats_synth.World):
            def logit(self, scene, plan, h, strong, modified):
                return 50 if h >= 0 or strong else -50
        paths, _ = study(self.path / "a", world=Flat(0), confirm=False)
        for path in paths["rows"] + paths["reused"]:
            rewrite(path, lambda r: {**r, "outcome": config.CF} if r["outcome"] == config.VWC else r)
        data = load(paths)
        motion = Motion(data, A1, stats.Booter(data, A1, 50))
        got = {r["n"]: r["estimate"] for r in motion.boot.table([({"n": n}, v) for n, _, v in motion.primary()])}
        self.assertEqual(got, {"P1": 0, "P1_default": 100, "P1_change": 100})
        change = [r for r in motion.pairs() if r["endpoint"] == "CF" and r["comparison"].startswith("ikB4 − default, seeds")]
        self.assertEqual({(r["h_cm"] < 0, r["gained"], r["lost"]) for r in change}, {(True, 16, 0), (False, 0, 0)})
        self.assertEqual({r["estimate"] for r in motion.instability()}, {0.})
        stage = motion.stage_pairs()
        self.assertEqual(sum(r["k"] for r in stage if r["abs_h_cm"] == 12.5 and r["budget"] == "default"
                             and r["ik_seed"] == 7 and r["rrt_seed"] == 0), 16)
        last = [r for r in motion.union() if r["h_cm"] == -12.5]
        self.assertEqual([r["union_pct"] for r in last], [0, 0, 0, 0, 100, 100, 100, 100])
        self.assertTrue(all("UNION" in r["quantity"] for r in last))

    def test_bits_keep_x_and_y_apart(self):
        _, data = study(self.path / "a", confirm=False)
        motion = Motion(data, A1, stats.Booter(data, A1, 20))
        rows = {(r["h_cm"], r["budget"], r["ik_seed"], r["rrt_seed"], r["event"]): r["plus_k"] for r in motion.bits()}
        for key in {k[:4] for k in rows}:
            got = {e: rows[(*key, e)] for e in ("X passes", "Y passes", "both pass", "X only", "Y only", "neither")}
            self.assertEqual(got["both pass"] + got["X only"], got["X passes"])
            self.assertEqual(got["both pass"] + got["Y only"], got["Y passes"])
            self.assertEqual(sum(got[e] for e in ("both pass", "X only", "Y only", "neither")), 12)
        self.assertGreater(sum(v for k, v in rows.items() if k[-1] == "Y only"), 0)

    def test_p3_rows_do_not_claim_a_failure_class(self):
        _, data = study(self.path / "a", confirm=False)
        rows = Motion(data, A1, stats.Booter(data, A1, 20)).failures()
        kinds = {r["class"] for r in rows if r["source"] == "P3 row"}
        self.assertIn(sd.NOT_SEPARATED, kinds)
        self.assertFalse(kinds & {"CANDIDATES_EXHAUSTED", "RRT_CAP_REACHED"})
        self.assertLessEqual({"CANDIDATES_EXHAUSTED", "RRT_CAP_REACHED"}, {r["class"] for r in rows})

    def test_policies(self):
        _, data = study(self.path / "a", confirm=False)
        policy = Policies(data, A1, stats.Booter(data, A1, 50))
        rows = {(r["contrast"], r["h_cm"]): r for r in policy.contrasts() if r["endpoint"] == "CF" and r["budget_x_B"] == 4}
        for name, *_ in policy.comparisons():
            r = rows[name, "mean"]
            self.assertEqual(r["gained"] + r["lost"] + r["both"] + r["both_fail"], 36)
            self.assertEqual(r["plus_k"] - r["minus_k"], r["gained"] - r["lost"])
        curve = policy.curve()
        for p in policy.policies:
            last = [r for r in curve if r["policy"] == p and r["h_cm"] == "mean"][-1]
            top = next(r for r in policy.success() if (r["endpoint"], r["policy"], r["budget_x_B"], r["h_cm"]) ==
                       ("CF", p, 4, "mean"))
            self.assertAlmostEqual(last["success_pct"], top["estimate"], 5)
        gains = [r for r in policy.decomposition() if r["contrast"] == "P3" and r["event"].startswith("extra")]
        self.assertEqual(sum(r["k"] for r in gains), rows["P3", "mean"]["gained"])

    def test_strongest_retry_rule(self):
        policy = Policies.__new__(Policies)
        policy.name, policy.heights, policy.top = "A1", [0.], 4
        policy.boot = Boot([1, 1], {1: 1}, 0, resamples=5)
        for wins, want in (({"R1_seeds": 1, "R2_strong": 1, "R3_strong_order": 1}, "R3_strong_order"),
                           ({"R1_seeds": 1, "R2_strong": 1, "R3_strong_order": 0}, "R2_strong"),
                           ({"R1_seeds": 1, "R2_strong": 0, "R3_strong_order": 0}, "R1_seeds")):
            policy.cells = lambda p, wins=wins: np.full((2, 1), float(wins[p]))
            self.assertEqual(policy.rank()[0]["policy"], want)

    def test_modified_checks(self):
        class Slab(stats_synth.World):
            def logit(self, scene, plan, h, strong, modified):
                return 50 if h >= 0 or "ceiling_relaxed" in (modified or "") else -50
        paths, _ = study(self.path / "a", world=Slab(0), confirm=False)
        for path in paths["rows"] + paths["reused"]:
            rewrite(path, lambda r: {**r, "outcome": config.CF} if r["outcome"] == config.VWC else r)
        data = load(paths)
        f = Modified(data, A1, stats.Booter(data, A1, 50))
        got = {(r["modified_check"], r["quantity"]): r["estimate"] for r in f.gaps()}
        self.assertEqual(got["none (ikB4)", "gap"], 100)
        self.assertEqual(got["ceiling_relaxed", "gap removed"], 100)
        self.assertEqual(got["ceiling_relaxed", "share of the gap removed"], 100)
        self.assertEqual(got["all_branches", "gap removed minus half the gap"], -50)
        extra = [r for r in f.changes() if r["population"].startswith("Experiment B")]
        self.assertEqual({r["h_cm"] for r in extra}, {-7.5, -5.0})
        self.assertNotIn("all_branches", {r["modified_check"] for r in extra})

    def test_crossovers_equal_the_job_builder(self):
        paths, data = study(self.path / "a", {A1: {0: 1, 1: 6, 2: 8, 3: 10}}, interaction=3.)
        plans = Plans(data, A1, stats.Booter(data, A1, 20), 1)
        source = [r for p in [*paths["rows"], *paths["reused"]] for r in config.read_jsonl(p)]
        built = jobs.crossovers(jobs.success_table(source, CFG), {s: i["root_id"] for s, i in data.meta.items()}, CFG)
        self.assertGreater(len(built), 2)
        self.assertEqual(plans.found(), built)
        self.assertEqual({f["scene_hash"] for f in built}, {s for s, x in zip(
            plans.scenes, crossing_scenes(plans.S["CF"], plans.exist)) if x})
        cases, matrix = plans.crossover_tables()
        self.assertEqual(len(matrix), len(cases) * 6 * 9)
        rows, summary = confirmation(data, [A1], 1, 50)
        self.assertEqual(summary[0]["confirmed"], min(12, len(built)))
        self.assertEqual(summary[0]["needed"], max(3, -(-summary[0]["confirmed"] // 3)))
        self.assertTrue(all(r["manifest_complete"] for r in rows))

    def test_lost_confirmation_cell_is_bounded(self):
        paths, _ = study(self.path / "a", {A1: {0: 1, 1: 6, 2: 8, 3: 10}}, interaction=3.)
        rewrite(paths["rows"][-1], lambda r: None if r["exp"] == "CONFIRM" else r)
        rows, summary = confirmation(load(paths), [A1], 1, 20)
        self.assertTrue(all(r["survives_at_best"] and not r["survives_at_worst"] for r in rows))
        self.assertEqual(summary[0]["survive_at_worst"], 0)


class BudgetTests(unittest.TestCase):
    def row(self, *attempts):
        return {"outcome": "x", "base_cpu_s": 10., "attempts": [{"outcome": o, "cpu_end_s": t} for o, t in attempts]}

    def test_only_completed_attempts_count(self):
        cf = config.CF
        self.assertIs(sd.within(1)(self.row(("Y_FAIL", 5.), (cf, 10.))), True)
        self.assertIs(sd.within(1)(self.row(("Y_FAIL", 5.), (cf, 10.1))), False)
        self.assertIs(sd.within(2)(self.row(("Y_FAIL", 5.), (cf, 10.1))), True)
        self.assertIs(sd.within(4)(self.row(("Y_FAIL", 5.), ("TRUNCATED_BUDGET", 40.))), False)

    def test_crashed_attempt_is_unknown_only_without_a_witness(self):
        self.assertIsNone(sd.within(4)(self.row(("UNKNOWN", 5.), ("Y_FAIL", 20.))))
        self.assertIs(sd.within(4)(self.row(("UNKNOWN", 5.), (config.CF, 20.))), True)
        self.assertIs(sd.within(1)(self.row(("Y_FAIL", 9.), ("UNKNOWN", 15.))), False)

    def test_stored_flags_are_checked(self):
        row = {**self.row(("Y_FAIL", 5.), (config.CF, 15.)), "cf_within": {"1": False, "2": True, "4": True},
               "verified_within": {"1": False, "2": True, "4": True}}
        self.assertEqual(sd.budget_problems(row), 0)
        row["cf_within"]["1"] = True
        self.assertEqual(sd.budget_problems(row), 1)


class SealTests(Temporary):
    def arguments(self, paths, out, *extra):
        return ["run", "--config", str(self.config), "--panel", str(paths["panel"]), "--bank", str(paths["bank"]),
                "--manifests", *map(str, paths["manifests"]), "--rows", *map(str, paths["rows"]), "--reused",
                *map(str, paths["reused"]), "--out", str(out), "--resamples", "100", *extra]

    def setUp(self):
        super().setUp()
        self.config = Path(__file__).parents[1] / "configs" / "height_verification_v1.yaml"
        self.paths, _ = study(self.path / "a", tiers=(A1, A0), confirm=False)

    def test_refusal(self):
        with self.assertRaises(sd.Sealed):
            stats.main(self.arguments(self.paths, self.path / "out"))
        self.assertFalse((self.path / "out").exists())
        with self.assertRaises(sd.Sealed):
            stats.main(self.arguments(self.paths, self.path / "out", "--unblind-a0"))

    def test_refused_by_name_marker_and_content(self):
        with self.assertRaises(sd.Sealed):                  # by name: the file need not exist
            sd.guard_path("nowhere/C_A0.reused.jsonl", False)
        folder = self.path / "blind"
        folder.mkdir()
        (folder / "BLIND").touch()
        with self.assertRaises(sd.Sealed):
            sd.guard_path(folder / "runs.jsonl", False)
        plain = self.path / "plain.jsonl"
        plain.write_text(json.dumps({"tier": A0, "outcome": "secret"}) + "\n")
        with self.assertRaises(sd.Sealed) as caught:
            list(sd.stream(plain, False))
        self.assertNotIn("secret", str(caught.exception))

    def lock(self, **change):
        value = {"protocol": config.VERSION, "analysis_commit": "a" * 40, "analysis_sha256": sd.analysis_hash(),
                 "config_sha256": CFG["config_sha256"], "strongest_R": "R1_seeds", **change}
        path = self.path / "lock.json"
        path.write_text(json.dumps(value))
        return path

    def test_lock_must_match(self):
        for change in ({"analysis_sha256": "0" * 64}, {"strongest_R": "S1_switch"}, {"config_sha256": "x"},
                       {"analysis_commit": "HEAD"}, {"protocol": "other"}):
            with self.assertRaises(sd.Sealed):
                sd.check_lock(json.loads(self.lock(**change).read_text()), CFG)

    def test_unblinded_run(self):
        a1 = {**self.paths, **{k: [p for p in self.paths[k] if "a0" not in str(p).lower().rsplit("/a/", 1)[1]]
                               for k in ("manifests", "rows", "reused")}}
        best = Policies(load(a1), A1, stats.Booter(load(a1), A1, 5)).strongest
        wrong = next(p for p in sd.R_POLICIES if p != best)
        extra = ("--unblind-a0", "--lock")
        with self.assertRaises(SystemExit):
            stats.main(self.arguments(self.paths, self.path / "bad", *extra, str(self.lock(strongest_R=wrong))))
        out = self.path / "out"
        with mock.patch("builtins.print"):
            stats.main(self.arguments(self.paths, out, *extra, str(self.lock(strongest_R=best))))
        self.assertEqual(json.loads((out / "meta.json").read_text())["strongest_R"], {"A1": best, "A0": best})
        rows = sd.read_table(out / "tables" / "P_primary_and_sensitivity.csv")
        self.assertIn("without layouts that occur in A1 (PA6)", {r["analysis"] for r in rows if r["tier"] == "A0"})
        checks = sd.read_table(out / "tables" / "V_conditions.csv")
        self.assertNotEqual(next(r for r in checks if r["tier"] == "A0")["state"], "NOT_AVAILABLE")

    def test_lock_needs_complete_a1_and_a_commit(self):
        a1 = [p for p in self.paths["manifests"] if "A1" in p.name]
        base = ["lock", "--config", str(self.config), "--panel", str(self.paths["panel"]), "--bank",
                str(self.paths["bank"]), "--manifests", *map(str, a1), "--commit", "0" * 40, "--out",
                str(self.path / "l.json"), "--rows"]
        with self.assertRaisesRegex(SystemExit, "complete A1"):
            empty = self.path / "empty.jsonl"
            empty.write_text("")
            stats.main([*base, str(empty)])
        with self.assertRaisesRegex(SystemExit, "differ from that commit"):
            stats.main([*base, str(self.paths["rows"][0])])

    def test_public_files_carry_no_private_names(self):
        paths, data = study(self.path / "b", confirm=False)
        out = self.path / "out"
        with mock.patch("builtins.print"):
            stats.main(self.arguments(paths, out))
        body = "".join(p.read_text() for p in [out / "report.md", out / "meta.json", *(out / "tables").iterdir()])
        for item in data.panel:
            self.assertNotIn(item["root_id"], body)
            self.assertNotIn(item["scene_hash"][:12], body)
        self.assertIn("SYNTHETIC / DEVELOPMENT DATA", body)
        self.assertIn(data.panel[0]["root_id"], (out / "private" / "case_key.csv").read_text())
        bad = self.path / "bad.md"
        bad.write_text(f"scene {data.panel[0]['scene_hash'][:14]}")
        self.assertEqual(sd.leaks([bad], data.panel), ["bad.md"])


def fact(estimate, low, high, bounds=None):
    lo, hi = bounds or (estimate, estimate)
    return {"estimate": estimate, "bound_lo": lo, "bound_hi": hi, "outer_lo95": low, "outer_hi95": high,
            "outer_lo98": low - 1, "outer_hi98": high + 1, "unknown_cells": 0}


class VerdictTests(unittest.TestCase):
    def setUp(self):
        self.a1 = {"P1": fact(20, 10, 30), "P1_default": fact(28, 20, 36), "P2": fact(0, -3, 3),
                   "FIXED_MINUS_ORIGINAL": fact(0, -6, 6), "P3": fact(-8, -12, -4), "S1_STRONGEST_R": fact(-8, -12, -4),
                   "F_GAP_none": fact(24, 14, 34), "F_GAP_all_branches": fact(22, 12, 32),
                   "F_REMOVED_all_branches": fact(2, -4, 8), "F_MARGIN_all_branches": fact(-10, -20, 0),
                   "F_REMOVED_ceiling_relaxed": fact(3, -6, 12), "F_MARGIN_ceiling_relaxed": fact(-9, -20, 2)}
        self.confirm = {"confirmed": 12, "survive": 4, "survive_at_worst": 4, "survive_at_best": 4, "needed": 4,
                        "tiers": "A1"}

    def states(self, a0=None, confirm="default", **change):
        facts = {"A1": {**self.a1, **change}, "A0": a0 or {}, "confirm": self.confirm if confirm == "default" else confirm}
        conditions, verdicts = judge(facts)
        self.conditions = conditions
        return {v["verdict"].split(" (PA3)")[0]: v["state"] for v in verdicts}, {v["verdict"]: v["note"] for v in verdicts}

    def test_search_explains(self):
        name = "Search explains the gap"
        self.assertEqual(self.states()[0][name], "NOT_SUPPORTED")
        states, notes = self.states(P1=fact(1, -3, 4.9))
        self.assertEqual(states[name], "SUPPORTED")
        self.assertIn("P1", notes[name])
        self.assertEqual(self.states(P1=fact(1, -3, 5))[0][name], "UNRESOLVED")     # must lie below, not touch
        states, notes = self.states(F_GAP_all_branches=fact(0, -4, 4))
        self.assertEqual((states[name], notes[name]), ("SUPPORTED", "rests on F (all_branches)"))
        notes = self.states(P1=fact(1, -3, 4), P1_default=fact(2, -5, 9))[1]
        self.assertIn("no gap to explain", notes[name])
        self.assertIn("reversed", self.states(P1=fact(-20, -30, -10))[1][name])

    def test_common_plan(self):
        name = "A better common plan suffices"
        self.assertEqual(self.states()[0][name], "UNRESOLVED")
        self.assertEqual(self.states(FIXED_MINUS_ORIGINAL=fact(8, 2, 14))[0][name], "SUPPORTED")
        self.assertEqual(self.states(FIXED_MINUS_ORIGINAL=fact(8, 2, 14), P2=fact(3, 0, 6))[0][name], "UNRESOLVED")
        self.assertEqual(self.states(FIXED_MINUS_ORIGINAL=fact(-8, -12, 0))[0][name], "NOT_SUPPORTED")

    def test_height_aware(self):
        name = "Height-aware selection is supported"
        good = fact(7, 2, 12)
        self.assertEqual(self.states(P2=good)[0][name], "SUPPORTED")
        self.assertEqual(self.states(P2=fact(4.9, 2, 8))[0][name], "NOT_SUPPORTED")
        self.assertEqual(self.states(P2=fact(7, 0, 14))[0][name], "UNRESOLVED")
        self.assertEqual(self.states(P2=good, confirm=None)[0][name], "PENDING")
        few = {**self.confirm, "survive_at_worst": 3, "survive_at_best": 3}
        self.assertEqual(self.states(P2=good, confirm=few)[0][name], "NOT_SUPPORTED")
        self.assertEqual(self.states(P2=good, confirm={**few, "survive_at_best": 4})[0][name], "UNRESOLVED")
        self.assertEqual(self.states(P2=fact(6, 2, 12, (4.5, 7)))[0][name], "UNRESOLVED")

    def test_switching(self):
        name, good = "Switching has algorithmic value", {"P3": fact(9, 3, 15), "S1_STRONGEST_R": fact(6, 1, 11)}
        self.assertEqual(self.states(**good)[0][name], "PENDING")
        self.assertEqual(self.states({"S1_STRONGEST_R": fact(1, -5, 7)}, **good)[0][name], "SUPPORTED")
        self.assertEqual(self.states({"S1_STRONGEST_R": fact(0, -5, 7)}, **good)[0][name], "NOT_SUPPORTED")
        self.assertEqual(self.states({"S1_STRONGEST_R": fact(1, -5, 7)}, **{**good, "S1_STRONGEST_R": fact(4, -1, 9)})[0][name],
                         "UNRESOLVED")                                         # PA7
        self.assertEqual(self.states()[0][name], "NOT_SUPPORTED")

    def test_unresolved(self):
        states, notes = self.states({"S1_STRONGEST_R": fact(1, -5, 7)})
        self.assertEqual(states["Unresolved"], "APPLIES")
        self.assertIn("width 12.0 pp", notes["Unresolved"])
        self.assertEqual(self.states(P1=fact(0, -4, 4))[0]["Unresolved"], "DOES_NOT_APPLY")
        self.assertEqual(self.states(P3=fact(9, 3, 15), S1_STRONGEST_R=fact(6, 1, 11))[0]["Unresolved"], "PENDING")

    def test_modified_check_labels(self):
        slab, search = ("Low-height loss is mainly a planner-rule effect",
                        "Low-height loss is mainly a search-truncation effect")
        self.assertEqual(self.states()[0][slab], "NOT_SUPPORTED")
        good = {"F_REMOVED_ceiling_relaxed": fact(15, 4, 26), "F_MARGIN_ceiling_relaxed": fact(3, -8, 14)}
        states = self.states(**good)[0]                       # more than half is a point rule, the change an interval rule
        self.assertEqual((states[slab], states[search]), ("SUPPORTED", "NOT_SUPPORTED"))
        self.assertEqual(self.states(**{**good, "F_REMOVED_ceiling_relaxed": fact(15, -1, 30)})[0][slab], "UNRESOLVED")
        self.assertEqual(self.states(**{**good, "F_MARGIN_ceiling_relaxed": fact(0, -8, 8)})[0][slab], "NOT_SUPPORTED")
        self.assertEqual(self.states(**good, F_GAP_none=fact(-3, -9, 3))[0][slab], "NOT_SUPPORTED")


if __name__ == "__main__":
    unittest.main()
