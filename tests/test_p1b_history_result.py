import gzip
import json
from pathlib import Path
import tempfile
import unittest

from vheight.p1b import history_result as r


def focus(*done, reached=None, kinds=None):
    tries = lambda d: [{"done": bool(x)} for x in d]
    h = [{"id": n, "kind": kinds[n] if kinds else "recorded" if not n else "other order", "order": [["a", [0, 0]]], "at": {"a": [float(n), 0.]}, "tries": tries(d), "model_centre": True, "model_real": True} for n, d in enumerate(done)]
    return {"root_id": "s", "h": .2, "group": "refused", "from": "refused", "path": [["a", [0, 0]]], "next": ["t0", [1, 1]], "histories": h, "reached": reached or len(h), "tried": 3, "excluded": []}


class Foci(unittest.TestCase):
    def test_disagreement(self):
        self.assertEqual(r.disagreement([focus([1] * 5, [0] * 5)]), (100., 0., 100.))
        self.assertEqual(r.disagreement([focus([1, 1, 0, 0, 0], [1, 1, 0, 0, 0])]), (0., 60., 60.))

    def test_chance(self):
        self.assertEqual(r.by_chance([focus([1] * 5, [1] * 5)], draws=20), 0)
        self.assertAlmostEqual(r.by_chance([focus([1] * 5, [0] * 5)], draws=2000), 12 / 32, delta=.05)   # at least four of five on one side

    def test_simple_corrections_are_not_histories(self):
        x = focus([0] * 10, [1] * 10, [1] * 10, reached=2, kinds=["recorded", "other direction", "S2"]) | {"differ": [[1, 0]], "screened": [[1, 0]]}
        line = r.judged(x)
        self.assertEqual((line["better_than_recorded"], line["worse_than_recorded"], line["S2"], line["best"], line["other_direction_best"]), (True, False, (10, 10), (10, 10), (10, 10)))
        self.assertEqual(r.spread(x), 1.)

    def test_screening_with_the_corrected_states(self):
        x = focus([0] * 5, [0] * 5, [1] * 5, reached=2, kinds=["recorded", "other direction", "S2"])
        self.assertEqual(r.with_corrections([x], draws=50)[0], 1)


class Whole(unittest.TestCase):
    def test_against_the_logged_run(self):
        row = lambda k, t=20.: [{"incumbents": [] if k is None else [{"relocations": k, "confirmed_cpu_s": t, "duration_s": 9.}]}, None, []]
        with tempfile.TemporaryDirectory() as d:
            put = lambda where, name, x: (Path(d) / where).mkdir(exist_ok=True) or gzip.open(Path(d) / where / f"{name}.json.gz", "wt").write(json.dumps(x))
            put("runs", "a_0.2_S0", row(None)), put("runs", "b_0.2_S0", row(4)), put("whole", "a_0.2_S1", row(6)), put("whole", "b_0.2_S1", row(3, 95.))
            pairs = [{"root_id": "a", "h": .2, "group": "missed"}, {"root_id": "b", "h": .2, "group": "refused"}]
            got = {(x["variant"], x["group"]): x for x in r.whole_runs(pairs, Path(d) / "runs", Path(d) / "whole")}
        self.assertEqual((got["S1", "missed"]["gained_plans"], got["S1", "missed"]["better"]), (1, 1))
        self.assertEqual((got["S1", "refused"]["lost_plans"], got["S1", "refused"]["worse"]), (1, 1))              # its plan came too late
        self.assertEqual(got["H", "missed"]["pairs"], 0)


if __name__ == "__main__":
    unittest.main()
