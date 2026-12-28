"""An offline table of what the arm needs at each shelf height, and cheap answers from it. No motion planning online.

    python -m vheight.p1a.heightmap build --view VIEW.json --out DIR --part K/N         simulation host, once per robot and shelf
    python -m vheight.p1a.heightmap join --out DIR
    ... --postures                                                                      every posture apart (second version)

``A[h, z, cell, direction, k]``: an object of height class ``z`` stands alone on ``cell`` of a shelf at height ``h``. The arm
reaches it from ``direction``, lifts it, and backs out. How thick may another object on cell ``k`` be? The entry is the best over
the sampled postures, and -1 if none works. The table belongs to the robot and the shelf, not to a scene.

A move from cell a to cell b in some arrangement is judged by its **slack** (metres):

    max over directions of min over standing objects of  min(A[a], A[b], A[cells passed], hand along the straight line) - radius

The table joins the best postures at each cell, so the slack is optimistic where the arm cannot go from one to the other, and
pessimistic where only a way around helps. It is a feature, not a verdict.

**A weakness of the first version**, found by the review: the best over postures is taken for every k on its own, so two objects can
be passed by two different postures although no single one passes both. ``PostureMap`` keeps the postures apart,

    P[h, z, cell, direction, posture, k]

and takes the best posture after the worst object. The pick and the place still choose their postures independently.
"""

import argparse
import json
from pathlib import Path

import numpy as np

HEIGHTS = np.round(np.arange(0.15, 0.6801, 0.04), 3)              # nearest one is used
SIZES = (0.08, 0.12, 0.16)                                       # height of the object (m), nearest one is used
AZIMUTHS = np.arange(16) * 22.5
CELLS, NONE, FAR = 36, -1.0, 0.08                                # values above FAR say the same: nothing in the way
PITCH, X0, GAP_STEPS = 0.075, 0.42, 7
XY = np.array([[X0 + (r - 2.5) * PITCH, (k - 2.5) * PITCH] for r in range(6) for k in range(6)])


# ---------------------------------------------------------------------------------------- offline


KEEP = 12                                                        # postures per cell and direction, the roomiest ones


def undominated(rows, keep=KEEP):
    """The postures that no other one beats on every cell, those with most room first."""
    out = []
    for m in sorted(rows, key=lambda m: -float(np.clip(m, NONE, FAR).sum())):
        if not any((o >= m - 1e-4).all() for o in out):
            out.append(m)
    return out[:keep]


def build(view, h, size, postures=False):
    """[cell, direction, k], or [cell, direction, posture, k]"""
    from ..hp import plan
    from ..hp.clock import Clock
    from ..hp.obstruct import Fields, Planned
    t = next(o for o in view["objects"] if o["id"] == "t0")
    alone = {**view, "objects": [{**t, "height": size}], "initial_cells": {"t0": [0, 0]}, "goal": [5, 5]}
    out = np.full((CELLS, len(AZIMUTHS), CELLS), NONE, np.float32)
    every = np.full((CELLS, len(AZIMUTHS), KEEP, CELLS), NONE, np.float32)
    for cell in range(CELLS):
        r, k = divmod(cell, 6)
        layer = Planned({**alone, "initial_cells": {"t0": [r, k]}, "goal": [5 - r, 5 - k]}, h, Clock(None), plan.IK_SEED, True)
        plan.quick_ik(layer.env)
        f = Fields(layer.view if hasattr(layer, "view") else {**alone, "initial_cells": {"t0": [r, k]}, "goal": [5 - r, 5 - k]}, layer)
        rows = {}
        for p in f.evaluate("t0", list(f.grasps("t0"))):
            a = int(round(p.grasp["azimuth_deg"] / 22.5)) % 16
            out[cell, a] = np.maximum(out[cell, a], np.minimum(p.margin, FAR))
            rows.setdefault(a, []).append(np.minimum(p.margin, FAR))
        for a, some in rows.items():
            best = undominated(some)
            every[cell, a, :len(best)] = best
    return every if postures else out


# ----------------------------------------------------------------------------------------- online


class HeightMap:
    """The table at one shelf height for the objects of one scene, and the slack of moves."""

    def __init__(self, table, view, h, outline=None):
        self.view, z = view, [int(np.argmin(np.abs(np.array(SIZES) - o["height"]))) for o in view["objects"]]
        self.names = [o["id"] for o in view["objects"]]
        self.radius = np.array([radius(o) for o in view["objects"]])
        self.arm = table[int(np.argmin(np.abs(HEIGHTS - h)))][z]                # [object, cell, direction, k]
        self.hand, self._moves = outline or hand_table(view), {}

    def move(self, o, a, b):
        """[direction, k]: room that a move of object ``o`` from cell a to cell b leaves on cell k."""
        key = o, a, b
        if key not in self._moves:
            passed = np.unique(np.argmin(np.linalg.norm(XY[:, None] - (XY[a] + np.linspace(0, 1, GAP_STEPS)[:, None] * (XY[b] - XY[a]))[None], axis=-1), 0))
            m = self.arm[o][[a, b, *passed]].min(0)
            self._moves[key] = np.minimum(m, self.hand(o, a, b))
        return self._moves[key]

    def slack(self, o, a, b, standing, extra):
        """[n]: best direction, worst object. ``standing`` [n, objects] cells, ``extra`` [n, objects] added to the radius."""
        m = self.move(o, a, b)[:, standing] - (self.radius + extra)[None]        # [direction, n, objects]
        m[:, :, o] = FAR
        return np.clip(m.min(-1).max(0), NONE, FAR)


class PostureMap(HeightMap):
    """The same questions, every posture apart. ``mixed``: the first version, still used to rank destinations."""

    def __init__(self, table, view, h, outline=None):
        super().__init__(table.max(4), view, h, outline)
        z = [int(np.argmin(np.abs(np.array(SIZES) - o["height"]))) for o in view["objects"]]
        self.every = table[int(np.argmin(np.abs(HEIGHTS - h)))][z]              # [object, cell, direction, posture, k]

    def slack(self, o, a, b, standing, extra):
        need = self.radius + extra                                              # [n, objects]
        need[:, o] = -np.inf
        passed = np.unique(np.argmin(np.linalg.norm(XY[:, None] - (XY[a] + np.linspace(0, 1, GAP_STEPS)[:, None] * (XY[b] - XY[a]))[None], axis=-1), 0))
        worst = (self.hand(o, a, b)[:, standing] - need[None]).min(-1)          # [direction, n]
        for cell in {a, b, *passed.tolist()}:
            room = (self.every[o, cell][:, :, standing] - need[None, None]).min(-1)        # [direction, posture, n]
            worst = np.minimum(worst, room.max(1))
        return np.clip(worst.max(0), NONE, FAR)


def radius(o):
    return o["size"] * (np.sqrt(2) if o["shape"] == "box" else 1.0)


def hand_table(view):
    """The hand and the carried object along the straight line, in the plane: the same at every height."""
    from ..hp.obstruct import GAP, Fields
    from ..hp.planar import Planar
    f = Fields.__new__(Fields)
    f.planar = Planar(view)
    f.radius = f.planar.radius
    names, cache = [o["id"] for o in view["objects"]], {}

    def hand(o, a, b):
        if (o, a, b) not in cache:
            points = XY[a] + np.linspace(0, 1, 2 + int(np.linalg.norm(XY[b] - XY[a]) / 0.006))[:, None] * (XY[b] - XY[a])
            d = XY[None] - points[:, None]
            cache[o, a, b] = np.minimum(np.array([f._outline(names[o], z, d).min(0) - GAP for z in AZIMUTHS]), FAR)
        return cache[o, a, b]
    return hand


def load(folder):
    return np.load(Path(folder) / "heightmap.npy")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("build", "join"))
    ap.add_argument("--view", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--part", default="0/1")
    ap.add_argument("--postures", action="store_true")
    a = ap.parse_args(argv)
    jobs = [(i, j) for i in range(len(HEIGHTS)) for j in range(len(SIZES))]
    name = lambda i, j: a.out / f"part_{i}_{j}.npy"
    if a.cmd == "join":
        np.save(a.out / "heightmap.npy", np.array([[np.load(name(i, j)) for j in range(len(SIZES))] for i in range(len(HEIGHTS))]).astype(np.float32))
        return
    from ..hp import mounts
    from ..hp.motion import warm
    from ..hv.bank import query_view
    mounts.select("floor_cabinet")
    warm()
    view, (k, n) = query_view(json.loads(a.view.read_text())), map(int, a.part.split("/"))
    for i, j in jobs[k::n]:
        if not name(i, j).exists():
            np.save(name(i, j), build(view, float(HEIGHTS[i]), SIZES[j], a.postures))


if __name__ == "__main__":
    main()
