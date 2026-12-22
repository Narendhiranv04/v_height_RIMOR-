"""Known answers, leakage, bounds, blinding and verdict logic of the hv statistics (no simulation)."""

from collections import Counter
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import numpy as np

from vheight.hv import config, jobs, stats, stats_data as sd, stats_rules, stats_synth
from vheight.hv.stats_core import Boot, bounded, clean, linear, paired_counts
from vheight.hv.stats_motion import ROUTE, Modified, Motion
from vheight.hv.stats_plans import (CONTRASTS, Plans, choose, confirmation, coverage, crossing_scenes, height_null, held_out,
                                    needed, priority, scene_contrasts, survival, CONFIRM_SIGN)
from vheight.hv.stats_policy import Policies
from vheight.hv.stats_verdict import BENEFIT, CLOSES, COMMON, MOST, SIGNAL, SLAB, SWITCHING, judge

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

    def test_confirmation_rules(self):
        """(reverses, strict, directional) for A and B at low, nominal, high."""
        cell = lambda *k: [[1] * n + [0] * (2 - n) for n in k]
        for a, b, want in (((2, 1, 0), (0, 1, 2), (True, True, True)), ((1, 1, 0), (0, 0, 2), (True, False, True)),
                           ((1, 2, 0), (1, 0, 2), (True, False, True)), ((2, 1, 0), (1, 1, 1), (False, False, True)),
                           ((2, 1, 0), (0, 1, 0), (False, False, True)), ((0, 1, 2), (2, 1, 0), (False, False, False)),
                           ((1, 0, 1), (0, 0, 2), (False, False, True))):
            self.assertEqual(tuple(survival([cell(*a), cell(*b)])), want, (a, b))
        coin = survival(np.random.default_rng(0).random((40000, 2, 3, 2)) < .5).mean(0)
        self.assertAlmostEqual(coin[0], (5 / 16) ** 2, delta=.006)            # PA16: about 10% by chance
        self.assertEqual([needed(n) for n in (0, 2, 3, 9, 10, 12)], [3, 3, 3, 3, 4, 4])

    def test_confirmation_bounds_enclose_every_completion(self):
        rng = np.random.default_rng(3)
        for _ in range(60):
            cells = (rng.random((2, 3, 2)) < .5) * 1.
            gaps = rng.permutation(12)[:4]
            got = []
            for fill in np.ndindex(*[2] * 4):
                full = cells.copy().ravel()
                full[gaps] = fill
                got.append(survival(full.reshape(2, 3, 2)))
            hole = cells.copy().ravel()
            hole[gaps] = NAN
            hole = hole.reshape(2, 3, 2)
            worst, best = (survival(np.where(np.isnan(hole), side, hole)) for side in (CONFIRM_SIGN < 0, CONFIRM_SIGN > 0))
            self.assertEqual(worst.tolist(), np.all(got, 0).tolist())
            self.assertEqual(best.tolist(), np.any(got, 0).tolist())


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
        got = {r["n"]: r["estimate"] for r in motion.boot.table([({"n": n}, v) for n, v in motion.primary().items()])}
        self.assertEqual(got, dict(zip(ROUTE, (100, 0, 100, 50, 100, 0))))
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
        self.assertEqual(got["ceiling_relaxed", "paired gain at -12.5 cm"], 100)
        self.assertEqual({q: v for (m, q), v in got.items() if m == "all_branches"}["paired gain at -12.5 cm"], 0)
        extra = [r for r in f.changes() if r["population"].startswith("Experiment B")]
        self.assertEqual({r["h_cm"] for r in extra}, {-7.5, -5.0})
        self.assertNotIn("all_branches", {r["modified_check"] for r in extra})

    def test_search_routes(self):
        """ikB4 alone rescues seed 11 only; all_branches rescues seed 7 as well."""
        class Search(stats_synth.World):
            def trial(self, token, scene, plan, h, ik, modified, order="-"):
                good = h > 0 or (ik["ik_branches"] > 4 and (ik["ik_seed"] == 11 or "all_branches" in (modified or "")))
                got, cpu = super().trial(token, scene, plan, h, ik, modified, order)
                return {**got, "outcome": config.CF if good else "Y_FAIL", "failure_class": "EXECUTION",
                        "y_fail": None if good else {"phase": "target", "reason": "EXECUTION_NOT_VERIFIED"}, "x_fail": None}, cpu
        paths, data = study(self.path / "a", world=Search(0), confirm=False)
        parts = stats.sections(data, A1, stats.Booter(data, A1, 50), None)
        rows = {(r["comparison"].split(":")[0], r["quantity"]): r for r in stats.search_table(parts) if r["endpoint"] == "CF"}
        got = {k: [rows[k, q]["estimate"] for q in ROUTE] for k in ("route 1", "route 2", "beyond ikB4")}
        self.assertEqual(got, {"route 1": [100, 50, 50, 0, 50, 0], "route 2": [100, 0, 100, 50, 100, 0],
                               "beyond ikB4": [100, 0, 100, 50, 100, 0]})
        tables, _ = stats.analyse(data, resamples=50)
        names = {r["contrast"]: r["estimate"] for r in tables["P_primary_and_sensitivity"] if r["analysis"].startswith("main")}
        self.assertEqual((names["P1"], names["P1_margin"], names["R2_left"], names["R2_gain_low"]), (50, 0, 0, 100))
        verdict = {r["verdict"]: (r["state"], r["note"]) for r in tables["V_verdicts"]}
        self.assertEqual(verdict[MOST][0], "SUPPORTED")
        self.assertNotIn("route 1", verdict[MOST][1])          # exactly half left is not less than half
        self.assertEqual(verdict[CLOSES][0], "SUPPORTED")

    def test_crossovers_equal_the_job_builder(self):
        paths, data = study(self.path / "a", {A1: {0: 1, 1: 6, 2: 8, 3: 10}}, interaction=3.)
        plans = Plans(data, A1, stats.Booter(data, A1, 20), 1)
        source = [r for p in [*paths["rows"], *paths["reused"]] for r in config.read_jsonl(p)]
        built = jobs.crossovers(jobs.success_table(source, data.panel, data.banks, CFG), {s: i["root_id"] for s, i in data.meta.items()}, CFG)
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
        self.assertTrue(all(r["reverses_at_best"] and not r["reverses_at_worst"] for r in rows))
        self.assertEqual((summary[0]["reverses_at_worst"], summary[0]["reverses_at_best"]), (0, summary[0]["confirmed"]))

    def test_empty_confirmation_manifest_is_a_result(self):
        paths, data = study(self.path / "a", confirm=False)
        self.assertEqual(confirmation(data, [A1], 1, 5), ([], []))                 # not built yet: pending
        empty = self.path / "a" / "CONFIRM.jsonl"
        empty.write_text("")
        paths["manifests"].append(empty)
        summary = confirmation(load(paths), [A1], 1, 5)[1][0]
        self.assertEqual((summary["confirmed"], summary["reverses_at_best"], summary["needed"]), (0, 0, 3))

    def test_selection_equals_analysis_with_shared_unknown_and_conflicting_rows(self):
        """`jobs confirm` and `Plans.found` list the same crossovers when A logged the shared cells (PA19)."""
        sizes = {A1: {0: 2, 1: 6, 2: 8, 3: 10}, A0: {0: 1, 1: 4, 2: 4, 3: 6}}
        folder = self.path / "a"
        paths = stats_synth.build(folder, CFG, sizes, tiers=(A1, A0), interaction=3., confirm=False)
        for tier in ("A1", "A0"):                               # the shared cells were rerun and logged once, as A rows
            for exp in "AC":
                rewrite(folder / f"{exp}_{tier}.jsonl", lambda j: {k: v for k, v in j.items() if k != "reuse"})
            stored = [{k: v for k, v in row.items() if k != "reused_from"} for row in
                      config.read_jsonl(folder / f"A_{tier}.reused.jsonl")]
            log = folder / f"run_{tier.lower()}" / "runs.jsonl"
            config.write_jsonl(log, [*config.read_jsonl(log), *stored])
        paths["reused"] = []

        def compare():
            data = load(paths, unblind=True)
            found = [f for t in (A1, A0) for f in Plans(data, t, stats.Booter(data, t, 5), 1).found()]
            found.sort(key=lambda f: data.meta[f["scene_hash"]]["panel_hash"])
            source = [r for p in paths["rows"] for r in config.read_jsonl(p)]
            built = jobs.exp_confirm(source, data.panel, data.banks, CFG)[2]["crossovers"]
            self.assertEqual(found, built)
            return data, built
        data, before = compare()
        self.assertGreater(len(before), 5)
        self.assertEqual({r["exp"] for r in data.rows.values() if r["kind"] == "trial"} - {"F"}, {"A", "C"})
        first, second = before[0], before[1]

        def damage(row):
            if row["kind"] == "trial" and (row["scene_hash"], row["plan_hash"]) == (first["scene_hash"], first["A"]):
                return {**row, "outcome": "UNKNOWN"} if row["h_cm"] == 0 and row["rrt_seed"] == 1 else row
            return row
        for path in paths["rows"]:
            rewrite(path, damage)
        log = paths["rows"][0]
        rows = config.read_jsonl(log)
        twin = next((r for p in paths["rows"] for r in config.read_jsonl(p) if r["kind"] == "trial" and r["exp"] == "C"
                     and (r["scene_hash"], r["plan_hash"]) == (second["scene_hash"], second["B"])), None)
        if twin:
            config.write_jsonl(log, [*rows, {**twin, "outcome": "X_FAIL" if twin["outcome"] == config.CF else config.CF}])
        after = {f["scene_hash"]: f for f in compare()[1]}
        self.assertNotEqual(after.get(first["scene_hash"], {}).get("A"), first["A"])
        self.assertNotEqual(after.get(second["scene_hash"], {}).get("B"), second["B"])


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
        with self.assertRaisesRegex(sd.Sealed, "a1-cell-keys"):
            stats.main(self.arguments(self.paths, self.path / "out", "--unblind-a0", "--lock", str(self.lock())))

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
        cells = self.path / "a" / "a1_cell_keys.txt"
        extra = ("--unblind-a0", "--a1-cell-keys", str(cells), "--lock")
        short = self.path / "short.txt"
        short.write_text(cells.read_text().split()[0])
        with self.assertRaisesRegex(SystemExit, "whole tier"):
            stats.main(self.arguments(self.paths, self.path / "bad", "--unblind-a0", "--a1-cell-keys", str(short),
                                      "--lock", str(self.lock(strongest_R=best))))
        with self.assertRaises(SystemExit):
            stats.main(self.arguments(self.paths, self.path / "bad", *extra, str(self.lock(strongest_R=wrong))))
        out = self.path / "out"
        with mock.patch("builtins.print"):
            stats.main(self.arguments(self.paths, out, *extra, str(self.lock(strongest_R=best))))
        self.assertEqual(json.loads((out / "meta.json").read_text())["strongest_R"], {"A1": best, "A0": best})
        rows = sd.read_table(out / "tables" / "P_primary_and_sensitivity.csv")
        name = "without layouts that occur anywhere in the A1 tier (PA6, PA19)"
        counts = {r["analysis"]: int(r["n_scenes"]) for r in rows if r["tier"] == "A0" and r["contrast"] == "P1"}
        shared = set(cells.read_text().split())
        panel = [i for i in config.read_jsonl(self.paths["panel"]) if i["tier"] == A0]
        self.assertEqual(counts[name], sum(i["cell_key"] not in shared for i in panel))
        self.assertTrue(0 < counts[name] < len(panel))
        self.assertFalse([k for k in counts if "full layout" in k])
        checks = sd.read_table(out / "tables" / "V_conditions.csv")
        self.assertNotEqual(next(r for r in checks if r["tier"] == "A0")["state"], "NOT_AVAILABLE")

    def test_cell_key_file_covers_the_whole_tier(self):
        scenes, flags, out = (self.path / n for n in ("scenes.jsonl", "flags.jsonl", "cells.txt"))
        config.write_jsonl(scenes, [{"scene_hash": f"s{i}", "tier": A1 if i < 5 else A0} for i in range(8)])
        config.write_jsonl(flags, [{"scene_hash": f"s{i}", "cell_key": f"c{i // 2}"} for i in range(8)])
        arguments = ["cells", "--scenes", str(scenes), "--flags", str(flags), "--out", str(out)]
        with mock.patch("builtins.print"):
            stats.main(arguments)
        self.assertEqual(out.read_text().split(), ["c0", "c1", "c2"])
        config.write_jsonl(flags, [{"scene_hash": "s0", "cell_key": "c0"}])
        with self.assertRaisesRegex(SystemExit, "4 of 5"):
            stats.main(arguments)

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


def fact(estimate, low, high, bounds=None, inner=None):
    lo, hi = bounds or (estimate, estimate)
    return {"estimate": estimate, "bound_lo": lo, "bound_hi": hi, "outer_lo95": low, "outer_hi95": high,
            "outer_lo98": low - 1, "outer_hi98": high + 1, "inner_lo95": low if inner is None else inner,
            "unknown_cells": 0}


def search(prefix, before, removed, margin, gain, left):
    names = ("P1_default", "P1_change", "P1_margin", "P1_gain_low", "P1") if prefix == "P1" else (
        "R2_default", "R2_change", "R2_margin", "R2_gain_low", "R2_left")
    return dict(zip(names, (before, removed, margin, gain, left)))


GOOD = (fact(20, 10, 30), fact(15, 5, 25), fact(5, -5, 15), fact(14, 6, 22), fact(5, -3, 13))


class VerdictTests(unittest.TestCase):
    def setUp(self):
        bad = (fact(20, 10, 30), fact(1, -6, 8), fact(-9, -19, 1), fact(1, -4, 6), fact(19, 9, 29))
        self.a1 = {**search("P1", *bad), **search("R2", *bad), "FIXED_MINUS_ORIGINAL": fact(0, -6, 6),
                   "P2_POOLED_TIES": fact(0, -3, 3), "P2_MATCHED": fact(1, -4, 6), "P3": fact(-8, -12, -4),
                   "S1_STRONGEST_R": fact(-8, -12, -4), "F_GAP_none": fact(24, 14, 34),
                   "F_REMOVED_ceiling_relaxed": fact(3, -6, 12), "F_MARGIN_ceiling_relaxed": fact(-9, -20, 2),
                   "F_GAIN_ceiling_relaxed": fact(3, -5, 11)}
        self.confirm = {"confirmed": 12, "reverses": 4, "reverses_at_worst": 4, "reverses_at_best": 4, "needed": 4,
                        "tiers": "A1+A0"}

    def judge(self, a0=None, confirm="default", **change):
        facts = {"A1": {**self.a1, **change}, "A0": a0 or {}, "confirm": self.confirm if confirm == "default" else confirm}
        self.conditions, verdicts = judge(facts)
        return {v["verdict"]: v for v in verdicts}

    def state(self, name, *args, **change):
        return self.judge(*args, **change)[name]["state"]

    def test_search_needs_all_four_conditions_on_one_route(self):
        self.assertEqual(self.state(MOST), "NOT_SUPPORTED")
        wrong = (fact(5, -1, 11), fact(5, -1, 11), fact(0, -9, 9), fact(5, -1, 11))
        for route in ("P1", "R2"):
            got = self.judge(**search(route, *GOOD))[MOST]
            self.assertEqual(got["state"], "SUPPORTED")
            self.assertIn({"P1": "route 1", "R2": "route 2"}[route], got["note"])
            self.assertNotIn({"P1": "route 2", "R2": "route 1"}[route], got["note"])
            for k, value in enumerate(wrong):
                parts = list(GOOD)
                parts[k] = value
                self.assertNotEqual(self.state(MOST, **search(route, *parts)), "SUPPORTED", (route, k))
        # half of the conditions on each route is not enough
        self.assertNotEqual(self.state(MOST, **search("P1", *GOOD[:3], wrong[3], GOOD[4]),
                                       **search("R2", wrong[0], *GOOD[1:])), "SUPPORTED")

    def test_gap_that_shrinks_because_the_higher_shelf_gets_worse(self):
        parts = (*GOOD[:3], fact(0, -5, 0), fact(1, -3, 4))
        for name in (MOST, CLOSES):
            self.assertEqual(self.state(name, **search("P1", *parts)), "NOT_SUPPORTED")

    def test_search_closes(self):
        self.assertEqual(self.state(CLOSES, **search("P1", *GOOD)), "UNRESOLVED")
        self.assertEqual(self.state(CLOSES, **search("P1", *GOOD[:4], fact(1, -3, 5))), "UNRESOLVED")   # below, not touching
        self.assertEqual(self.state(CLOSES, **search("P1", *GOOD[:4], fact(1, -3, 4.9))), "SUPPORTED")
        got = self.judge(**search("R2", *GOOD[:4], fact(-9, -15, -3)))
        self.assertEqual(got[CLOSES]["state"], "SUPPORTED")
        self.assertIn("reversed", got[CLOSES]["note"])
        # a small remaining gap on one route does not help the other
        self.assertNotEqual(self.state(CLOSES, **search("P1", *GOOD), R2_left=fact(1, -3, 4)), "SUPPORTED")

    def test_missing_route(self):
        none = search("R2", *[None] * 5)
        self.assertEqual(self.state(MOST, **none), "PENDING")
        self.assertEqual(self.state(MOST, **none, **search("P1", *GOOD)), "SUPPORTED")

    def test_common_plan(self):
        gain = {"FIXED_MINUS_ORIGINAL": fact(8, 2, 14)}
        self.assertEqual(self.state(COMMON), "UNRESOLVED")
        self.assertEqual(self.state(COMMON, **gain), "SUPPORTED")
        self.assertEqual(self.state(COMMON, **gain, P2_POOLED_TIES=fact(3, 0, 6)), "UNRESOLVED")
        self.assertEqual(self.state(COMMON, FIXED_MINUS_ORIGINAL=fact(-8, -12, 0)), "NOT_SUPPORTED")
        self.assertEqual(self.state(COMMON, **gain, P2_MATCHED=fact(5, .1, 10)), "NOT_SUPPORTED")
        self.assertEqual(self.state(COMMON, **gain, P2_MATCHED=fact(5, 0, 10)), "SUPPORTED")
        self.assertEqual(self.state(COMMON, **gain, P2_MATCHED=fact(4, -1, 10, inner=1)), "UNRESOLVED")  # unknown cells decide
        self.assertEqual(self.state(COMMON, **gain, P2_MATCHED=None), "PENDING")
        self.assertEqual(self.state(COMMON, FIXED_MINUS_ORIGINAL=fact(-8, -12, 0), P2_MATCHED=None), "PENDING")
        self.assertEqual(self.state(COMMON, **gain, P2=fact(20, 10, 30)), "SUPPORTED")     # P2 as first defined: reported only

    def test_signal_and_benefit(self):
        signal = {"P2_MATCHED": fact(9, 4, 14)}
        self.assertEqual(self.state(SIGNAL), "UNRESOLVED")
        self.assertEqual(self.state(SIGNAL, **signal), "SUPPORTED")
        self.assertEqual(self.state(SIGNAL, confirm=None, **signal), "PENDING")
        few = {**self.confirm, "reverses_at_worst": 3, "reverses_at_best": 3}
        self.assertEqual(self.state(SIGNAL, confirm=few, **signal), "NOT_SUPPORTED")
        self.assertEqual(self.state(SIGNAL, confirm={**few, "reverses_at_best": 4}, **signal), "UNRESOLVED")
        two = {"confirmed": 2, "reverses": 2, "reverses_at_worst": 2, "reverses_at_best": 2, "needed": needed(2), "tiers": "A1"}
        self.assertEqual(self.state(SIGNAL, confirm=two, **signal), "NOT_SUPPORTED")
        self.assertEqual(self.state(BENEFIT, **signal), "NOT_SUPPORTED")
        good = {**signal, "P2_POOLED_TIES": fact(7, 2, 12)}
        self.assertEqual(self.state(BENEFIT, **good), "SUPPORTED")
        self.assertEqual(self.state(BENEFIT, **{**good, "P2_MATCHED": fact(9, -1, 19)}), "UNRESOLVED")
        self.assertEqual(self.state(BENEFIT, confirm=few, **good), "NOT_SUPPORTED")
        self.assertEqual(self.state(BENEFIT, **{**good, "P2_POOLED_TIES": fact(4.9, 2, 8)}), "NOT_SUPPORTED")
        self.assertEqual(self.state(BENEFIT, **{**good, "P2_POOLED_TIES": fact(7, 0, 14)}), "UNRESOLVED")
        self.assertEqual(self.state(BENEFIT, **{**good, "P2_POOLED_TIES": fact(6, 2, 12, (4.5, 7))}), "UNRESOLVED")

    def test_switching(self):
        good = {"P3": fact(9, 3, 15), "S1_STRONGEST_R": fact(6, 1, 11)}
        same, other = {"S1_STRONGEST_R": fact(1, -5, 7)}, {"S1_STRONGEST_R": fact(0, -5, 7)}
        self.assertEqual(self.state(SWITCHING, **good), "PENDING")
        self.assertEqual(self.state(SWITCHING, same, **good), "SUPPORTED")
        self.assertEqual(self.state(SWITCHING, other, **good), "NOT_SUPPORTED")
        self.assertEqual(self.state(SWITCHING, same, **{**good, "S1_STRONGEST_R": fact(4, -1, 9)}), "UNRESOLVED")    # PA7
        self.assertEqual(self.state(SWITCHING), "NOT_SUPPORTED")

    def test_state_at_98(self):
        # `fact` widens every interval by 1 pp for 98.33%
        same = {"S1_STRONGEST_R": fact(1, -5, 7)}
        got = self.judge(same, P3=fact(9, 3, 15), S1_STRONGEST_R=fact(6, 1, 11))[SWITCHING]
        self.assertEqual((got["state"], got["state_98"]), ("SUPPORTED", "UNRESOLVED"))
        got = self.judge(same, P3=fact(9, 3, 15), S1_STRONGEST_R=fact(6, 1.1, 11))[SWITCHING]
        self.assertEqual((got["state"], got["state_98"]), ("SUPPORTED", "SUPPORTED"))
        # a wider interval must not make "not above 0" easier
        gain = {"FIXED_MINUS_ORIGINAL": fact(8, 2, 14), "P2_MATCHED": fact(5, .5, 10)}
        self.assertEqual(self.judge(**gain)[COMMON]["state_98"], "NOT_SUPPORTED")
        self.assertEqual(self.judge()[SLAB]["state_98"], "not required")

    def test_98_never_supports_more_than_95(self):
        rng = np.random.default_rng(1)
        for _ in range(400):
            change = {}
            for name in self.a1:
                x, w = rng.normal(5, 6), rng.uniform(1, 6)
                change[name] = fact(x, x - w, x + w)
            got = self.judge({"S1_STRONGEST_R": fact(1, -5, 7)}, **change)
            for v in got.values():
                self.assertFalse(v["state_98"] == "SUPPORTED" != v["state"])
            held = {k for k, v in got.items() if v["state"] == "SUPPORTED"}
            self.assertFalse({COMMON, SIGNAL} <= held)
            self.assertTrue(CLOSES not in held or MOST in held)
            self.assertTrue(BENEFIT not in held or SIGNAL in held)
            self.assertEqual(got["Unresolved"]["state"] == "DOES_NOT_APPLY", bool(held - {SLAB}))

    def test_unresolved(self):
        same = {"S1_STRONGEST_R": fact(1, -5, 7)}
        got = self.judge(same)["Unresolved"]
        self.assertEqual(got["state"], "APPLIES")
        self.assertIn("width 12.0 pp", got["note"])
        self.assertEqual(self.state("Unresolved", **search("P1", *GOOD)), "DOES_NOT_APPLY")
        self.assertEqual(self.state("Unresolved", P3=fact(9, 3, 15), S1_STRONGEST_R=fact(6, 1, 11)), "PENDING")

    def test_slab_label(self):
        self.assertEqual(self.state(SLAB), "NOT_SUPPORTED")
        good = {"F_REMOVED_ceiling_relaxed": fact(15, 4, 26), "F_MARGIN_ceiling_relaxed": fact(3, -8, 14),
                "F_GAIN_ceiling_relaxed": fact(14, 6, 22)}
        self.assertEqual(self.state(SLAB, **good), "SUPPORTED")          # the half is a point rule, the changes interval rules
        for change, want in (({"F_REMOVED_ceiling_relaxed": fact(15, -1, 30)}, "UNRESOLVED"),
                             ({"F_MARGIN_ceiling_relaxed": fact(0, -8, 8)}, "NOT_SUPPORTED"),
                             ({"F_GAIN_ceiling_relaxed": fact(1, -5, 7)}, "UNRESOLVED"),
                             ({"F_GAIN_ceiling_relaxed": fact(-3, -6, 0)}, "NOT_SUPPORTED"),
                             ({"F_GAP_none": fact(-3, -9, 3)}, "NOT_SUPPORTED")):
            self.assertEqual(self.state(SLAB, **{**good, **change}), want)


class RuleSimulationTests(unittest.TestCase):
    def test_extreme_truths(self):
        boots = {n: Boot(np.repeat([1, 2, 3], k), {1: 36, 2: 94, 3: 178}, 1, i, 200)
                 for i, (n, k) in enumerate((("all", 40), ("A1", 32), ("A0", 16)))}
        got, _, means = stats_rules.scenario(CFG, "x", {"closed": 1., "interaction": 5., "gap": 40.}, 5, boots, 1, 5.)
        self.assertGreaterEqual(min(got["most"], got["signal"], got["benefit"]), .8)
        self.assertEqual(got["common plan"], 0)
        self.assertAlmostEqual(means["mean P1_default"], 40, delta=8)
        got, *_ = stats_rules.scenario(CFG, "y", {"gap": 40.}, 5, boots, 1, 5.)
        self.assertEqual((got["most"], got["signal"], got["benefit"], got["slab (PA3)"]), (0, 0, 0, 0))


if __name__ == "__main__":
    unittest.main()
