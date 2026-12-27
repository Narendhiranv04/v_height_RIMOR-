"""Tables, frozen heights and matched windows of rimor-hp-v4, on made-up rows."""

import unittest

from vheight.hp import freeze4, mechanism, metrics4
from vheight.hp.metrics import FULL


def row(at=None, moves=0, stop="direct_solution"):
    found = [] if at is None else [{"confirmed_cpu_s": at, "guidance_cpu_s": 1., "relocations": moves, "duration_s": 20., "replay_cpu_s": 1.}]
    return {"class": "VERIFIED_CONTACT_FREE" if found else None, "incumbents": found, "stop_reason": stop if found else "budget", "cpu_s": at or FULL}


def pair(scene, h=.3, **runs):
    return {"scene": scene, "h": h, "stratum": "dense", "class": None, "runs": runs}


class MetricsTests(unittest.TestCase):
    def test_exact_limit(self):
        self.assertAlmostEqual(metrics4.most_lost(0, 100), 1 - .0125 ** .01, 6)
        self.assertEqual(metrics4.most_lost(3, 3), 1.0)
        self.assertGreater(metrics4.most_lost(2, 100), metrics4.most_lost(1, 100))

    def test_primary_counts(self):
        pairs = [pair(f"s{k}", M7S=row(5.), M6G=row(10.)) for k in range(9)] + [pair("s9", M7S=row(), M6G=row(20.))]
        got = metrics4.test_of(pairs, "M7S", "M6G")
        self.assertEqual((got["only_new"], got["only_old"], got["scenes_with_loss"], got["both_solved"]), (0, 1, 1, 9))
        self.assertAlmostEqual(got["ratio"], (45 + FULL) / 110)
        self.assertAlmostEqual(got["ratio_both_solved"], .5)
        self.assertFalse(got["coverage_condition"])

    def test_effects_are_savings(self):
        pairs = [pair(f"s{k}", M3H=row(30.), M4H=row(25.), M3X=row(28.), M4X=row(15.)) for k in range(4)]
        got = {(r["effect"], r["measure"]): r["value"] for r in metrics4.effects(pairs) if r["group"] == "all"}
        self.assertAlmostEqual(got["contact at the true height: D - B", "capped s"], -10)
        self.assertAlmostEqual(got["interaction: (B - D) - (A - C)", "capped s"], 8)

    def test_more_relocations(self):
        three = [pair("a", M7S=row()), pair("b", M7S=row(9., 2)), pair("c", M7S={**row(), "stop_reason": "proved_none"})]
        five = [pair("a", M7S=row(30., 4)), pair("b", M7S=row(9., 2)), pair("c", M7S=row(30., 5))]
        got = metrics4.relocations(three, five, ["M7S"])[0]
        self.assertEqual((got["solved_3"], got["solved_5"], got["best_plan_4_or_5"], got["more_than_3_proved_necessary"]), (1, 3, 2, 1))

    def test_kinds_of_change(self):
        kind = lambda excess, frees: metrics4.kind_of({"excess": excess, "nominal_sets_that_free_the_target": frees})
        self.assertEqual([kind(None, 0), kind(-1, 0), kind(0, 2), kind(1, 1)],
                         ["no set found", "wrong: frees the target no more", "right", "too large"])


class FreezeTests(unittest.TestCase):
    def test_heights_and_members(self):
        for track, ranges in (("hard", [(.15, .415), (.415, .68)]), ("wide", [(.15, .68)]), ("low", [(.15, .47)])):
            drawn = freeze4.draw(track, "abc", 0)
            self.assertEqual(drawn, freeze4.draw(track, "abc", 7))
            for h, (low, high) in zip(drawn, ranges, strict=True):
                self.assertTrue(low <= h <= high)
        dense, none, other = {"stratum": "dense", "requested_class": None}, {"stratum": "upstream", "requested_class": "NONE"}, {"stratum": "random", "requested_class": None}
        self.assertEqual([[freeze4.member(t, s) for s in (dense, none, other)] for t in ("hard", "wide", "low")],
                         [[True, True, False], [False, False, True], [False, False, True]])


class WindowTests(unittest.TestCase):
    def scene(self, name, sizes, changes):
        n = len(sizes)
        return {"scene": name, "objects": 4, "levels": [round(.3 + .01 * k, 2) for k in range(n)], "smallest": sizes, "minimal": [[["a"] * s] for s in sizes],
                "changes": changes, "radius": {"a": .02, "b": .02},
                "tracks": [{"margin": {str(k): {"a": -1 if s else 1, "b": 1} for k, s in enumerate(sizes)}, "reason": {}}]}

    def test_a_change_gets_a_still_window_of_another_scene(self):
        moving = self.scene("m", [0] * 6 + [1] * 6, [{"h": .355, "from": 0, "to": 1, "cause": "posture"}])
        still = self.scene("s", [0] * 12, [])
        found, changes = mechanism.match([moving, still])
        self.assertEqual((changes, [w["kind"] for w in found], [w["scene"] for w in found]), (1, ["posture", "stable"], ["m", "s"]))
        self.assertEqual(found[0]["smallest"], [0, 1])
        self.assertEqual(found[1]["smallest"], [0, 0])

    def test_report_compares_matched_windows(self):
        own = {"solved": True, "first_s": 5., "first_moves": 1}
        def item(match, kind, smallest, up):
            tried = {f"{a} plan at {b}": {"solved": a == b or a == "high" or up, "failure": {"stage": "grasp"}} for a in ("low", "high") for b in ("low", "high")}
            return {"match": match, "kind": kind, "smallest": smallest, "own": {"low": own, "high": own}, "tried": tried}
        rows = [x for m in range(4) for x in (item(m, "posture", [0, 1], False), item(m, "stable", [0, 0], True))]
        transfer, matched = mechanism.report(rows)
        up, down = matched[:2]
        self.assertEqual((up["matched"], up["only_change_fails"], up["only_still_fails"], up["sign_p"]), (4, 4, 0, .125))
        self.assertEqual((down["works_across_change"], down["works_in_still_window"]), (4, 4))
        self.assertEqual(next(r["fails_at"] for r in transfer if r["plan_from"] == "low" and r["tried_at"] == "high"), "grasp 4")


class NamedTests(unittest.TestCase):
    def test_first_candidate_and_the_three_primaries(self):
        run = lambda ok, first, t: {"solved": ok, "class": "VERIFIED_CONTACT_FREE" if ok else None, "candidates": [{"solved": first, "start_cpu_s": 0.}], "first_solution_cpu_s": t if ok else None,
                                    "incumbents": [{"cpu_s": t, "confirmed_cpu_s": t, "guidance_cpu_s": 0., "relocations": 1, "duration_s": 1.}] if ok else [], "stop_reason": "first_plan" if ok else "budget"}
        pairs = [{"scene": str(k), "h": .3, "runs": {"R4": run(True, True, 2.), "R0": run(k % 2 == 0, False, 9.), "M7X": run(True, True, 4.),
                                                     "R0h": run(True, k % 4 == 0, 3.), "R0b": run(True, False, 3.)}} for k in range(40)]
        rows = {r["test"]: r for r in metrics4.named(pairs)}
        self.assertAlmostEqual(rows["coverage"]["value"], .5)
        self.assertAlmostEqual(rows["first candidate"]["value"], .25)
        self.assertAlmostEqual(rows["time"]["value"], .5)
        self.assertTrue(rows["coverage"]["low"] < .5 < rows["coverage"]["high"] and abs(rows["time"]["high"] - .5) < 1e-9)


if __name__ == "__main__":
    unittest.main()
