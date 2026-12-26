"""The part of the problem that the shelf height cannot change. Pure numpy.

The source tests the carried object and the level hand against every other object in the table plane, as if each
object were a column (``plan_carry_xy`` with NO_OVERPASS). That test knows the object sizes, their places and the
grasp direction. It does not know the shelf height, the arm or a random seed. The grasp directions are a finite set.
So a statement "in every direction some object of this set is in the way" is a proof for every height.

``Planar`` holds this relaxation: hand and object only, no arm. What fails here fails at every height. What passes
here may still fail with the arm.
"""

from itertools import combinations
import math

import numpy as np

from .mounts import SETBACK

SIDE, PITCH, X0 = 6, 0.075, 0.42 + SETBACK
AZIMUTHS = tuple(22.5 * k for k in range(16))
GAP = 0.006                              # CARRY_GAP
CLEARANCE = 0.006                        # FINGER_CLEARANCE, per side
BANDS = ((-0.03, 0.00), (0.00, 0.02), (0.02, 0.03), (0.03, 0.04), (0.04, 0.05), (0.05, 0.30))
TARGET = "t0"


def half_widths(gap):
    return (gap / 2 + 0.016, gap / 2 + 0.026, gap / 2 + 0.036, 0.072, gap / 2 + 0.050, 0.052)


def cell_xy(cell):
    return np.array([X0 + (cell[0] - (SIDE - 1) / 2) * PITCH, (cell[1] - (SIDE - 1) / 2) * PITCH])


class Planar:
    """``tol`` (m) is subtracted from every clearance, so that a "blocked" also holds for objects that stand
    up to ``tol`` away from the assumed place. Use 0 to predict, a positive value to prove."""

    def __init__(self, view, tol=0.0):
        self.tol, self.goal = tol, tuple(view["goal"])
        self.objects = {o["id"]: o for o in view["objects"]}
        self.names = sorted(self.objects)
        self.others = [n for n in self.names if n != TARGET]
        self.start = {n: tuple(c) for n, c in view["initial_cells"].items()}
        self.radius = {n: o["size"] * (math.sqrt(2) if o["shape"] == "box" else 1.0) for n, o in self.objects.items()}
        self._offsets = {}

    def width(self, name, azimuth):
        o, a = self.objects[name], math.radians(azimuth)
        round_ = o["shape"] == "cylinder"
        return 2 * o["size"] * (1.0 if round_ else abs(math.sin(a)) + abs(math.cos(a))) + 2 * CLEARANCE

    def blocks(self, name, azimuth, offsets, other):
        """[bool]: does ``other`` at ``offsets`` (its centre minus the centre of ``name``) stop the hand?"""
        d, a, r = np.asarray(offsets, float), math.radians(azimuth), self.radius[other] + GAP - self.tol
        side, closing = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
        hit = np.hypot(d[..., 0], d[..., 1]) < self.radius[name] + r
        across, along = np.abs(d @ closing), d @ side
        for (lo, hi), ey in zip(BANDS, half_widths(self.width(name, azimuth))):
            hit |= np.hypot(np.maximum(across - ey, 0), np.maximum(np.abs(along - (lo + hi) / 2) - (hi - lo) / 2, 0)) < r
        return hit

    def end_blockers(self, name, goal, azimuth, where):
        """Objects of ``where`` {name: cell} without which the hand would have room at both ends."""
        a, b = cell_xy(self.start[name]), cell_xy(goal)
        return frozenset(o for o, c in where.items() if o != name and self.blocks(
            name, azimuth, np.array([cell_xy(c) - a, cell_xy(c) - b]), o).any())

    def ends_bound(self):
        """Fewest objects that must leave their place so that the target has room at start and goal: a lower bound
        on the relocations of every plan, at every height."""
        return min(len(self.end_blockers(TARGET, self.goal, a, self.start)) for a in AZIMUTHS)


# ------------------------------------------------------------------------------------------- routes

SPAN = SIDE * PITCH / 2 + 0.25 * PITCH       # the source plans a carry inside this square around the grid centre
STEP = 0.004                                 # m, grid of route points
SLACK = STEP / math.sqrt(2)                  # half a diagonal: any route point has a grid point this near
_AXIS = np.arange(-SPAN, SPAN + STEP, STEP)
GRID = np.stack(np.meshgrid(X0 + _AXIS, _AXIS, indexing="ij"), -1)


def index(xy):
    return tuple(np.clip(np.rint((np.asarray(xy) - (X0, 0.0) + SPAN) / STEP).astype(int), 0, len(_AXIS) - 1))


class Routes:
    """Connectivity of the carry in the plane. The source checks a route about every 3 mm, on short legs up to 4.5 mm
    (it rounds the count down). Each checked point has a grid point within ``SLACK``. Two consecutive points mostly lie
    in the same or in neighbouring grid squares. If they skip a square, they have a common neighbour within 3.0 mm of
    one of them. A grid point blocked with ``tol`` stands for a blocked disc of radius ``tol`` less the placement error.
    So with ``tol`` = ``SLACK`` + 0.5 mm, "not connected" on the 8-neighbour grid proves that no route exists, as long
    as the standing objects are within 0.3 mm of their cell centres."""

    def __init__(self, planar):
        self.planar, self._masks = planar, {}

    def mask(self, name, azimuth, other, cell):
        key = name, azimuth, other, cell
        if key not in self._masks:
            self._masks[key] = self.planar.blocks(name, azimuth, cell_xy(cell) - GRID, other)
        return self._masks[key]

    def connected(self, name, goal, azimuth, where):
        from scipy.ndimage import label
        blocked = np.zeros(GRID.shape[:2], bool)
        for other, cell in where.items():
            if other != name:
                blocked |= self.mask(name, azimuth, other, cell)
        parts, _ = label(~blocked, np.ones((3, 3), int))
        a, b = parts[index(cell_xy(self.planar.start[name]))], parts[index(cell_xy(goal))]
        return bool(a and a == b)

    def clearing_sets(self, name, goal, azimuth, where, largest):
        """All smallest-first minimal sets of at most ``largest`` objects whose removal leaves a route."""
        must, found = self.planar.end_blockers(name, goal, azimuth, where), []
        rest = sorted(set(where) - must - {name})
        for size in range(len(must), largest + 1):
            for extra in combinations(rest, size - len(must)):
                gone = must | set(extra)
                if not any(f <= gone for f in found) and self.connected(
                        name, goal, azimuth, {o: c for o, c in where.items() if o not in gone}):
                    found.append(frozenset(gone))
        return found


STANDING = 5e-4                          # m: how far a settled start may lie from its cell centre in a proof


def fewest(view, largest=3):
    """Lower bound on the relocations of any plan of the grammar for this scene, at every shelf height and for every
    arm that holds the level hand: the target moves once, from its start to its goal, in one of the finite hand
    directions, and what does not leave its start still stands there. ``largest + 1`` means: more than ``largest``."""
    exact, loose = Planar(view, STANDING), Planar(view, SLACK + STANDING)
    routes, best = Routes(loose), largest + 1
    where = {n: c for n, c in exact.start.items() if n != TARGET}
    for azimuth in AZIMUTHS:
        least = len(exact.end_blockers(TARGET, exact.goal, azimuth, exact.start))
        if least < best:
            sets = routes.clearing_sets(TARGET, exact.goal, azimuth, where, best - 1)
            best = min(best, max(least, min(map(len, sets), default=best)))
    return best
