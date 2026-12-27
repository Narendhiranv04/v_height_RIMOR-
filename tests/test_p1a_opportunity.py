import unittest

from vheight.p1a.opportunity import kind, summary


def row(**k):
    return {"usable": False, "given": True, "fewest": 2, "enough_all": True, "enough_own": True, "enough_all_5": True, "enough_own_5": True, "h": .3, "objects": 9, **k}


class Opportunity(unittest.TestCase):
    def test_first_reason_that_holds(self):
        self.assertEqual(kind(row(usable=True, fewest=5)), "usable")
        self.assertEqual(kind(row(fewest=4, enough_own=False)), "many")
        self.assertEqual(kind(row(fewest=None)), "many")
        self.assertEqual(kind(row(enough_all=False, enough_own=False)), "no places")
        self.assertEqual(kind(row(enough_own=False)), "places")
        self.assertEqual(kind(row()), "carry")

    def test_other_height_says_nothing_about_usable(self):
        s = summary("x", [row(given=False), row(given=False, fewest=0)])
        self.assertIsNone(s["usable"])
        self.assertEqual((s["usable_or_carry"], s["something_must_move"]), (2, 1))

    def test_many_is_no_statement_about_the_scene(self):
        s = summary("x", [row(fewest=4), row(fewest=5, objects=10, enough_own_5=False)], {(.3, 9): 3, (.3, 10): None})
        self.assertEqual((s["many"], s["many_but_verified_plan_with_three"], s["many_and_places_closed_with_five"]), (2, 1, 1))


if __name__ == "__main__":
    unittest.main()
