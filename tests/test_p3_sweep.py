"""P3-E1 sweep runner tests. No MuJoCo: the per-job function is replaced by synthetic jobs."""

import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace

from vheight.p3 import sweep
from vheight.p3.decide import collect, compare
from vheight.p3.scenes import TIER_ORDER

SRC = Path(__file__).resolve().parents[1] / "src"


def scenes(n=6):
    out = []
    for i in range(n):
        tier = TIER_ORDER[i % len(TIER_ORDER)]
        out.append({"scene_hash": f"{i:064x}", "root_id": f"r{i}", "root_sha256": "0" * 64,
                    "tier": tier, "tier_rank": TIER_ORDER.index(tier), "split": "TRAIN",
                    "K": "1", "category": "route", "n_objects": 3, "robust": i % 2 == 0,
                    "sealed": None})
    return out


def decisions(rows):
    return {s["scene_hash"]: {"scene_hash": s["scene_hash"], "decision": "REPAIR",
                              "source": "P3E1_PREDICT", "seq": [[1, 5]]} for s in rows}


def args(out, **kw):
    base = dict(out=out, roots=out, workers=3, wall_cap_s=30., ram_floor_gb=0.,
                disk_floor_gb=0., out_cap_gb=100., limit=None, log_every_s=3600.)
    return SimpleNamespace(**{**base, **kw})


def fake_run_job(job, scene, decision, ctx):
    mode = os.environ.get("FAKE_MODE", "ok")
    if mode == "slow":
        time.sleep(float(os.environ.get("FAKE_SLEEP", "0.3")))
    if mode == "hang" and job["placement_cm"] == [0.0, 0.0]:
        time.sleep(60)
    if mode == "crash" and job["placement_cm"] == [0.0, 0.0]:
        os._exit(7)
    return {"outcome": "VERIFIED_CONTACT_FREE", "cpu_s": 0.0}


class PlanTests(unittest.TestCase):
    def test_placements_nominal_first_and_21_unique(self):
        order = sweep.placement_order()
        self.assertEqual(order[0], (0.0, 0.0))
        self.assertEqual(len(order), 21)
        self.assertEqual(len(set(order)), 21)
        self.assertTrue(all(u == 0 or h == 0 for u, h in order))
        self.assertEqual({max(abs(u), abs(h)) for u, h in order} - {0.0}, {
            2.5, 5.0, 7.5, 10.0, 12.5})

    def test_part_a_and_b_counts_and_tier_order(self):
        rows = scenes(12)
        a = sweep.plan_jobs(rows, "A")
        b = sweep.plan_jobs(rows, "B")
        self.assertEqual(sweep.plan_jobs(rows, "AB"), a + b)
        self.assertEqual(len(a), 12 * 21)
        self.assertEqual(len(b), 6 * 2 * 21)
        self.assertEqual({j["seed"] for j in a}, {0})
        self.assertEqual({j["seed"] for j in b}, {1, 2})
        ranks = [next(s for s in rows if s["scene_hash"] == j["scene_hash"])["tier_rank"] for j in a]
        self.assertEqual(ranks, sorted(ranks))
        keys = [sweep.job_key(j["scene_hash"], j["placement_cm"], j["seed"], j["ik_seed"])
                for j in a + b]
        self.assertEqual(len(keys), len(set(keys)))

    def test_job_key_is_stable_under_float_noise(self):
        self.assertEqual(sweep.job_key("h", (0.1 + 0.2 - 0.3, -12.5), 1, 7),
                         sweep.job_key("h", (0.0, -12.5), 1, 7))

    def test_ik_budget_extends_key_only_when_non_default(self):
        base = sweep.job_key("h", (0.0, -10.0), 0, 7)
        self.assertEqual(sweep.job_key("h", (0.0, -10.0), 0, 7, {}), base)
        b4 = {"ik_random_seeds": 63, "ik_limit": 16, "ik_branches": 16}
        key = sweep.job_key("h", (0.0, -10.0), 0, 7, b4)
        self.assertTrue(key.startswith(base + "|"))
        self.assertIn("ik_branches=16,ik_limit=16,ik_random_seeds=63", key)
        job = {"scene_hash": "h", "placement_cm": [0.0, -10.0], "seed": 0, "ik_seed": 7,
               "ik": {**b4, "ik_seed": 99}}
        self.assertEqual(sweep.key_of(job), key)  # the seed lives in ik_seed, not in ik
        self.assertEqual(sweep.ik_budget(job), b4)

    def test_ik_context_passes_seed_and_budget(self):
        context, hook = sweep.ik_context(11, {"ik_random_seeds": 63, "ik_limit": 16,
                                              "ik_branches": 16})
        self.assertEqual(hook, "vheight.ik")
        with context as params:
            self.assertEqual(params, {"ik_seed": 11, "ik_random_seeds": 63, "ik_limit": 16,
                                      "ik_branches": 16})


class OutcomeTests(unittest.TestCase):
    valid = {"outcome": "VERIFIED"}

    def xy(self, x, y, xphase=None, yphase=None, assurance="VERIFIED_CONTACT_FREE"):
        return {"x": {"x": x, "phase": xphase, "status": "s", "outcome": "UNKNOWN"},
                "y": {"y": y, "phase": yphase, "status": "t", "outcome": "UNKNOWN"},
                "assurance": assurance}

    def test_classes(self):
        self.assertEqual(sweep.classify_row({"outcome": "INVALID_START"}, "REPAIR", {})["outcome"],
                         "INVALID_START")
        self.assertEqual(sweep.classify_row(self.valid, "ABSTAIN", {})["outcome"], "ABSTAIN")
        row = sweep.classify_row(self.valid, "REPAIR", self.xy(0, 0, "relocation:0", "target"))
        self.assertEqual(row["outcome"], "X_FAIL")
        self.assertEqual(row["x_fail"]["step"], "0")
        self.assertEqual(sweep.classify_row(self.valid, "REPAIR", self.xy(0, 1, "connector"))
                         ["x_fail"]["phase"], "connector")
        self.assertEqual(sweep.classify_row(self.valid, "REPAIR", self.xy(1, 0, None, "target"))
                         ["outcome"], "Y_FAIL")
        self.assertEqual(sweep.classify_row(self.valid, "REPAIR", self.xy(None, 1))["outcome"],
                         "UNKNOWN")
        self.assertEqual(sweep.classify_row(self.valid, "REPAIR", self.xy(1, None))["outcome"],
                         "UNKNOWN")
        self.assertEqual(sweep.classify_row(self.valid, "NOOP", self.xy(
            1, 1, assurance="VERIFIED_WITH_CONTACT"))["outcome"], "VERIFIED_WITH_CONTACT")

    def test_v34_rule_puts_y_failure_first(self):
        self.assertEqual(sweep.v34_outcome(0, 0), "FAIL_Y")
        self.assertEqual(sweep.v34_outcome(0, 1), "FAIL_X")
        self.assertEqual(sweep.v34_outcome(1, 1), "SUCCESS")
        self.assertEqual(sweep.v34_outcome(None, 1), "UNKNOWN")

    def test_reason_classes(self):
        cases = {
            "": "feasible",
            "grasp pose [0.1 0.2 0.3] is out of reach (or the arm would hit the structure there)":
                "grasp_pose_unreachable",
            "the hand (closing axis -68 deg) would overlap a neighbour at the goal": "neighbour_overlap",
            "the arm / hand would hit o01, o02 near [0 0 0]": "object_collision",
            "the arm / hand would hit t0 near [0 0 0]": "object_collision",
            "the arm / hand would hit the floor_board near [0 0 0]": "floor_board",
            "the arm / hand would hit the arm_ceiling near [0 0 0]": "arm_ceiling",
            "the arm / hand would hit the base, floor_board near [0 0 0]": "floor_board",
            "the arm / hand would hit the base near [0 0 0]": "other_static",
            "the arm / hand would hit the itself near [0 0 0]": "self_collision",
            "out of reach at [0 0 0]": "chain_out_of_reach",
            "IK jumps branch near [0 0 0]": "ik_branch_jump",
            "free move: RRT-Connect found no joint-space route": "rrt_no_route",
            "something new": "other",
        }
        for reason, expected in cases.items():
            self.assertEqual(sweep.reason_class(reason), expected, reason)

    def test_grasp_summary(self):
        steps = [{"object": "o1", "dest": [1, 1], "ok": True, "status": "VERIFIED", "grasp_id": 2,
                  "azimuth": 45.0, "raw_grasp_reasons": {
                      "0": "the hand (closing axis -68 deg) would overlap a neighbour at the goal",
                      "1": "out of reach at [0 0 0]", "2": ""}}]
        out = sweep.grasp_summary("x", steps)[0]
        self.assertEqual((out["tried"], out["feasible"], out["azimuth"], out["step"]), (3, 1, 45.0, 0))
        self.assertEqual(out["blocked"], {"chain_out_of_reach": 1, "neighbour_overlap": 1})


class ParityTests(unittest.TestCase):
    def test_parity_ignores_timing_only(self):
        ref = {"root_id": "r", "pose": [0.1, 0.0], "seed": 1, "label": "K1-a", "wall_s": 3,
               "x": {"x": 1, "wall_s": 2, "steps": [{"grasp_id": 3}]}, "outcome": "VERIFIED"}
        row = {"root_id": "r", "pose_m": [0.1, 0.0], "seed": 1, "scene_hash": "h",
               "xy_status": "SUCCESS",
               "xy": {**ref, "label": "other", "wall_s": 9, "x": {**ref["x"], "wall_s": 7}}}
        self.assertTrue(sweep.parity([row], [ref])[0]["exact"])
        row["xy"]["x"] = {"x": 1, "steps": [{"grasp_id": 4}]}
        self.assertEqual(sweep.parity([row], [ref])[0]["differing_fields"], ["x"])


class LogTests(unittest.TestCase):
    def test_append_read_and_partial_tail(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "runs.jsonl"
            sweep.append_line(path, {"job_key": "a", "outcome": "X_FAIL"})
            sweep.append_line(path, {"job_key": "b", "outcome": "ABSTAIN"})
            with path.open("a") as handle:
                handle.write('{"job_key": "c", "outc')
            self.assertEqual(sweep.repair_tail(path), len('{"job_key": "c", "outc'))
            self.assertEqual(set(sweep.read_done(path)), {"a", "b"})
            self.assertEqual(sweep.repair_tail(path), 0)


class DecideTests(unittest.TestCase):
    def test_collect_prefers_sealed_and_checks_reproduction(self):
        rows = scenes(2)
        rows[0]["sealed"] = {"decision": "REPAIR", "seq": [[1, 5]], "root_id": "r0"}
        pred = [{"root_id": "r0", "decision": "REPAIR", "score_p11": .9, "p_noop": .1,
                 "moves": [{"object_index": 1, "destination_cell": 5}], "device": "cuda",
                 "proposals": {}, "n_scored": 1},
                {"root_id": "r1", "decision": "NOOP", "score_p11": None, "p_noop": .9,
                 "moves": [], "device": "cuda", "proposals": {}, "n_scored": 1}]
        table = collect(rows, pred, {"v34_commit": "c72eb1ef"})
        self.assertEqual([t["source"] for t in table], ["SEALED_V34", "P3E1_PREDICT"])
        self.assertEqual(table[0]["reproduced"], True)
        self.assertEqual(table[1]["seq"], [])
        self.assertIsNone(table[1]["reproduced"])
        self.assertEqual(compare(pred, pred)["decision_mismatches"], 0)


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)
        self.rows = scenes(3)
        self.scene_map = {s["scene_hash"]: s for s in self.rows}
        self.decisions = decisions(self.rows)
        self.jobs = sweep.plan_jobs(self.rows, "A")[:12]
        self.original = sweep.run_job
        sweep.run_job = fake_run_job

    def tearDown(self):
        sweep.run_job = self.original
        os.environ.pop("FAKE_MODE", None)
        self.tmp.cleanup()

    def runner(self, **kw):
        return sweep.Runner(args(self.out, **kw), self.jobs, self.scene_map, self.decisions,
                            {"code_sha256": "x"})

    def recorded(self):
        lines = (self.out / "runs.jsonl").read_text().splitlines()
        return [json.loads(line) for line in lines]

    def test_runs_all_then_is_idempotent(self):
        self.assertEqual(self.runner().run(), 0)
        first = self.recorded()
        self.assertEqual(len(first), 12)
        self.assertEqual({r["outcome"] for r in first}, {"VERIFIED_CONTACT_FREE"})
        self.assertEqual(len({r["job_key"] for r in first}), 12)
        self.assertTrue(all(r["decision"] == "REPAIR" and r["tier"] for r in first))
        self.runner().run()
        self.assertEqual(self.recorded(), first)
        self.assertEqual(list((self.out / "pending").iterdir()), [])

    def test_limit_and_resume_complete_the_plan_once(self):
        self.runner(limit=5).run()
        self.assertEqual(len(self.recorded()), 5)
        self.runner().run()
        keys = [r["job_key"] for r in self.recorded()]
        self.assertEqual(len(keys), 12)
        self.assertEqual(len(set(keys)), 12)

    def test_wall_cap_records_unknown_admin_wall(self):
        os.environ["FAKE_MODE"] = "hang"
        self.jobs = self.jobs[:2]
        start = time.monotonic()
        self.runner(wall_cap_s=1.0).run()
        self.assertLess(time.monotonic() - start, 20)
        rows = {tuple(r["placement_cm"]): r for r in self.recorded()}
        self.assertEqual(rows[(0.0, 0.0)]["outcome"], "UNKNOWN")
        self.assertEqual(rows[(0.0, 0.0)]["unknown_reason"], "ADMIN_WALL")
        self.assertEqual(len(rows), 2)

    def test_worker_crash_is_unknown(self):
        os.environ["FAKE_MODE"] = "crash"
        self.jobs = self.jobs[:2]
        self.runner().run()
        rows = {tuple(r["placement_cm"]): r for r in self.recorded()}
        self.assertEqual(rows[(0.0, 0.0)]["unknown_reason"], "WORKER_EXIT:7")

    def test_stop_file_stops_launching(self):
        (self.out / "STOP").write_text("")
        self.runner().run()
        self.assertFalse((self.out / "runs.jsonl").exists())

    def test_done_marker_and_summary_only_when_complete(self):
        self.runner(limit=4).run()
        self.assertFalse((self.out / "DONE").exists())
        self.runner().run()
        summary = json.loads((self.out / "summary.json").read_text())
        self.assertTrue((self.out / "DONE").exists())
        self.assertEqual(summary["jobs"], 12)
        self.assertEqual(summary["outcomes"], {"VERIFIED_CONTACT_FREE": 12})

    def test_busy_pattern_lowers_workers(self):
        r = self.runner(workers=16, busy_pattern="python", busy_workers=8)
        self.assertEqual(r.worker_target(), 8)
        r = self.runner(workers=16, busy_pattern="no-such-process-xyz-123", busy_workers=8)
        self.assertEqual(r.worker_target(), 16)
        self.assertFalse(sweep.busy("vheight.p3.sweep"))  # a runner never counts as busy work
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)",
                                 "marker-xyz-987"])
        try:
            time.sleep(0.3)
            self.assertTrue(sweep.busy("marker-xyz-987"))
        finally:
            proc.kill()
            proc.wait()

    def test_disk_guard_stops_with_code_3(self):
        self.assertEqual(self.runner(disk_floor_gb=1e9).run(), 3)


KILL_SCRIPT = """
import json, os, sys
sys.path.insert(0, {src!r}); sys.path.insert(0, {tests!r})
from vheight.p3 import sweep
import test_p3_sweep as t
sweep.run_job = t.fake_run_job
rows = t.scenes(4)
out = {out!r}
r = sweep.Runner(t.args(out, workers=2), sweep.plan_jobs(rows, "A")[:30],
                 {{s["scene_hash"]: s for s in rows}}, t.decisions(rows), {{}})
sys.exit(r.run())
"""


class KillResumeTests(unittest.TestCase):
    def test_sigterm_mid_run_then_resume_records_each_job_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = KILL_SCRIPT.format(src=str(SRC), tests=str(Path(__file__).parent), out=tmp)
            env = {**os.environ, "FAKE_MODE": "slow", "FAKE_SLEEP": "0.3"}
            proc = subprocess.Popen([sys.executable, "-c", script], env=env,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            log = Path(tmp) / "runs.jsonl"
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline and (not log.exists() or
                                                    len(log.read_text().splitlines()) < 5):
                time.sleep(0.1)
            proc.send_signal(signal.SIGTERM)
            proc.wait(timeout=30)
            partial = len(log.read_text().splitlines())
            self.assertGreaterEqual(partial, 5)
            self.assertLess(partial, 30)
            env["FAKE_SLEEP"] = "0"
            subprocess.run([sys.executable, "-c", script], env=env, check=True, timeout=120,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            keys = [json.loads(line)["job_key"] for line in log.read_text().splitlines()]
            self.assertEqual(len(keys), 30)
            self.assertEqual(len(set(keys)), 30)


if __name__ == "__main__":
    unittest.main()


class EstimateTests(unittest.TestCase):
    def test_fit_and_totals(self):
        from vheight.p3 import estimate as est
        self.assertEqual(est.fit([(1, 2.0), (3, 4.0)]), (1.0, 1.0))
        self.assertEqual(est.fit([(2, 5.0), (2, 7.0)]), (6.0, 0.0))
        self.assertEqual(est.fit([(1, 4.0), (3, 2.0)])[1], 0.0)  # never decreasing in n
        rows = scenes(2)
        dec = {rows[0]["scene_hash"]: {"decision": "REPAIR", "seq": [[1, 2]]},
               rows[1]["scene_hash"]: {"decision": "ABSTAIN", "seq": []}}
        smoke = [{"outcome": "X_FAIL", "seq": [[1, 2]], "placement_cm": [0.0, 0.0],
                  "n_objects": 3, "cpu_s": 10.0, "wall_s": 10.0},
                 {"outcome": "X_FAIL", "seq": [[1, 2]], "placement_cm": [0.0, 12.5],
                  "n_objects": 3, "cpu_s": 20.0, "wall_s": 20.0},
                 {"outcome": "ABSTAIN", "seq": [], "placement_cm": [0.0, 12.5],
                  "n_objects": 3, "cpu_s": 1.0, "wall_s": 1.0}]
        out = est.estimate(rows, dec, smoke, workers=1)
        # scene 0: 1 nominal x 10 + 20 off x 20 s; scene 1: 21 x 1 s (Part A, robust scene 0 also in B)
        self.assertAlmostEqual(out["parts"]["A"]["cpu_h"] * 3600, 10 + 400 + 21)
        self.assertAlmostEqual(out["parts"]["B"]["cpu_h"] * 3600, 2 * (10 + 400))
        self.assertEqual(out["parts"]["A"]["executed"], 21)
        out = est.estimate(rows, dec, smoke, invalid=[[0.0, 12.5]], workers=1)
        self.assertAlmostEqual(out["parts"]["A"]["cpu_h"] * 3600, 10 + 19 * 20 + 1 + 21)
