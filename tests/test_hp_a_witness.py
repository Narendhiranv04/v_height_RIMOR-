"""Witness sources, scene generation helpers and calibration tables. Simulation parts run on the host."""

import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

from vheight.hp import calibrate, generate, witness
from vheight.hv.bank import legal, query_view

SNAPSHOT = os.environ.get("RIMOR_TEACHER_SNAPSHOT")


def root():
    names = ["t0", "o00", "o01", "o02"]
    return {"ids": {"root_id": "secret"}, "goal": [3, 3], "verified_K": 2, "roles": {},
            "initial_cells": {"t0": [1, 1], "o00": [2, 2], "o01": [2, 3], "o02": [4, 4]},
            "objects": [{"id": n, "shape": "cylinder", "size": .015, "height": .15, "color": "red"} for n in names],
            "intended_blockers": ["o00", "o01"],
            "parking": {"o00": [[5, 0]], "o01": [[5, 5], [5, 4]], "o02": [[1, 5]]},
            "alt_parking": {"o00": [[5, 0], [4, 0]], "o01": [[5, 5]], "o02": [[1, 5]]},
            "greedy_blockers": [{"cell": [2, 2], "blocks_azimuths": [180., 157.5]},
                                {"cell": [2, 3], "blocks_azimuths": [180.]}]}


class SourceTests(unittest.TestCase):
    def test_constructive_order(self):
        scene, tried = root(), None
        self.assertEqual(witness.repair_sets(scene), [("o00",), ("o00", "o01")])
        tried = list(witness.constructive(scene))
        self.assertEqual(tried[:4], [[], [["o00", [5, 0]]], [["o00", [5, 0]], ["o01", [5, 5]]],
                                     [["o01", [5, 5]], ["o00", [5, 0]]]])
        self.assertIn([["o01", [5, 4]], ["o00", [4, 0]]], tried)
        self.assertEqual(len(tried), len({json.dumps(s) for s in tried}))
        self.assertTrue(all(legal(query_view(scene), s) for s in tried))
        last = [any(n == "o02" for n, _ in s) for s in tried]
        self.assertEqual(last, sorted(last))                    # objects that are no blockers come last
        scene["greedy_blockers"], scene["intended_blockers"] = [], []
        self.assertEqual(list(witness.constructive(scene))[:2], [[], [["o00", [5, 0]]]])
        for key in ("parking", "alt_parking", "greedy_blockers", "intended_blockers"):
            del scene[key]
        self.assertEqual(list(witness.constructive(scene)), [[]])

    def test_unguided(self):
        view = query_view(root())
        ones = list(witness.unguided(view, 1, random.Random(0)))
        self.assertGreater(len(ones), 80)                      # 3 objects x 31 free cells, almost all
        self.assertLessEqual(len(ones), 93)
        self.assertEqual(list(witness.unguided(view, 0, random.Random(0))), [[]])
        some = witness.unguided(view, 3, random.Random(1))
        first = [next(some) for _ in range(50)]
        self.assertTrue(all(len(s) == 3 and legal(view, s) for s in first))
        again = witness.unguided(view, 3, random.Random(1))
        self.assertEqual(first, [next(again) for _ in range(50)])
        self.assertEqual(list(witness.unguided(view, 4, random.Random(0))), [])
        self.assertAlmostEqual(sum(witness.SHARES), 1.0)

    def test_methods_get_the_view_only(self):
        asked = witness.query(root(), .6, 90, 3)
        self.assertEqual(set(asked), {"view", "h", "budget_s", "seed"})
        self.assertEqual(set(asked["view"]), {"ids", "objects", "initial_cells", "goal"})
        self.assertNotIn("secret", json.dumps(asked))
        self.assertNotIn("parking", json.dumps(asked))

    def test_denied_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            hidden = Path(folder) / "witness"
            hidden.mkdir()
            (hidden / "row").write_text("x")
            (Path(folder) / "scene").write_text("ok")
            code = ("import sys, os\nfrom vheight.hp.witness import deny\n"
                    f"os.chdir({folder!r})\ndeny('witness')\nassert open('scene').read() == 'ok'\n"
                    "for call in (lambda: open('witness/row'), lambda: os.listdir('witness'),\n"
                    "             lambda: open('witness/../witness/row')):\n"
                    "    try:\n        call()\n    except PermissionError:\n        continue\n    sys.exit(1)\n")
            source = str(Path(witness.__file__).parents[2])
            done = subprocess.run([sys.executable, "-c", code], env={**os.environ, "PYTHONPATH": source})
            self.assertEqual(done.returncode, 0)

    def test_job_key(self):
        job = {"root_id": "a", "h": .6, "source": "unguided", "seed": 0, "budget_s": 10}
        row = {**job, "budget_s": 10.0, "ceiling_relaxed": False, "solved": True}
        self.assertEqual(witness.job_key(job), witness.job_key(row))
        self.assertNotEqual(witness.job_key(job), witness.job_key({**job, "ceiling_relaxed": True}))


class TableTests(unittest.TestCase):
    def test_heights_go_outward(self):
        up, down = list(calibrate.outward("up", .65)), list(calibrate.outward("down", .45))
        self.assertEqual(up, [.55, .575, .6, .625, .65])
        self.assertEqual(down, [.55, .525, .5, .475, .45])

    def test_pairs_are_fixed(self):
        chosen = calibrate.pairs()
        self.assertEqual(chosen, calibrate.pairs())
        self.assertEqual(len(set(chosen)), calibrate.N_PAIRS)
        self.assertTrue(all(a != b and 1 <= a[0] and 1 <= a[1] <= 4 and 1 <= b[0] for a, b in chosen))

    def test_scene_comparison(self):
        record = {k: [1] for k in ("objects", "initial_cells", "goal", "parking", "alt_parking", "intended_blockers")}
        self.assertEqual(generate.same_scene(record, record), [])
        self.assertEqual(generate.same_scene({**record, "goal": [2]}, record), ["goal"])


class SceneSetTests(unittest.TestCase):
    def test_heights_one_per_third(self):
        region = (.4, .7)
        for scene in ("a", "b", "c"):
            drawn = generate.draw_heights(scene, region)
            self.assertEqual(drawn, generate.draw_heights(scene, region))
            for k, h in enumerate(drawn):
                self.assertTrue(.4 + .1 * k - 5e-5 <= h <= .5 + .1 * k + 5e-5)
                self.assertEqual(h, round(h, 4))
        self.assertNotEqual(generate.draw_heights("a", region), generate.draw_heights("b", region))

    def test_request_order(self):
        order = generate.request_order([("0", 8), ("NONE", 6)], "x")
        self.assertEqual(sorted(order), ["0"] * 8 + ["NONE"] * 6)
        self.assertEqual(order, generate.request_order([("0", 8), ("NONE", 6)], "x"))
        self.assertNotEqual(order, ["0"] * 8 + ["NONE"] * 6)

    def test_heldout_choice(self):
        def scene(i, tier="A1_X", K="3"):
            return {"scene_hash": f"s{i}", "tier": tier, "K": K}
        scenes = [scene(i) for i in range(6)] + [scene(6, "A0_X"), scene(7, K="2")]
        flags = [{"scene_hash": f"s{i}", "cell_key": f"c{i}", "leak_cell_in_v34_train": i == 0} for i in range(8)]
        flags[2]["cell_key"] = "c1"                                    # s2 shares the layout of a panel scene
        chosen, eligible = generate.pick_heldout(scenes, [{"scene_hash": "s1", "cell_key": "c1"}], flags, 2)
        self.assertEqual(eligible, 3)
        self.assertLessEqual({c["scene_hash"] for c in chosen}, {"s3", "s4", "s5"})
        with self.assertRaises(ValueError):
            generate.pick_heldout(scenes, [], flags, 9)

    def test_direct_bank(self):
        scene = root()
        bank = generate.plan_bank(scene, [], {"o00": [[5, 0], [2, 3]]})
        plans = [p["sequence"] for p in bank["plans"]]
        self.assertEqual(plans[:2], [[], [["o00", [5, 0]]]])           # direct, then the only legal proposal
        self.assertEqual(len(plans), 6)
        self.assertTrue(all(len(p) == 1 and legal(query_view(scene), p) for p in plans[1:]))
        same = generate.plan_bank(scene, [["o00", [5, 0]]], {})
        self.assertEqual(same["plans"][0]["sequence"], [["o00", [5, 0]]])


@unittest.skipUnless(SNAPSHOT, "needs the pinned teacher snapshot")
class HostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from vheight.source import ROOTS, read_root
        cls.root = read_root(ROOTS[0])

    def test_witness_is_replayed_and_stored(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / "roots").mkdir()
            (folder / "roots" / "r.json").write_text(json.dumps(self.root))
            job = {"root_id": "r", "h": .55, "source": "constructive", "budget_s": 60, "seed": 0}
            witness.run_jobs([job], folder / "roots", folder / "w")
            witness.run_jobs([job], folder / "roots", folder / "w")       # resumed: nothing new
            rows = [json.loads(line) for line in (folder / "w" / "rows_0of1.jsonl").read_text().splitlines()]
            self.assertEqual(len(rows), 1)
            self.assertTrue(rows[0]["solved"], rows[0])
            self.assertEqual(rows[0]["max_deviation"], 0.0)
            trace = json.loads((folder / "w" / "traces" / (rows[0]["trace_sha256"] + ".json")).read_text())
            self.assertTrue(witness.replay(query_view(self.root), .55, trace)["valid"])

    def test_budget_ends_a_search(self):
        row, trace = witness.search(self.root, .55, "unguided", .5, 0)
        self.assertFalse(row["solved"])
        self.assertIsNone(trace)
        self.assertEqual(row["stop_reason"], "budget")
        self.assertLess(row["search_cpu_s"], 1.5)

    def test_memo_changes_no_plan(self):
        import numpy as np
        from vheight.scene_adapter import A
        goal, plans = self.root["goal"], []

        def ask():
            env = A.build(self.root["objects"], self.root["initial_cells"])
            A.settle(env, self.root["initial_cells"])
            return A.query(env, "t0", goal)

        plans.append(ask())
        with generate.memo() as stats:
            plans += [ask(), ask()]
        self.assertGreater(stats["ik"], 1.9 * stats["ik_solved"])
        for plan, info in plans[1:]:
            self.assertEqual(info, plans[0][1])
            self.assertEqual(plan is None, plans[0][0] is None)
            for a, b in zip((plan or {"segments": []})["segments"], (plans[0][0] or {"segments": []})["segments"]):
                if a["kind"] != "grip":
                    np.testing.assert_array_equal(np.asarray(a["q"]), np.asarray(b["q"]))

    def test_known_scenes_are_rebuilt_exactly(self):
        raw = Path(SNAPSHOT) / "raw"
        known = [e for e in generate.read_jsonl(raw / "ledger.jsonl") if e["spec"]["K"] in (0, 1)]
        with tempfile.TemporaryDirectory() as folder:
            generate.reproduce(known, raw / "roots", 1, Path(folder) / "rows")
            rows = generate.read_jsonl(Path(folder) / "rows")
        self.assertEqual([(r["kind"], r["differences"]) for r in rows], [("0", []), ("1", [])])

    def test_random_layouts(self):
        from vheight.scene_adapter import A
        seen = set()
        for seed in range(40):
            objects, cells, goal, _ = generate.random_layout(seed, A)
            self.assertTrue(3 <= len(objects) - 1 <= 8)
            occupied = [tuple(c) for c in cells.values()]
            self.assertEqual(len(set(occupied + [tuple(goal)])), len(objects) + 1)
            self.assertTrue(1 <= cells["t0"][0] and 1 <= cells["t0"][1] <= 4 and goal[0] >= 1)
            seen.add(len(objects) - 1)
        self.assertEqual(seen, set(range(3, 9)))


if __name__ == "__main__":
    unittest.main()
