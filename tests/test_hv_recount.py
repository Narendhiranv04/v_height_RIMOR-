"""HV-1 recount: reason parsing, censoring, reconciliation and report checks on synthetic rows (no MuJoCo)."""

import json
from pathlib import Path
import re
import tempfile
import unittest

from vheight.hv import recount as R

ROOT = Path(__file__).resolve().parents[1]
MERGED = "grasp pose [0.27 0.2  0.62] is out of reach (or the arm would hit the structure there)"
SLAB = "the arm / hand would hit the arm_ceiling near [ 0.3 -0.1  0.6]"


def query(obj, reasons, ok=True, status=None):
    planned = "" in reasons
    return {"object": obj, "dest": [1, 2], "ok": ok and planned, "tried": len(reasons),
            "status": status or ("VERIFIED" if ok and planned else "no feasible side grasp"),
            "raw_grasp_reasons": {str(i): r for i, r in enumerate(reasons)},
            **({"grasp_id": len(reasons) - 1, "azimuth": 180.0} if planned else {})}


def event(*pairs, **fields):
    return {"physics_steps": 5, "groups": {"robot_shelf": {"max_penetration_mm": 0., "pairs": [
        {"geoms": list(p), "max_penetration_mm": .5} for p in pairs]}}, **fields}


def raw_row(scene, h, length, x_steps, y_step, connector=None, contacts=()):
    x_ok = len(x_steps) == length and all(s["ok"] for s in x_steps)
    if x_ok and connector is None:
        connector = {"ok": True, "failure": None, "waypoints": 2}
    x_bit = int(x_ok and connector["ok"])
    y_bit = int(y_step["ok"])
    outcome = ("X_FAIL" if not x_bit else "Y_FAIL" if not y_bit else R.VC if contacts else R.CF)
    events = [event(grasp_id=s["grasp_id"]) for s in x_steps if "grasp_id" in s]
    if x_ok and connector["failure"] != "CONNECTOR_NO_PLAN":
        events.append(event(operation="connector"))
    return {"job_key": f"{scene}|{h}", "scene_hash": scene, "tier": R.A1, "decision": "REPAIR" if length else "NOOP",
            "seq": [[1, 1]] * length, "placement_cm": [0.0, h], "outcome": outcome, "cpu_s": 1., "wall_s": 1.,
            "start": {"outcome": "VERIFIED"}, "provenance": {"code_sha256": "c", "git_commit": "g"}, "part": "A",
            "max_penetration_mm": 0., "xy": {"cpu_s": 1., "x": {
                "x": x_bit, "phase": None, "status": "VERIFIED", "steps": x_steps, "contact_audit": events,
                "connector": connector if x_ok else None, "wall_s": .5, "witnesses": []},
                "y": {"y": y_bit, "status": y_step["status"], "steps": [y_step], "wall_s": .5, "witnesses": [],
                      "contact_audit": [event(*contacts, grasp_id=0)] if "grasp_id" in y_step else []}}}


def dataset(rows, cell_keys=None):
    """A Data object holding the synthetic rows, padded with a nominal copy at every missing height."""
    folder = Path(tempfile.mkdtemp())
    slim, scenes = [], {}
    for scene, (length, heights) in rows.items():
        scenes[scene] = length
        for h in R.HEIGHTS:
            slim.append(R.slim_row(raw_row(scene, h, length, *heights.get(h, heights[0.0]))))
    tiers = {s: R.A1 for s in scenes}

    def dump(name, items):
        path = folder / name
        path.write_text("".join(json.dumps(i) + "\n" for i in items))
        return path
    return R.Data(dump("slim", slim), dump("scenes", [{"scene_hash": s, "tier": t} for s, t in tiers.items()]),
                  dump("decisions", [{"scene_hash": s, "decision": "REPAIR" if n else "NOOP", "seq": [[1, 1]] * n}
                                     for s, n in scenes.items()]),
                  dump("manifest", [{"scene_hash": s, "cell_key": (cell_keys or {}).get(s, s), "layout_hash": s,
                                     "leak_cell_in_v34_train": s == "a", "leak_layout_in_v34_train": False}
                                    for s in scenes]))


GOOD = query("t0", ["", ])
BAD = query("t0", [MERGED] * 20 + [SLAB] * 12)
STEP = query("o00", [SLAB, ""])


class Reasons(unittest.TestCase):
    def test_every_raise_site(self):
        cases = {
            "": "FEASIBLE", MERGED: "NO_IK_CANDIDATE", "out of reach at [0.1 0.2 0.3]": "CHAIN_REACH",
            "IK jumps branch near [0.1 0.2 0.3]": "CHAIN_JUMP", SLAB: "HIT_STRUCTURE",
            "the arm / hand would hit the itself near [0. 0. 0.]": "HIT_SELF",
            "the arm / hand would hit o01, o01 near [ 0.303 -0.111  0.615]": "HIT_OBJECT",
            "the hand (closing axis -90 deg) would overlap a neighbour at the goal": "OVERLAP_GOAL",
            "the hand (closing axis -90 deg) would overlap a neighbour at the start": "OVERLAP_START",
            "no sideways route for o01 to cell (1, 2, 0): other objects block it": "CARRY_RRT_CAP",
            "goal cell (1, 2, 0) is occupied by o03": "GOAL_OCCUPIED",
            "free move: RRT-Connect found no joint-space route": "FREE_RRT_CAP",
            "free move: RRT-Connect: start configuration is in collision": "FREE_START_HIT",
            "free move: RRT-Connect: goal configuration is in collision": "FREE_GOAL_HIT",
            "something new": "OTHER",
        }
        for text, kind in cases.items():
            self.assertEqual(R.parse_reason(text)[0], kind, text)

    def test_structure_names(self):
        text = "the arm / hand would hit the floor_board, arm_ceiling near [0. 0. 0.]"
        self.assertEqual(R.parse_reason(text), ("HIT_STRUCTURE", ("arm_ceiling", "floor_board")))
        self.assertEqual(R.parse_reason("the arm / hand would hit o01, o02, o")[0], "OTHER")  # cut inside a name

    def test_tried_must_match_reasons(self):
        with self.assertRaises(ValueError):
            R.slim_step("x", 0, {**STEP, "tried": 5})


class Rows(unittest.TestCase):
    def test_censoring_and_first_action(self):
        row = R.slim_row(raw_row("s", 0.0, 2, [BAD], GOOD))
        self.assertEqual(R.action(row, "x", 0), (False, False))
        self.assertIsNone(R.action(row, "x", 1))
        self.assertEqual(R.first_action(row), (False, False))
        self.assertEqual(R.action(row, "y", 0), (True, True))       # Y runs although X failed
        direct = R.slim_row(raw_row("s", 0.0, 0, [], GOOD, contacts=[("ceiling", "left_finger_pad_2")]))
        self.assertEqual(R.first_action(direct), (True, False))

    def test_digest_ignores_timing_and_ik(self):
        a = {"x": {"wall_s": 1, "steps": [1]}, "cpu_s": 2}
        b = {"x": {"wall_s": 9, "steps": [1]}, "cpu_s": 3, "ik": {"ik_seed": 7}}
        self.assertEqual(R.stable_digest(a), R.stable_digest(b))
        self.assertNotEqual(R.stable_digest(a), R.stable_digest({"x": {"steps": [2]}}))

    def test_paired(self):
        out = R.paired([1, 1, 0, 0, 0], [1, 0, 1, 1, 0])
        self.assertEqual([out[k] for k in ("both", "only_lower", "only_higher", "neither")], [1, 1, 2, 1])
        self.assertEqual(out["diff_pp"], 20.0)
        self.assertLessEqual(out["ci_low"], 20.0)
        self.assertEqual(R.paired([1, 0], [1, 0])["ci_high"], 0.0)

    def test_part_class(self):
        self.assertEqual([R.part_class(n) for n in ("o01_g", "t0", "left_finger_pad_2", "geom:50", "ceiling")],
                         ["object", "object", "finger pad", "other hand/arm geom", "ceiling"])


class Tables(unittest.TestCase):
    def setUp(self):
        self.data = dataset({
            "a": (0, {0.0: ([], GOOD), -7.5: ([], BAD)}),
            "b": (2, {0.0: ([STEP, STEP], GOOD), -7.5: ([STEP, BAD], GOOD), 12.5: ([BAD], BAD)}),
            "c": (1, {0.0: ([STEP], GOOD), -12.5: (
                [STEP], GOOD, {"ok": False, "failure": "CONNECTOR_NO_PLAN",
                               "reason": "free move: RRT-Connect found no joint-space route"})}),
        }, {"b": "same", "c": "same"})

    def test_counts_reconcile(self):
        rows = {(r["subset"], r["h_cm"]): r for r in R.counts_table(self.data) if r["tier"] == "A1"}
        self.assertEqual((rows["all", 0.0]["executed"], rows["all", 0.0]["cf"]), (3, 3))
        self.assertEqual((rows["all", -7.5]["x_fail"], rows["all", -7.5]["y_fail"]), (1, 1))
        self.assertEqual(rows["cell-clean", 0.0]["scenes"], 2)

    def test_stages_reconcile(self):
        rows = {(r["h_cm"], r["stage"]): r for r in R.stage_table(self.data) if r["tier"] == "A1"}
        self.assertEqual((rows[12.5, "X relocation 2"]["required"], rows[12.5, "X relocation 2"]["censored"]), (1, 1))
        self.assertEqual(rows[-7.5, "X connector"]["censored"], 1)
        self.assertEqual(rows[-12.5, "X connector"]["rrt_cap"], 1)
        self.assertEqual(rows[12.5, "Y target"]["attempted"], 3)

    def test_lost_scenes(self):
        stages, fates = R.lost_tables(self.data)
        self.assertEqual({(r["L"], r["failed_stages"]) for r in stages}, {(0, "Y target"), (2, "X relocation 2")})
        self.assertEqual({r["prefix"] for r in fates}, {"same start", "same grasp history"})
        total = next(r for r in R.lost_summary(fates) if (r["tier"], r["failed_stage"]) == ("A1", "all"))
        self.assertEqual(total["failed_queries"], 2)

    def test_merged_and_branches(self):
        row = next(r for r in R.merged_table(self.data) if (r["tier"], r["h_cm"], r["query"]) == ("A1", -7.5, "failed"))
        self.assertEqual((row["queries"], row["merged"], row["merged_near_top"], row["slab_grasps"]), (2, 40, 8, 24))
        ready = {r["start"]: r for r in R.branch_table(self.data) if (r["tier"], r["h_cm"]) == ("A1", -7.5)}
        self.assertEqual((ready["ready"]["failed_queries"], ready["chained"]["failed_queries"]), (1, 1))

    def test_later_actions_need_equal_prefix(self):
        rows = {(r["low_h"], r["high_h"], r["stage"]): r for r in R.later_actions(self.data) if r["tier"] == "A1"}
        self.assertEqual(rows[-7.5, -5.0, "X relocation 2"]["only_high"], 1)
        self.assertEqual(rows[-12.5, 12.5, "X relocation 2"]["reached_at_both"], 0)
        self.assertEqual(rows[-12.5, 0.0, "X connector"]["only_high"], 1)

    def test_one_scene_per_layout(self):
        self.assertEqual(len(self.data.scenes(R.A1, subset="one-per-layout")), 2)

    def test_incomplete_rows_are_refused(self):
        with self.assertRaises(ValueError):
            R.stage_line(R.A1, 0.0, "Y target", 1, [R.slim_step("y", 0, query("t0", [MERGED] * 5))])


class Provenance(unittest.TestCase):
    def test_package_hash_matches_the_runner(self):
        from vheight.p3.sweep import code_hash
        self.assertEqual(R.package_hash(ROOT / "src" / "vheight"), code_hash())

    def test_listing(self):
        folder = Path(tempfile.mkdtemp())
        for name in ("a", "b", "x"):
            (folder / name).write_text(name)
        good = R.file_sha(folder / "a")
        self.assertEqual(R.compare_listing(folder, {"a": good, "b": good, "c": good}), (["a"], ["b"], ["c"], ["x"]))


class Report(unittest.TestCase):
    report = ROOT / "docs" / "reports" / "HV1_p3_recount.md"
    tables = ROOT / "experiments" / "hv" / "recount" / "tables"

    def test_public_safe(self):
        text = self.report.read_text()
        for pattern in (r"3ds66-", r"/home/", r"\b\d{1,3}(\.\d{1,3}){3}\b", r"~/"):
            self.assertIsNone(re.search(pattern, text), pattern)

    def test_blocks_match_tables(self):
        if not self.tables.is_dir():
            self.skipTest("local tables are not present")
        text = self.report.read_text()
        self.assertEqual(R.check(self.tables, text), [])
        self.assertIn("counts", R.check(self.tables, text.replace("| A1 | -12.5 | 402 | 123 |", "| A1 | -12.5 | 402 | 124 |")))


if __name__ == "__main__":
    unittest.main()
