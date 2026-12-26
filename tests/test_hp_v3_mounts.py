"""Study mounts and the verdict rules of the mounting study. No MuJoCo."""

import unittest

from vheight.hp import mount_study as study, mounts

NAMES = ("base", "floor_board", "back_wall", "ceiling", "front_step")
SOURCE = {"levels": [{"z": .55}], "statics": [
    f'<geom name="{n}" type="box" pos="0.43 0 {.1 * (k + 1)}" size="0.27 0.38 0.01"/>' for k, n in enumerate(NAMES)]}


class VariantTests(unittest.TestCase):
    def test_only_the_named_parts_go(self):
        full = mounts.on_floor(SOURCE, SOURCE, .4)["statics"]
        for name, gone in mounts.VARIANTS.items():
            self.assertEqual(mounts.without({"statics": full}, gone)["statics"],
                             [e for e, n in zip(full, NAMES) if n not in gone])
            self.assertEqual(mounts.check(name), name)
        self.assertEqual(mounts.without({"statics": full}, ())["statics"], full)
        with self.assertRaises(RuntimeError):
            mounts.without({"statics": full}, ("legs",))

    def test_studies_keep_their_two_mounts(self):
        self.assertEqual(mounts.MOUNTS, ("translated", "floor_cabinet"))
        self.assertEqual(mounts.current(), mounts.LEGACY)
        self.assertFalse(set(mounts.VARIANTS) & set(mounts.MOUNTS))


class VerdictTests(unittest.TestCase):
    def test_absent_parts(self):
        self.assertEqual(study.absent("floor_cabinet", True), set())
        self.assertEqual(study.absent("wall_board", False), {"cabinet", "step", "arm ceiling"})
        self.assertEqual(study.absent("wall_board_step", True), {"cabinet"})

    def test_first_reason_depends_on_the_mounting(self):
        record = {"events": [["approach", ["step"]], ["lift", ["cabinet", "arm ceiling"]], ["carry", ["reach"]]],
                  "retreats": []}
        self.assertEqual(study.verdict(record, set()), ("approach", "step"))
        self.assertEqual(study.verdict(record, {"step"}), ("lift", "cabinet"))
        self.assertEqual(study.verdict(record, {"step", "cabinet"}), ("lift", "arm ceiling"))
        self.assertEqual(study.verdict(record, study.OPTIONAL), ("carry", "reach"))

    def test_any_retreat_is_enough(self):
        record = {"events": [], "retreats": [[["retreat", ["cabinet"]]], [["retreat", ["arm ceiling"]]]]}
        self.assertEqual(study.verdict(record, set()), ("retreat", "arm ceiling"))
        self.assertIsNone(study.verdict(record, {"cabinet"}))
        self.assertIsNone(study.verdict({"events": [], "retreats": [[]]}, set()))

    def test_decided(self):
        self.assertFalse(study.decided([["approach", ["step", "cabinet"]]]))
        self.assertTrue(study.decided([["approach", ["step", "board"]]]))

    def test_smallest_sets(self):
        asked = []
        def ask(s):
            asked.append(s)
            return {"a", "c"} <= set(s) or {"b", "c"} <= set(s)
        self.assertEqual(study.smallest("abcd", [{"c"}], ask), (2, [["a", "c"], ["b", "c"]], 4))
        self.assertTrue(all("c" in s for s in asked))
        self.assertEqual(study.smallest("abcd", [{"c"}], ask, largest=1)[0], None)
        self.assertEqual(study.smallest("ab", [], ask), (None, [], 0))          # no pick at all: unknown


if __name__ == "__main__":
    unittest.main()
