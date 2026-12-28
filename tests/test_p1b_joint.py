"""The search over arrangements: its bound against brute force, the cuts of the plane, the rules of the wider grammar."""

from itertools import combinations, permutations
import random
import unittest

import numpy as np

from vheight.p1b.grammar import faults
from vheight.p1b.joint import closed, cuts, minimal, peeled


def brute(ways, picks):
    n = len(picks)
    for size in range(n + 1):
        for some in combinations(range(n), size):
            need = sum(1 << o for o in some)
            if any(not w & ~need for w in ways) and not peeled(need, picks)[1]:
                return size
    return None


class Bound(unittest.TestCase):
    def test_smallest_closed_set_against_all_subsets(self):
        rng, sizes = random.Random(3), set()
        for _ in range(600):
            n = rng.randint(1, 7)
            some = lambda k: sum(1 << o for o in rng.sample(range(n), min(n, k)))
            ways = [some(rng.randint(0, 3)) for _ in range(rng.randint(1, 4))]
            picks = [[some(rng.randint(0, 3)) & ~(1 << o) for _ in range(rng.randint(0, 3))] for o in range(n)]
            best = brute(ways, picks)
            for limit in (2, 7):
                got = closed(ways, [minimal(p) for p in picks], limit)
                self.assertEqual(None if got is None else got.bit_count(), best if best is not None and best <= limit else None)
            sizes.add(best)
        self.assertGreater(len(sizes), 4)

    def test_peeling_is_order_free(self):
        picks = [[0b010], [0], [0b011]]
        self.assertEqual(peeled(0b111, picks), (0b111, 0))
        self.assertEqual(peeled(0b101, picks), (0, 0b101))
        self.assertTrue(any(all(any(not b & ~sum(1 << q for q in order[:k]) for b in picks[o]) for k, o in enumerate(order)) for order in permutations(range(3))))


try:
    import scipy.ndimage as _nd                                    # simulation host only
except ImportError:
    _nd = None


@unittest.skipUnless(_nd, "needs scipy")
class Plane(unittest.TestCase):
    def test_cuts_against_all_subsets(self):
        from scipy.ndimage import label
        rng = np.random.default_rng(5)
        for _ in range(60):
            cover = np.zeros((14, 14), int)
            for o in range(5):
                r, c, a, b = rng.integers(0, 14), rng.integers(0, 14), rng.integers(1, 6), rng.integers(1, 14)
                cover[max(r - a, 0):r + a, max(c - b, 0):c + b] |= 1 << o
            def joined(gone):
                parts, _ = label(cover & ~gone == 0, np.ones((3, 3), int))
                return parts[0, 0] and parts[0, 0] == parts[13, 13]
            want = minimal([g for g in range(32) if joined(g)])
            self.assertEqual(sorted(cuts(cover, (0, 0), (13, 13), 5)), sorted(want))
            self.assertEqual(sorted(cuts(cover, (0, 0), (13, 13), 2)), sorted(w for w in want if w.bit_count() <= 2))


class LazyOrders(unittest.TestCase):
    def test_same_orders_as_the_full_list(self):
        from types import SimpleNamespace
        from vheight.p1b.grammar import Orders
        rng = random.Random(8)
        for _ in range(200):
            names, table = [f"o{k}" for k in range(5)], {}
            start = dict.fromkeys(["t0", *names, "z"], 0)
            free = lambda n, where: [0] * table.setdefault((n, frozenset(where)), rng.choice((0, 1, 2, 3, 3)))
            search = SimpleNamespace(fields=SimpleNamespace(start=start, layer=SimpleNamespace(clock=SimpleNamespace(check=lambda: None))), _free_picks=free, counters={"actions": 0})
            full = []
            for order in permutations(names):
                n = [len(free(o, {q: 0 for q in start if q != o and q not in order[:k]})) for k, o in enumerate(order)]
                if all(n):
                    full.append((-min(n), order))
            some = Orders(search, names, 100)
            self.assertEqual(list(some), [o for _, o in sorted(full)])
            self.assertEqual(list(some), [o for _, o in sorted(full)])       # a second round starts again
            search.counters["actions"] = 0
            for k, _ in enumerate(some):
                search.counters["actions"] += 60
            if len(full) > 1:
                self.assertEqual(k, 1)


class Rules(unittest.TestCase):
    view = {"initial_cells": {"t0": [2, 2], "a": [0, 0], "b": [0, 1]}, "goal": [5, 5]}

    def test_wider_rules(self):
        f = lambda s, v, r: faults(self.view, s, v, r)
        self.assertEqual(f([["a", [3, 3]], ["b", [0, 0]]], True, 0), [])
        self.assertEqual(f([["a", [3, 3]], ["b", [0, 0]]], False, 0), ["initially_occupied"])
        self.assertEqual(f([["b", [0, 0]], ["a", [3, 3]]], True, 0), ["occupied"])
        self.assertEqual(f([["a", [3, 3]], ["a", [3, 4]]], True, 0), ["object_twice"])
        self.assertEqual(f([["a", [5, 5]], ["b", [1, 1]], ["a", [3, 4]]], True, 1), [])
        self.assertEqual(f([["a", [5, 5]]], True, 1), ["goal_cell"])
        self.assertEqual(f([["t0", [3, 3]]], True, 1), ["target_moved"])


class Fine(unittest.TestCase):
    def test_places_between_cells_and_back(self):
        try:
            from vheight.p1b.fine import between
            from vheight.scene_adapter import PoseEnv
        except Exception as error:                                  # the simulator is missing
            self.skipTest(str(error))
        from vheight.hp import obstruct, shadow
        from vheight.p1b import grammar, joint
        old, before = PoseEnv.cell_at, (shadow.CELLS, obstruct.RES, joint.GRID)
        with between():
            self.assertEqual(len(shadow.CELLS), 121)
            self.assertEqual(shadow.CELLS[:36], before[0])
            self.assertEqual(shadow.NUMBER[2.5, 3], shadow.CELLS.index((2.5, 3)))
            np.testing.assert_allclose(shadow.CENTRES[shadow.NUMBER[2.5, 3]], (shadow.CENTRES[shadow.NUMBER[2, 3]] + shadow.CENTRES[shadow.NUMBER[3, 3]]) / 2)
            self.assertEqual(faults({"initial_cells": {"t0": [0, 0], "a": [1, 1]}, "goal": [5, 5]}, [["a", [2.5, 3]]], True, 0), [])
            self.assertIs(joint.CELLS, shadow.CELLS)
        self.assertEqual((shadow.CELLS, obstruct.RES, joint.GRID), before)
        self.assertIs(PoseEnv.cell_at, old)
        self.assertEqual(grammar.NUMBER, shadow.NUMBER)


if __name__ == "__main__":
    unittest.main()
