"""Planning with a wider grammar: which variants exist, and a replay that knows their rules.

    python -m vheight.p1b.grammar run --methods J0 JV ... (options of vheight.hp.runner)

    M7S, M7X, M6G    as in the fourth study: cells that are empty at the start, every object at most once
    X..  (XV)        the search of M7X, on cells that have become empty as well: the simplest wider domain
    RSC              the search from the last action backwards after Stilman et al. (``reverse``), every object at most once
    JVN              JV that searches with the geometry of a shelf at 0.55 m, whatever the height: the control for the height
    JVS              JV at the true height, but it tells the executor no grasps and postures, like JVN: the partner of that control
    JW               JV with a weaker bound: the objects that stop the target, whether they can be picked or not (ablation)
    JF, JFR          JV, JVR that may also put objects midway between cells (``fine``)
    J..              the search over arrangements (``joint``). J0: grammar of M7X. V: vacated cells. R: one repeated relocation

The number of relocations comes from ``--max-moves``, or from a digit after the name: JV8, M7X5. A plan is checked by the replay of the first study. Only the rules about
the sequence are replaced, by a walk through the arrangements.
"""

from contextlib import contextmanager
import sys

from ..hp import heights, plan, runner
from ..hp.shadow import NUMBER
from ..hp.streams import TARGET
from .fine import between

VARIANTS = {"J0": (False, 0), "JV": (True, 0), "JR": (False, 1), "JVR": (True, 1), "RSC": (True, 0), "JVN": (True, 0), "JVS": (True, 0), "JW": (True, 0), "JF": (True, 0), "JFR": (True, 1)}
FINE = ("JF", "JFR")
SIMPLE = {"XV": "M7X", "SV": "M7S"}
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


def parts(what):
    """The ``use`` of ``plan.solve`` for a variant."""
    from .joint import Grammar, Joint, PlacedMotion, Places
    from .reverse import Reverse
    use = plan.parts()
    source_replay = use.replay
    vacated, repeats = VARIANTS.get(what, (True, 0))

    def replay(*args, **options):
        with rules(vacated, repeats):
            return source_replay(*args, **options)

    use.replay = replay
    if what in SIMPLE:
        use.Search = simple(use.Search)
    else:
        use.Planned, use.Fields = PlacedMotion, Places
        search = Reverse if what == "RSC" else Joint

        def make(view, fields, seed, max_moves, **_):
            if what != "JVN":
                made = search(view, fields, seed, Grammar(max_moves, vacated, repeats))
                made.silent, made.plain = what == "JVS", what == "JW"
                return made
            layer = use.Planned(view, heights.NOMINAL, fields.layer.clock, fields.layer.ik_seed, True)
            use.tune(layer.env)
            layer.smoothing, layer.footprint_first = fields.layer.smoothing, fields.layer.footprint_first
            layer.fields = use.Fields(view, layer)
            made = search(view, layer.fields, seed, Grammar(max_moves, vacated, repeats))
            made.silent = True                                # its postures are those of another height
            return made

        use.Search = make
    return use


def split(name):
    """"JV8" -> ("JV", 8): a method with its own number of relocations. "M7X" -> ("M7X", None)."""
    return (name[:-1], int(name[-1])) if name in LIMITED else (name, None)


def work(item, ctx):
    what, most = split(item["what"])
    item = {**item, "what": what, **({"max_moves": most} if most else {})}
    if what not in VARIANTS and what not in SIMPLE:
        row, trace = runner.work(item, ctx)
    else:
        with between(what in FINE):
            row, trace = runner.work(item, ctx, SIMPLE.get(what, "M7X"), use=parts(what))
    row["method"] = name_of(what, most)
    return row, trace


def name_of(what, most):
    return what + (str(most) if most else "")


if __name__ == "__main__":
    sys.exit(runner.main(function=work, methods=("M6G", "M7S", "M7X", *SIMPLE, *VARIANTS, *LIMITED)))
