"""Search after the first plan: the counterexample of the review, known best plans of small scenes, plans that only get shorter."""

import random
import unittest
from types import SimpleNamespace

from stub_arm import EIGHT, fewest, run, scene
from vheight.p1b.anytime import Guessing, Rerouting, Tightening
from vheight.p1b.grammar import Relay, plain
from vheight.p1b.joint import Joint


class Counterexample(unittest.TestCase):
    """Review P1B-R: the search ends although a plan exists, because no known way of the target survives the only useful step."""

    def case(self):
        rng = random.Random(187)
        import stub_arm
        view = stub_arm.scene_of(rng, 12)
        return view, rng.sample(EIGHT, 1)

    def test_joint_misses_it_and_rerouting_finds_it(self):
        view, azimuths = self.case()
        self.assertEqual(fewest(view, azimuths, 1), 1)
        self.assertEqual(run(Joint, view, azimuths, moves=1)[0], [])
        found, stream = run(Rerouting, view, azimuths, moves=1, most=100)
        self.assertEqual([k for k, *_ in found], [1])
        self.assertGreater(stream.counters["ways_after_moves"], 0)


class SmallScenes(unittest.TestCase):
    """Best plans known from trying everything. The scenes are the first ones of a scan in which JV misses the best plan."""

    def test_plans_only_get_shorter_and_reach_the_best(self):
        for seed, best, first in ((25, 2, None), (31, 2, 3), (73, 1, None)):
            with self.subTest(seed=seed):
                view, azimuths = scene(seed, 12), random.Random(seed).sample(EIGHT, 1)
                self.assertEqual(fewest(view, azimuths, 2), best)
                old, _ = run(Joint, view, azimuths)
                self.assertEqual(old[0][0] if old else None, first)
                found = {kind: [k for k, *_ in run(kind, view, azimuths, most=400)[0]] for kind in (Tightening, Rerouting)}
                for lengths in found.values():
                    self.assertEqual(lengths, sorted(set(lengths), reverse=True))          # strictly shorter every time
                    self.assertTrue(all(k >= best for k in lengths))
                self.assertEqual(found[Rerouting][-1], best)
                self.assertNotIn(best, found[Tightening])                                  # more samples of the old kind do not help

    def test_random_sets_keep_the_rules(self):
        """The ablation asks as many ways at random. Its plans are plans and only get shorter, it just finds them later or not at all."""
        for seed, best in ((25, 2), (31, 2), (73, 1)):
            view, azimuths = scene(seed, 12), random.Random(seed).sample(EIGHT, 1)
            lengths = [k for k, *_ in run(Guessing, view, azimuths, most=400)[0]]
            self.assertEqual(lengths, sorted(set(lengths), reverse=True))
            self.assertTrue(all(k >= best for k in lengths))

    def test_rerouting_may_find_another_first_plan_when_postures_come_late(self):
        """Review P1B-FR: the first plan of JD is not always that of JV. Here it is a longer one, found a round earlier. JA keeps JV's."""
        view = scene(32, 12)
        late = {(m["id"], 90.) for m in view["objects"]}
        first = {kind: [k for k, *_ in run(kind, view, [45., 90.], late=late, most=3000)[0]] for kind in (Joint, Tightening, Rerouting)}
        self.assertEqual((first[Joint], first[Tightening], first[Rerouting]), ([0], [0], [3, 0]))

    def test_first_plan_is_that_of_joint(self):
        """If there is one in the first round."""
        for seed in (2, 3, 5, 7):
            view, azimuths = scene(seed, 10), random.Random(seed).sample(EIGHT, 2)
            old, new = run(Joint, view, azimuths)[0], run(Rerouting, view, azimuths, most=30)[0]
            self.assertEqual(new[0][2], old[0][2])

    def test_postures_that_are_found_late(self):
        """The arm finds one direction of the target only when it is patient. The first plan may be longer, the next pass repairs it."""
        shorter = 0
        for seed in range(12):
            view, azimuths = scene(seed, 9), random.Random(seed).sample(EIGHT, 3)
            late = {("t0", azimuths[0])}
            lengths = [k for k, *_ in run(Tightening, view, azimuths, most=30, late=late)[0]]
            shorter += len(lengths) > 1
            self.assertEqual(lengths, sorted(set(lengths), reverse=True))
        self.assertGreater(shorter, 0)



class Relays(unittest.TestCase):
    """Two planners one after the other: when the second begins, and with which limit."""

    class Listed:
        def __init__(self, items, limit=8):
            self.items, self.limit, self.fields, self.passes, self.counters = list(items), limit, SimpleNamespace(chains=SimpleNamespace(patient=True)), 0, {"cpu_s": 1.}

        def next(self):
            return self.items.pop(0)

    def test_second_begins_after_the_first_plan_with_its_limit(self):
        first, second = self.Listed([None, "a", "never"]), self.Listed(["b"])
        r = Relay(first, lambda: second)
        self.assertEqual([r.next(), r.next()], [None, "a"])
        r.limit = 4                                                   # what the solver does after a plan with five
        self.assertEqual((r.next(), second.limit, first.items, first.fields.chains.patient), ("b", 4, ["never"], False))
        self.assertEqual(r.counters["cpu_s"], 2.)

    def test_second_begins_when_the_first_gives_up(self):
        r = Relay(self.Listed([None, "a", None, None, "never"]), lambda: self.Listed(["b"]), rounds=2)
        self.assertEqual([r.next() for _ in range(4)], [None, "a", None, "b"])
        r = Relay(self.Listed([None] * 6), lambda: None)
        self.assertEqual([r.next() for _ in range(6)], [None] * 6)

    def test_no_random_sequences(self):
        from vheight.hp.obstruct import Search
        self.assertIsNone(plain(Search)._unguided(SimpleNamespace(asked=3)))


if __name__ == "__main__":
    unittest.main()
