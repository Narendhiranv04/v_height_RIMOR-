"""P3-V1 figure tests.  TEST-ONLY synthetic sweep rows (temp dirs only); no real data, nothing written to experiments/."""

import json
from pathlib import Path
import tempfile
import unittest

try:
    import matplotlib  # noqa: F401
    HAVE_MPL = True
except ImportError:
    HAVE_MPL = False

from vheight.p3 import fig_data as fd

STEPS = fd.STEPS
PLACEMENTS = [(0.0, s) for s in STEPS] + [(s, 0.0) for s in STEPS if s != 0.0]


def synthetic_row(scene, tier, u, h, seed=0, part="A", outcome="VERIFIED_CONTACT_FREE", decision="REPAIR",
                  robust=False, K="1", blocked=None):
    """A minimal sweep row with the fields `fig_data.compact` reads (synthetic, test-only)."""
    row = {"job_key": f"{scene}|{u:+.4f}|{h:+.4f}|{seed}|7", "scene_hash": scene, "tier": tier, "split": "S",
           "K": K, "category": "route", "n_objects": 3, "robust": robust, "part": part, "placement_cm": [u, h],
           "seed": seed, "ik_seed": 7, "decision": decision, "decision_source": "TEST",
           "seq": [[1, 2]] if decision == "REPAIR" else [], "outcome": outcome, "cpu_s": 1.0 + abs(h),
           "wall_s": 1.0, "provenance": {"git_commit": "c0ffee"}}
    if decision == "ABSTAIN":
        return row
    ok_tgt = outcome != "Y_FAIL"
    row["grasps"] = [
        {"phase": "x", "step": 0, "ok": outcome != "X_FAIL", "feasible": int(outcome != "X_FAIL"), "tried": 3,
         "azimuth": 180.0 if outcome != "X_FAIL" else None, "blocked": blocked or {"object_collision": 2}},
        {"phase": "y", "step": "target", "ok": ok_tgt, "feasible": int(ok_tgt), "tried": 2 if ok_tgt else 32,
         "azimuth": 135.0 if ok_tgt else None, "blocked": blocked or {"arm_ceiling": 5, "object_collision": 1}}]
    if outcome == "X_FAIL":
        row["x_fail"] = {"phase": "relocation:0", "step": "0", "reason": "no feasible side grasp",
                         "evidence": "UNKNOWN"}
    if outcome == "Y_FAIL":
        row["y_fail"] = {"phase": "target", "reason": "no feasible side grasp", "evidence": "UNKNOWN"}
    row["xy"] = {"x": {"witnesses": ["a"]}, "y": {"witnesses": ["b"] if ok_tgt else []}}
    return row


def synthetic_sweep():
    """Three scenes: s-good always VERIFIED (robust, 3 seeds); s-low fails below h=-5; s-abs abstains."""
    rows = []
    for u, h in PLACEMENTS:
        rows.append(synthetic_row("s-good", "A0_SEALED_BENCH", u, h, robust=True))
        for seed in (1, 2):
            rows.append(synthetic_row("s-good", "A0_SEALED_BENCH", u, h, seed=seed, part="B", robust=True))
        rows.append(synthetic_row("s-low", "A0_SEALED_BENCH", u, h,
                                  outcome="Y_FAIL" if h < -5 else "VERIFIED_CONTACT_FREE"))
        rows.append(synthetic_row("s-abs", "B_V34_TRAIN_VAL", u, h, outcome="ABSTAIN", decision="ABSTAIN"))
    return rows


class DataTests(unittest.TestCase):
    def setUp(self):
        self.rows = [fd.compact(r) for r in synthetic_sweep()]

    def test_compact_and_fail_class(self):
        r = fd.compact(synthetic_row("x", "A0_SEALED_BENCH", 0.0, -12.5, outcome="Y_FAIL"))
        self.assertEqual(r["fcls"], "Y: no grasp · shelf board (ceiling/floor)")
        r = fd.compact(synthetic_row("x", "A0_SEALED_BENCH", 0.0, 0.0, outcome="X_FAIL",
                                     blocked={"grasp_pose_unreachable": 3, "arm_ceiling": 3}))
        self.assertEqual(r["fcls"], "X: no grasp · shelf board (ceiling/floor)")   # tie -> GROUP_ORDER
        self.assertEqual(r["xstep"], "0")
        self.assertIsNone(fd.compact(synthetic_row("x", "A0_SEALED_BENCH", 0, 0))["fcls"])

    def test_rate_excludes_abstain_and_never_pools_tiers(self):
        rates = fd.axis_rates(self.rows, "h")
        self.assertEqual(rates[("A0_SEALED_BENCH", -12.5)]["k"], 1)
        self.assertEqual(rates[("A0_SEALED_BENCH", -12.5)]["n"], 2)
        self.assertEqual(rates[("A0_SEALED_BENCH", 0.0)]["p"], 1.0)
        self.assertEqual(rates[("B_V34_TRAIN_VAL", 0.0)]["n"], 0)          # ABSTAIN-only tier: no denominator
        allrate = fd.rate([r for r in self.rows if r["part"] == "A" and (r["u"], r["h"]) == (0.0, 0.0)], "all")
        self.assertEqual((allrate["k"], allrate["n"]), (2, 3))

    def test_wilson(self):
        lo, hi = fd.wilson(0, 10)
        self.assertEqual(lo, 0.0)
        self.assertAlmostEqual(hi, 0.2775, places=3)
        lo, hi = fd.wilson(5, 10)
        self.assertAlmostEqual(lo, 0.2366, places=3)
        self.assertAlmostEqual(hi, 0.7634, places=3)

    def test_paired_flips_and_differing(self):
        flips = fd.paired_flips(self.rows, "A0_SEALED_BENCH")
        self.assertEqual(flips[(0.0, -12.5)]["s2f"], 1)
        self.assertEqual(flips[(0.0, -5.0)]["s2f"], 0)
        self.assertEqual(flips[(0.0, -12.5)]["n"], 2)
        diff = fd.differing_counts(self.rows)
        self.assertEqual(diff["s-low"], ("A0_SEALED_BENCH", True, 3))
        self.assertEqual(diff["s-good"][2], 0)
        self.assertNotIn("s-abs", diff)

    def test_seed_agreement(self):
        agree = fd.seed_agreement(self.rows)
        self.assertEqual(agree[("A0_SEALED_BENCH", 0.0, -12.5)]["all3"], 1)
        self.assertEqual(agree[("A0_SEALED_BENCH", 0.0, -12.5)]["mixed"], 0)

    def test_selection_is_deterministic(self):
        picks = {p["kind"]: p for p in fd.select_examples(self.rows)}
        self.assertEqual(picks["height_failure"]["scene"], "s-low")
        self.assertIsNone(picks["lateral_failure"]["scene"])
        self.assertEqual(picks["robust_success"]["scene"], "s-good")
        self.assertEqual(fd.select_examples(list(reversed(self.rows)))[0]["scene"], "s-low")

    def test_extract_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            runs = Path(d) / "runs.jsonl"
            runs.write_text("".join(json.dumps(r) + "\n" for r in synthetic_sweep()))
            meta = fd.extract(runs, Path(d) / "data")
            rows, meta2 = fd.load_compact(Path(d) / "data")
            self.assertEqual(meta["rows"], len(rows))
            self.assertEqual(meta2["runs_sha256"], fd.file_sha256(runs))
            self.assertEqual(meta["sweep_git_commits"], {"c0ffee": len(rows)})


@unittest.skipUnless(HAVE_MPL, "matplotlib not installed")
class PlotTests(unittest.TestCase):
    def test_all_figures_render_with_relative_index(self):
        from vheight.p3 import figures
        with tempfile.TemporaryDirectory() as d:
            rows = [fd.compact(r) for r in synthetic_sweep()]
            meta = {"runs_sha256": "0" * 64, "rows": len(rows), "sweep_git_commits": {"c0ffee": len(rows)}}
            ctx = figures.Ctx(rows, meta, Path(d) / "figs", "testcommit", banner="SYNTHETIC TEST FIXTURE")
            items = figures.run_all(ctx)
            self.assertGreaterEqual(len(items), 12)
            html = (Path(d) / "figs" / "index.html").read_text()
            self.assertNotIn(str(d), html)
            for it in items:
                for f in it["files"].values():
                    self.assertTrue((Path(d) / "figs" / f).is_file(), f)
                    self.assertIn(f, html)
            ik = Path(d) / "ik_pass.csv"
            ik.write_text("group,tier,u_cm,h_cm,executed,verified_default,verified_ikB4_only,verified_unstable\n"
                          "IK_LOW,A0_SEALED_BENCH,0.0,-12.5,10,4,1,1\nIK_LOW,ALL,0.0,-12.5,10,4,1,1\n"
                          "IK_NOM,A0_SEALED_BENCH,0.0,0.0,5,5,0,0\n")
            f = figures.fig_ik(ctx, figures.read_ik_table(ik), "ik_pass.csv (synthetic)")
            rows = (Path(d) / "figs" / f["csv"]).read_text().splitlines()
            self.assertEqual(len(rows), 3)          # pooled ALL row not drawn
            self.assertIn("0.5", rows[1])           # union (4 + 1) / 10
            f3 = (Path(d) / "figs" / "F3_cross_map.csv").read_text().splitlines()
            self.assertEqual(len(f3) - 1, 21)   # only the measured cells, no fill


if __name__ == "__main__":
    unittest.main()
