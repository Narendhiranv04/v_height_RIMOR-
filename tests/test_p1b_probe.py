"""The diagnosis of Project 1B changes no decision and counts its time as it says."""

import inspect
import re
import subprocess
import sys
import textwrap
import time
import unittest

from vheight.hp.obstruct import Search
from vheight.p1b.pairs import match
from vheight.p1b.probe import Diary, Metered, Meter


def busy(seconds):
    end = time.process_time() + seconds
    while time.process_time() < end:
        pass


def inner(function):
    """The recursive ``search`` inside ``_place``, without notes."""
    text = inspect.getsource(function)
    text = text[text.index("        def search("):]
    text = textwrap.dedent(text[:text.index("            return None\n\n") + len("            return None\n")])
    text = re.sub(r"\n *if stuck:\n *note\(.*?not before\)\)(?=\n)", "", text, flags=re.S)
    text = text.replace("stuck, closed, tried = True, 0, 0", "stuck = True")
    return [line for line in text.splitlines() if not re.match(r" *(note\(|closed \+= 1|tried \+= 1)", line)]


class Probe(unittest.TestCase):
    def test_the_copy_with_notes_is_the_original(self):
        self.assertGreater(len(inner(Search._place)), 50)
        self.assertEqual(inner(Search._place), inner(Diary._place))

    def test_time_is_exclusive_and_credited_once(self):
        m = Meter()
        with m("outer"):
            busy(.02)
            with m("ik", "table", "kernels"):
                busy(.03)
                with m("routes"):
                    busy(.04)
                running = m.free("table")
        self.assertAlmostEqual(m.time["outer"], .02, delta=.01)
        self.assertAlmostEqual(m.time["ik"], .03, delta=.01)
        self.assertAlmostEqual(m.time["routes"], .04, delta=.01)
        self.assertAlmostEqual(m.free("table"), m.time["ik"], places=6)
        self.assertAlmostEqual(running, m.time["ik"], delta=.005)
        self.assertEqual(m.free("charged"), 0)

    def test_the_diary_is_on_no_clock_and_a_credit_lengthens_the_run(self):
        c = Metered(.05)
        c.meter, c.leading, c.most = Meter(), "table", 2.0
        with c.meter("diary", "diary"):
            busy(.2)
        self.assertLess(c.spent(), .03)
        with c.meter("ik", "table"):
            busy(.06)
        c.check()                                              # charged .06, table 0
        with c.meter("ik", "table"):
            busy(.05)
        with self.assertRaises(Exception):
            c.check()                                          # charged above twice the budget

    def test_pairs(self):
        p = lambda root, h, n, s="random": {"root_id": root, "h": h, "n_objects": n, "stratum": s}
        failed = [p("a", .3, 11), p("a", .5, 11), p("b", .3, 12)]
        solved = [p("a", .4, 11), p("c", .31, 11), p("c", .52, 11), p("d", .5, 11), p("e", .3, 12, "dense"), p("f", .7, 12)]
        pairs = match(failed, solved)
        self.assertEqual(sorted((a["root_id"], b["root_id"]) for a, b in pairs), [("a", "c"), ("a", "d"), ("b", "f")])
        self.assertTrue(all(a["stratum"] == b["stratum"] for a, b in pairs))

    def test_no_learned_code(self):
        code = ("import sys; import vheight.p1b.run, vheight.p1b.pairs\n"
                "print([m for m in ('rimor', 'teach') if 'vheight.hp.' + m in sys.modules])")
        self.assertEqual(subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.strip(), "[]")


if __name__ == "__main__":
    unittest.main()
