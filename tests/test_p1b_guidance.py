"""The four arms of `p1b-guidance-v1`: the height that the search reads and the one at which everything is executed. Needs the simulator."""

import json
import os
from pathlib import Path
import unittest

try:
    import mujoco                                                  # noqa: F401
except ImportError:
    mujoco = None
ROOTS = os.environ.get("VHEIGHT_TEST_ROOTS")                       # a folder with opened scenes


@unittest.skipUnless(mujoco and ROOTS, "needs the simulator and a folder of scenes")
class Guidance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from vheight.hp import mounts, plan
        from vheight.hp.motion import warm
        from vheight.p1b import arms
        from vheight.p1b.history import view_of
        arms.select()
        mounts.select(mounts.FLOOR)
        plan.parts()
        warm()
        names = sorted(p.stem for p in Path(ROOTS).glob("*.json"))
        cls.view = min((view_of(ROOTS, n) for n in names[:40]), key=lambda v: abs(len(v["objects"]) - 7))    # some work, and plans within seconds

    def asked(self, what, h, most=6):
        """The first proposals of the search, all refused, and the layers it was built with."""
        from vheight.hp import plan
        from vheight.hp.clock import Clock
        from vheight.p1b import grammar
        use = grammar.parts(what)
        layer = use.Planned(self.view, h, Clock(40.), plan.IK_SEED, True)
        use.tune(layer.env)
        layer.smoothing, layer.footprint_first = plan.SMOOTHING, True
        layer.fields = use.Fields(self.view, layer)
        stream, out = use.Search(self.view, layer.fields, 0, 8, rank=True, lessons=False, entry=False), []
        try:
            for _ in range(200):
                item = stream.next()
                if item is not None:
                    self.assertIsNone(stream.hints)                 # postures of the search never reach the executor
                    out.append(json.dumps(item[0]))
                    stream.tell(item[1], {"solved": False, "needs": "ik", "depth": len(item[0]), "stage": "carry", "objects": []})
                if len(out) == most:
                    break
        except plan.Deadline:
            pass
        now = getattr(stream, "now", stream)
        self.assertIsNot(now.fields, layer.fields)
        self.assertIsNot(now.fields.layer.env, layer.env)
        self.assertEqual(now.fields.layer.ik_seed, layer.ik_seed + 500)            # agreement by equal samples would look like an effect of the height
        self.assertEqual(use.empty_passes, float("inf"))
        self.assertEqual((layer.h, layer.fields.layer.h), (h, h))
        self.assertEqual(sum(map(len, layer.fields._picks.values())), 0)       # nothing was computed in the executor's layer
        return out, now.fields.layer.h

    def test_nominal_guidance_does_not_know_the_height(self):
        for what in ("JDN", "JXN"):
            low, at = self.asked(what, .20)
            high, too = self.asked(what, .66)
            n = min(len(low), len(high))
            self.assertGreater(n, 0)
            self.assertEqual(low[:n], high[:n])
            self.assertEqual((at, too), (.55, .55))

    def test_true_guidance_reads_the_height(self):
        for what in ("JDT", "JXT"):
            low, at = self.asked(what, .20)
            high, too = self.asked(what, .66)
            self.assertEqual((at, too), (.20, .66))
            self.assertNotEqual(low, high)


if __name__ == "__main__":
    unittest.main()
