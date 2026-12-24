"""Tables, recount and figures of rimor-hp-v1 on synthetic rows. No MuJoCo."""

import importlib.util
import json
from pathlib import Path
import random
import tempfile
import unittest

from vheight.hp import metrics, recount

FREE = metrics.FREE
A, B, C = ["o00", [0, 0]], ["o01", [0, 1]], ["o02", [0, 2]]
BANK = [[A, B], [B, A], [A]]


def method(root, h, name, at=None, moves=1, sequence=None, guidance=0.0, stop="budget", stage="carry", duration=30.0,
           candidates=()):
    """One solve; ``at`` = CPU time at which its only plan was confirmed, None = unsolved."""
    sequence = sequence or [A, B, C][:moves]
    plan = [] if at is None else [{"confirmed_cpu_s": at, "cpu_s": at - 1, "guidance_cpu_s": guidance,
                                   "relocations": len(sequence), "duration_s": duration, "sequence": sequence}]
    return {"root_id": root, "h": h, "role": "method", "what": name, "ceiling_relaxed": False, "solved": bool(plan),
            "class": FREE if plan else None, "incumbents": plan, "stop_reason": stop, "bank_sequences": BANK,
            "failure": None if plan else {"stage": stage, "object": "t0"},
            "candidates": [{"sequence": s} for s in candidates]}


def witness(root, h, source, solved):
    row = {"root_id": root, "h": h, "role": "witness", "what": source, "ceiling_relaxed": False, "solved": solved,
           "stop_reason": "solved" if solved else "budget"}
    return {**row, "class": FREE} if solved else row


def scene(name, heights=(.35, .5, .65), stratum="development"):
    return {"root_id": name, "stratum": stratum, "heights": list(heights)}


def four(root, h, m1=None, m2=None, m3=None, m4=None):
    return [method(root, h, m, at) for m, at in zip(("M1", "M2", "M3", "M4"), (m1, m2, m3, m4))]


def find(rows, **wanted):
    got = [r for r in rows if all(r[k] == v for k, v in wanted.items())]
    assert len(got) == 1, (wanted, len(got))
    return got[0]


def random_study(seed, scenes=9):
    rng, frozen, rows = random.Random(seed), [], []
    for k in range(scenes):
        heights = sorted(round(rng.uniform(.305, .68), 4) for _ in range(3))
        if k == 0:
            heights[1] = .55
        frozen.append(scene(f"s{k}", heights, rng.choice(["upstream", "random"])))
        for h in heights:
            if rng.random() < .08:
                continue                                                      # never launched
            invalid = rng.random() < .05
            for name in metrics.METHODS[:4 if rng.random() < .95 else 2]:
                at = None if invalid or rng.random() < .35 else rng.uniform(3, 96)
                row = method(f"s{k}", h, name, at, sequence=rng.sample([A, B, C], rng.randint(0, 3)),
                             guidance=rng.uniform(0, 3) if name in ("M3", "M4") else 0., duration=rng.uniform(20, 60),
                             stop="INVALID_START" if invalid else rng.choice(["budget", "ADMIN_WALL"]),
                             stage=rng.choice(["carry", "lift", "none"]), candidates=[[A], [B]][:rng.randint(0, 2)])
                if at and rng.random() < .5:
                    row["incumbents"].append({**row["incumbents"][0], "confirmed_cpu_s": at + 5, "relocations": 0,
                                              "sequence": []})
                rows.append(row)
            rows.append(witness(f"s{k}", h, "constructive", rng.random() < .4))
            if rng.random() < .5:
                rows.append(witness(f"s{k}", h, "unguided", rng.random() < .3))
            if rng.random() < .3:
                rows.append({**method(f"s{k}", h, "M4", rng.choice([None, 200.])), "role": "audit"})
    return frozen, rows


class TableTests(unittest.TestCase):
    def test_checkpoint_uses_first_confirmation(self):
        rows = four("a", .5, m1=23.43, m2=23.44, m3=93.72, m4=93.73)
        table = metrics.tables([scene("a", [.5])], rows)["rates"]
        k = [[find(table, set="all", group="all", method=m, checkpoint=c)["k"] for c in metrics.CHECKPOINTS]
             for m in metrics.METHODS]
        self.assertEqual(k, [[1, 1, 1], [0, 1, 1], [0, 0, 1], [0, 0, 0]])
        late = metrics.tables([scene("a", [.5])], rows)["failures"]
        self.assertEqual([(r["method"], r["stage"]) for r in late], [("M4", "confirmed late")])

    def test_contact_does_not_count(self):
        row = {**method("a", .5, "M4", 5.), "class": "VERIFIED_WITH_CONTACT"}
        self.assertFalse(metrics.solved(row, 93.72))
        self.assertEqual(recount.digest_row(row), [])

    def test_witnessed_set_ignores_guided_methods(self):
        frozen = [scene("a", [.35, .5, .65])]
        rows = four("a", .35, m3=5, m4=5) + four("a", .5, m1=5) + four("a", .65)
        rows += [witness("a", .35, "constructive", False), witness("a", .65, "unguided", True)]
        rows += [{**method("a", .35, "M4", 200.), "role": "audit"}]
        flow = metrics.tables(frozen, rows)["flow"][0]
        self.assertEqual((flow["W"], flow["W_off"], flow["only_M3_or_M4"], flow["unresolved"]), (2, 1, 1, 0))
        self.assertEqual((flow["audited"], flow["audit_found_plan"], flow["evaluated"]), (1, 1, 3))

    def test_flow_counts_every_pair_once(self):
        frozen = [scene("a"), scene("b", stratum="random")]
        rows = four("a", .35, 5, 5, 5, 5) + four("a", .5, 5)[:2]
        rows += [{**r, "stop_reason": "INVALID_START"} for r in four("b", .5)]
        flow = metrics.tables(frozen, rows)["flow"]
        first = flow[0]
        self.assertEqual([first[k] for k in ("drawn", "not_started", "incomplete", "invalid_start", "evaluated")],
                         [6, 3, 1, 1, 1])
        self.assertEqual(find(flow, group="random/middle")["invalid_start"], 1)

    def test_contrast_and_scene_clustering(self):
        # scene a: three wins; scene b: one loss, two ties. Six pairs, two scenes.
        frozen = [scene("a"), scene("b")]
        rows = [r for h in (.35, .5, .65) for r in four("a", h, m1=5, m4=5)]
        rows += four("b", .35, m1=5, m3=5) + four("b", .5, m1=5) + four("b", .65, m1=5)
        got = find(metrics.tables(frozen, rows)["contrasts"], set="W", group="all", contrast="M4-M3",
                   checkpoint=93.72, clock="charged")
        self.assertEqual((got["wins"], got["losses"], got["n"], got["scenes"]), (3, 1, 6, 2))
        self.assertAlmostEqual(got["difference"], 2 / 6)
        # whole scenes are drawn: only a+a, a+b, b+b exist
        self.assertAlmostEqual(got["low95"], -1 / 3)
        self.assertAlmostEqual(got["high95"], 1.)
        self.assertEqual((got["scenes_plus"], got["scenes_minus"], got["sign_p"]), (1, 1, 1.))

    def test_sign_test(self):
        self.assertAlmostEqual(metrics.sign_test(5, 0), 2 / 32)
        self.assertAlmostEqual(metrics.sign_test(4, 1), 12 / 32)
        self.assertEqual(metrics.sign_test(0, 0), 1)

    def test_times_relocations_and_joint(self):
        frozen = [scene("a", [.35, .5])]
        rows = [method("a", .35, m, 10., moves=2, duration=40.) for m in ("M1", "M2", "M3")]
        rows += [method("a", .35, "M4", 20., moves=1, duration=30.)] + four("a", .5, m1=30.)
        got = metrics.tables(frozen, rows)
        m1 = find(got["times"], set="all", method="M1")
        self.assertEqual((m1["median_s"], m1["solved"], m1["restricted_mean_s"]), (20., 2, 20.))
        m4 = find(got["times"], set="all", method="M4")
        self.assertAlmostEqual(m4["restricted_mean_s"], (20 + 93.72) / 2)
        shares = [find(got["relocations"], set="all", method="M1", at_most=k)["k"] for k in range(4)]
        self.assertEqual(shares, [0, 1, 2, 2])
        joint = find(got["joint"], contrast="M4-M1")
        self.assertEqual((joint["n"], joint["of"], joint["fewer_relocations"], joint["mean_execution_s"],
                          joint["median_first_solution_s"]), (1, 2, 1, -10., 10.))

    def test_rescue_classes(self):
        cases = {"same sequence": [A, B], "subset": [["o00", [5, 5]]], "other or additional object": [A, B, C],
                 "other destination or order": [B, A]}
        for wanted, sequence in cases.items():
            self.assertEqual(metrics.rescue_class(sequence, [A, B]), wanted)
        rows = four("a", .5, m2=5.)[:3] + [method("a", .5, "M4", 5., sequence=[B, A])]
        table = metrics.tables([scene("a", [.5])], rows)["rescues"]
        got = find(table, baseline="M1", **{"class": "other destination or order"})
        self.assertEqual((got["count"], got["in_bank"], got["rescued"]), (1, 1, 1))
        self.assertEqual({r["rescued"] for r in table if r["baseline"] == "M2"}, {0})

    def test_guidance_removed(self):
        rows = four("a", .5)[:3] + [method("a", .5, "M4", 25., guidance=5.)]
        got = metrics.tables([scene("a", [.5])], rows)
        self.assertEqual(find(got["net_rates"], set="all", method="M4", checkpoint=23.43)["k"], 1)
        self.assertEqual(find(got["rates"], set="all", group="all", method="M4", checkpoint=23.43)["k"], 0)

    def test_weights_heights_and_repeated_scenes(self):
        # scene a at three heights: win far below nominal only; scene b at one height: loss near nominal
        frozen = [scene("a", [.35, .5, .65]), scene("b", [.54])]
        rows = four("a", .35, m1=5, m4=5) + four("a", .5, m1=5) + four("a", .65, m1=5) + four("b", .54, m1=5, m3=5)
        got = metrics.tables(frozen, rows)
        weights = find(got["sensitivity"], set="all", contrast="M4-M3")
        self.assertAlmostEqual(weights["pair_equal"], 0)
        self.assertAlmostEqual(weights["scene_equal"], (1 / 3 - 1) / 2)
        self.assertAlmostEqual(weights["third_equal"], 0)            # lower: (+1 -1)/2, others 0
        self.assertEqual(find(got["height_relation"], set="all", what="0.15-1.00 m")["wins"], 1)
        self.assertGreater(find(got["height_relation"], set="all", what="slope per 0.1 m")["value"], 0)
        three = find(got["repeated_scenes"], heights_in_W=3)
        self.assertEqual((three["scenes"], three["n"], three["solved_M4"]), (1, 3, 1))
        bins = [r for r in got["height_bins"] if r["set"] == "all" and r["method"] == "M4"]
        self.assertEqual([r["n"] for r in bins], [1, 0, 1, 1, 1])
        self.assertEqual((bins[0]["from_m"], bins[-1]["to_m"]), (.305, .68))

    def test_nominal_check(self):
        rows = [method("a", .55, "M3", candidates=[[A], [B]]), method("a", .55, "M4", candidates=[[A]])]
        self.assertEqual(metrics.tables([scene("a", [.55])], rows)["nominal_check"],
                         [{"pairs": 1, "compared_sequences": 1, "pairs_that_differ": 0}])
        rows[1]["candidates"][0]["sequence"] = [C]
        self.assertEqual(metrics.tables([scene("a", [.55])], rows)["nominal_check"][0]["pairs_that_differ"], 1)

    def test_refuses_foreign_repeated_and_mixed_rows(self):
        row, frozen = method("a", .5, "M1"), [scene("a", [.5])]
        for rows in ([row, row], [row, {**row, "what": "M2", "ceiling_relaxed": True}], [{**row, "root_id": "x"}]):
            with self.assertRaises(ValueError):
                metrics.tables(frozen, rows)


class RecountTests(unittest.TestCase):
    def test_equal_on_synthetic_rows(self):
        for seed in range(4):
            frozen, rows = random_study(seed)
            result = json.loads(json.dumps(metrics.tables(frozen, rows)))
            mine = recount.count(frozen, rows)
            self.assertEqual(recount.compare(result, mine), [])
            self.assertGreater(len(mine), 2000)

    def test_planted_errors_are_found(self):
        frozen, rows = random_study(5)
        result, mine = metrics.tables(frozen, rows), recount.count(frozen, rows)
        find(result["rates"], set="W", group="all", method="M4", checkpoint=46.86)["k"] += 1
        find(result["contrasts"], set="all", group="all", contrast="M4-M3", checkpoint=93.72,
             clock="charged")["low95"] -= .001
        result["joint"].pop()
        wrong = [key for key, *_ in recount.compare(result, mine)]
        self.assertIn("rates|W|all|M4|46.86|k", wrong)
        self.assertIn("contrasts|all|all|M4-M3|93.72|charged|low95", wrong)
        self.assertTrue(any(key.startswith("joint|M4-M1") for key in wrong))
        self.assertEqual(len([k for k in wrong if not k.startswith("joint")]), 2)

    def test_changed_rows_change_the_recount(self):
        frozen, rows = random_study(6)
        result = metrics.tables(frozen, rows)
        row = next(r for r in rows if r["role"] == "method" and not r["incumbents"] and r["stop_reason"] == "budget")
        row.update(method(row["root_id"], row["h"], row["what"], 5.))
        self.assertTrue(recount.compare(result, recount.count(frozen, rows)))

    def test_no_shared_code(self):
        text = Path(recount.__file__).read_text()
        self.assertNotIn("import metrics", text)
        self.assertNotIn("from .", text)

    def test_command_line(self):
        frozen, rows = random_study(7, scenes=4)
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / "scenes.jsonl").write_text("".join(json.dumps(s) + "\n" for s in frozen))
            (folder / "rows.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
            common = ["--scenes", str(folder), "--rows", str(folder / "rows.jsonl")]
            metrics.main([*common, "--out", str(folder / "out")])
            tables = folder / "out" / "tables.json"
            self.assertEqual(recount.main([*common, "--tables", str(tables)]), 0)
            self.assertNotIn('"s1"', tables.read_text())             # no scene id in a table
            tables.write_text(tables.read_text().replace('"evaluated": ', '"evaluated": 1', 1))
            self.assertEqual(recount.main([*common, "--tables", str(tables)]), 1)


@unittest.skipUnless(importlib.util.find_spec("matplotlib"), "needs matplotlib")
class FigureTests(unittest.TestCase):
    def test_draws_all(self):
        from vheight.hp import figures
        with tempfile.TemporaryDirectory() as folder:
            figures.draw(metrics.tables(*random_study(1)), folder)
            names = {p.name for p in Path(folder).iterdir()}
            for stem in ("recovery_by_height", "rescues", "solved_against_cpu"):
                self.assertTrue({f"{stem}.png", f"{stem}.svg", f"{stem}.csv"} <= names)

    def test_empty_sets_do_not_break(self):
        from vheight.hp import figures
        with tempfile.TemporaryDirectory() as folder:
            figures.draw(metrics.tables([scene("a", [.5])], four("a", .5)), folder)


if __name__ == "__main__":
    unittest.main()
