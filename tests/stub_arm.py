"""Real search, fields and plane on scenes without a simulator. The arm is a stub that can do whatever the hand has room for, except the
motions that a test forbids. So the best plan of a small scene can be found by trying everything. After a harness of review P1B-R."""

import random
import sys
import types

import numpy as np

try:
    import scipy.ndimage                                          # noqa: F401
except ImportError:                                               # host without scipy: the one function that is used
    def label(a, structure=None):
        a = np.asarray(a, bool)
        out, n = np.zeros(a.shape, int), 0
        for start in zip(*np.nonzero(a)):
            if out[start]:
                continue
            n += 1
            out[start], todo = n, [start]
            while todo:
                x, y = todo.pop()
                for u in range(max(x - 1, 0), min(x + 2, a.shape[0])):
                    for v in range(max(y - 1, 0), min(y + 2, a.shape[1])):
                        if a[u, v] and not out[u, v]:
                            out[u, v] = n
                            todo.append((u, v))
        return out, n
    scipy = types.ModuleType("scipy")
    scipy.ndimage = types.ModuleType("scipy.ndimage")
    scipy.ndimage.label = label
    sys.modules.update({"scipy": scipy, "scipy.ndimage": scipy.ndimage})

from vheight.hp.clock import Deadline
from vheight.hp.obstruct import Move, Pick, slack
from vheight.hp.planar import Planar, cell_xy
from vheight.hp.shadow import CELLS, NUMBER
from vheight.p1b import joint

EIGHT = [0., 45., 90., 135., 180., 225., 270., 315.]


class Clock:
    """Counts questions instead of seconds."""

    def __init__(self, most=10 ** 9):
        self.left = most

    def check(self):
        self.left -= 1
        if self.left < 0:
            raise Deadline


class Layer:
    ghost = joint.PlacedMotion.ghost

    def __init__(self, view, azimuths, most):
        self.clock, self.counters, self.azimuths, self.ik_seed, self.n_random = Clock(most), {}, azimuths, 0, 0
        self.initial = {n: np.array([*cell_xy(c), 0.]) for n, c in view["initial_cells"].items()}
        self.env = types.SimpleNamespace(q_ready=np.zeros(1))

    def grasps(self, name, position=None):
        return {i: {"id": i, "azimuth_deg": a, "position": self.initial[name].copy(), "open_width": .05} for i, a in enumerate(self.azimuths)}


class Fields(joint.Places):
    """``late`` {(name, azimuth)}: picks that only a patient arm finds. ``refused`` (move) -> bool: carries that the arm cannot do."""

    def __init__(self, view, azimuths, late=(), refused=lambda move: False, most=10 ** 9):
        self.view, self.layer = view, Layer(view, azimuths, most)
        self.env, self.planar, self.goal = self.layer.env, Planar(view), tuple(view["goal"])
        self.radius, self.start = self.planar.radius, {n: NUMBER[tuple(c)] for n, c in view["initial_cells"].items()}
        self.slack = slack(self.start)
        self._maps, self._picks, self._grasps, self._moves, self._routes, self._templates = {}, {}, {}, {}, {}, {}
        self._hands, self._asked, self._enter, self._solved = {}, {}, {}, {}
        self.counters, self.unhurried, self.scalar, self.entry = {"picks": 0, "moves": 0, "routes": 0}, set(), False, False
        self.chains, self.late, self.refused = types.SimpleNamespace(patient=False), set(late), refused

    def evaluate(self, name, ids):
        asked, known = self._asked.setdefault(name, set()), self._picks.setdefault(name, [])
        for i in ids:
            if i not in asked:
                asked.add(i)
                g = self.grasps(name)[i]
                if self.chains.patient or (name.partition("@")[0], g["azimuth_deg"]) not in self.late:
                    known.append(Pick(name, g, 0, np.zeros(1), [np.zeros(1)], np.zeros(1), self.at_pick(name, g["azimuth_deg"])))
        return known

    def moves(self, pairs, cell):
        made = [Move(p, r, np.minimum(p.margin, self.along(p.name, p.grasp["azimuth_deg"], r)), [np.zeros(1)]) for p, r in pairs]
        return [None if self.refused(m) else m for m in made]

    def new_starts(self, names, seed):
        self._picks.clear()
        self._asked.clear()


def scene(seed, n):
    return scene_of(random.Random(seed), n)


def scene_of(rng, n):
    cells, names = rng.sample(CELLS, n + 2), ["t0", *(f"o{k:02d}" for k in range(n))]
    return {"objects": [{"id": m, "shape": "cylinder", "size": rng.uniform(.012, .02)} for m in names],
            "initial_cells": dict(zip(names, map(list, cells))), "goal": list(cells[-1])}


def fewest(view, azimuths, most, **options):
    """Fewest relocations of any plan that ``act`` allows, vacated cells included, every object at most once. None: more than ``most``."""
    fields = Fields(view, azimuths, **options)
    fields.chains.patient = True
    objects = sorted(n for n in fields.start if n != "t0")
    front = {tuple(fields.start[o] for o in objects): [0]}
    for done in range(most + 1):
        following = {}
        for where, moved_sets in front.items():
            there = dict(zip(objects, where))
            if fields.act("t0", fields.goal, there):
                return done
            if done == most:
                continue
            standing = {**there, "t0": fields.start["t0"]}
            for k, o in enumerate(objects):
                able = [m for m in moved_sets if not m >> k & 1]
                if not able:
                    continue
                for c in range(len(CELLS)):
                    if c not in standing.values() and c != NUMBER[fields.goal] and fields.act(o, CELLS[c], {q: d for q, d in standing.items() if q != o}):
                        after = following.setdefault((*where[:k], c, *where[k + 1:]), [])
                        after += [m | 1 << k for m in able if m | 1 << k not in after]
        front = following
    return None


def run(kind, view, azimuths, moves=3, most=10 ** 9, accept=lambda path: True, depth=lambda path: 0, **options):
    """What ``plan.solve`` does with a stream, without an executor: [(relocations, questions so far), ...]."""
    fields = Fields(view, azimuths, most=most, **options)
    stream, found = kind(view, fields, 0, joint.Grammar(moves, True, 0)), []
    try:
        for _ in range(100000):
            item = stream.next()
            if item is None:
                if stream.passes > 3:
                    break
                continue
            sequence, source = item
            good = accept(sequence)
            stream.tell(source, {"solved": True} if good else {"solved": False, "needs": "ik", "depth": depth(sequence)})
            if good:
                found.append((len(sequence), most - fields.layer.clock.left, sequence))
                stream.limit = len(sequence) - 1
                if not sequence:
                    break
    except Deadline:
        pass
    return found, stream
