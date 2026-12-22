"""Runner: idempotence, resume, guards, blind mode (fake handlers; no MuJoCo)."""

import contextlib
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from vheight.hv import runner
from vheight.hv.config import CF, file_sha
from vheight.hv.jobs import SEALED, finish


def fake(job, root, ctx):
    action = job["note"]
    if action == "boom":
        raise ValueError("synthetic")
    if action == "die":
        os._exit(7)
    if action == "sleep":
        time.sleep(60)
    if action == "burn":
        end = time.process_time() + 0.3
        while time.process_time() < end:
            pass
    return {"outcome": CF, "root_seen": root["ids"]["root_id"]}


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        (self.dir / "roots").mkdir()
        path = self.dir / "roots" / "r1.json"
        path.write_text(json.dumps({"ids": {"root_id": "r1"}}))
        self.panel = [{"scene_hash": "s1", "root_id": "r1", "root_sha256": file_sha(path), "tier": "B",
                       "L": 1, "n_objects": 3}]
        for number in (signal.SIGTERM, signal.SIGINT):
            self.addCleanup(signal.signal, number, signal.getsignal(number))
        patch = mock.patch.dict(runner.HANDLERS, {"probe": fake})
        patch.start()
        self.addCleanup(patch.stop)

    def jobs(self, actions, **extra):
        return finish([{"kind": "probe", "exp": "B", "scene_hash": "s1", "h_cm": float(i), "note": a,
                        "tier": "B", **extra} for i, a in enumerate(actions)])

    def run_jobs(self, jobs, *flags, out="out"):
        args = runner.parser().parse_args(["run", "--config", "c", "--panel", "p", "--roots",
                                           str(self.dir / "roots"), "--out", str(self.dir / out), "--jobs",
                                           "x", "--workers", "3", "--poll-s", "0.02", "--ram-floor-gb", "0",
                                           "--disk-floor-gb", "0", *flags])
        args.out.mkdir(exist_ok=True)
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            code = runner.Runner(args, jobs, self.panel, {"code": "x"}).run()
        log = args.out / "runs.jsonl"
        rows = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
        return code, rows, text.getvalue(), args.out

    def test_rows_failures_and_cpu(self):
        code, rows, _, out = self.run_jobs(self.jobs(["", "boom", "die", "burn"]))
        by = {r["note"]: r for r in rows}
        self.assertEqual((code, len(rows)), (0, 4))
        self.assertEqual((by[""]["outcome"], by[""]["root_seen"], by[""]["L"]), (CF, "r1", 1))
        self.assertEqual((by["boom"]["outcome"], by["boom"]["failure_class"]), ("UNKNOWN", "EXCEPTION"))
        self.assertEqual(by["die"]["failure_class"], "WORKER_EXIT")
        self.assertGreater(by["burn"]["cpu_s"], 0.25)
        self.assertTrue((out / "DONE").exists())
        self.assertEqual(json.loads((out / "summary.json").read_text())["outcomes"][f"B|{CF}"], 2)

    def test_resume_is_idempotent_and_repairs_a_partial_tail(self):
        jobs = self.jobs([""] * 6)
        self.run_jobs(jobs, "--limit", "4")
        log = self.dir / "out" / "runs.jsonl"
        self.assertFalse((self.dir / "out" / "DONE").exists())
        log.write_bytes(log.read_bytes()[:-20])  # crash in the middle of the last append
        _, rows, text, _ = self.run_jobs(jobs)
        self.assertIn("TRUNCATED_PARTIAL_TAIL", text)
        self.assertEqual(sorted(r["key"] for r in rows), sorted(j["key"] for j in jobs))
        before = log.read_bytes()
        self.run_jobs(jobs)
        self.assertEqual(log.read_bytes(), before)

    def test_missing_cells_are_not_done(self):
        jobs = self.jobs(["", "", ""])
        self.run_jobs(jobs, "--limit", "2")
        args = runner.parser().parse_args(["run", "--config", "c", "--panel", "p", "--roots", "r",
                                           "--out", str(self.dir / "out"), "--jobs", "x"])
        with contextlib.redirect_stdout(io.StringIO()) as text:
            self.assertFalse(runner.Runner(args, jobs, self.panel, {}).write_done())
        self.assertIn("missing=1", text.getvalue())

    def test_wall_cap_is_unknown(self):
        _, rows, _, _ = self.run_jobs(self.jobs(["sleep"]), "--wall-cap-s", "0.3")
        self.assertEqual((rows[0]["outcome"], rows[0]["unknown_reason"]), ("UNKNOWN", "ADMIN_WALL"))
        self.assertIsNotNone(rows[0]["cpu_s"])

    def test_stop_file_and_reused_jobs(self):
        jobs = self.jobs(["", ""])
        jobs[0]["reuse"] = {"log": "main", "key": "k"}
        _, rows, _, out = self.run_jobs(jobs)
        self.assertEqual([r["key"] for r in rows], [jobs[1]["key"]])
        self.assertTrue((out / "DONE").exists())
        (self.dir / "halt").mkdir()
        (self.dir / "halt" / "STOP").touch()
        _, rows, _, out = self.run_jobs(jobs, out="halt")
        self.assertEqual((rows, (out / "DONE").exists()), ([], False))

    def test_low_disk_and_output_cap_stop_launching(self):
        for flags in (("--disk-floor-gb", "1e9"), ("--out-cap-gb", "-1")):
            code, rows, text, _ = self.run_jobs(self.jobs([""]), *flags, out="g" + flags[0])
            self.assertEqual((code, rows), (3, []))
            self.assertIn("DISK_GUARD", text)

    def test_blind_hides_outcomes(self):
        code, rows, text, out = self.run_jobs(self.jobs(["", "boom", "burn"]), "--blind")
        self.assertEqual((code, len(rows)), (0, 3))
        shown = text + (out / "events.log").read_text() + (out / "summary.json").read_text() \
            + json.dumps(runner.status(out))
        for word in ("VERIFIED", "UNKNOWN", "FAIL", "EXCEPTION", "cpu_h", "outcomes"):
            self.assertNotIn(word, shown)
        self.assertEqual(runner.status(out)["harness_errors"], 1)
        with self.assertRaises(SystemExit):
            self.run_jobs(self.jobs([""]))  # the directory stays blind

    def test_sealed_tier_requires_blind(self):
        for exp in "ACDF":
            with self.assertRaises(SystemExit):
                runner.check_blind([{"tier": SEALED, "exp": exp}], False)
        runner.check_blind([{"tier": SEALED, "exp": "A"}], True)
        runner.check_blind([{"tier": SEALED, "exp": "PARITY"}, {"tier": "A1_HELDOUT_EVAL", "exp": "A"}], False)

    def test_merge_checks_keys_and_shares_duplicates(self):
        jobs = self.jobs(["", ""])
        merged, shared = runner.merge([jobs, [{**jobs[0], "exp": "C"}]])
        self.assertEqual((len(merged), shared), (2, 1))
        with self.assertRaises(ValueError):
            runner.merge([[{**jobs[0], "h_cm": 9.0}]])

    def test_children_die_with_the_runner(self):
        script = (
            "import sys, time, os\n"
            "from pathlib import Path\n"
            "from vheight.hv import runner\n"
            "from vheight.hv.jobs import finish\n"
            "def slow(job, root, ctx):\n"
            "    (ctx['out'] / 'pid').write_text(str(os.getpid())); time.sleep(60)\n"
            "runner.HANDLERS['probe'] = slow\n"
            "out = sys.argv[1]; Path(out).mkdir()\n"
            "args = runner.parser().parse_args(['run','--config','c','--panel','p','--roots','r','--out',out,"
            "'--jobs','x','--ram-floor-gb','0','--disk-floor-gb','0'])\n"
            "jobs = finish([{'kind':'probe','exp':'B','scene_hash':'none','h_cm':0.0}])\n"
            "runner.Runner(args, jobs, [], {}).run()\n")
        out = self.dir / "kill"
        proc = subprocess.Popen([sys.executable, "-c", script, str(out)], stdout=subprocess.DEVNULL,
                                env={**os.environ, "PYTHONPATH": str(Path(runner.__file__).parents[2])})
        deadline = time.monotonic() + 20
        while not (out / "pid").exists() or not (out / "pid").read_text():
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.05)
        pid = int((out / "pid").read_text())
        proc.kill()
        proc.wait()
        while Path(f"/proc/{pid}").exists() and Path(f"/proc/{pid}/stat").read_text().split()[2] != "Z":
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.05)


if __name__ == "__main__":
    unittest.main()
