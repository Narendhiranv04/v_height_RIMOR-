"""Rules of `p1b-history-v1`: who is compared, what counts as a difference, and the search that keeps orders apart. No simulator."""

import random
import unittest

from stub_arm import EIGHT, run, scene
from vheight.p1b import history
from vheight.p1b.anytime import Rerouting
from vheight.p1b.history import Splitting


class Rules(unittest.TestCase):
    def test_differences(self):
        yes, no = [True], [False]
        done = {0: no * 5, 1: yes * 4 + no, 2: yes * 3 + no * 2, 3: []}
        self.assertEqual(history.differences(done), [(1, 0)])
        ten = {0: no * 9 + yes, 1: yes * 9 + no, 2: yes * 8 + no * 2}
        self.assertEqual(history.differences(ten, .9, .1), [(1, 0)])

    def test_orders_and_directions_take_turns(self):
        path = [["a", [0, 0]], ["b", [1, 0]], ["c", [2, 0]]]
        out = history.variants(path, {"a": 90., "b": 180., "c": 270.}, random.Random(0))
        self.assertEqual([k for k, *_ in out[:6]], ["other order", "other direction"] * 3)
        self.assertEqual([w for k, _, w in out if k == "other direction"], [{"c": 270.}, {"b": 180.}, {"a": 90.}])
        orders = [p for k, p, _ in out if k == "other order"]
        self.assertEqual((len(orders), len(set(orders))), (5, 5))
        self.assertEqual({tuple(sorted(p)) for p in orders}, {tuple(sorted((o, tuple(c)) for o, c in path))})

    def test_pairs_of_the_pilot(self):
        def row(root, h, k=3, refused=0, t=20.):
            inc = [] if k is None else [{"relocations": k, "confirmed_cpu_s": t, "duration_s": 50.}]
            return {"root_id": root, "h": h, "method": "JD8", "seed": 0, "incumbents": inc, "candidates": [{"solved": False}] * refused + [{"solved": True}] * bool(inc)}
        rows = [row("a", .2, None), row("a", .6), row("b", .2, refused=5), row("b", .6, None), row("c", .2, refused=2), row("c", .6), row("d", .2, refused=1), row("d", .6, 1), row("e", .2), row("e", .6), row("f", .2, t=95.), row("f", .6)]
        got = {(p["root_id"], p["h"]): p["group"] for p in history.pick(rows, refused=1, ordinary=5)}
        self.assertEqual({k for k, g in got.items() if g == "missed"}, {("a", .2), ("b", .6), ("f", .2)})                 # f was verified too late
        self.assertEqual({k for k, g in got.items() if g == "refused"}, {("b", .2)})
        self.assertEqual({k for k, g in got.items() if g == "matched"}, {("a", .6), ("f", .6)})
        self.assertEqual(sorted(k[0] for k, g in got.items() if g == "ordinary"), ["c", "e"])                           # one height per scene, no refusal, two moves

    def test_foci_come_from_different_arrangements(self):
        a, b, c = ["a", [0, 0]], ["b", [1, 0]], ["c", [2, 0]]
        no = {"what": "attempt", "solved": False, "stage": "contact", "kinds": [], "objects": [], "stages": {}}
        log = [{**no, "sequence": [a], "depth": 0, "prefix": []}, {**no, "sequence": [a], "depth": 1, "prefix": [1]}, {**no, "sequence": [a, b], "depth": 2, "prefix": [2]},
               {**no, "sequence": [b, a], "depth": 2, "prefix": [3]}, {**no, "sequence": [a, b, c], "depth": 2, "prefix": [4]}]
        got = history.foci({}, None, log)
        self.assertEqual([(f["steps"], f["after"]) for f in got], [([2], []), ([4], [c]), ([1], [])])

    def test_was_an_order_offered(self):
        log = [{"what": "offered", "where": (0, 1), "steps": [(0, 5), (1, 6)], "put_off": []}, {"what": "offered", "where": (5, 1), "steps": [(1, 6)], "put_off": []}]
        self.assertEqual(history.offered(log, [(0, 5), (1, 6)]), "merged")
        self.assertEqual(history.offered(log, [(1, 6), (0, 5)]), {"not offered": 1, "arrangement reached": False})


class OrdersApart(unittest.TestCase):
    def test_without_refusals_it_is_the_same_search(self):
        for seed in (25, 73):
            view, azimuths = scene(seed, 12), random.Random(seed).sample(EIGHT, 1)
            a, b = (run(kind, view, azimuths, most=400) for kind in (Rerouting, Splitting))
            self.assertEqual([k for k, *_ in a[0]], [k for k, *_ in b[0]])
            self.assertEqual([s for *_, s in a[0]], [s for *_, s in b[0]])

    def test_a_plan_that_works_in_one_order_only(self):
        """The executor refuses every plan but one order of its moves. JD8 has closed the arrangement by then."""
        found = 0
        for seed in range(60):
            view, azimuths = scene(seed, 9), random.Random(seed).sample(EIGHT, 2)
            asked = []
            run(Splitting, view, azimuths, most=150, depth=len, accept=lambda path: asked.append(tuple((o, tuple(c)) for o, c in path)))
            groups = {}
            for path in dict.fromkeys(asked):
                groups.setdefault(frozenset(path), []).append(path)
            twice = next((g for g in groups.values() if len(g) > 1), None)
            if twice is None:
                continue
            found += 1
            self.assertLessEqual(max(map(len, groups.values())), 1 + history.ALTERNATIVES)
            only = lambda path: tuple((o, tuple(c)) for o, c in path) == twice[1]
            self.assertEqual([k for k, *_ in run(Splitting, view, azimuths, most=150, depth=len, accept=only)[0]], [len(twice[1])])
            if found == 3:
                break
        self.assertGreater(found, 0)


if __name__ == "__main__":
    unittest.main()
