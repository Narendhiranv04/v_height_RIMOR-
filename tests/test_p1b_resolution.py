"""`p1b-resolution-v1`: levels, conditions, job lists, choice of the reversal cases, limits for few discordant pairs. No simulator."""

import json
from pathlib import Path
import tempfile
import unittest

from vheight.hp import runner
from vheight.p1b import grammar, paired, resolution as R, resolution_after as after, resolution_result as result


def scene(k, h, cell="frg9"):
    return {"root_id": f"{cell}-{k}", "stratum": "dense", "heights": [h], "n_objects": 9, "scene_hash": str(k)}


class Levels(unittest.TestCase):
    def test_levels_and_ties(self):
        self.assertEqual(R.levels(3), [.15, .415, .68])
        self.assertEqual(R.levels(5), [.15, .2825, .415, .5475, .68])
        self.assertTrue(set(R.levels(3)) < set(R.levels(5)) < set(R.levels(9)))
        for n, worst in ((3, .1325), (5, .06625), (9, .033125)):
            errors = [abs(R.nearest(.15 + .0001 * k, n) - .15 - .0001 * k) for k in range(5301)]
            self.assertLessEqual(max(errors), worst + 1e-9)
            for low, high in zip(R.levels(n), R.levels(n)[1:]):
                self.assertEqual(R.nearest((low + high) / 2, n), low)              # a tie goes down

    def test_conditions_with_one_height_are_one_run(self):
        a = R.assumed(.415)
        self.assertEqual(set(a.values()), {.415, .55})
        s = [scene(0, .415), scene(1, .30)]
        jobs = R.panel(s, {"frg9-0": {"rank": 0, "offset": False}, "frg9-1": {"rank": 99, "offset": False}})
        self.assertEqual(sorted(j["search_h"] for j in jobs if j["root_id"] == "frg9-0"), [.415, .55])
        self.assertEqual(sorted(j["search_h"] for j in jobs if j["root_id"] == "frg9-1"), [.2825, .30])      # only the primary ones
        self.assertEqual(len({runner.job_key(j) for j in jobs}), len(jobs))

    def test_offsets_never_leave_the_region(self):
        self.assertTrue(R.eligible(.23) and R.eligible(.60))
        self.assertFalse(R.eligible(.2299) or R.eligible(.6001))

    def test_units_stay_together(self):
        jobs = [{"unit": "a", "k": 1}, {"k": 2}, {"unit": "a", "k": 3}, {"k": 4}]
        self.assertEqual([[j["k"] for j in u] for u in runner.in_units(jobs)], [[1, 3], [2], [4]])
        old = {"role": "method", "root_id": "r", "h": .3, "what": "JD8", "seed": 0, "budget_s": 9., "ceiling_relaxed": True}
        self.assertNotIn("search_h", runner.job_key(old))                         # keys of earlier studies do not change
        self.assertNotEqual(runner.job_key({**old, "search_h": .3}), runner.job_key({**old, "search_h": .4}))

    def test_the_height_of_the_search_has_no_default(self):
        with self.assertRaises(ValueError):
            grammar.parts("JDH")
        with self.assertRaises(ValueError):
            grammar.parts("JD", search_h=.3)
        self.assertEqual(grammar.split("JDH8"), ("JDH", 8))


class Cases(unittest.TestCase):
    def test_triple_grows_with_the_height(self):
        self.assertEqual(R.triple({.15: 1, .2825: 2, .415: 3, .5475: 3, .68: 3}), (.15, .2825, .415))
        self.assertIsNone(R.triple({.15: 4, .2825: 3, .415: 2, .5475: 2, .68: 1}))
        self.assertIsNone(R.triple({.15: 1, .2825: 1, .415: 3, .5475: 3, .68: None}))
        self.assertIsNone(R.triple({.15: 7, .2825: 8, .415: 9}))                     # above 6 only known to be larger: no middle
        self.assertEqual(R.triple({.15: 2, .2825: 3, .415: 7, .5475: 3, .68: 5}), (.15, .2825, .68))      # a known size first, then the lower height

    def test_crossed_shrinks(self):
        self.assertEqual(R.crossed({.15: 3, .2825: 2, .415: 2, .5475: 1, .68: 5}), (.15, .2825))
        self.assertIsNone(R.crossed({.15: 1, .2825: 2, .415: None}))
        self.assertIsNone(R.crossed({.15: 9, .2825: 8}))

    def test_jobs(self):
        s = [scene(k, .4) for k in range(4)]
        need = ([1, 2, 3, 3, 3], [2] * 5, [0, 1, 1, 4, None], [3, 2, 3, 4, 4])
        scans = [{"scene": x["root_id"], "levels": [{"h": h, "needed": n} for h, n in zip(R.levels(5), v)]} for x, v in zip(s, need)]
        found = R.candidates(s, scans, "triple")
        self.assertEqual({x["root_id"] for x, _ in found}, {"frg9-0", "frg9-2", "frg9-3"})
        again = [{"scene": x["root_id"], "levels": [{"h": h, "needed": n} for h, n in zip(t, (1, 2, 2 if x["root_id"] == "frg9-3" else 3))]} for x, t in found]
        jobs, chosen = R.cases(s, again, "triple", 5)                                 # one is not confirmed
        self.assertEqual((len(chosen), len(jobs)), (2, 12))
        for c in chosen:
            mine, h = [j for j in jobs if j["root_id"] == c["scene"]], c["careful"][0]
            self.assertEqual({j["h"] for j in mine}, {h})
            self.assertTrue(c["bold"][1] < h < c["careful"][1])
            self.assertEqual({(j["seed"], j["search_h"]) for j in mine}, {(k, a) for k in (0, 1) for a in (h, c["bold"][1], c["careful"][1])})
        self.assertEqual(len(R.cases(s, again, "triple", 1)[1]), 1)
        (x, at), = R.candidates(s, scans, "crossed")
        jobs, (c,) = R.cases(s, [{"scene": x["root_id"], "levels": [{"h": at[0], "needed": 3}, {"h": at[1], "needed": 2}]}], "crossed", 5)
        self.assertEqual({(j["h"], j["search_h"], j["seed"]) for j in jobs}, {(h, a, 0) for h in at for a in at})
        self.assertEqual((c["careful"], c["bold"]), ([at[1], at[0]], [at[0], at[1]]))        # real height with the smaller set, assumed with the larger


class Paired(unittest.TestCase):
    def test_no_discordant_case_is_not_certainty(self):
        z2 = 1.6448536 ** 2
        for n in (30, 256):
            low, high = paired.score(0, 0, n, .95)
            self.assertAlmostEqual(high, z2 / (n + z2), 6)
            self.assertAlmostEqual(low, -high, 9)
        self.assertGreater(paired.conservative(0, 0, 256, .95)[1], paired.score(0, 0, 256, .95)[1])

    def test_symmetry_and_order(self):
        a, b = paired.score(9, 3, 100, .975), paired.score(3, 9, 100, .975)
        self.assertAlmostEqual(a[0], -b[1], 9)
        self.assertLess(a[0], .06)
        self.assertGreater(a[1], .06)
        self.assertGreater(paired.score(10, 3, 100, .95)[1], paired.score(9, 3, 100, .95)[1])
        self.assertAlmostEqual(paired.score(0, 0, 256, .95)[1] * 100, 1.0458, 3)

    def test_every_case_lost(self):
        self.assertGreater(paired.score(20, 0, 20, .95)[0], .7)

    def test_error_of_the_rule(self):
        for d in (.05, .10):
            self.assertLess(paired.size(100, .05, d), .06)
            self.assertLess(paired.size(100, .05, d, limit=paired.conservative), .05)
        self.assertGreater(paired.size(256, (.05, 0.), .05), .9)


def run(h=.4, a=.4, plans=(), cpu=93.7, shared=()):
    """A made-up row. ``plans``: (relocations, second when it was verified)."""
    return {"h": h, "search_h": a, "seed": 0, "what": "JDH8", "budget_s": 93.72, "stop_reason": "BUDGET", "counters": {}, "candidates": [], "cpu_s": cpu, "layers": {"executor_h": h, "search_h": a, "shared": list(shared), "ik_seeds": [7, 507]},
            "incumbents": [{"relocations": k, "confirmed_cpu_s": t, "duration_s": 30.} for k, t in plans]}


class Outcomes(unittest.TestCase):
    def test_a_late_plan_is_no_plan(self):
        good, late = run(plans=[(3, 20.)]), run(plans=[(2, 93.8)])
        self.assertEqual((result.loss(good, late), result.loss(late, good), result.loss(late, run())), (1, -1, 0))
        self.assertEqual(result.audit({("s", .4): {(.4, 0): late}})["only a late plan"], 1)
        self.assertEqual((result.loss(run(plans=[(3, 20.), (2, 70.)]), run(plans=[(2, 30.)]), 40), result.loss(run(plans=[(3, 20.), (2, 70.)]), run(plans=[(2, 30.)]))), (-1, 0))

    def test_all_ties_and_all_failures(self):
        tie = result.compare([(run(plans=[(2, 9.)]), run(plans=[(2, 12.)]))] * 256)
        none = result.compare([(run(), run())] * 256)
        lost = result.compare([(run(plans=[(2, 9.)]), run())] * 256)
        worse = {"loss_lower_one_sided": 9.}
        self.assertEqual(result.verdict(tie, worse), "good enough within the margins")
        self.assertIn("undecided", result.verdict(none, none))                      # nothing solved by anybody shows nothing
        self.assertEqual(result.verdict(lost, worse), "too coarse")
        few = result.compare([(run(plans=[(2, 9.)]), run(plans=[(2, 12.)]))] * 30)
        self.assertIn("undecided", result.verdict(few, worse))                      # all ties, but too few

    def test_a_run_that_shares_ends_the_analysis(self):
        with self.assertRaises(SystemExit):
            result.demand("panel", {("s", .4): {(.4, 0): run(shared=["motions"])}})
        with self.assertRaises(SystemExit):
            result.demand("panel", {}, [{"root_id": "s", "h": .4, "search_h": .4, "seed": 0}])


class After(unittest.TestCase):
    def test_mirror_and_again(self):
        self.assertEqual((after.below(.65), after.below(.63)), (.62, .58))
        s = [{"root_id": "a", "heights": [.65], "stratum": "x"}, {"root_id": "b", "heights": [.2], "stratum": "x"}]
        rows = {("a", .65): {(.65, 0): run(.65, .65, [(3, 9.)]), (.68, 0): run(.65, .68, [(4, 9.)])}, ("b", .2): {(.2, 0): run(.2, .2, [(3, 9.)]), (.15, 0): run(.2, .15, [(3, 9.)])}}
        again, mirror = after.jobs(s, {"a": {"rank": 0}, "b": {"rank": 1}}, rows)
        self.assertEqual({(j["root_id"], j["search_h"], j["seed"]) for j in again}, {("a", .65, 1), ("a", .68, 1)})      # only the scene that differed
        self.assertEqual([(j["root_id"], j["search_h"], j["seed"]) for j in mirror], [("a", .62, 0)])                   # only the high band
        design = {"a": {"rank": 0, "offset": False}, "b": {"rank": 1, "offset": False}}
        was = [j["search_h"] for j in R.panel(s, design) if j["root_id"] == "a" and j["search_h"] in (.65, .68)]
        self.assertEqual([(j["root_id"], j["search_h"], j["seed"]) for j in after.swapped(s, design, rows)], [("a", x, 0) for x in was[::-1]])
        self.assertEqual((after.sign(5, 0), after.sign(0, 0), after.sign(3, 3)), (.0625, 1., 1.))


class Separation(unittest.TestCase):
    def test_sharing_is_seen(self):
        class Box:
            pass
        def layer(h):
            x = Box()
            x.h, x.ik_seed, x.env, x._arm_chains, x._solved, x.fields = h, 7, Box(), {}, {}, Box()
            x.fields._maps, x.fields._picks = {}, {}
            return x
        a, b = layer(.3), layer(.4)
        self.assertEqual(grammar.separation(a, b)["shared"], [])
        b._arm_chains = a._arm_chains                                           # contamination on purpose
        self.assertEqual(grammar.separation(a, b)["shared"], ["motions"])
        b.fields = a.fields
        self.assertEqual(grammar.separation(a, b)["shared"], ["motions", "fields", "clearances", "picks"])


if __name__ == "__main__":
    unittest.main()
