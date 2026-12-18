import copy
import json
import os
import tempfile
import unittest

from vheight.p3 import inventory as inv
from vheight.source import PROTOCOL, SOURCE_FILES


def scene(cells=None, goal=(3, 5), ids=("t0", "o00", "o01")):
    cells = cells or {"t0": [3, 1], "o00": [1, 1], "o01": [2, 2]}
    return {
        "ids": {"robot_protocol": PROTOCOL, "config_hash": inv.CONFIG_HASH, "root_id": "r"},
        "source_files": dict(SOURCE_FILES), "geometry": dict(inv.SHELF66),
        "objects": [{"id": i, "shape": "cylinder", "size": 0.017 + 0.001 * n, "height": 0.12 + 0.01 * n}
                    for n, i in enumerate(ids)],
        "initial_cells": cells, "goal": list(goal),
    }


class HashTests(unittest.TestCase):
    def test_scene_hash_ignores_key_and_object_order(self):
        a = scene()
        b = copy.deepcopy(a)
        b["objects"].reverse()
        b["initial_cells"] = dict(reversed(list(b["initial_cells"].items())))
        self.assertEqual(inv.scene_hash(a), inv.scene_hash(b))

    def test_scene_hash_sensitive_to_content(self):
        a, b = scene(), scene(goal=(3, 4))
        self.assertNotEqual(inv.scene_hash(a), inv.scene_hash(b))
        c = scene()
        c["objects"][1]["height"] += 1e-9
        self.assertNotEqual(inv.scene_hash(a), inv.scene_hash(c))

    def test_layout_hash_catches_renumbering(self):
        a = scene()
        b = copy.deepcopy(a)
        b["objects"][1]["id"], b["objects"][2]["id"] = "o01", "o00"
        b["initial_cells"] = {"t0": [3, 1], "o01": [1, 1], "o00": [2, 2]}
        self.assertNotEqual(inv.scene_hash(a), inv.scene_hash(b))
        self.assertEqual(inv.layout_hash(a), inv.layout_hash(b))

    def test_cell_key_ignores_dimensions(self):
        a, b = scene(), scene()
        b["objects"][1]["size"] = 0.02
        self.assertNotEqual(inv.layout_hash(a), inv.layout_hash(b))
        self.assertEqual(inv.cell_key(a), inv.cell_key(b))


class CompatibilityTests(unittest.TestCase):
    def test_nominal_scene_is_compatible(self):
        self.assertEqual(inv.compatibility(scene()), [])

    def test_each_mismatch_is_reported(self):
        cases = {
            "SOURCE_FILES_MISMATCH": lambda r: r["source_files"].update({"shelf_scene.py": "x"}),
            "ROBOT_PROTOCOL_MISMATCH": lambda r: r["ids"].update(robot_protocol="other"),
            "CONFIG_HASH_MISMATCH": lambda r: r["ids"].update(config_hash="0"),
            "SHELF66_GEOMETRY_MISMATCH": lambda r: r["geometry"].update(table_z=0.6),
            "CELLS_INVALID": lambda r: r["initial_cells"].update(o01=[1, 1]),
            "GOAL_INVALID": lambda r: r.update(goal=[6, 0]),
            "OBJECT_CELL_MISMATCH": lambda r: r["initial_cells"].pop("o01"),
        }
        for reason, mutate in cases.items():
            rec = scene()
            mutate(rec)
            self.assertTrue(any(x.startswith(reason) for x in inv.compatibility(rec)), reason)

    def test_k_scope(self):
        self.assertTrue(inv.k_in_scope("3") and inv.k_in_scope("NONE"))
        self.assertFalse(inv.k_in_scope("4") or inv.k_in_scope(None))
        self.assertEqual(inv.normk("K2"), "2")
        self.assertEqual(inv.normk("none"), "NONE")


def row(**kw):
    base = {"compatible": True, "rimor_v34_decision": None, "k_in_rimor_scope": True, "K": "2",
            "in_v34_train_or_val": False, "eval_split": True, "splits": ["TEST_SHORT_3D"],
            "incompatible_reasons": [], "category": ["route", "grasp"], "n_objects": 4,
            "multi_split": False, "K_conflict": False, "leak_layout_in_v34_train": False,
            "leak_cell_in_v34_train": False, "leak_exact_eval_in_v34_train": False,
            "copy_sha_conflict": False, "known_sha_unmatched": False, "root_ids": ["r"]}
    base.update(kw)
    return base


class TierAndCostTests(unittest.TestCase):
    def test_tiers(self):
        self.assertEqual(inv.tier(row(compatible=False)), "X_INCOMPATIBLE")
        sealed = {"decision": "REPAIR", "seq": [[1, 3]]}
        self.assertEqual(inv.tier(row(rimor_v34_decision=sealed)), "A0_SEALED_BENCH")
        self.assertEqual(inv.tier(row(k_in_rimor_scope=False, K="4")), "C_BEYOND_KMAX")
        self.assertEqual(inv.tier(row(k_in_rimor_scope=False, K=None)), "D_UNLABELLED")
        self.assertEqual(inv.tier(row(in_v34_train_or_val=True)), "B_V34_TRAIN_VAL")
        self.assertEqual(inv.tier(row()), "A1_HELDOUT_EVAL")
        self.assertEqual(inv.tier(row(eval_split=False)), "D_OTHER_UNSEEN")

    def test_placements(self):
        self.assertEqual(len(inv.PLACEMENTS), 21)
        self.assertIn((0.0, 0.0), inv.PLACEMENTS)
        self.assertEqual(max(max(abs(u), abs(h)) for u, h in inv.PLACEMENTS), 12.5)
        self.assertTrue(all(u == 0.0 or h == 0.0 for u, h in inv.PLACEMENTS))

    def test_robust_subset_is_stratified_and_deterministic(self):
        rows = [row(scene_hash=f"s{i}", K=str(i % 2)) for i in range(50)] + [row(scene_hash="lone", K="3")]
        sub = inv.robust_subset(rows, 0.10, 3)
        self.assertEqual(sub, inv.robust_subset(list(reversed(rows)), 0.10, 3))
        by_k = {k: sum(r["K"] == k for r in sub) for k in ("0", "1", "3")}
        self.assertEqual(by_k, {"0": 3, "1": 3, "3": 1})

    def test_costs_reconcile(self):
        rows = [row(scene_hash="a", rimor_v34_decision={"decision": "REPAIR", "seq": [[1, 3], [2, 4]]}),
                row(scene_hash="b", rimor_v34_decision={"decision": "ABSTAIN", "seq": None}, K="NONE"),
                row(scene_hash="c")]
        runs = [{"pose": pose, "sequence": [["o"]] * n, "cpu_s": c, "outcome": o}
                for pose in ([0.1, 0.0], [0.0, 0.0])
                for n, c, o in ((0, 1.0, "VERIFIED"), (1, 2.0, "VERIFIED"), (2, 10.0, "VERIFIED"),
                                (2, 30.0, "UNKNOWN"), (3, 40.0, "VERIFIED"))]
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "runs.jsonl")
            with open(path, "w") as f:
                f.writelines(json.dumps(r) + "\n" for r in runs)
            out = inv.costs(rows, path)
        self.assertEqual(out["cpu_by_length"][2][1], 20.0)
        self.assertAlmostEqual(out["fail_cost_share"], 30.0 / 83.0)
        pick = lambda s, p, v: next(t for t in out["table"] if t["scenes"] == s and t["part"] == p and t["variant"] == v)
        a = pick("S0_sealed", "A", "central")
        self.assertEqual((a["n_scenes"], a["jobs"], a["executed_jobs_expected"]), (2, 42, 21))
        self.assertAlmostEqual(a["cpu_h"], round(20.0 * 21 / 3600, 1))
        self.assertEqual(pick("S0_sealed", "B", "central")["jobs"], 2 * 21 * 2)
        self.assertGreaterEqual(pick("S0_sealed", "A", "pessimistic")["cpu_h"], a["cpu_h"])
        self.assertEqual(pick("S3_all_compatible", "A", "central")["inference_needed"], 1)

    def test_recount_counts(self):
        rows = [row(), row(splits=["TEST_SHORT_3D", "V34SNAP_TEST"], multi_split=True),
                row(compatible=False, incompatible_reasons=["ROOT_JSON_NOT_FOUND"], K=None)]
        t = inv.recount(rows)
        self.assertEqual(t["n_unique_scenes"], 3)
        self.assertEqual(t["by_split_K"][("TEST_SHORT_3D", "2")], 2)
        self.assertEqual(t["reasons"]["ROOT_JSON_NOT_FOUND"], 1)
        self.assertEqual(t["compatible"][True], 2)


if __name__ == "__main__":
    unittest.main()
