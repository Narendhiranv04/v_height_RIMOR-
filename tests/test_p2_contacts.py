import unittest

from vheight.p2.contact import assurance, contact_groups


class ContactTests(unittest.TestCase):
    def test_group_membership(self):
        robot, shelf, objects, handled, permitted = {0, 1}, {2, 3}, {4, 5}, {4}, {1, 2, 4}

        def groups(first, second):
            return list(contact_groups((first, second), robot, shelf, objects, handled, permitted))

        self.assertEqual(groups(2, 0), ["robot_shelf"])
        self.assertEqual(groups(1, 5), ["robot_other_object"])
        self.assertEqual(groups(4, 0), ["handled_other"])
        self.assertEqual(groups(3, 4), ["handled_other"])
        self.assertEqual(groups(5, 4), ["handled_other"])
        self.assertEqual(groups(1, 4), [])
        self.assertEqual(groups(4, 2), [])
        self.assertEqual(groups(5, 3), [])

    def test_zero_depth_contact_is_still_contact(self):
        move = {"groups": {"robot_shelf": {"pairs": [], "max_penetration_mm": 0.}}}
        self.assertEqual(assurance([move])["assurance"], "VERIFIED_CONTACT_FREE")
        move["groups"]["robot_shelf"]["pairs"].append({"geoms": ["ceiling", "finger"]})
        self.assertEqual(assurance([move])["assurance"], "VERIFIED_WITH_CONTACT")
