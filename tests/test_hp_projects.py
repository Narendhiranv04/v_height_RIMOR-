"""Projects 1A and 1B stay apart: nothing of 1B, the planning without learned parts, may load the learned code of 1A."""

import subprocess
import sys
import unittest

GEOMETRIC = ("plan", "streams", "obstruct", "shadow", "planar", "hypo", "motion", "critical", "tracks", "intervals", "mechanism")
LEARNED = ("rimor", "teach")


class Projects(unittest.TestCase):
    def test_1b_loads_no_learned_code(self):
        code = ("import sys, importlib\n"
                f"for m in {GEOMETRIC!r}: importlib.import_module('vheight.hp.' + m)\n"
                "from vheight.hp import plan\n"
                f"print([m for m in {LEARNED!r} if 'vheight.hp.' + m in sys.modules], callable(plan.learned('make')))")
        found = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.strip()
        self.assertEqual(found, "[] True")


if __name__ == "__main__":
    unittest.main()
