"""Figures from synthetic tables: every file exists, is stamped, captioned and free of private names."""

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from vheight.hv import config, figures, stats, stats_synth
from vheight.hv.stats_data import read_table

CONFIG = Path(__file__).parents[1] / "configs" / "height_verification_v1.yaml"
A1 = "A1_HELDOUT_EVAL"
try:
    import matplotlib  # noqa: F401
    HAVE = True
except ImportError:
    HAVE = False


def refmap(path):
    lines = ["check,budget,row,col,azimuth,level,h=-12.5,h=+0,h=+12.5"]
    for row in range(6):
        for col in range(6):
            for azimuth in range(4):
                states = ["reachable" if azimuth < k else "ik_not_converged" for k in (1, 4, 3)]
                lines.append(",".join(map(str, ("primary", "default", row, col, azimuth, "low", *states))))
    path.write_text("\n".join(lines) + "\n")
    return path


class ReaderTests(unittest.TestCase):
    def test_refmap_is_tolerant(self):
        with tempfile.TemporaryDirectory() as folder:
            table, heights = figures.read_refmap(refmap(Path(folder) / "a.csv"))
            self.assertEqual(heights, [-12.5, 0, 12.5])
            cell = table["primary", "default", 0, 0]
            self.assertEqual([len(cell[h]) for h in heights], [1, 4, 3])
            other = Path(folder) / "b.csv"
            other.write_text("something,else\n1,2\n")
            self.assertEqual(figures.read_refmap(other), (None, []))

    def test_label_spreading(self):
        got = figures.spread([10., 10.5, 30.], 5)
        self.assertGreaterEqual(got[1] - got[0], 5 - 1e-9)


@unittest.skipUnless(HAVE, "matplotlib is not installed")
class FigureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.path = Path(cls.folder.name)
        paths = stats_synth.build(cls.path / "a", config.load(CONFIG), {A1: {0: 3, 1: 4, 2: 5, 3: 6}}, interaction=3.,
                                  unknown=.01)
        with mock.patch("builtins.print"):
            stats.main(["run", "--config", str(CONFIG), "--panel", str(paths["panel"]), "--bank", str(paths["bank"]),
                        "--manifests", *map(str, paths["manifests"]), "--rows", *map(str, paths["rows"]), "--reused",
                        *map(str, paths["reused"]), "--out", str(cls.path / "out"), "--resamples", "50"])
        cls.done = figures.build(cls.path / "out", cls.path / "fig", refmap(cls.path / "refmap.csv"))
        cls.panel = config.read_jsonl(paths["panel"])

    def test_every_figure_has_its_files(self):
        self.assertTrue(all(self.done.values()), self.done)
        self.assertEqual(len(self.done), 8)
        for path in (self.path / "fig").glob("*.svg"):
            self.assertTrue(path.with_suffix(".png").exists())
            self.assertGreater(len(read_table(path.with_suffix(".csv"))), 0)

    def test_stamp_caption_and_privacy(self):
        captions = (self.path / "fig" / "captions.md").read_text()
        self.assertEqual(captions.count(figures.STAMP), 8)
        for word in ("n = ", "Tier A1", "95% percentile bootstrap", "seed"):
            self.assertIn(word, captions)
        for path in (self.path / "fig").glob("*.svg"):
            body = path.read_text()
            self.assertIn(figures.STAMP, body)
            for item in self.panel:
                self.assertNotIn(item["root_id"], body)
                self.assertNotIn(item["scene_hash"], body)

    def test_leak_stops_the_build(self):
        book = figures.Book(self.path / "out", self.path / "leaky")
        (book.out / "x.csv").write_text(self.panel[0]["root_id"])
        with self.assertRaises(SystemExit):
            figures.check_public(book)

    def test_missing_tables_draw_nothing(self):
        empty = self.path / "empty"
        (empty / "tables").mkdir(parents=True)
        (empty / "meta.json").write_text((self.path / "out" / "meta.json").read_text())
        self.assertFalse(any(figures.build(empty, self.path / "none").values()))


if __name__ == "__main__":
    unittest.main()
