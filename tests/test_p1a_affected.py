"""Public part of Project 1A: which pairs the change of Experiment A can touch, and that the learned part loads late."""
import subprocess
import sys
import unittest

from vheight.p1a.affected import affected


class Affected(unittest.TestCase):
    def test_only_proposals_that_move_something(self):
        c = lambda source, *seq: {"source": source, "sequence": list(seq)}
        self.assertFalse(affected({"candidates": []}))
        self.assertFalse(affected({"candidates": [c("rimor")]}))
        self.assertFalse(affected({"candidates": [c("sweep", ["a", [0, 0]])]}))
        self.assertTrue(affected({"candidates": [c("rimor"), c("rimor", ["a", [0, 0]])]}))

    def test_the_runner_loads_without_the_private_module(self):
        code = "import sys, vheight.p1a.run; print('vheight.p1a.learned' in sys.modules, 'vheight.hp.rimor' in sys.modules)"
        self.assertEqual(subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.strip(), "False False")


if __name__ == "__main__":
    unittest.main()
