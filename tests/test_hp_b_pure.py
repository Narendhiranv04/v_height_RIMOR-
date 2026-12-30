"""Streams and executor loop with a fake motion layer. No MuJoCo."""

from itertools import permutations
from types import SimpleNamespace
import unittest

from vheight.hp import clock, plan, streams
from vheight.hv.bank import legal

FREE = plan.FREE


def view(n=3):
    names = ["t0", *(f"o{k:02d}" for k in range(n))]
    return {"ids": {"root_id": "toy"}, "goal": [0, 0], "initial_cells": {m: [3, k] for k, m in enumerate(names)},
            "objects": [{"id": m, "shape": "cylinder", "size": .015, "height": .15, "color": "red"} for m in names]}


class Rules:
    """A toy shelf: the target needs ``blockers`` away; ``o`` may only go to ``cells[o]``."""

    def __init__(self, blockers=(), cells=None, bad=(), h_only=None):
        self.blockers, self.cells, self.bad, self.h_only = set(blockers), cells or {}, set(bad), h_only

    def clear(self, h, name, cell, where, start):
        if self.h_only is not None and h != self.h_only:
            return False
        if name == "t0":
            return all(where[o] != start[o] for o in self.blockers)
        return tuple(cell) in self.cells.get(name, [tuple(cell)])


class Layer:
    log = []

    def __init__(self, v, h, timer, ik_seed=7, *_, **__):
        self.view, self.h, self.clock, self.ik_seed = v, h, timer, ik_seed
        self.start = {k: tuple(c) for k, c in v["initial_cells"].items()}
        self.where, self.arm, self.counters, self.env = dict(self.start), "ref", {}, None
        self.plans = []

    def plan(self, name, cell, seed=0, avoid=(), first=True):
        self.clock.check()
        self.plans.append((dict(self.where), name, tuple(cell), seed))
        if self.work:
            until = self.clock.spent() + self.work
            while self.clock.spent() < until:
                self.clock.check()
        rules = self.rules
        for branch in range(2):
            if (0, branch) not in avoid and rules.clear(self.h, name, cell, self.where, self.start):
                return {"name": name, "goal": tuple(cell), "grasp_id": 0, "branch": branch}, []
        return None, [{"stage": "approach", "kind": "object", "objects": ["o00"], "capped": False}]

    def free_to_ready(self, seed):
        return "path"


class Run:
    def __init__(self, layer):
        self.layer, self.failed, self.done, self.loads = layer, None, [], 0

    def do(self, p):
        name, cell = p["name"], p["goal"]
        contact = (name, p["branch"]) in self.layer.rules.bad
        self.layer.where[name], self.layer.arm = cell, name
        self.done.append((name, cell))
        return {"ok": True, "contact_free": not contact, "status": "VERIFIED", "displaced": []}

    def ready(self, path):
        self.layer.arm = "ref"
        return {"ok": True, "contact_free": True}

    def state_key(self):
        return tuple(self.layer.where[k] for k in sorted(self.layer.where)), self.layer.arm, self.layer.h

    def save(self):
        return dict(self.layer.where), self.layer.arm, list(self.done)

    def load(self, token):
        self.layer.where, self.layer.arm, self.done = dict(token[0]), token[1], list(token[2])

    def summary(self):
        moves = [[n, list(c)] for n, c in self.done if n != "t0"]
        return {"class": FREE, "relocations": len(moves), "sequence": moves, "duration_s": 5. * len(self.done)}

    def trace(self):
        return {"steps": list(self.done)}


class Guess:
    """Hypothetical questions answered by the toy rules at height ``h``."""

    def __init__(self, v, h, timer=None, *_, **__):
        self.start = {k: tuple(c) for k, c in v["initial_cells"].items()}
        self.h, self.counters, self.asked = h, {"cpu_s": 0.}, []

    def answer(self, name, cell, moved, removed):
        where = {**self.start, **moved, **{o: None for o in removed}}
        ok = self.rules.clear(self.h, name, cell, where, self.start)
        return SimpleNamespace(ok=ok, sure=ok, arm=name)

    def target(self, moved=None, removed=(), seed=0):
        self.asked.append(tuple(removed))
        return self.answer("t0", None, moved or {}, removed)

    def relocation(self, name, cell, moved=None, arm=None, seed=0):
        return self.answer(name, cell, moved or {}, ())

    def stuck(self, name, moved=None):
        return False

    def new_pass(self, number):
        pass


def world(rules, work=0., valid=True):
    """Fresh fake parts, so that a test can look at what they saw."""
    layers = []

    class L(Layer):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            layers.append(self)
    L.rules, L.work = rules, work

    class G(Guess):
        pass
    G.rules = rules
    return SimpleNamespace(Motion=L, Execution=Run, Hypothetical=G, warm=lambda: None, more=lambda *_: 0, tune=lambda env: None, layers=layers,
                           replay=lambda v, h, t, max_moves: {"valid": valid, "class": FREE})


def take(stream, n):
    out = []
    while len(out) < n:
        item = stream.next()
        if item is not None:
            out.append(item)
    return out


class StreamTests(unittest.TestCase):
    def sweep(self, rules, h=.5, seed=0, v=None, **options):
        v = v or view()
        guess = type("G", (Guess,), {"rules": rules})(v, h)
        return streams.Sweep(v, guess, seed, **options)

    def test_every_sequence_is_legal(self):
        v = view()
        record = {"sequence": [["o00", [5, 5]]]}
        bank = {"plans": [{"sequence": s} for s in ([["o00", [5, 5]]], [], [["o01", [5, 4]], ["o00", [5, 5]]])]}
        for stream in (streams.make("M1", v, 0, record=record), streams.make("M2", v, 0, record=bank),
                       streams.make("M5", v, 0), self.sweep(Rules(["o00", "o01"]))):
            for sequence, _ in take(stream, 200):
                self.assertTrue(legal(v, sequence), sequence)

    def test_max_moves(self):
        for stream in (streams.Random(view(), 0, 1), self.sweep(Rules(["o00"]), max_moves=1)):
            self.assertEqual({len(s) for s, _ in take(stream, 60)} - {0}, {1})

    def test_random_is_complete_and_shares_lengths(self):
        v = view(2)
        stream, seen = streams.Random(v, 0, 1), set()
        while (item := stream.next()) is not None:
            seen.add(str(item[0]))
        cells = len(streams.free_cells(v))
        self.assertEqual(len(seen), 1 + 2 * cells)
        self.assertEqual(stream.passes, 1)
        lengths = [len(s) for s, _ in take(streams.Random(view(4), 0), 100)]
        self.assertEqual([lengths.count(k) for k in range(4)], [10, 30, 30, 30])

    def test_sweep_finds_the_only_plan(self):
        """Two blockers, one cell each, which block each other unless moved in the right order."""
        v, only = view(), {"o00": [(5, 1)], "o02": [(4, 4)]}
        stream = self.sweep(Rules(["o00", "o02"], only), v=v)
        found = [s for s, source in take(stream, 200) if source == "sweep"]
        wanted = [list(map(list, p)) for p in permutations([("o00", [5, 1]), ("o02", [4, 4])])]
        self.assertIn(found[0], wanted)

    def test_subsets_by_size(self):
        stream = self.sweep(Rules(["o00", "o01", "o02"]))
        while stream.next()[1] != "sweep":
            pass
        subsets = [s for s in dict.fromkeys(stream.hypo.asked) if s is not None]
        sizes = [len(s) for s in subsets if len(s) == len(set(s))]
        self.assertEqual(sizes[:8], sorted(sizes[:8]))
        self.assertEqual(subsets[0], ())

    def test_every_fifth_is_unguided(self):
        sources = [s for _, s in take(self.sweep(Rules(["o00"])), 50)]
        self.assertEqual([k for k, s in enumerate(sources) if s == "random"], list(range(4, 50, 5)))

    def test_a_silent_guide_cannot_exclude(self):
        stream = self.sweep(Rules(h_only=.9))
        self.assertEqual({source for _, source in take(stream, 20)}, {"random"})

    def test_a_long_search_gives_the_unguided_stream_a_turn(self):
        """Every subset clears the target but nothing can be moved: proposals must still come."""
        v = view(5)
        rules = Rules(["o00"], {f"o{k:02d}": [] for k in range(5)})
        stream = self.sweep(rules, v=v)
        sources = [stream.next() for _ in range(3)]
        self.assertEqual({item[1] for item in sources}, {"random"})
        self.assertEqual(stream.passes, 0)

    def test_height_blind_equals_height_aware_at_nominal(self):
        v, rules = view(), Rules(["o01"])
        a = plan.solve(v, .55, 5, 0, "M3", use=world(rules))
        b = plan.solve(v, .55, 5, 0, "M4", use=world(rules))
        self.assertEqual([c["sequence"] for c in a["candidates"]], [c["sequence"] for c in b["candidates"]])

    def test_deterministic_for_a_seed(self):
        first, again, other = ([s for s, _ in take(self.sweep(Rules(["o00", "o01"]), seed=k), 30)] for k in (1, 1, 2))
        self.assertEqual(first, again)
        self.assertNotEqual(first, other)

    def test_records(self):
        for method, record in (("M4", {"sequence": []}), ("M5", {"plans": []}), ("M1", None), ("M2", None)):
            with self.assertRaises(ValueError):
                streams.make(method, view(), 0, record=record)
        self.assertEqual(streams.make("M1", view(), 0, record={"sequence": []}).next()[0], [])


class SolveTests(unittest.TestCase):
    def test_result(self):
        result = plan.solve(view(), .5, 5, 0, "M4", use=world(Rules(["o01"])))
        self.assertTrue(result["solved"])
        self.assertEqual((result["class"], result["relocations"]), (FREE, 1))
        self.assertEqual(result["sequence"][0][0], "o01")
        self.assertIsNone(result["failure"])
        self.assertLessEqual(result["first_solution_cpu_s"], result["cpu_s"])

    def test_direct_solution_stops(self):
        result = plan.solve(view(), .5, 5, 0, "M5", use=world(Rules()))
        self.assertEqual((result["relocations"], result["stop_reason"], len(result["candidates"])),
                         (0, "direct_solution", 1))

    def test_only_shorter_after_an_incumbent(self):
        result = plan.solve(view(), .5, 5, 0, "M5", use=world(Rules(["o00"])))
        best = 9
        solved = [c["solved"] for c in result["candidates"]]
        for candidate in result["candidates"]:
            self.assertLess(len(candidate["sequence"]), best)
            if candidate["solved"]:
                best = len(candidate["sequence"])
        self.assertTrue(any(solved))
        self.assertEqual((result["relocations"], result["stop_reason"]), (1, "shorter_passes_over"))
        self.assertEqual(result["incumbents"][-1]["relocations"], 1)

    def test_deadline_returns_the_incumbent(self):
        parts = world(Rules(["o00", "o01"]), work=.005)
        result = plan.solve(view(), .5, .4, 0, "M5", use=parts)
        self.assertEqual(result["stop_reason"], "budget")
        self.assertTrue(result["solved"])
        result = plan.solve(view(), .5, .05, 0, "M4", use=world(Rules(h_only=.9), work=.005))
        self.assertEqual((result["solved"], result["stop_reason"], result["failure"]["evidence"]),
                         (False, "budget", "UNKNOWN"))

    def scripted(self, ends, **options):
        """A run on a clock that only the replays move: the k-th one ends at ``ends[k]``."""
        class Hand:
            now = 0.
            __init__ = lambda self, budget_s: setattr(self, "budget_s", budget_s)
            spent = lambda self: Hand.now
            left = lambda self: self.budget_s - Hand.now

            def check(self):
                if Hand.now >= self.budget_s:
                    raise clock.Deadline("hand")
        parts, at = world(Rules(["o00"])), iter(ends)
        parts.Clock = Hand

        def replay(v, h, t, max_moves):
            Hand.now = next(at)
            return {"valid": True, "class": FREE}
        parts.replay = replay
        return plan.solve(view(), .5, 10, 0, "M5", use=parts, **options)

    def test_in_time_a_plan_verified_late_is_not_the_result(self):
        r = self.scripted([12.], in_time=True)
        self.assertEqual((r["solved"], r["trace"], r["relocations"], r["duration_s"], r["first_solution_cpu_s"], r["stop_reason"]), (False, None, None, None, None, "budget"))
        self.assertEqual((len(r["incumbents"]), r["late"], r["failure"]["evidence"]), (1, r["incumbents"][0]["relocations"], "UNKNOWN"))
        self.assertTrue(self.scripted([12.])["solved"])                  # frozen protocols: unchanged

    def test_in_time_the_timely_plan_stays_after_a_late_one(self):
        full = self.scripted([4., 5., 6., 7.], in_time=True)
        self.assertGreater(len(full["incumbents"]), 1)
        self.assertIsNone(full["late"])
        r = self.scripted([4., 12.], in_time=True)
        one, two = r["incumbents"]
        self.assertGreater(one["relocations"], two["relocations"])
        self.assertEqual((r["solved"], r["relocations"], r["sequence"], r["duration_s"]), (True, one["relocations"], one["sequence"], one["duration_s"]))
        self.assertEqual((r["late"], r["best_cpu_s"], r["stop_reason"]), (two["relocations"], one["cpu_s"], "budget"))
        self.assertEqual(self.scripted([4., 12.])["relocations"], two["relocations"])

    def test_in_time_a_replay_that_ends_with_the_budget_counts(self):
        self.assertTrue(self.scripted([10.], in_time=True)["solved"])

    def test_rejected_replay_is_no_solution(self):
        result = plan.solve(view(), .5, .05, 0, "M4", use=world(Rules(["o00"]), work=.001, valid=False))
        self.assertFalse(result["solved"])
        self.assertGreater(result["counters"]["replay_rejected"], 0)

    def test_no_method_reads_more_than_its_inputs(self):
        with self.assertRaises(ValueError):
            plan.solve(view(), .5, 1, 0, "M4", record={"sequence": []}, use=world(Rules()))
        for bad in (55., -.05):
            with self.assertRaises(ValueError):
                plan.solve(view(), bad, 1, use=world(Rules()))


class ExecutorTests(unittest.TestCase):
    def executor(self, rules, h=.5):
        parts = world(rules)
        layer = parts.Motion(view(), h, clock.Clock())
        run = Run(layer)
        return plan.Executor(view(), layer, run, 0, parts.more), layer, run

    def test_prefix_is_restored_not_repeated(self):
        executor, layer, run = self.executor(Rules(["o00", "o01"]))
        first = ("o00", [5, 5])
        self.assertFalse(executor.attempt([first])["solved"])
        before = executor.counters["executions"]
        self.assertTrue(executor.attempt([first, ("o01", [5, 4])])["solved"])
        self.assertEqual(executor.counters["executions"] - before, 2)
        self.assertEqual(executor.counters["steps_from_cache"], 1)
        self.assertEqual(run.done, [("o00", (5, 5)), ("o01", (5, 4)), ("t0", (0, 0))])
        self.assertEqual(layer.where["o02"], (3, 3))

    def test_identity_in_the_key(self):
        """The same cells filled by the other objects are another state."""
        executor, layer, run = self.executor(Rules(["o02"]))
        executor.attempt([("o00", [5, 5]), ("o01", [5, 4])])
        executor.attempt([("o00", [5, 4]), ("o01", [5, 5])])
        states = [k[0] for k in executor.edges if k[1] == "t0"]
        self.assertEqual(len(states), 2)
        self.assertEqual(len(set(states)), 2)

    def test_height_in_the_key(self):
        keys = []
        for h in (.5, .55):
            executor, _, _ = self.executor(Rules(), h)
            executor.attempt([])
            keys.append(set(executor.edges))
        self.assertFalse(keys[0] & keys[1])

    def test_contact_tries_another_branch(self):
        executor, _, run = self.executor(Rules(bad=[("t0", 0)]))
        self.assertTrue(executor.attempt([])["solved"])
        self.assertEqual((executor.counters["executions"], executor.counters["executions_with_contact"]), (2, 1))
        executor, _, run = self.executor(Rules(bad=[("t0", 0), ("t0", 1)]))
        report = executor.attempt([])
        self.assertEqual((report["solved"], report["stage"], report["needs"]), (False, "contact", "exec"))

    def test_an_old_entry_does_not_drop_a_state_that_was_made_again(self):
        """The queue of kept states names a step twice after its prefix was redone. Dropping the older entry must leave the newer state."""
        executor, _, _ = self.executor(Rules(["o02"]))
        limit, plan.MAX_STATES = plan.MAX_STATES, 1
        try:
            executor.attempt([("o00", [5, 5])])
            edge = executor.edges[executor.root.key, "o00", (5, 5)]
            edge.child = None                                       # what the executor does when it redoes a prefix
            self.assertEqual(executor.attempt([("o00", [5, 5])])["depth"], 1)
            self.assertIsNotNone(edge.child)
        finally:
            plan.MAX_STATES = limit

    def test_deterministic_failure_asks_for_ik(self):
        executor, layer, _ = self.executor(Rules(["o00"]))
        calls = []
        executor.more = lambda _, name, seed: calls.append((name, seed)) or 0
        for _ in range(3):
            self.assertEqual(executor.attempt([])["needs"], "ik")
        self.assertEqual([c[0] for c in calls], ["t0", "t0"])
        self.assertEqual(len({c[1] for c in calls}), 2)
        self.assertEqual(len({p[3] for p in layer.plans}), 3)       # never the same seed from the same state


if __name__ == "__main__":
    unittest.main()
