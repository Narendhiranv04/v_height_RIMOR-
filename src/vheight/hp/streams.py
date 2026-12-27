"""Sequence streams of methods M1-M5 (protocol section 7). Pure: no MuJoCo import.

A stream proposes discrete sequences ``[[object, [row, col]], ...]`` and knows nothing about
execution. ``next()`` returns ``(sequence, source)`` or None at the end of a pass over the sequences
that ``limit`` still allows. ``limit`` is the largest length; the executor lowers it after an
incumbent. Every sequence is legal under ``hv.bank.violations``, whose limit of three moves is replaced by the query's own.
"""

from itertools import combinations, permutations

import numpy as np

from ..hv.bank import SIDE, TARGET, violations

LAZY = ("M6L", "M6V", "M6U")        # M6G with IK only where the hand has room; also wider limits; also hints (v4)
MATCHED = ("M6B", "M6H", "M6W", *LAZY)    # M6G with batched carries; also hints to the executor; also wider limits
NEW = ("M6", "M6C", "M6N", "M6F", "M6G", *MATCHED)    # the v2 method; without repairs; with guidance at the nominal height; on the primitives of M7; that without free moves in the guidance
FIELDS = ("M7", "M7R", "M7L", "M7E", "M7X", "M7S", "M7O", "M7T", "M7P")    # search over clearance fields; ablations: cells in random order, no lessons, free moves left to the executor, M7L and M7E together; M7S, M7O (v4): M7X with carries one by one, with cheap orders of sets and cells, on a complete motion table that is not charged, with slow postures for objects that have no other pick
ABLATION = ("M4s", "M4r", "M4c")    # M4 with M6's shorter smoothing; also one geometry cache; also hand room first and remembered blockers
LEARNED = ("R0", "R1", "R2", "R1t", "R2t", "R2m", "R3", "R3l", "R3p", "R3c", "R4", "R0b", "R0s", "R0h", "R2ts", "R2th", "R3lh", "R4s", "R4h", "R4u", "R4n")    # RIMOR's networks (rimor.py, protocol rimor-hr-v1)
METHODS = ("M1", "M2", "M3", "M4", "M5", "M3R", "M4H", "M3H", "M4X", "M3X", *NEW, *FIELDS, *ABLATION, *LEARNED)    # M4X, M3X: contact but no free moves; M4H, M3H: post hoc controls, M4 and M3 blind to arm-object contact
GUIDED = ("M3", "M4", "M3R", "M4H", "M3H", "M4X", "M3X", *NEW, *ABLATION)
MAX_MOVES = 3
UNGUIDED_EVERY = 5            # every fifth sequence of M3 and M4 comes from M5
CELL_TRIES = 12               # relocation questions per level of one depth-first search
QUESTIONS = 60                # questions about cells per subset and pass
PATIENCE = 100                # so many cell questions without a proposal also give M5 a turn
REPAIRS = 3                   # M6: further placements of one subset after failed ones, per pass
PICK = ("ik", "approach", "lift", "free_move")       # stages in which an object has not left its place
RANDOM_LENGTHS = (0, 1, 2, 3, 1, 2, 3, 1, 2, 3)


def movable(view):
    return sorted(o["id"] for o in view["objects"] if o["id"] != TARGET)


def free_cells(view):
    taken = {tuple(c) for c in view["initial_cells"].values()} | {tuple(view["goal"])}
    return [(r, c) for r in range(SIDE) for c in range(SIDE) if (r, c) not in taken]


def as_sequence(pairs):
    return [[name, [int(v) for v in cell]] for name, cell in pairs]


def culprit(sequence, report):
    """The decision a failed step depended on: (steps before, object) or (steps before, object, cell)."""
    depth, name = report["depth"], report["object"]
    before = tuple((n, tuple(c)) for n, c in sequence[:depth])
    if name == TARGET or before and report["stage"] in PICK:
        return before, name
    return before, name, tuple(sequence[depth][1])


class Stream:
    def tell(self, source, report):
        """Only M6 listens to the executor."""


class Fixed(Stream):
    """M1 (one recorded sequence) and M2 (the recorded bank), round robin."""

    def __init__(self, view, sequences, source, max_moves=MAX_MOVES):
        self.sequences = [as_sequence(s) for s in sequences]
        if not self.sequences or any(len(s) > max(max_moves, MAX_MOVES) or set(violations(view, s)) - {"length"} for s in self.sequences):
            raise ValueError("The recorded sequence is not legal in this scene")
        self.source, self.limit, self.passes, self.at = source, max_moves, 0, 0

    def next(self):
        while self.at < len(self.sequences):
            sequence, slot = self.sequences[self.at], self.at
            self.at += 1
            if len(sequence) <= self.limit:
                return sequence, f"{self.source}:{slot}"
        self.at, self.passes = 0, self.passes + 1
        return None


class Random(Stream):
    """M5: legal sequences without geometry, a fixed share per length, uniform within a length.

    Without repetition within a pass, except that the direct plan returns with its share.
    """

    def __init__(self, view, seed, max_moves=MAX_MOVES):
        self.objects, self.cells = movable(view), free_cells(view)
        self.rng, self.limit, self.passes, self.turn = np.random.default_rng([seed, 5]), max_moves, 0, 0
        self.seen = {}

    def count(self, length):
        """Number of legal sequences of this length."""
        n = 1
        for k in range(length):
            n *= max(len(self.objects) - k, 0) * max(len(self.cells) - k, 0)
        return n

    def exhausted(self, length):
        return len(self.seen.get(length, ())) >= self.count(length)

    def next(self):
        if all(self.exhausted(k) for k in range(self.limit + 1)):
            self.seen, self.passes, self.turn = {}, self.passes + 1, 0
            return None
        while True:
            length = RANDOM_LENGTHS[self.turn % len(RANDOM_LENGTHS)]
            self.turn += 1
            if length > self.limit or (self.exhausted(length) and length):
                continue
            seen = self.seen.setdefault(length, set())
            while True:
                names = self.rng.permutation(len(self.objects))[:length]
                cells = self.rng.permutation(len(self.cells))[:length]
                pick = tuple((self.objects[i], self.cells[j]) for i, j in zip(names, cells))
                if pick not in seen or not length:
                    break
            seen.add(pick)
            return as_sequence(pick), "random"


class Sweep(Stream):
    """M3 and M4: subset sweep (protocol section 6). ``hypo`` answers the questions; its height is the
    only difference between the two methods.

    ``hypo`` needs ``target(moved, removed, seed)``, ``relocation(name, cell, moved, arm, seed)``,
    ``stuck(name, moved)`` and ``new_pass(number)``.
    One pass proposes at most one sequence per kept subset, smaller subsets first.
    """
    cell_tries, questions = CELL_TRIES, QUESTIONS

    def __init__(self, view, hypo, seed, max_moves=MAX_MOVES, rank_subsets=False, rank_cells=False, lazy=False, repairs=0):
        self.objects, self.cells = movable(view), free_cells(view)
        self.hypo, self.seed, self.limit = hypo, seed, max_moves
        self.rank_subsets, self.rank_cells, self.lazy = rank_subsets, rank_cells, lazy
        self.repairs, self.report = repairs, None         # M6: how the executor fared with the last proposal
        self.unguided = Random(view, seed, max_moves)
        self.passes, self.given, self.asked = 0, 0, 0
        self.counters = {"subsets_asked": 0, "subsets_kept": 0, "subsets_without_sequence": 0}
        self._pass, self._dry, self._conflicts, self._blocks = None, False, None, {}

    def next(self):
        if self._dry or (self.given + 1) % UNGUIDED_EVERY == 0:        # also after a pass without a proposal
            self._dry = False
            item = self._unguided()
            if item is not None:
                return item
        if self._pass is None:
            if self.passes:
                self.hypo.new_pass(self.passes)
            self._pass, self._dry = self._sweep(self.passes), True
        for sequence in self._pass:
            if sequence is None:                       # many questions without a proposal
                item, self._dry = self._unguided(), False
                if item is not None:
                    return item
            elif len(sequence) <= self.limit:
                self.given, self.asked, self._dry = self.given + 1, 0, False
                return sequence, "sweep"
        self._pass, self.passes = None, self.passes + 1
        return None

    def _unguided(self):
        self.asked, self.unguided.limit = 0, self.limit
        item = self.unguided.next()
        self.given += item is not None
        return item

    def _sweep(self, number):
        for size in range(len(self.objects) + 1):
            if size > self.limit:
                return
            for subset in (self._as_found if self.lazy else self._all_first)(size, number):
                if size > self.limit:
                    return
                self.counters["subsets_kept"] += 1
                if self.repairs:
                    yield from self._with_repairs(subset, number)
                    continue
                sequence = self._place(subset, number)
                if sequence is None:
                    self.counters["subsets_without_sequence"] += 1
                    if self.asked >= PATIENCE:
                        yield None
                else:
                    yield sequence

    def _with_repairs(self, subset, number):
        """M6: stay with a subset that the guidance keeps while its placements fail in execution.

        A step that failed because a capped path search ended is asked again at once; the executor then
        searches longer. If it still fails, exactly the decision it depended on is taken back: a step that
        never left its place blames the placements before it, so the last of them changes (or the order);
        any other failure blames its own cell. The search is otherwise the same depth-first search, so
        the executed prefix in front of the changed decision is kept. Nothing is excluded for good: the next
        pass starts without ``dead``.
        """
        dead = set()
        for number_of_tries in range(self.repairs + 1):
            sequence = self._place(subset, number, dead)
            if sequence is None:
                self.counters["subsets_without_sequence"] += not number_of_tries
                if self.asked >= PATIENCE:
                    yield None
                return
            self.counters["repairs"] = self.counters.get("repairs", 0) + bool(number_of_tries)
            for again in (False, True):
                if again:
                    self.counters["longer_searches"] = self.counters.get("longer_searches", 0) + 1
                self.report = None
                yield sequence
                if self.report is None or self.report["solved"]:
                    return
                if self.report["needs"] != "path":
                    break
            dead.add(culprit(sequence, self.report))

    def tell(self, source, report):
        """What the executor made of the last proposal."""
        if source == "sweep":
            self.report = report

    def _all_first(self, size, number):
        """The kept subsets of one size, after every one has been asked."""
        kept = []
        for subset in self._subsets(size):
            self.counters["subsets_asked"] += 1
            answer = self.hypo.target(removed=subset, seed=number)
            if answer.ok:
                kept.append((not answer.sure, subset))
        yield from (subset for _, subset in sorted(kept, key=lambda item: item[0]))      # stable

    def _as_found(self, size, number):
        """The same subsets, each as soon as it is found; those with an open free move last."""
        unsure = []
        for subset in self._subsets(size):
            if size > self.limit:
                return
            self.counters["subsets_asked"] += 1
            answer = self.hypo.target(removed=subset, seed=number)
            if answer.ok and answer.sure:
                yield subset
            elif answer.ok:
                unsure.append(subset)
        yield from unsure

    def _rng(self, number, *key):
        return np.random.default_rng([self.seed, 3, number, *key])

    def _place(self, subset, number, dead=()):
        """First complete sequence of a depth-first search over orders and cells, or None. ``dead``: see
        ``_with_repairs``."""
        rng = self._rng(number, *(self.objects.index(n) for n in subset))
        orders = list(permutations(subset))
        left = [self.questions]

        def search(order, moved, arm, before=()):
            if not order:
                return None if (before, TARGET) in dead else []
            name, later = order[0], order[1:]
            cells = [c for c in (self.cells[k] for k in rng.permutation(len(self.cells))) if c not in moved.values()]
            if self.rank_cells:
                cells.sort(key=lambda c: self._blocked(name, c, subset))
            if (before, name) in dead:
                return None
            for cell in cells[:self.cell_tries]:
                if (before, name, cell) in dead:
                    continue
                if left[0] <= 0 or self.hypo.stuck(name, moved):
                    return None
                left[0] -= 1
                self.asked += 1
                there = {**moved, name: cell}
                if not self.hypo.target(there, later, seed=number).ok:
                    continue
                answer = self.hypo.relocation(name, cell, moved, arm, seed=number)
                if not answer.ok:
                    continue
                rest = search(later, there, answer.arm, (*before, (name, cell)))
                if rest is not None:
                    return [(name, cell), *rest]
            return None

        for k in rng.permutation(len(orders)):
            found = search(orders[k], {}, None)
            if found is not None:
                return as_sequence(found)
        return None

    # -- optional rankings, off by default

    def _subsets(self, size):
        subsets = list(combinations(self.objects, size))
        if self.rank_subsets and 0 < size < len(self.objects):
            if self._conflicts is None:
                self._conflicts = self.hypo.target_conflicts()
            subsets.sort(key=lambda s: -sum(c <= set(s) for c in self._conflicts))     # stable
        return subsets

    def _blocked(self, mover, cell, subset):
        """How many hand poses of the target and of the other objects of ``subset`` the cell blocks."""
        total = 0
        for name in (TARGET, *(n for n in subset if n != mover)):
            key = mover, cell, name
            if key not in self._blocks:
                self._blocks[key] = self.hypo.blocked_grasps(mover, cell, name)
            total += self._blocks[key]
        return total


def make(method, view, seed, *, hypo=None, record=None, max_moves=MAX_MOVES, rank_subsets=False, rank_cells=False):
    """The stream of a method. Only M1 and M2 take a frozen ``record``: {"sequence": ...} or {"plans": ...}."""
    if method not in METHODS:
        raise ValueError(f"Unknown method {method}")
    if (record is not None) != (method in ("M1", "M2")):
        raise ValueError("M1 and M2 need their frozen record; the other methods must not see one")
    if method == "M1":
        return Fixed(view, [record["sequence"] or []], "original", max_moves)
    if method == "M2":
        return Fixed(view, [p["sequence"] for p in record["plans"]] or [[]], "bank", max_moves)
    if method == "M5":
        return Random(view, seed, max_moves)
    return Sweep(view, hypo, seed, max_moves, rank_subsets, rank_cells, lazy=method in NEW,
                 repairs=REPAIRS if method in ("M6", "M6N", "M6F", "M6G", *MATCHED) else 0)
