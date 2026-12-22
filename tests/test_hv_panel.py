"""Panel, manifests, keys, reuse matching and crossover selection (no MuJoCo)."""

import copy
from pathlib import Path
import random
import unittest

from vheight.hv import config, jobs, panel

CFG = config.load(Path(__file__).parents[1] / "configs" / "height_verification_v1.yaml")
A1, A0 = "A1_HELDOUT_EVAL", "A0_SEALED_BENCH"


def source():
    scenes, decisions, manifest = [], [], []
    for tier, weights in CFG["source_tier_executed"].items():
        for length, n in list(config.counts(weights).items()) + [("ABSTAIN", 5)]:
            for i in range(n):
                name = f"{tier}-{length}-{i}"
                scenes.append({"scene_hash": config.sha(name), "root_id": name, "root_sha256": "r" + name,
                               "tier": tier, "n_objects": 4, "K": "SECRET"})
                kind = "ABSTAIN" if length == "ABSTAIN" else "REPAIR" if length else "NOOP"
                seq = [[j + 1, j] for j in range(length)] if kind == "REPAIR" else None
                decisions.append({"scene_hash": scenes[-1]["scene_hash"], "decision": kind, "seq": seq})
                manifest.append({"scene_hash": scenes[-1]["scene_hash"], "cell_key": "c" + str(i // 2),
                                 "leak_cell_in_v34_train": i % 3 == 0})
    return scenes, decisions, manifest


SCENES, DECISIONS, MANIFEST = source()
PANEL = panel.build(SCENES, DECISIONS, CFG, MANIFEST)


def bank_of(item, n=3):
    sequences = [[["o00", [0, i]]] for i in range(n)]
    return {"scene_hash": item["scene_hash"], "plans": [
        {"slot": i, "sequence": s, "plan_hash": config.plan_hash(s)} for i, s in enumerate(sequences)]}


class PanelTests(unittest.TestCase):
    def test_counts_and_order_independence(self):
        self.assertEqual(len(PANEL), 180)
        self.assertEqual(sum(r["tier"] == A1 for r in PANEL), 120)
        self.assertEqual(sum(r["sub_B"] for r in PANEL), 24)
        shuffled = [list(x) for x in (SCENES, DECISIONS, MANIFEST)]
        for i, rows in enumerate(shuffled):
            random.Random(i).shuffle(rows)
        self.assertEqual(panel.build(shuffled[0], shuffled[1], CFG, shuffled[2]), PANEL)

    def test_first_in_hash_order_without_abstain_or_labels(self):
        group = [s for s in SCENES if s["root_id"].startswith(A1 + "-3-")]
        expected = sorted((config.sha("rimor-height-v1|" + s["root_id"]), s["root_id"]) for s in group)[:54]
        got = [(r["panel_hash"], r["root_id"]) for r in PANEL if r["tier"] == A1 and r["L"] == 3]
        self.assertEqual(got, expected)
        self.assertFalse(any("ABSTAIN" in r["root_id"] or "K" in r for r in PANEL))
        self.assertTrue(all(r["cell_key"] is not None for r in PANEL))

    def test_source_weights_must_match(self):
        with self.assertRaises(ValueError):
            panel.build(SCENES[1:], DECISIONS, CFG, MANIFEST)


class JobTests(unittest.TestCase):
    def setUp(self):
        self.plans = {i["scene_hash"]: [] if i["L"] == 0 else [["o00", [0, 0]]] for i in PANEL}
        self.banks = {i["scene_hash"]: bank_of(i) for i in PANEL if i["L"]}

    def test_manifest_sizes_and_unique_keys(self):
        part = [i for i in PANEL if i["tier"] == A1]
        a, c, d = (jobs.exp_A(part, self.plans, CFG), jobs.exp_C(part, self.banks, CFG),
                   jobs.exp_D(part, self.banks, CFG, 10.))
        self.assertEqual((len(a), len(c), len(d)), (120 * 40, 96 * 3 * 9, 96 * 15))
        for manifest in (a, c, d):
            self.assertEqual(len({j["key"] for j in manifest}), len(manifest))

    def test_experiment_F(self):
        for tier, extra in ((A1, 24 * 4), (A0, 0)):
            part = [i for i in PANEL if i["tier"] == tier]
            batch = jobs.exp_F(part, self.plans, CFG)
            self.assertEqual(len(batch), len(part) * 9 + extra)
            self.assertEqual({j["modified"] for j in batch}, set(CFG["experiment_F"]["modified"]))
            self.assertEqual({(j["ik"]["ik_limit"], j["ik"]["ik_seed"], j["rrt_seed"]) for j in batch},
                             {(16, 7, 0)})
            self.assertFalse(any(j["modified"] == "all_branches" for j in batch if j["h_cm"] in (-7.5, -5)))
            self.assertIn([], [j["sequence"] for j in batch])

    def test_key_contains_every_outcome_field_and_nothing_else(self):
        base = jobs.exp_A(PANEL[:1], self.plans, CFG)[0]
        changes = {"h_cm": 2.5, "plan_hash": "x", "rrt_seed": 9, "grasp_order": 3, "modified": "m",
                   "scene_hash": "y", "ik": {**base["ik"], "ik_limit": 5}, "kind": "continuity"}
        keys = {jobs.key_of({**base, **{k: v}}) for k, v in changes.items()}
        self.assertEqual(len(keys | {base["key"]}), len(changes) + 1)
        for field in ("ik_seed", "ik_random_seeds", "ik_limit", "ik_branches"):
            self.assertNotEqual(jobs.key_of({**base, "ik": {**base["ik"], field: 99}}), base["key"])
        for field in jobs.META:
            self.assertEqual(jobs.key_of({**base, field: "z"}), base["key"])
        policy = jobs.exp_D([i for i in PANEL if i["L"]][:1], self.banks, CFG, 10.)[0]
        for field, value in (("policy", "x"), ("base_cpu_s", 11.), ("multiples", [1]), ("schedule", "x"),
                             ("plans", policy["plans"][:1])):
            self.assertNotEqual(jobs.key_of({**policy, field: value}), policy["key"])

    def test_policies_of_a_query_stay_adjacent(self):
        part = [i for i in PANEL if i["L"]][:20]
        order = [(j["scene_hash"], j["h_cm"]) for j in jobs.exp_D(part, self.banks, CFG, 10.)]
        self.assertTrue(all(len(set(order[i:i + 5])) == 1 for i in range(0, len(order), 5)))

    def test_pilot_refuses_evaluation_roots(self):
        with self.assertRaises(ValueError):
            jobs.pilot(PANEL[:1], self.banks, CFG)


def stored(item, plan, /, **changes):
    """A P3 main-log row that matches the default job at nominal height."""
    pins, pose = CFG["pins"], [0.0, 0.0]
    row = {"scene_hash": item["scene_hash"], "root_id": item["root_id"], "root_sha256": item["root_sha256"],
           "placement_cm": [0.0, 0.0], "pose_m": pose, "seed": 0, "ik_seed": 7, "ik": {}, "ik_params": None,
           "ik_hook": "source_default", "sequence": plan, "outcome": "X_FAIL", "job_key": "k",
           "start": {"outcome": "VERIFIED"}, "cpu_s": 3.0,
           "xy": {"root_id": item["root_id"], "seed": 0, "sequence": plan, "pose": pose,
                  "decision": "REPAIR", "source_commit": pins["teacher_commit"], "x": {"x": 0}, "y": {"y": 1}},
           "provenance": {"git_commit": pins["launch_code"]["main"] + "0" * 33,
                          **{k: pins[k] for k in ("teacher_commit", "v34_commit", "scenes_sha256",
                                                  "decisions_sha256")}}}
    for path, value in changes.items():
        target = row
        *parents, leaf = path.split("__")
        for name in parents:
            target = target[name]
        target[leaf] = value
    return row


class ReuseTests(unittest.TestCase):
    def setUp(self):
        self.item = next(i for i in PANEL if i["L"] == 1)
        self.sequence = [["o00", [0, 0]]]
        self.jobs = jobs.exp_A([self.item], {self.item["scene_hash"]: self.sequence}, CFG)

    def reuse(self, row, log="main"):
        batch, inputs = copy.deepcopy(self.jobs), jobs.stored_inputs(row, log, CFG)
        index = {} if inputs is None else {inputs: row}
        return jobs.apply_reuse(batch, [self.item], {log: index}), batch

    def test_exact_match_is_reused_with_cost_and_origin(self):
        rows, batch = self.reuse(stored(self.item, self.sequence))
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["cpu_s"], rows[0]["reused_from"]), (3.0, {"log": "main", "key": "k"}))
        self.assertEqual(sum("reuse" in j for j in batch), 1)
        self.assertEqual(rows[0]["key"], next(j["key"] for j in batch if "reuse" in j))

    def test_any_differing_input_blocks_reuse(self):
        other = [["o00", [0, 1]]]
        for change in ({"root_sha256": "z"}, {"seed": 1}, {"xy__seed": 5}, {"ik_seed": 11},
                       {"ik": {"ik_limit": 16}}, {"xy__sequence": other}, {"sequence": other},
                       {"placement_cm": [2.5, 0.0]}, {"pose_m": [0.0, 0.025]},
                       {"provenance__git_commit": "abc"}, {"provenance__teacher_commit": "abc"},
                       {"provenance__decisions_sha256": "abc"}, {"outcome": "UNKNOWN"},
                       {"start": {"outcome": "INVALID_START"}}, {"ik_hook": "vheight.ik"},
                       {"xy__x": {"x": None}}):
            self.assertEqual(self.reuse(stored(self.item, self.sequence, **change))[0], [], change)

    def test_reuse_needs_parity_with_the_same_evaluator_and_teacher(self):
        files, teacher = config.evaluator_files(), {"t": "1"}
        good = {"passed": True, "evaluator_files": files, "teacher_files": teacher}
        jobs.check_reuse(good, files, teacher)
        for report, current, source in (
                (None, files, teacher), ({**good, "passed": False}, files, teacher),
                (good, {**files, "ik.py": "x"}, teacher), (good, files, {"t": "2"}),
                ({**good, "evaluator_files": {}}, files, teacher)):
            with self.assertRaises(ValueError):
                jobs.check_reuse(report, current, source)
        self.assertEqual(files, jobs.IK_LAUNCH)
        self.assertEqual(sum(jobs.LAUNCH_EVALUATOR["main"][k] != v for k, v in files.items()), 3)


class CrossoverTests(unittest.TestCase):
    def rows(self, item, table, drop=0):
        """table: {plan index: (successes at -12.5, 0, 12.5)}"""
        out, plans = [], bank_of(item)["plans"]
        for index, hits in table.items():
            for h, n in zip((-12.5, 0.0, 12.5), hits):
                for k, (seed, rrt) in enumerate(CFG["experiment_C"]["seed_pairs"]):
                    out.append({**jobs.trial("C", item, plans[index], h,
                                             config.ik_params(CFG, "default", seed), rrt, "default"),
                                "outcome": config.CF if k < n else "VERIFIED_WITH_CONTACT"})
        return out[drop:]

    def test_crossover_control_and_missing_cells(self):
        items = [i for i in PANEL if i["tier"] == A1 and i["L"] == 3][:4]
        rows = (self.rows(items[0], {0: (3, 1, 0), 1: (0, 2, 3), 2: (2, 2, 1)})
                + self.rows(items[1], {0: (3, 3, 3)})
                + self.rows(items[2], {0: (3, 0, 0), 1: (0, 0, 3)}, drop=1)   # a missing cell
                + self.rows(items[3], {0: (2, 0, 1), 1: (2, 0, 2)}))          # no crossing
        banks = {i["scene_hash"]: bank_of(i) for i in items}
        confirm, replay, detail = jobs.exp_confirm(rows, PANEL, banks, CFG)
        self.assertEqual([(f["scene_hash"], f["contrast"], f["strict"]) for f in detail["crossovers"]],
                         [(items[0]["scene_hash"], 6, True)])
        self.assertEqual(detail["controls"][0]["scene_hash"], items[1]["scene_hash"])
        self.assertEqual((len(confirm), len(replay)), (12, 9))
        self.assertEqual({(j["ik"]["ik_seed"], j["rrt_seed"], j["ik"]["ik_limit"]) for j in confirm},
                         {(23, 3, 16), (29, 4, 16)})
        self.assertEqual({j["kind"] for j in replay}, {"continuity"})


if __name__ == "__main__":
    unittest.main()
