"""``intervals``: the map from height to blocking sets, on a scene small enough to check by hand."""

import unittest

from vheight.hp import intervals as I


def track(blocks, reason=None, ik=None):
    """``blocks``: {level: objects in the way}."""
    return {"margin": {str(k): {o: (0. if o in b else .1) for o in "ab"} for k, b in blocks.items()}, "reason": reason or {}, "ik": ik or sorted(blocks)}


class Intervals(unittest.TestCase):
    def setUp(self):
        self.scene = {"objects": 2, "levels": [.1, .2, .3, .4, .5], "radius": {"a": .03, "b": .03}, "changes": [
            {"from": 1, "to": 2, "cause": "posture", "reasons": [["carry", "floor_board"], ["grasp", "no IK solution"]]},
            {"from": 2, "to": None, "cause": "posture", "reasons": [["carry", "back_wall"]]}, {"from": 2, "to": 1, "cause": "crossing", "reasons": []}],
            "tracks": [track({0: "a", 1: "a"}, {"2": ["carry", "floor_board"]}), track({0: "ab", 1: "ab", 2: "ab", 4: "b"}, {"3": ["approach", "arm with itself"]}), track({})]}

    def test_runs(self):
        self.assertEqual(I.runs([5, 1, 2, 4]), [(1, 2), (4, 5)])
        self.assertEqual(I.runs([]), [])

    def test_scene(self):
        f = I.scene_facts(self.scene)
        self.assertEqual(f["runs"], [[(0, 1)], [(0, 2), (4, 4)]])
        self.assertEqual((f["tracks"], f["tracks_that_work_somewhere"]), (3, 2))
        # {a} at 0 and 1, {a, b} at 2, nothing at 3, {b} at 4
        self.assertEqual((f["pieces_of_the_family"], f["pieces_of_the_size"], f["minimal_sets_over_all_heights"], f["entries_that_cover"]), (4, 4, 3, 3))
        self.assertEqual(f["distinct_per_run"], [1, 1, 1])

    def test_an_entry_keeps_one_set(self):
        # one posture, two sets of the same size: two entries, because one plan does not serve both
        self.assertEqual(I.cover([{0: frozenset("a"), 1: frozenset("b")}], 2), 2)

    def test_causes_and_ends(self):
        causes, _, ends = I.report("x", [self.scene])
        both = causes[0]
        self.assertEqual((both["changes"], both["posture"], both["crossing"]), (3, 2, 1))
        self.assertEqual(both["ended_by arm or hand with the shelf"], 1)
        self.assertEqual(both["ended_by arm or hand with the shelf+grasp posture ends"], 1)
        self.assertEqual(sum(e["count"] for e in ends), 3)          # after 1, after 2, before 4; the edge of the range is no end
        self.assertEqual([c["changes"] for c in causes[1:]], [2, 1])


if __name__ == "__main__":
    unittest.main()
