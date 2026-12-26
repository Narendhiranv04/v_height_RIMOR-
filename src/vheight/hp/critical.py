"""How the obstruction sets of a scene change with the shelf height. Predictions of the clearance fields only.

    python -m vheight.hp.critical --roots DIR --out FILE [--scenes N] [--heights N] [--part K/N] [--transfer]

One row per (scene, height):
  counts     target realisations by how far they get with nothing but the shelf there, and how many can be entered
  blockers   for every realisation that works alone: the objects at their starts that stop it, and the arm part that does
  smallest   size and members of the smallest sets (straight carries; ``None``: no realisation works alone)
  plan       the sequence the search of M7 proposes first, up to three moves (``None``: none found within its first pass)
``--transfer`` adds, per scene, which of these sequences the fields still allow at each of the other heights.

A missing realisation is a miss of the sampled grasps, branches and routes. It is never a proof.
"""

import argparse
from collections import Counter
import json
from pathlib import Path
import random

import numpy as np

from . import heights, mounts
from .motion import warm
from .obstruct import Fields, Planned, Search
from .planar import TARGET, cell_xy
from .plan import IK_SEED
from .shadow import NUMBER

PARTS = {"hand": ("hand", "gripper", "finger", "knuckle", "link7"), "wrist": ("link5", "link6"),
         "forearm": ("link3", "link4"), "upper arm": ("link_base", "link1", "link2")}


def part_of(body):
    return next(p for p, words in PARTS.items() if any(w in body for w in words))


def layer_at(view, h, ceiling_relaxed=True):
    layer = Planned(view, h, None, IK_SEED, ceiling_relaxed)
    layer.fields = Fields(view, layer)
    return layer


def culprits(fields, move, names):
    """{object: arm part that comes closest to it}, "hand" also for the flat footprint of hand and carried object."""
    if not names:
        return {}
    by_link = fields.shadow([*move.pick.path, *move.path], move.pick.grasp["open_width"], by_link=True).min(0)
    flat = fields.along(TARGET, move.pick.grasp["azimuth_deg"], move.route)
    found = {}
    for o in names:
        k, c = int(by_link[:, fields.start[o]].argmin()), fields.start[o]
        found[o] = part_of(fields.shadow.links[k]) if by_link[k, c] - .005 < min(flat[c], fields.radius[o]) else "hand"
    return found


def at_height(view, h):
    """(row, fields, search) of one scene at one height."""
    fields = layer_at(view, h).fields
    fields.chains.patient = True
    search = Search(view, fields, 0)
    others = {o: c for o, c in fields.start.items() if o != TARGET}
    grasps, solved = fields.grasps(TARGET), fields.solve(TARGET)
    branches = sum(q is not None for kept in solved.values() for q in kept)
    picks = fields.picks(TARGET)
    line = [fields._grasp_xy(TARGET), cell_xy(fields.goal)]
    moves = [m for m in fields.moves([(p, line) for p in picks], fields.goal) if m]
    sets = [fields.blockers(m.margin, others) for m in moves]
    smallest = min(map(len, sets), default=None)
    parts = Counter(p for m, s in zip(moves, sets) for p in set(culprits(fields, m, s).values()))
    entered = [m for m in moves if fields.enterable(m.pick.hover)]
    row = {"h": h, "grasps": len(grasps), "grasps_with_ik": sum(bool(v) for g, v in solved.items() if g in grasps),
           "branches": branches, "picks": len(picks), "moves": len(moves), "enterable": len(entered),
           "azimuths": sorted({m.pick.grasp["azimuth_deg"] for m in moves}),
           "azimuths_enterable": sorted({m.pick.grasp["azimuth_deg"] for m in entered}),
           "parts": dict(parts), "smallest": smallest,
           "sets": sorted({tuple(sorted(s)) for s in sets if len(s) == smallest}),
           "minimal": sorted({tuple(sorted(s)) for s in sets if not any(t < s for t in sets)}),
           "hand_bound": fields.planar.ends_bound()}
    row["plan"] = predicted(search)
    return row, fields, search


def predicted(search):
    """The first proposal of the first pass, as [[object, cell], ...], or None."""
    for size in range(search.limit + 1):
        for subset in search._as_found(size, 0):
            sequence = search._place(subset, 0)
            if sequence is not None:
                return sequence
    return None


def allowed(fields, sequence):
    """Do the fields of this height allow the sequence? Every step from the arm pose of the step before."""
    where, arm = dict(fields.start), None
    for name, cell in [*sequence, [TARGET, list(fields.goal)]]:
        moves = fields.act(name, tuple(cell), {o: c for o, c in where.items() if o != name}, arm)
        if not moves:
            return False
        where[name], arm = NUMBER[tuple(cell)], moves[0].end
    return True


def scene(view, levels, transfer):
    rows, layers = [], []
    for h in levels:
        row, fields, _ = at_height(view, h)
        rows.append(row)
        layers.append(fields)
    if transfer:
        for row in rows:
            row["works_at"] = None if row["plan"] is None else [allowed(f, row["plan"]) for f in layers]
    return rows


def main(argv=None):
    from ..hv.bank import query_view
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--roots", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--scenes", type=int, default=24)
    ap.add_argument("--heights", type=int, default=15)
    ap.add_argument("--part", default="0/1")
    ap.add_argument("--transfer", action="store_true")
    args = ap.parse_args(argv)
    mounts.select(mounts.FLOOR)
    warm()
    low, high = heights.region(mounts.FLOOR, True)
    levels = [round(float(h), 4) for h in np.linspace(low, high, args.heights)]
    files = sorted(Path(args.roots).glob("*.json"))
    random.Random(1).shuffle(files)
    k, n = map(int, args.part.split("/"))
    with open(args.out, "a") as out:
        for path in files[:args.scenes][k::n]:
            view = query_view(json.loads(path.read_text()))
            for row in scene(view, levels, args.transfer):
                out.write(json.dumps({"scene": path.stem, "objects": len(view["objects"]), **row}) + "\n")
            out.flush()


if __name__ == "__main__":
    main()
