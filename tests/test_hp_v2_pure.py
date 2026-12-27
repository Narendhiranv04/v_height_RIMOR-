"""Mounts, repairs and lazy subsets with the fake motion layer. No MuJoCo."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest

from vheight.hp import freeze2, heights, mounts, plan, streams

spec = importlib.util.spec_from_file_location("toy", Path(__file__).with_name("test_hp_b_pure.py"))
toy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(toy)

SOURCE = {"levels": [{"z": .55}], "statics": [
    '<geom name="base" type="box" pos="0.4300 0.0000 0.2600" size="0.2750 0.3850 0.2600" rgba="1 1 1 1"/>',
    '<geom name="floor_board" type="box" pos="0.4300 0.0000 0.5350" size="0.2750 0.3850 0.0150"/>',
    '<geom name="front_step" type="box" pos="0.1275 0.0000 0.0400" size="0.0275 0.3850 0.0400"/>']}


class MountTests(unittest.TestCase):
    def moved(self, h):
        return {**SOURCE, "statics": [s.replace("0.5350", f"{h - .015:.4f}") for s in SOURCE["statics"]]}

    def test_cabinet_stands_on_the_floor(self):
        for h in (.2, .305, .4712, .68):
            parts = mounts.on_floor(self.moved(h), SOURCE, h)["statics"]
            base = parts[0].split('pos="')[1].split('"')[0].split(), parts[0].split('size="')[1].split('"')[0].split()
            middle, half = float(base[0][2]), float(base[1][2])
            self.assertAlmostEqual(middle - half, 0)
            self.assertAlmostEqual(middle + half, h - .03)
            self.assertEqual(base[0][:2] + base[1][:2], ["0.4300", "0.0000", "0.2750", "0.3850"])
            self.assertEqual(parts[1], self.moved(h)["statics"][1])
            self.assertEqual(parts[2], SOURCE["statics"][2])

    def test_nominal_is_untouched(self):
        self.assertEqual(mounts.on_floor(SOURCE, SOURCE, .55)["statics"], SOURCE["statics"])

    def test_refusals(self):
        with self.assertRaises(ValueError):
            mounts.on_floor(SOURCE, SOURCE, .10)
        with self.assertRaises(ValueError):
            mounts.select("jack")
        self.assertEqual(mounts.current(), mounts.LEGACY)
        with mounts.use(mounts.FLOOR):
            self.assertEqual(mounts.current(), mounts.FLOOR)
        self.assertEqual(mounts.current(), mounts.LEGACY)


def world(rules, **options):
    """The toy parts; the guidance classes of M3-R and M6 take the executor's layer."""
    use = toy.world(rules, **options)

    class WithLayer(use.Hypothetical):
        def __init__(self, *a, layer, **k):
            super().__init__(*a, **k)

    use.Reached = use.Shared = WithLayer
    return use


def _with(thing, **fields):
    for key, value in fields.items():
        setattr(thing, key, value)
    return thing


def report(depth, name, stage, needs="ik"):
    return {"solved": False, "depth": depth, "object": name, "stage": stage, "needs": needs}


class Repair(unittest.TestCase):
    def stream(self, method="M6", n=4, blockers=("o00", "o01")):
        view = toy.view(n)
        use = world(toy.Rules(blockers))
        return streams.make(method, view, 0, hypo=use.Shared(view, .4, layer=None))

    def ask(self, stream):
        while True:
            sequence, source = toy.take(stream, 1)[0]
            if source == "sweep":
                return sequence

    def test_a_capped_search_is_asked_again_once(self):
        stream = self.stream()
        first = self.ask(stream)
        stream.tell("sweep", report(2, "t0", "free_move", "path"))
        self.assertEqual(self.ask(stream), first)
        stream.tell("sweep", report(2, "t0", "free_move", "path"))
        self.assertNotEqual(self.ask(stream), first)

    def test_target_failure_changes_only_the_last_placement(self):
        stream = self.stream()
        first = self.ask(stream)
        stream.tell("sweep", report(2, "t0", "carry_route"))
        second = self.ask(stream)
        self.assertEqual(second[0], first[0])
        self.assertEqual(second[1][0], first[1][0])
        self.assertNotEqual(second[1][1], first[1][1])

    def test_a_blocked_pick_changes_the_placement_before_it(self):
        stream = self.stream()
        first = self.ask(stream)
        stream.tell("sweep", report(1, first[1][0], "approach"))
        self.assertNotEqual(self.ask(stream)[0], first[0])

    def test_a_blocked_way_changes_its_own_cell(self):
        stream = self.stream()
        first = self.ask(stream)
        stream.tell("sweep", report(0, first[0][0], "lower"))
        second = self.ask(stream)
        self.assertEqual(second[0][0], first[0][0])
        self.assertNotEqual(second[0][1], first[0][1])

    def test_repairs_are_bounded_and_forgotten(self):
        stream, seen = self.stream(n=2), []
        for _ in range(12):
            seen.append(self.ask(stream))
            stream.tell("sweep", report(2, "t0", "carry_route"))
            if stream.passes:
                break
        self.assertEqual(len(seen), streams.REPAIRS + 2)               # one more from the second pass
        self.assertEqual(stream.counters["repairs"], streams.REPAIRS)

    def test_an_unguided_result_is_not_mistaken_for_it(self):
        stream = self.stream()
        self.ask(stream)
        stream.tell("random", report(0, "o00", "ik"))
        self.assertIsNone(stream.report)

    def test_the_control_never_repairs(self):
        stream = self.stream("M6C")
        first = self.ask(stream)
        stream.tell("sweep", report(2, "t0", "free_move", "path"))
        second = self.ask(stream)
        self.assertNotEqual({n for n, _ in second}, {n for n, _ in first})

    def test_guidance_height(self):
        """With rules that hold at 0.4 m only, the variant guided at 0.55 m keeps no subset."""
        kept = {}
        for method in ("M6", "M6N"):
            use = world(toy.Rules(["o01"], h_only=.4))
            guide = use.Hypothetical
            use.Hypothetical = lambda *a, guide=guide, **k: _with(guide(*a, **k), layer=SimpleNamespace(counters={}))
            kept[method] = plan.solve(toy.view(3), .4, .3, 0, method, use=use)["counters"]["stream"]["subsets_kept"]
        self.assertGreater(kept["M6"], 0)
        self.assertEqual(kept["M6N"], 0)

    def test_solve_with_both(self):
        for method in ("M6", "M6C"):
            result = plan.solve(toy.view(3), .4, 5, 0, method, use=world(toy.Rules(["o01"], bad=[("t0", 0)])))
            self.assertTrue(result["solved"])
            self.assertEqual(result["relocations"], 1)


class FreezeTests(unittest.TestCase):
    def test_heights_come_from_the_scene_alone(self):
        for k in range(40):
            main, slab = freeze2.draw("main", f"s{k}", k), freeze2.draw("slab", f"s{k}", k)
            self.assertEqual(main, freeze2.draw("main", f"s{k}", k))
            self.assertEqual(main[3:], [heights.NOMINAL] * (k % 5 == 0))
            for third, h in enumerate(main[:3]):
                self.assertTrue(.15 + .53 * third / 3 - 1e-4 <= h <= .15 + .53 * (third + 1) / 3 + 1e-4)
            self.assertTrue(.305 <= slab[0] < freeze2.LOW)

    def test_region_depends_on_the_geometry(self):
        with mounts.use(mounts.FLOOR):
            self.assertEqual(heights.check(.25, ceiling_relaxed=True), .25)
            self.assertRaises(ValueError, heights.check, .25)
        self.assertRaises(ValueError, heights.check, .25, False, True)              # the translated shelf


class Lazy(unittest.TestCase):
    def test_same_subsets_as_asking_all_first(self):
        view, rules = toy.view(4), toy.Rules(["o01"])
        kept = []
        for method in ("M4", "M6C"):
            use = world(rules)
            hypo = (use.Hypothetical if method == "M4" else use.Shared)(view, .4, **({} if method == "M4" else {"layer": None}))
            found = [s for s, source in toy.take(streams.make(method, view, 0, hypo=hypo), 60) if source == "sweep"]
            kept.append({tuple(sorted(n for n, _ in s)) for s in found})
        self.assertEqual(*kept)

    def test_open_free_moves_come_last(self):
        view = toy.view(3)
        hypo = SimpleNamespace(target=lambda moved=None, removed=(), seed=0: SimpleNamespace(
            ok=True, sure=tuple(removed) != ("o00",)), relocation=None)
        sweep = streams.make("M6", view, 0, hypo=hypo)
        self.assertEqual(list(sweep._as_found(1, 0)), [("o01",), ("o02",), ("o00",)])

    def test_a_recorded_plan_may_be_as_long_as_the_query_allows(self):
        view = toy.view(5)
        plan = [[f"o0{i}", list(c)] for i, c in enumerate(streams.free_cells(view)[:4])]
        self.assertEqual(streams.make("M1", view, 0, record={"sequence": plan}, max_moves=5).next()[0], plan)
        self.assertRaises(ValueError, streams.make, "M1", view, 0, record={"sequence": plan}, max_moves=3)


if __name__ == "__main__":
    unittest.main()
