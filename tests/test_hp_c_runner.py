"""Scheduling, resume, limits and blindness of the launch, with fake jobs. No MuJoCo."""

import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest

from vheight.hp import runner

SECRET = "7.654321"


def scenes(n=12, stratum=lambda k: ("upstream", "random", "random")[k % 3]):
    return [{"root_id": f"r{k}", "stratum": stratum(k), "heights": [.35, .5, .65], "root_sha256": "",
             "n_objects": 4} for k in range(n)]


def quick(item, ctx):
    if item["what"] == "M3" and item["h"] == .5:
        raise RuntimeError("a secret reason")
    solved = item["what"] == "M4"
    print("VERIFIED", SECRET)
    return {"solved": solved, "class": runner.FREE if solved else None, "stop_reason": "budget",
            "incumbents": [{"confirmed_cpu_s": float(SECRET)}] if solved else []}, {"path": [1]} if solved else None


def slow(item, ctx):
    time.sleep(30)


def where(item, ctx):
    return {"solved": False, "class": None, "stop_reason": "budget", "cores": sorted(os.sched_getaffinity(0)),
            "began": time.monotonic()}, None


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name) / "out"
        self.out.mkdir()

    def runner(self, frozen, function=quick, budget=1., **options):
        args = SimpleNamespace(**{**dict(out=self.out, cores=[None, None], cpu_cap_h=1., blind=False, limit=None,
                                         ram_floor_gb=0., disk_floor_gb=0., out_cap_gb=1., wall_extra_s=60.,
                                         log_every_s=60., poll_s=.005), **options})
        units = [[{**j, "key": runner.job_key(j)} for j in u]
                 for u in runner.method_units(frozen, runner.METHODS, budget, 0)][:args.limit]
        return runner.Runner(args, units, {}, lambda item: {"bank_sequences": [[]]}, {"code": "x"}, function)

    def run_it(self, *args, **options):
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            code = self.runner(*args, **options).run()
        return code, text.getvalue()

    def rows(self):
        return runner.read_jsonl(self.out / "rows.jsonl")


class OrderTests(unittest.TestCase):
    def test_every_prefix_is_balanced(self):
        pairs = runner.balanced(runner.pairs_of(scenes(60)))
        self.assertEqual(len(pairs), 180)
        for stop in (45, 90, 135):
            for stratum, share in (("upstream", 1 / 3), ("random", 2 / 3)):
                for third in range(3):
                    n = sum(p["stratum"] == stratum and p["third"] == third for p in pairs[:stop])
                    self.assertLessEqual(abs(n - stop * share / 3), 1.01)

    def test_order_ignores_the_input_order(self):
        self.assertEqual(runner.balanced(runner.pairs_of(scenes())), runner.balanced(runner.pairs_of(scenes()[::-1])))

    def test_methods_rotate(self):
        units = runner.method_units(scenes(60), runner.METHODS, 1., 0)
        firsts = [u[0]["what"] for u in units]
        self.assertTrue(all(sorted(j["what"] for j in u) == list(runner.METHODS) for u in units))
        self.assertTrue(all(25 <= firsts.count(m) <= 65 for m in runner.METHODS))


class RunnerTests(Case):
    def test_one_row_per_solve_and_traces(self):
        code, _ = self.run_it(scenes(3))
        rows = self.rows()
        self.assertEqual((code, len(rows), len({r["key"] for r in rows})), (0, 36, 36))
        self.assertTrue((self.out / "DONE").exists())
        solved = [r for r in rows if r["solved"]]
        self.assertTrue(all((self.out / "traces" / r["trace_file"]).exists() for r in solved))
        self.assertEqual(sum(r["stop_reason"] == "EXCEPTION" for r in rows), 3)
        self.assertEqual(list((self.out / "pending").iterdir()), [])

    def test_resume_without_repeats(self):
        self.run_it(scenes(3), limit=2)
        path = self.out / "rows.jsonl"
        lines = path.read_text().splitlines(keepends=True)
        path.write_text("".join(lines[:5]) + lines[5][:20])             # crash in the middle of a write
        self.run_it(scenes(3))
        keys = [r["key"] for r in self.rows()]
        self.assertEqual((len(keys), len(set(keys))), (36, 36))
        self.run_it(scenes(3))
        self.assertEqual(len(self.rows()), 36)

    def test_other_settings_are_refused(self):
        self.run_it(scenes(3), limit=1)
        with self.assertRaises(SystemExit):
            self.run_it(scenes(3), blind=True)

    def test_blind_output_leaks_nothing(self):
        _, shown = self.run_it(scenes(3), blind=True)
        shown += (self.out / "events.log").read_text() + json.dumps(runner.status(self.out))
        for word in ("VERIFIED", "UNKNOWN", SECRET, "secret", "M1", "M4", "solved", "EXCEPTION", "outcome", "r1"):
            self.assertNotIn(word, shown)
        self.assertEqual(set(runner.status(self.out)), {"finished", "cpu_h", "crashes", "done", "blind"})
        self.assertIn("finished=36/36", shown)

    def test_blind_hides_the_size_of_a_derived_list(self):
        r = self.runner(scenes(3), blind=True)
        for unit in r.units:
            for j in unit:
                j["derived"] = True
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            r.run()
        self.assertNotIn("jobs=", text.getvalue())
        self.assertNotIn("/36", text.getvalue())

    def test_wall_watchdog(self):
        began = time.monotonic()
        self.run_it(scenes(1), slow, budget=.01, wall_extra_s=.2, limit=1)
        self.assertLess(time.monotonic() - began, 10)
        self.assertEqual([(r["outcome"], r["stop_reason"]) for r in self.rows()], [("UNKNOWN", "ADMIN_WALL")] * 4)

    def test_cap_and_stop_file_finish_whole_pairs(self):
        need = 4 * (runner.WORST[0] * 1. + runner.WORST[1])
        code, shown = self.run_it(scenes(3), cpu_cap_h=need * 1.5 / 3600, cores=[None])
        self.assertIn("END", shown)
        self.assertLessEqual(sum(r["process_cpu_s"] for r in self.rows()), need * 1.5)
        self.assertEqual(len(self.rows()) % 4, 0)
        (self.out / "rows.jsonl").unlink()
        _, shown = self.run_it(scenes(3), cpu_cap_h=need * .9 / 3600)
        self.assertIn("CPU_CAP", shown)
        self.assertFalse((self.out / "rows.jsonl").exists())
        (self.out / "STOP").touch()
        _, shown = self.run_it(scenes(3))
        self.assertIn("STOP file", shown)
        self.assertFalse((self.out / "DONE").exists())

    def test_pairs_stay_together_on_one_core(self):
        cores = sorted(os.sched_getaffinity(0))[:2]
        self.run_it(scenes(2), where, cores=cores)
        pairs = {}
        for row in self.rows():
            self.assertEqual(row["cores"], [row["core"]])
            pairs.setdefault((row["root_id"], row["h"]), []).append(row)
        for (root, h), rows in pairs.items():
            self.assertEqual(len({r["core"] for r in rows}), 1)
            self.assertEqual([r["what"] for r in sorted(rows, key=lambda r: r["began"])],
                             runner.rotated(runner.METHODS, {"root_id": root, "h": h}))


class JobListTests(unittest.TestCase):
    def test_lists_follow_the_witness_rules(self):
        frozen = [{"root_id": "a", "stratum": "random", "heights": [.35, .5, .65]}]

        def rows(h, *solved, start="budget"):
            jobs = [("witness", "constructive"), *(("method", m) for m in runner.METHODS)]
            return [{"root_id": "a", "h": h, "role": role, "what": what, "solved": what in solved, "ceiling_relaxed": False,
                     "class": runner.FREE if what in solved else None, "stop_reason": start} for role, what in jobs]

        have = rows(.35, "M4", "M3") + rows(.5, "M1") + rows(.65, start="INVALID_START")
        self.assertEqual(len(runner.job_list("constructive", frozen, [], 60, 0)), 3)
        jobs = runner.job_list("unguided", frozen, have, 300, 0)
        self.assertEqual([(j["h"], j["what"]) for j in jobs], [(.35, "unguided")])        # M3 and M4 are no evidence
        self.assertEqual(runner.job_list("audit", frozen, have, 300, 1001, 5), [])        # unguided has not run yet
        have += [{**have[0], "what": "unguided"}]
        audit = runner.job_list("audit", frozen, have, 300, 1001, 5)
        self.assertEqual([(j["role"], j["what"], j["h"], j["seed"]) for j in audit], [("audit", "M4", .35, 1001)])


@unittest.skipUnless(importlib.util.find_spec("vheight.hp.witness"), "needs the witness module")
class DenialTests(Case):
    def test_child_cannot_open_private_directories(self):
        private = self.out.parent / "witness"
        private.mkdir()
        (private / "plan").write_text("x")

        def curious(item, ctx):
            from vheight.hp import witness
            for folder in ctx["denied"]:
                witness.deny(folder)
            seen = []
            for path in ctx["probe"]:
                try:
                    open(path).close()
                    seen.append("open")
                except PermissionError:
                    seen.append("denied")
            return {"solved": False, "class": None, "stop_reason": "budget", "seen": seen}, None

        r = self.runner(scenes(1), curious, limit=1)
        r.ctx = {"denied": [private, self.out / "rows.jsonl"],
                 "probe": [private / "plan", self.out / "rows.jsonl", __file__]}
        with contextlib.redirect_stdout(io.StringIO()):
            r.run()
        self.assertEqual({tuple(x["seen"]) for x in self.rows()}, {("denied", "denied", "open")})

    def test_method_input_has_no_construction_field(self):
        """``work`` up to ``solve``: only the query view, the own record, and closed directories."""
        from unittest import mock
        root = {"ids": {"root_id": "r0"}, "objects": [], "initial_cells": {}, "goal": [0, 0], "parking": {"o": 1}}
        folder = self.out.parent / "roots"
        folder.mkdir()
        (folder / "r0.json").write_text(json.dumps(root))
        ctx = {"roots": folder, "bank": {"r0": {"plans": [{"sequence": [1]}, {"sequence": [2]}]}}, "allow_untested": False,
               "root_sha256": {"r0": runner.file_sha(folder / "r0.json")}, "denied": ["nowhere"]}
        calls = []

        def solve(view, h, budget, seed, method, **options):
            calls.append((view, method, options["record"]))
            return {"trace": None}

        fakes = SimpleNamespace(query=lambda r, h, b, s: {"view": {"goal": r["goal"]}, "h": h, "budget_s": b, "seed": s},
                                deny=lambda f: calls.append(f))
        import vheight.hp.plan
        import vheight.hp.witness  # noqa: F401
        with mock.patch.object(vheight.hp, "witness", fakes), mock.patch("vheight.hp.plan.solve", solve):
            for m in runner.METHODS:
                runner.work(runner.job({"root_id": "r0", "h": .5}, "method", m, 1, 0), {**ctx})
        self.assertEqual([c for c in calls if c == "nowhere"], ["nowhere"] * 4)
        got = [c for c in calls if c != "nowhere"]
        self.assertTrue(all("parking" not in view for view, *_ in got))
        self.assertEqual([r for *_, r in got], [{"sequence": [1]}, {"plans": [{"sequence": [1]}, {"sequence": [2]}]},
                                                None, None])


if __name__ == "__main__":
    unittest.main()
