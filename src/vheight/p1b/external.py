"""An external planner on our motions: PDDLStream as released, its ``focused`` algorithm with Fast Downward.

Not part of the repository: set ``PDDLSTREAM`` to a checkout of github.com/caelan/pddlstream (GPL) with Fast Downward built.

Everything geometric is the same as in ``joint``. The ways of the target that JV knows at its start are given as facts. A relocation is a
pick of the same clearance fields with a straight carry, or one around what stands there at the start. The planner samples them through a
stream that gives a place with its motions, one for each smallest set of objects that stops them at the start. With each comes the list of the places on which each object would stop it
(facts of a "wild" stream, as in the FFRob example of the library): a look-up in the clearance field. A motion that was not sampled yet
counts as free, that is the optimism of the method. Every object moves at most once, the number of relocations is not limited.
``focused`` plans again after every round of samples and returns a plan only if it uses sampled motions alone. The ``adaptive`` algorithm
binds samples to a plan without looking at such facts and proposed motions that something stops. Two other formulations were far slower: single (motion, object, place) tests as a stream of their own, and places as inputs.

A plan goes to the common executor. A motion that it refuses is withdrawn and the planner is asked again. The CPU of Fast Downward counts.
"""

from collections import Counter
import contextlib
import os
import random
import resource
import sys
import tempfile
import time

import numpy as np

from ..hp.clock import Clock
from ..hp.obstruct import PLACED
from ..hp.shadow import CELLS, CENTRES
from ..hp.streams import TARGET
from .joint import Joint

DOMAIN = """
(define (domain shelf)
  (:requirements :strips :equality)
  (:predicates (Obj ?o) (Cell ?c) (Mover ?o) (Motion ?o ?c ?m) (Way ?m) (Stops ?o ?c ?m) (Any ?m)
               (At ?o ?c) (Taken ?c) (Still ?o) (Done) (Unsafe ?m))
  (:functions (total-cost))
  (:action relocate
    :parameters (?o ?a ?c ?m)
    :precondition (and (Motion ?o ?c ?m) (Cell ?a) (At ?o ?a) (Still ?o) (not (Taken ?c)) (not (Unsafe ?m)))
    :effect (and (At ?o ?c) (Taken ?c) (not (At ?o ?a)) (not (Taken ?a)) (not (Still ?o)) (increase (total-cost) 1)))
  (:action retrieve
    :parameters (?m)
    :precondition (and (Way ?m) (not (Unsafe ?m)))
    :effect (and (Done) (increase (total-cost) 1)))
  (:derived (Unsafe ?m)
    (exists (?o ?c) (and (Any ?m) (Stops ?o ?c ?m) (At ?o ?c))))
)
"""
STREAMS = """
(define (stream shelf)
  (:stream sample-motion :inputs (?o) :domain (Mover ?o) :outputs (?c ?m) :certified (and (Cell ?c) (Motion ?o ?c ?m) (Any ?m)))
)
"""


class FamilyClock(Clock):
    """CPU of this process and of the programs that it has started."""

    @staticmethod
    def _children():
        usage = resource.getrusage(resource.RUSAGE_CHILDREN)
        return usage.ru_utime + usage.ru_stime

    def __init__(self, budget_s=None):
        super().__init__(budget_s)
        self.before = self._children()

    def spent(self):
        return super().spent() + self._children() - self.before


@contextlib.contextmanager
def inside(folder):
    """The library writes its problem files into the working directory."""
    before = os.getcwd()
    os.chdir(folder)
    try:
        yield
    finally:
        os.chdir(before)


class Item:
    """A motion as the planner sees it."""

    def __init__(self, name, move):
        self.name, self.move, self.refused = name, move, False

    def __repr__(self):
        return f"m{id(self) % 10 ** 6}"


class PDDLStream(Joint):
    """Proposes the plans of PDDLStream. Uses ``Joint`` for its ways of the target and its fields only."""

    def _library(self):
        sys.path.insert(0, os.environ["PDDLSTREAM"])
        from pddlstream.algorithms.meta import solve
        from pddlstream.language.constants import And, PDDLProblem
        from pddlstream.language.stream import PartialInputs, StreamInfo, WildOutput
        import options                                         # of Fast Downward's translator, on the path since the first import
        options.invariant_generation_max_candidates = 0        # "o stands on c" as single facts. As one variable per object the list of
                                                               # places that stop a motion is multiplied out and fills the memory
        return solve, And, PDDLProblem, WildOutput, {"sample-motion": StreamInfo(opt_gen_fn=PartialInputs(unique=True))}   # every object its own place

    def items(self, name, cell):
        """Motions of ``name`` to ``cell``, computed once, handed out one by one."""
        f, key = self.fields, (name, cell)
        if key not in self._items:
            picks = f.evaluate(name, list(f.grasps(name)))
            line, others = [f._grasp_xy(name), CENTRES[cell]], {o: c for o, c in f.start.items() if o != name}
            pairs = [(p, line) for p in picks]
            for a in sorted({p.grasp["azimuth_deg"] for p in picks}):
                route = f.route(name, a, CELLS[cell], others)
                if route is not None and len(route) > 2:
                    pairs += [(p, route) for p in picks if p.grasp["azimuth_deg"] == a]
            found = [m for k in range(0, len(pairs), 16) for m in f.moves(pairs[k:k + 16], CELLS[cell]) if m]
            found.sort(key=lambda m: len(f.blockers(m.margin, others)))
            self._items[key] = [Item(name, m) for m in found]
        return self._items[key]

    def next(self):
        began = self.fields.layer.clock.spent()
        try:
            return self._plan()
        finally:
            self.counters["cpu_s"] += self.fields.layer.clock.spent() - began

    def _plan(self):
        solve, And, PDDLProblem, WildOutput, info = self._library()
        f, clock = self.fields, self.fields.layer.clock
        if not hasattr(self, "_items"):
            self._items, self._samplers, self._given = {}, {}, []
            self.straight_ways()
            for size in range(1, self.grammar.moves + 1):
                self.ways_around(size)
            self._target = [Item(TARGET, m) for m in self._ways]
        else:
            self.refuse()
        cells, names = [f"c{k}" for k in range(len(CELLS))], [*self.objects, TARGET]
        number = {c: k for k, c in enumerate(cells)}

        room = {n: f.radius[n] + PLACED * (np.arange(len(CELLS)) != f.start[n]) for n in names}

        def stops(m):
            return [("Stops", n, cells[k], m) for n in names if n != m.name for k in np.flatnonzero(m.move.margin < room[n]) if k == f.start[n] or n != TARGET and k != self.goal]

        def facts(some):
            """The motion itself is among the facts as well: ``focused`` keeps what a stream certifies out of the next plans until its
            complexity is reached again, facts of a wild stream are seen at once."""
            return [fact for c, m in some for fact in (("Cell", c), ("Any", m), ("Motion", m.name, c, m), *stops(m))]

        def batch(some):
            self._given += some
            return some, facts(some)

        def motions(o):
            """What was sampled for an earlier plan of this pass is given at the start, the sampler goes on where it was."""
            return self._samplers.setdefault(o, sampler(o))

        def sampler(o):
            """One cell after the other in random order, each with one motion for each smallest set of objects that stops it at the start."""
            waiting, dice = [], random.Random(f"{self.seed}|{self.passes}|{o}")
            for c in dice.sample([k for k in range(len(CELLS)) if k != f.start[o] and k not in (self.goal, f.start[TARGET])], len(CELLS) - 3):
                clock.check()
                batches = {}
                for m in self.items(o, c):
                    if not m.refused:
                        batches.setdefault(f.blockers(m.move.margin, {n: k for n, k in f.start.items() if n != o}), []).append((cells[c], m))
                kinds = [batches[k] for k in batches if not any(j < k for j in batches)]
                if kinds:
                    waiting.append(kinds)
                    yield WildOutput(*batch([k.pop(0) for k in kinds]))
            while waiting:
                kinds = [k for k in waiting.pop(0) if k]
                if kinds:
                    waiting.append(kinds)
                    yield WildOutput(*batch([k.pop(0) for k in kinds]))

        init = [("Obj", n) for n in names] + [("Mover", n) for n in self.objects] + [("Cell", cells[f.start[n]]) for n in self.objects]
        init += [("At", n, cells[f.start[n]]) for n in names] + [("Still", n) for n in self.objects]
        init += [("Taken", cells[f.start[n]]) for n in names] + [("Taken", cells[self.goal])]
        ways = [m for m in self._target if not m.refused]
        init += [(k, m) for m in ways for k in ("Way", "Any")] + [fact for m in ways for fact in stops(m)]
        init += facts([(c, m) for c, m in self._given if not m.refused])
        problem = PDDLProblem(DOMAIN, {}, STREAMS, {"sample-motion": motions}, init, And(("Done",)))
        self.counters["calls"] += 1
        with tempfile.TemporaryDirectory() as folder, inside(folder), open(os.environ.get("PDDLSTREAM_LOG", os.devnull), "a", 1) as sink, contextlib.redirect_stdout(sink):
            plan, *_ = solve(problem, algorithm="focused", stream_info=info, unit_costs=False, max_time=max(1.0, clock.left()), planner=os.environ.get("PDDLSTREAM_PLANNER", "ff-astar2"), max_planner_time=30, verbose="PDDLSTREAM_LOG" in os.environ)
        clock.check()
        if plan is None:
            self.counters["no_plan"] += 1
            self.passes += 1
            self.more_starts(self.passes)
            del self._items
            return None
        self._last = [a.args[-1] for a in plan]
        self.hints = [[m.move.hint] for m in self._last]
        return [[a.args[0], list(CELLS[number[a.args[2]]])] for a in plan[:-1]], "pddlstream"

    def refuse(self):
        report = self._report
        if report is not None and not report["solved"]:
            self._last[report["depth"]].refused = True
            self.counters["motions_refused"] += 1
