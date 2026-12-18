"""P2 figure pipeline tests.  Synthetic records live only in temp dirs; nothing is written to experiments/."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

try:
    import matplotlib  # noqa: F401
    HAVE_MPL = True
except ImportError:
    HAVE_MPL = False

from vheight.p2 import figures_core as fc
from vheight.p2.protocol import POSES

ROOT = "synthetic-root-0000"
CANDS = {"c-noop": [], "c-one": [["o00", [3, 0]]], "c-two": [["o00", [3, 0]], ["o01", [5, 5]]]}


def step(obj, dest, ok, gid=1, reasons=None):
    return {"object": obj, "dest": list(dest), "grasp_id": gid, "ok": ok, "raw_grasp_reasons": reasons or {}}


def grasps(n_feasible):
    reasons = ["grasp pose [0 0 0] is out of reach (or the arm would hit the structure there)",
               "the arm / hand would hit o00, o00 near [0 0 0]",
               "the hand (closing axis 90 deg) would overlap a neighbour at the goal"]
    return [{"azimuth": 22.5 * (i % 16), "height": "middle" if i < 16 else "top", "grasp_id": i,
             "feasible": i < n_feasible, "reason": "" if i < n_feasible else reasons[i % 3]} for i in range(32)]


def make_row(pose, seed, test, outcome, candidate=None, **extra):
    row = {"root_id": ROOT, "stratum": "1", "pose": list(pose), "seed": seed, "test": test, "candidate": candidate,
           "outcome": outcome, "wall_s": 10.0, "witnesses": []}
    if outcome == "VERIFIED" and test != fc.T0:
        row["assurance"] = "VERIFIED_CONTACT_FREE" if (pose[0] + seed) != 0.1 else "VERIFIED_WITH_CONTACT"
    row.update(extra)
    return row


def synthetic_rows(seeds=(0,)):
    rows = []
    for i, pose in enumerate(POSES):
        for seed in seeds:
            rows.append(make_row(pose, seed, fc.T0, "VERIFIED"))
            rows.append(make_row(pose, seed, fc.T1, "VERIFIED", all_grasps=grasps(5),
                                 steps=[step("t0", (2, 2), True)], sequence=[]))
            rows.append(make_row(pose, seed, fc.T3, "UNKNOWN", all_grasps=grasps(0), failed_step="target",
                                 steps=[step("t0", (2, 2), False, None, {str(k): g["reason"] for k, g in enumerate(grasps(0))})],
                                 sequence=[], reason="no feasible side grasp"))
            t4 = "VERIFIED" if i % 3 else "UNKNOWN"
            rows.append(make_row(pose, seed, fc.T4, t4, verified_K=1 if t4 == "VERIFIED" else None,
                                 executed_K_upper_bound=1 if t4 == "VERIFIED" else None,
                                 labels={"B": [{"role": "minimal", "y": 1, "assurance": "VERIFIED_CONTACT_FREE"}]}))
            for j, (cid, seq) in enumerate(CANDS.items()):
                ok = (i + j + seed) % 2 == 0 and cid != "c-noop"
                if ok:
                    row = make_row(pose, seed, fc.T5, "VERIFIED", cid, sequence=seq,
                                   steps=[step(o, c, True) for o, c in seq] + [step("t0", (2, 2), True)])
                elif cid == "c-two" and i == 4:
                    row = make_row(pose, seed, fc.T5, "DOMAIN_EXHAUSTED", cid, sequence=seq, failed_step=0,
                                   steps=[step("o00", (3, 0), False, None,
                                               {"0": "the hand (closing axis 90 deg) would overlap a neighbour at the goal"})])
                else:
                    row = make_row(pose, seed, fc.T5, "UNKNOWN", cid, sequence=seq, failed_step=0 if seq else "target",
                                   steps=[step("o00" if seq else "t0", (3, 0), False, None,
                                               {"0": "grasp pose [0 0 0] is out of reach (or the arm would hit the structure there)"})])
                rows.append(row)
    return rows


def write_records(directory, rows):
    directory.mkdir(parents=True, exist_ok=True)
    for i, pose in enumerate(POSES):
        for seed in sorted({r["seed"] for r in rows}):
            part = [r for r in rows if tuple(r["pose"]) == pose and r["seed"] == seed]
            (directory / f"K1_pose{i}_seed{seed}.jsonl").write_text("\n".join(json.dumps(r) for r in part) + "\n")
    cands = {"1": {"candidates": [{"candidate": c, "roles": ["no_op"] if not s else [], "sequence": s} for c, s in CANDS.items()]}}
    (directory / "candidates.json").write_text(json.dumps(cands))


def write_rimor(directory):
    directory.mkdir(parents=True, exist_ok=True)
    runs = []
    for i, pose in enumerate(POSES):
        for seed in (0, 1):
            ok = (i + seed) % 3 != 0
            runs.append({"root_id": ROOT, "label": "K1-a", "decision": "REPAIR", "sequence": CANDS["c-one"], "pose": list(pose),
                         "seed": seed, "test": "T6_rimor_xy", "outcome": "VERIFIED" if ok else "UNKNOWN",
                         "xy_status": "SUCCESS" if ok else "FAIL_X", "assurance": "VERIFIED_CONTACT_FREE" if ok else None,
                         "wall_s": 30.0, "x": {"x": int(ok), "phase": None if ok else "connector"}, "y": {"y": 1}})
    (directory / "runs.jsonl").write_text("\n".join(json.dumps(r) for r in runs) + "\n")
    (directory / "view3d_sha256.json").write_text(json.dumps({"K1-a": "ab" * 32, "K1-b": "cd" * 32}))


class StatusStyleTests(unittest.TestCase):
    def test_unknown_is_never_red_or_purple(self):
        hue, sat = fc.hue_sat(fc.STYLES["UNKNOWN"].color)
        self.assertLess(sat, 0.05)                      # neutral gray: no red/purple hue possible
        self.assertTrue(fc.STYLES["UNKNOWN"].hatch)
        for other in ("CERTIFIED_INFEASIBLE", "DOMAIN_EXHAUSTED", "INVALID_START", "VERIFIED_CF", "VERIFIED_C"):
            self.assertNotEqual(fc.STYLES["UNKNOWN"].color, fc.STYLES[other].color)
            self.assertNotEqual(fc.STYLES["UNKNOWN"].hatch, fc.STYLES[other].hatch)
        red_h, _ = fc.hue_sat(fc.STYLES["CERTIFIED_INFEASIBLE"].color)
        purple_h, _ = fc.hue_sat(fc.STYLES["DOMAIN_EXHAUSTED"].color)
        self.assertTrue(red_h < 0.05 or red_h > 0.95)
        self.assertTrue(0.7 < purple_h < 0.8)
        self.assertEqual(fc.STYLES["NOT_RUN"].color, "#ffffff")

    def test_status_mapping_is_conservative(self):
        legacy = {"outcome": "UNKNOWN", "legacy_kind": "CERTIFIED"}
        self.assertEqual(fc.row_status(legacy), "UNKNOWN")
        self.assertEqual(fc.row_status({"outcome": "SOMETHING_NEW"}), "UNKNOWN")
        self.assertEqual(fc.row_status({"outcome": "VERIFIED", "assurance": "VERIFIED_CONTACT_FREE"}), "VERIFIED_CF")
        self.assertEqual(fc.row_status({"outcome": "VERIFIED", "assurance": "VERIFIED_WITH_CONTACT"}), "VERIFIED_C")
        self.assertEqual(fc.cell_status([]), "NOT_RUN")
        self.assertEqual(fc.cell_status([legacy, {"outcome": "DOMAIN_EXHAUSTED"}]), "UNKNOWN")
        self.assertEqual(fc.cell_status([{"outcome": "DOMAIN_EXHAUSTED"}] * 2), "DOMAIN_EXHAUSTED")
        both = [{"outcome": "VERIFIED", "assurance": "VERIFIED_CONTACT_FREE"},
                {"outcome": "VERIFIED", "assurance": "VERIFIED_WITH_CONTACT"}]
        self.assertEqual(fc.cell_status(both), "VERIFIED_C")
        # P2-V1b: a union over alternative plans is contact-free if ANY verified row is contact-free
        self.assertEqual(fc.cell_status(both, prefer_cf=True), "VERIFIED_CF")
        contact_only = [{"outcome": "VERIFIED", "assurance": "VERIFIED_WITH_CONTACT"}, {"outcome": "UNKNOWN"}]
        self.assertEqual(fc.cell_status(contact_only, prefer_cf=True), "VERIFIED_C")
        self.assertEqual(fc.cell_status([{"outcome": "UNKNOWN"}], prefer_cf=True), "UNKNOWN")

    def test_reason_classes(self):
        self.assertEqual(fc.reason_class("grasp pose [1 2 3] is out of reach (or the arm would hit the structure ther"), "IK_OUT_OF_REACH")
        self.assertEqual(fc.reason_class("the arm / hand would hit o00, o00 near [0 0 0]"), "ARM_HIT_OBJECT")
        self.assertEqual(fc.reason_class("the hand (closing axis 90 deg) would overlap a neighbour at the start"), "CARRY_OVERLAP")
        self.assertEqual(fc.reason_class("free move: RRT-Connect found no joint-space route"), "TRANSIT_RRT")
        self.assertEqual(fc.reason_class("", True), "FEASIBLE")
        self.assertEqual(fc.hit_objects("the arm / hand would hit o01, o03, o01 near"), ["o01", "o03"])

    def test_thermal_guard(self):
        temps = iter([85., 83., 79.])
        slept = []
        self.assertEqual(fc.cool_down(read=lambda: next(temps), sleep=slept.append, poll=1.), 79.)
        self.assertEqual(len(slept), 2)
        with self.assertRaises(RuntimeError):
            fc.cool_down(read=lambda: 90., sleep=lambda s: None, poll=10., max_wait=20.)

    def test_no_mujoco(self):
        import vheight.p2.figures  # noqa: F401
        self.assertNotIn("mujoco", sys.modules)


@unittest.skipUnless(HAVE_MPL, "matplotlib not installed")
class FigureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from vheight.p2 import figures
        cls.F = figures
        cls.tmp = tempfile.TemporaryDirectory()
        base = Path(cls.tmp.name)
        cls.rec_dir, cls.rimor_dir, cls.out = base / "smoke", base / "rimor", base / "figs"
        write_records(cls.rec_dir, synthetic_rows((0, 1, 2)))
        write_rimor(cls.rimor_dir)
        cls.rec = fc.load_records(cls.rec_dir, {ROOT: "K1-a"})

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_k_label_is_upper_bound(self):
        self.assertEqual(self.F.k_label(2), "≤2")
        self.assertEqual(self.F.k_label(0), "≤0")
        self.assertEqual(self.F.k_label(None), "UNK")
        k, kind = self.F.best_found(self.rec, ROOT, (0., 0.))
        self.assertIsNotNone(k)
        self.assertLessEqual(k, 1)
        # an UNKNOWN-only pose has no bound and is never reported as a number
        unk = [r for r in self.rec.rows if r["test"] != fc.T0]
        for r in unk:
            if tuple(r["pose"]) == (-0.1, -0.1):
                r["outcome"] = "UNKNOWN"
        self.assertEqual(self.F.best_found(self.rec, ROOT, (-0.1, -0.1))[0], None)

    def test_failure_modes(self):
        rows = {(r["test"], r.get("candidate")): r for r in synthetic_rows() if tuple(r["pose"]) == (-0.1, -0.1)}
        self.assertEqual(self.F.row_failure(rows[(fc.T3, None)])["category"], "collision")
        self.assertEqual(self.F.row_failure(rows[(fc.T3, None)])["phase"], "target")
        self.assertEqual(self.F.row_failure(rows[(fc.T5, "c-one")])["category"], "unreachable IK")
        self.assertIsNone(self.F.row_failure(rows[(fc.T1, None)]))

    def test_each_figure_runs_and_index_is_offline(self):
        out = self.out
        banner = fc.FIXTURE_BANNER
        reg = self.F.run_all(self.rec, out, self.rimor_dir, banner)
        ids = {r["id"] for r in reg}
        self.assertTrue({"V03", "V04", "V05", "V06", "V07", "V08", "V09"} <= ids)
        for entry in reg:
            for kind in ("png", "svg"):
                self.assertTrue((out / entry["files"][kind]).stat().st_size > 1000, entry["title"])
        from vheight.p2.figures_html import write_index
        rim = self.F.load_rimor(self.rimor_dir)
        write_index(self.rec, rim, out, reg, banner, self.F.sequence_cards(self.rec), self.rec_dir, self.rimor_dir, {})
        html = (out / "index.html").read_text()
        self.assertIn(banner, html)
        self.assertNotIn("http://", html)
        self.assertNotIn("https://", html)
        self.assertIn('id="root"', html)
        self.assertIn('id="pose"', html)
        self.assertTrue((out / "V06_sequence_cards.csv").is_file())
        self.assertTrue((out / "V08_rimor_vs_teacher.csv").is_file())
        prov = json.loads((out / "provenance.json").read_text())
        self.assertEqual(prov["records_combined_sha256"], self.rec.combined_hash)

    def test_v08_without_rimor_is_marked_not_available(self):
        with tempfile.TemporaryDirectory() as d:
            reg = self.F.run_all(self.rec, Path(d), None, None)
            v08 = [r for r in reg if r["id"] == "V08"]
            self.assertEqual(len(v08), 1)
            self.assertEqual(v08[0]["files"], {})

    def test_gate_values_are_used(self):
        pairs = self.F.jaccard_pairs(self.rec)
        self.assertEqual(len(pairs), 36)
        self.assertTrue(all(0. <= p["jaccard"] <= 1. for p in pairs))
        self.assertTrue(any(p["gate_eligible"] for p in pairs))   # three seeds present in this synthetic set


def write_inputs(directory):
    """Frozen-inputs stand-in: manifest order gives labels; NONE root is ABSTAIN with no execution rows."""
    directory.mkdir(parents=True, exist_ok=True)
    manifest = {"pilot": {"1": [{"root_id": ROOT, "rimor_decision": "REPAIR"}],
                          "NONE": [{"root_id": "synthetic-none-0000", "rimor_decision": "ABSTAIN"}]}}
    (directory / "P2_root_manifest_FROZEN.json").write_text(json.dumps(manifest))
    sealed = [{"root_id": ROOT, "K": "1", "decision": "REPAIR"},
              {"root_id": "synthetic-none-0000", "K": "NONE", "decision": "ABSTAIN"}]
    (directory / "rimor_sealed_pilot.jsonl").write_text("\n".join(json.dumps(r) for r in sealed) + "\n")


@unittest.skipUnless(HAVE_MPL, "matplotlib not installed")
class PilotRenderTests(unittest.TestCase):
    """P2-V1b: provenance, sealed ABSTAIN decisions, V06 selection rule."""

    @classmethod
    def setUpClass(cls):
        from vheight.p2 import figures
        cls.F = figures
        cls.tmp = tempfile.TemporaryDirectory()
        base = Path(cls.tmp.name)
        cls.rec_dir, cls.rimor_dir, cls.inputs = base / "pilot", base / "rimor", base / "inputs"
        write_records(cls.rec_dir, synthetic_rows((0, 1, 2)))
        (cls.rec_dir / "provenance.json").write_text(json.dumps({"commit": "c0ffee" * 6}))
        (cls.rec_dir / "candidates.sha256.json").write_text(json.dumps(fc.sha(cls.rec_dir / "candidates.json")))
        write_rimor(cls.rimor_dir)
        write_inputs(cls.inputs)
        cls.rec = fc.load_records(cls.rec_dir, {ROOT: "K1-a"})

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_provenance_line(self):
        line = self.rec.provenance_line()
        self.assertIn(self.rec.combined_hash[:16], line)
        self.assertIn("candidates.json sha256 " + self.rec.candidates_hash[:16] + " (= pinned)", line)
        self.assertIn("run commit c0ffeec0ffee", line)
        self.assertFalse(fc.is_fixture(self.rec_dir))   # pilot dir never gets the smoke banner

    def test_sealed_labels_and_abstain(self):
        sealed, files = fc.load_sealed(self.inputs)
        self.assertEqual(sealed["synthetic-none-0000"]["label"], "NONE-a")
        self.assertEqual(sealed[ROOT]["label"], "K1-a")
        self.assertEqual(set(files), {"P2_root_manifest_FROZEN.json", "rimor_sealed_pilot.jsonl"})
        rim = self.F.load_rimor(self.rimor_dir, self.inputs)
        dec = self.F.rimor_decisions(rim)
        self.assertEqual(dec["NONE-a"], "ABSTAIN")
        self.assertEqual(self.F.decision_text(dec["NONE-a"]), "ABSTAIN (no execution)")
        self.assertEqual(self.F.decision_text(None), "no exec rows (decision unknown)")
        with tempfile.TemporaryDirectory() as d:
            self.F.fig_v08(self.rec, rim, Path(d))
            self.F.fig_v08_compare(self.rec, rim, Path(d))
            grid = (Path(d) / "V08_rimor_grid.csv").read_text()
            self.assertIn("NONE-a,ABSTAIN", grid)

    def test_v06_selection_rule(self):
        ex = self.F.select_v06_examples(self.rec)
        again = self.F.select_v06_examples(self.rec)
        self.assertEqual(ex, again)                      # deterministic
        by = {e["kind"]: e for e in ex}
        for kind, e in by.items():
            rows_p = self.F.seed_rows(self.rec, e["root"], e["p"], fc.T5, e["candidate"])
            rows_q = self.F.seed_rows(self.rec, e["root"], e["q"], fc.T5, e["candidate"])
            self.assertEqual(len(rows_p), 3)
            if kind.startswith("positive"):
                self.assertTrue(all(r["outcome"] == "VERIFIED" for r in rows_p))
                self.assertTrue(all(r["outcome"] != "VERIFIED" for r in rows_q))
            elif kind == "control":
                self.assertTrue(all(r["outcome"] == "VERIFIED" for r in rows_p + rows_q))
            else:
                self.assertTrue(all(r["outcome"] == "UNKNOWN" for r in rows_p + rows_q))
        self.assertIn("failed_unknown", by)

    def test_v06_selection_requires_all_seeds(self):
        rows = [r for r in synthetic_rows((0, 1, 2))]
        for r in rows:   # seed 1 never verifies a T5 row: no candidate is VERIFIED under every seed at any pose
            if r["test"] == fc.T5 and r["seed"] == 1:
                r["outcome"] = "UNKNOWN"
        with tempfile.TemporaryDirectory() as d:
            write_records(Path(d) / "pilot", rows)
            rec = fc.load_records(Path(d) / "pilot", {ROOT: "K1-a"})
            kinds = {e["kind"] for e in self.F.select_v06_examples(rec)}
        self.assertFalse(any(k.startswith("positive") for k in kinds))


if __name__ == "__main__":
    unittest.main()
