"""IK sampler parameter plumbing (P3-K1). Synthetic source text; no simulator."""

import json
import os
import subprocess
import sys
from pathlib import Path
import unittest

import numpy as np

from vheight import ik

# Synthetic stand-in for the two edited statements; the real method is checked on the host.
SYNTHETIC = '''def seeds(self, base):
    out = []
    if True:
        rng = np.random.default_rng(7)
        for _ in range(12):
            out.append(base + rng.normal(scale=0.9, size=7))
    return out
'''


class Holder:
    pass


def compiled(text):
    namespace = {"np": np}
    exec(compile(text, "<synthetic>", "exec"), namespace)
    return namespace["seeds"]


class IkParameterTests(unittest.TestCase):
    def setUp(self):
        self.saved = os.environ.pop(ik.ENV, None)
        ik._current = None

    def tearDown(self):
        ik._current = None
        os.environ.pop(ik.ENV, None)
        if self.saved is not None:
            os.environ[ik.ENV] = self.saved

    def test_default_is_pinned_source(self):
        self.assertEqual(ik.current(), {"ik_seed": 7, "ik_random_seeds": 12, "ik_limit": 4,
                                        "ik_branches": 4})
        self.assertEqual(ik.seed_count(ik.DEFAULT), 17)
        self.assertTrue(ik.is_default({}))

    def test_validation(self):
        for bad in ({"ik_seed": -1}, {"ik_limit": 0}, {"ik_branches": 0}, {"ik_seed": True},
                    {"ik_seed": 7.0}, {"seed": 7}):
            with self.assertRaises((TypeError, ValueError)):
                ik.validate(bad)
        self.assertEqual(ik.validate({"ik_random_seeds": 0})["ik_random_seeds"], 0)

    def test_sampler_sets_and_restores(self):
        with ik.sampler(ik_seed=11) as params:
            self.assertEqual(params["ik_seed"], 11)
            self.assertEqual(json.loads(os.environ[ik.ENV])["ik_seed"], 11)
            with ik.sampler(ik_branches=16):
                self.assertEqual(ik.current(), {**ik.DEFAULT, "ik_seed": 11, "ik_branches": 16})
            self.assertEqual(ik.current()["ik_branches"], 4)
        self.assertEqual(ik.current(), ik.DEFAULT)
        self.assertNotIn(ik.ENV, os.environ)

    def test_sampler_restores_after_error(self):
        with self.assertRaises(KeyError):
            with ik.sampler(ik_seed=23):
                raise KeyError
        self.assertEqual(ik.current(), ik.DEFAULT)

    def test_environment_reaches_child_processes(self):
        src = str(Path(ik.__file__).resolve().parents[1])
        with ik.sampler(ik_seed=101, ik_limit=16):
            output = subprocess.run(
                [sys.executable, "-c", "from vheight import ik; import json; print(json.dumps(ik.current()))"],
                capture_output=True, text=True, check=True, env={**os.environ, "PYTHONPATH": src})
        self.assertEqual(json.loads(output.stdout), {**ik.DEFAULT, "ik_seed": 101, "ik_limit": 16})

    def test_set_global_ignores_unset_cli_values(self):
        self.assertEqual(ik.set_global(ik_seed=None, ik_limit=None), ik.DEFAULT)
        self.assertEqual(ik.set_global(ik_seed=1009)["ik_seed"], 1009)

    def test_edit_requires_exact_counts(self):
        edited = ik.edit(SYNTHETIC)
        self.assertIn("default_rng(self.ik_seed)", edited)
        self.assertIn("range(self.ik_random_seeds)", edited)
        with self.assertRaises(RuntimeError):
            ik.edit(edited)  # already edited
        with self.assertRaises(RuntimeError):
            ik.edit(SYNTHETIC + SYNTHETIC.replace("def seeds", "def other"))  # twice
        with self.assertRaises(RuntimeError):
            ik.edit(SYNTHETIC.replace("default_rng(7)", "default_rng(8)"))

    def test_default_edit_is_bit_identical_and_alternatives_differ(self):
        original, edited = compiled(SYNTHETIC), compiled(ik.edit(SYNTHETIC))
        base = np.linspace(-1, 1, 7)
        holder = Holder()
        holder.ik_seed, holder.ik_random_seeds = ik.DEFAULT["ik_seed"], ik.DEFAULT["ik_random_seeds"]
        reference = original(holder, base)
        same = edited(holder, base)
        self.assertEqual(len(same), 12)
        for left, right in zip(reference, same):
            self.assertEqual(left.tobytes(), right.tobytes())
        holder.ik_seed = 11
        self.assertFalse(np.array_equal(np.array(reference), np.array(edited(holder, base))))
        holder.ik_seed, holder.ik_random_seeds = 7, 63
        larger = edited(holder, base)
        self.assertEqual(len(larger), 63)
        for left, right in zip(reference, larger):  # the 4x budget extends the default stream
            self.assertEqual(left.tobytes(), right.tobytes())


class PlanConfigTests(unittest.TestCase):
    def test_configs(self):
        try:
            from vheight.p3 import k1
        except ImportError as error:  # pragma: no cover
            self.skipTest(str(error))
        self.assertEqual(k1.CONFIGS["ik7"], ik.DEFAULT)
        for name in k1.ALT_SEEDS + k1.RIMOR_CONFIGS:
            self.assertEqual({k: v for k, v in k1.CONFIGS[name].items() if k != "ik_seed"},
                             {k: v for k, v in ik.DEFAULT.items() if k != "ik_seed"})
            self.assertNotEqual(k1.CONFIGS[name]["ik_seed"], 7)
        budget = k1.CONFIGS["ikB4"]
        self.assertEqual(ik.seed_count(budget), 4 * ik.seed_count(ik.DEFAULT))
        self.assertEqual(budget["ik_limit"], 4 * ik.DEFAULT["ik_limit"])
        self.assertEqual(budget["ik_branches"], 4 * ik.DEFAULT["ik_branches"])
        self.assertEqual(budget["ik_seed"], ik.DEFAULT["ik_seed"])

    def test_cells_merge_instances(self):
        from vheight.p3 import k1

        frozen = {"r": {"candidates": [{"candidate": "c", "sequence": [["o1", [1, 1]]]}]}}
        found = [{"root_id": "r", "label": "K1-a", "candidate": "c", "verified_at": [0.0, 0.0],
                  "failing_at": [0.0, -0.1], "pair_type": "height"},
                 {"root_id": "r", "label": "K1-a", "candidate": "c", "verified_at": [0.1, 0.0],
                  "failing_at": [0.0, -0.1], "pair_type": "diagonal"}]
        cells = k1.cells(found, frozen)
        failing = [c for c in cells if c["side"] == "failing"]
        self.assertEqual(len(failing), 1)
        self.assertEqual(failing[0]["instances"], [0, 1])
        self.assertEqual(sum(c["side"] == "control" for c in cells), 2)
        self.assertEqual(k1.ptype((0, 0), (0.1, -0.1)), "diagonal")


if __name__ == "__main__":
    unittest.main()
