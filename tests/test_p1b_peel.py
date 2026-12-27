"""Taking objects out one after another, on made-up blockers."""

import unittest

from vheight.p1b.peel import kind, minimal, reachable


class Peel(unittest.TestCase):
    def test_order_matters_and_a_ring_never_opens(self):
        f = frozenset
        got = reachable("abcd", {"a": [f()], "b": [f("a")], "c": [f("d")], "d": [f("c")]})
        self.assertEqual(set(got), {f(), f("a"), f("ab")})

    def test_minimal_and_kind(self):
        f = frozenset
        self.assertEqual(set(minimal([f("a"), f("ab"), f("bc")])), {f("a"), f("bc")})
        self.assertEqual([kind(x) for x in (None, 6, 5, 0)], ["none", "many", "few", "few"])


if __name__ == "__main__":
    unittest.main()
