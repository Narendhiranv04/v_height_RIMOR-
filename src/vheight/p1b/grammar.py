"""Planning with a wider grammar: which variants exist, and a replay that knows their rules.

    python -m vheight.p1b.grammar run --methods J0 JV ... (options of vheight.hp.runner)

    M7S, M7X, M6G    as in the fourth study: cells that are empty at the start, every object at most once
    X..  (XV)        the search of M7X, on cells that have become empty as well: the simplest wider domain
    XL               XV with its orders drawn one by one, best first, and only while the questions of the round last. Same choices in the
                     same order as XV, without listing 8! orders first (control added after the independent review)
    XA               XL that goes on after its first plan, as JA does: new samples, one relocation less, until the time is over
    JXA              JV until its first plan, then XA for a shorter one: two planners that use all of the time (both after review P1B-FR)
    XC, JXC          XL and JXA without the random sequences that M7 hands to the executor now and then, and without giving up before the
                     time is over; JXC also hands over when JV gives up without a plan (after review P1B-FR2)
    RSC              the search from the last action backwards after Stilman et al. (``reverse``), every object at most once
    JVN              JV that searches with the geometry of a shelf at 0.55 m, whatever the height: the control for the height
    JVS              JV at the true height, but it tells the executor no grasps and postures, like JVN: the partner of that control
    JVT              JVS with a layer of its own at the true height, as JVN has one at 0.55 m: nothing computed is shared with the
                     executor (control added after the independent review)
    JDT, JDN         JD that searches in a layer of its own, at the true height and at 0.55 m; JXT, JXN the same for JXC (``p1b-guidance-v1``)
    JDH              JD that searches in a layer of its own at the height that the job names (``search_h``), the only thing that changes between the
                     conditions of ``p1b-resolution-v1``. At the true height it is JDT, at 0.55 m JDN
    JW               JV with a weaker bound: the objects that stop the target, whether they can be picked or not (ablation)
    JF, JFR          JV, JVR that may also put objects midway between cells (``fine``)
    JT, JP           JV that asks the slow postures of the target, or of everything, from the start (development)
    JA, JAn          JV that goes on after its first plan: new samples, one relocation less (``anytime``). JAn: slow postures late, as in JV
    JTA, JTD         JA and JD that ask the slow postures of the target from the start, as JT
    JDr, JTDr        JD, JTD whose ways are asked around sets of objects drawn at random (ablation)
    JD               JA that also asks for ways of the target around what was put down, where the bound had dropped a step
    PS               PDDLStream as released, on the same motions (``external``; needs a checkout of it)
    J..              the search over arrangements (``joint``). J0: grammar of M7X. V: vacated cells. R: one repeated relocation

The number of relocations comes from ``--max-moves``, or from a digit after the name: JV8, M7X5. A plan is checked by the replay of the first study. Only the rules about
the sequence are replaced, by a walk through the arrangements.
"""

from contextlib import contextmanager
from heapq import heappop, heappush
import sys

from ..hp import heights, plan, runner
from ..hp.shadow import NUMBER
from ..hp.streams import TARGET
from . import arms
from .fine import between

VARIANTS = {"J0": (False, 0), "JV": (True, 0), "JR": (False, 1), "JVR": (True, 1), "RSC": (True, 0), "JVN": (True, 0), "JVS": (True, 0), "JVT": (True, 0), "JW": (True, 0), "JF": (True, 0), "JFR": (True, 1),
            "JT": (True, 0), "JP": (True, 0), "JA": (True, 0), "JAn": (True, 0), "JD": (True, 0), "JTA": (True, 0), "JTD": (True, 0), "JDr": (True, 0), "JTDr": (True, 0), "PS": (True, 0), "JXA": (True, 0), "JXC": (True, 0),
            "JDT": (True, 0), "JDN": (True, 0), "JXT": (True, 0), "JXN": (True, 0), "JDH": (True, 0)}
ANYTIME = ("JA", "JAn", "JD", "JTA", "JTD", "JDr", "JTDr", "XA", "JXA", "JXC", "JDT", "JDN", "JXT", "JXN", "JDH")
FINE = ("JF", "JFR")
SIMPLE = {"XV": "M7X", "SV": "M7S", "XL": "M7X", "XA": "M7X", "XC": "M7X"}
GUIDANCE = ("JDT", "JDN", "JXT", "JXN", "JDH")              # samples of their own in the search, and they do not give up before the time is over
_AT = lambda h: h, lambda h: heights.NOMINAL
APART = {"JVT": _AT[0], "JVN": _AT[1], "JDT": _AT[0], "JDN": _AT[1], "JXT": _AT[0], "JXN": _AT[1]}      # height of the geometry in a layer of its own
LIMITED = tuple(m + str(k) for m in ("M6G", "M7S", "M7X", *SIMPLE, *VARIANTS) for k in (5, 6, 7, 8))


def faults(view, sequence, vacated, repeats):
    """What is wrong with ``sequence`` under the wider rules, in the words of ``hv.bank.violations``."""
    where = {n: tuple(c) for n, c in view["initial_cells"].items()}
    first, moved, bad = set(where.values()), [], []
    for name, cell in sequence:
        cell = tuple(cell)
        if name not in where:
            return ["unknown_object"]
        if name == TARGET:
            bad.append("target_moved")
        if cell not in NUMBER:
            bad.append("not_support_cell")
        if cell in where.values():
            bad.append("occupied")
        if not vacated and cell in first:
            bad.append("initially_occupied")
        moved.append(name)
        where[name] = cell
    if len(moved) - len(set(moved)) > repeats:
        bad.append("object_twice")
    if tuple(view["goal"]) in {c for n, c in where.items() if n != TARGET}:
        bad.append("goal_cell")
    return bad


@contextmanager
def rules(vacated, repeats):
    from ..hv import bank
    before = bank.violations
    bank.violations = lambda view, sequence: faults(view, sequence, vacated, repeats)
    try:
        yield
    finally:
        bank.violations = before


def simple(base):
    """The search of M7 that may also put an object where a moved one stood. Nothing else changes."""
    from ..hp.shadow import CELLS

    class Vacated(base):
        def _open_cells(self, name, where):
            left = [CELLS[c] for o, c in self.fields.start.items() if where.get(o) != c and c not in where.values()]
            return [*self.cells, *left]
    return Vacated


class Orders:
    """The orders of ``Search.orders``, in the same order, found when they are asked for. Best first over beginnings: the fewest free
    picks of a beginning can only fall when it grows. Ends when the round has asked all its questions, after which ``_place`` would
    look at the other orders without being able to try a cell."""

    def __init__(self, search, subset, questions):
        self.search, self.subset, self.questions = search, tuple(subset), questions
        self.found, self.heap, self.free = [], [(-10 ** 9, ())], {}

    def _more(self):
        s = self.search
        while self.heap:
            s.fields.layer.clock.check()
            worst, order = heappop(self.heap)
            if len(order) == len(self.subset):
                self.found.append(order)
                return True
            gone = frozenset(order)
            for name in self.subset:
                if name in gone:
                    continue
                if (gone, name) not in self.free:
                    self.free[gone, name] = len(s._free_picks(name, {o: c for o, c in s.fields.start.items() if o != name and o not in gone}))
                if self.free[gone, name]:
                    heappush(self.heap, (max(worst, -self.free[gone, name]), (*order, name)))
        return False

    def __iter__(self):
        asked, k = self.search.counters["actions"], 0
        while (k < len(self.found) or self._more()) and self.search.counters["actions"] - asked < self.questions:
            yield self.found[k]
            k += 1


def lazy(base):
    from ..hp.obstruct import QUERIES

    class Lazy(simple(base)):
        def _place(self, subset, number, dead=()):
            self._number = number
            return super()._place(subset, number, dead)

        def orders(self, subset):
            return Orders(self, subset, QUERIES * (self._number + 1))
    return Lazy


def going(base):
    """The lazy search that does not end after its first plan. The limit of ``plan.solve`` makes it look for shorter ones only."""
    class Going(lazy(base)):
        def next(self):
            while True:
                self.fields.layer.clock.check()
                item = super().next()
                if item is not None or not self.improving:
                    return item
        improving = property(lambda self: self.limit < self.most)

        def __init__(self, view, fields, seed, max_moves, **options):
            super().__init__(view, fields, seed, max_moves, **options)
            self.most = max_moves
    return Going


def plain(base):
    """The lazy search with its own proposals only. It never gives up: an empty round is followed by one with new samples."""
    class Plain(going(base)):
        improving = True

        def _unguided(self):
            self.asked = 0
    return Plain


class Relay:
    """``first`` until it has a plan, then ``begin()``, on the same fields: what the first one computed is free for the second.
    ``rounds``: hand over as well after so many empty rounds."""

    silent = False                                   # no hints for the executor

    def __init__(self, first, begin, rounds=None):
        self.now, self.before, self.begin, self.most, self.rounds, self.empty = first, None, begin, first.limit, rounds, 0

    def next(self):
        if self.before is None:
            item = self.now.next() if self.limit == self.most else None
            self.empty = 0 if item else self.empty + 1
            if item or self.limit == self.most and self.empty != self.rounds:
                return item
            limit, self.before = self.limit, self.now
            self.now.fields.chains.patient = False
            self.now = self.begin()
            self.limit = limit
        return self.now.next()

    def tell(self, source, report):
        self.now.tell(source, report)

    limit = property(lambda self: self.now.limit, lambda self, value: setattr(self.now, "limit", value))
    hints = property(lambda self: None if self.silent else getattr(self.now, "hints", None))
    passes = property(lambda self: self.now.passes)

    @property
    def counters(self):
        one = self.before.counters if self.before else {}
        return {**one, **self.now.counters, "cpu_s": one.get("cpu_s", 0.0) + self.now.counters["cpu_s"]}


def parts(what, prove=False, search_h=None):
    """The ``use`` of ``plan.solve`` for a variant. ``prove``: a method that goes on after its first plan ends as soon as the plane
    shows that no plan has fewer relocations (``planar.fewest``). In comparisons it is off, so that all of them use the same time. ``search_h``: height of the geometry in the search
    of JDH. It has no default, so that a job that forgot it cannot pass for the true height."""
    from .anytime import Guessing, Rerouting, Tightening
    from .joint import Grammar, Joint, PlacedMotion, Places
    from .reverse import Reverse
    use = plan.parts()
    source_replay = use.replay
    vacated, repeats = VARIANTS.get(what, (True, 0))
    if (what == "JDH") != (search_h is not None):
        raise ValueError("JDH needs the height of its search, no other method takes one")
    apart = {**APART, "JDH": lambda h: float(search_h)}

    def replay(*args, **options):
        with rules(vacated, repeats):
            return source_replay(*args, **options)

    use.replay = replay
    if what in SIMPLE:
        use.Search = {"XL": lazy, "XA": going, "XC": plain}.get(what, simple)(use.Search)
        if what == "XA" and not prove:
            use.fewest = lambda *_: 0
    else:
        second, use.Planned, use.Fields = (plain if what in ("JXC", "JXT", "JXN") else going)(use.Search), PlacedMotion, Places
        search = Reverse if what == "RSC" else Rerouting if what in ("JD", "JTD", "JDT", "JDN", "JDH") else Guessing if what in ("JDr", "JTDr") else Tightening if what in ANYTIME else Joint
        if what == "PS":
            from .external import FamilyClock, PDDLStream
            use.Clock, search = FamilyClock, PDDLStream
        if what in ANYTIME and not prove:
            use.fewest = lambda *_: 0
        if what in GUIDANCE:
            use.empty_passes = float("inf")

        def relay(view, fields, seed, max_moves, rounds, **options):
            return Relay(Joint(view, fields, seed, Grammar(max_moves, vacated, repeats)), lambda: second(view, fields, seed, max_moves, **options), rounds)

        def make(view, fields, seed, max_moves, **options):
            if what in ("JXA", "JXC"):
                return relay(view, fields, seed, max_moves, plan.EMPTY_PASSES if what == "JXC" else None, **options)
            if what not in apart:
                made = search(view, fields, seed, Grammar(max_moves, vacated, repeats))
                made.silent, made.plain = what == "JVS", what == "JW"
                made.patient = what != "JAn"
                if what in ("JT", "JTA", "JTD", "JTDr"):
                    fields.unhurried.add(TARGET)
                if what == "JP":
                    fields.chains.patient = True
                return made
            layer = use.Planned(view, apart[what](fields.layer.h), fields.layer.clock, fields.layer.ik_seed + (500 if what in GUIDANCE else 0), True)
            use.tune(layer.env)
            layer.smoothing, layer.footprint_first = fields.layer.smoothing, fields.layer.footprint_first
            layer.fields = use.Fields(view, layer)
            use.layers = fields.layer, layer                   # for the audit of every run
            made = relay(view, layer.fields, seed, max_moves, plan.EMPTY_PASSES, **options) if what in ("JXT", "JXN") else search(view, layer.fields, seed, Grammar(max_moves, vacated, repeats))
            made.silent = True                                # its postures are not the executor's
            return made

        use.Search = make
    return use


def separation(executor, search):
    """What a run of a search with a layer of its own reports: the two heights, and whether anything computed is shared."""
    kept = lambda x: {"simulator": x.env, "motions": x._arm_chains, "postures": x._solved, "fields": x.fields, "clearances": x.fields._maps, "picks": x.fields._picks}
    a, b = kept(executor), kept(search)
    return {"executor_h": executor.h, "search_h": search.h, "shared": [k for k in a if a[k] is b[k]], "ik_seeds": [executor.ik_seed, search.ik_seed]}


def split(name):
    """"JV8" -> ("JV", 8): a method with its own number of relocations. "M7X" -> ("M7X", None)."""
    return (name[:-1], int(name[-1])) if name in LIMITED else (name, None)


def work(item, ctx):
    what, most = split(item["what"])
    item = {**item, "what": what, **({"max_moves": most} if most else {})}
    if what in ANYTIME:
        item["first_only"] = False                             # ``--first-only`` is meant for the others: these end with the budget
    if what not in VARIANTS and what not in SIMPLE:
        row, trace = runner.work(item, ctx)
    else:
        with between(what in FINE):
            use = parts(what, search_h=item.get("search_h"))
            row, trace = runner.work(item, ctx, SIMPLE.get(what, "M7X"), use=use, in_time=True)
            if hasattr(use, "layers"):
                row["layers"] = separation(*use.layers)
    row["method"] = name_of(what, most)
    return row, trace


def name_of(what, most):
    return what + (str(most) if most else "")


if __name__ == "__main__":
    arms.select()                                              # another arm, if VHEIGHT_ARM names one
    sys.exit(runner.main(function=work, methods=("M6G", "M7S", "M7X", *SIMPLE, *VARIANTS, *LIMITED)))
