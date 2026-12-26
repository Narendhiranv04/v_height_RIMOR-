"""What does clutter at the true height tell beyond nominal clutter plus reach at the true height?

    python -m vheight.hp.diagnose --roots DIR --pairs PAIRS.jsonl --out OUT.jsonl [--arm-ceiling]

For every pair (scene, h) the same transfers are asked four times with the guidance questions of the planners:
at 0.55 m and at ``h``, with the other objects in place and without them. Transfers: every other object to a few
fixed cells, and the target to its goal with up to two objects removed. The combination that separates M4 from
M3-R is "yes in clutter at 0.55 m, yes alone at h, no in clutter at h" and its opposite. Development only.

``--sets`` asks another question: what is the smallest set of removed objects that lets the target through, at
0.55 m and at ``h``, with and without regard to contact between arm and objects; how high is the arm above the board? It also asks the set in ``pair["set"]``, if
given (one that a planner used).
"""

import argparse
from itertools import combinations
import json
from pathlib import Path
import random
import time

from . import mounts
from .heights import NOMINAL
from .streams import TARGET, free_cells

CELLS = 6


def transfers(view, names, key):
    """[(object, cell, removed)], drawn once per pair."""
    rng, others = random.Random(f"diagnose|{key}"), [n for n in names if n != TARGET]
    cells = free_cells(view)
    asked = [(n, c, ()) for n in others for c in rng.sample(cells, min(CELLS, len(cells)))]
    return asked + [(TARGET, tuple(view["goal"]), s) for k in range(3) for s in combinations(others, k)]


def answers(view, h, relaxed):
    from .hypo import Hypothetical, placement
    rows, guides = [], {"nominal": Hypothetical(view, NOMINAL, ceiling_relaxed=relaxed),
                        "true": Hypothetical(view, h, ceiling_relaxed=relaxed, allow_untested=True)}
    names = guides["true"].names
    for name, cell, removed in transfers(view, names, f"{view['ids']['root_id']}|{h}"):
        row = {"object": "target" if name == TARGET else "other", "removed": len(removed)}
        for level, guide in guides.items():
            for scene, gone in (("clutter", removed), ("alone", [n for n in names if n != name])):
                answer = guide.ask(placement(names, removed=gone), name, cell)
                row[f"{level}_{scene}"] = answer.ok
        rows.append(row)
    return rows


LINKS = ("link4", "link5", "link6", "link7")


def clearing(view, h, relaxed, given, largest=3):
    """Per height: sizes and members of the smallest clearing sets, the given set, link heights at the target."""
    import mujoco
    import numpy as np
    from .hypo import HandClear, Hypothetical, placement
    row, goal = {}, tuple(view["goal"])
    for level, height, kind in (("nominal", NOMINAL, Hypothetical), ("true", h, Hypothetical), ("hand", h, HandClear),
                                ("hand_nominal", NOMINAL, HandClear)):
        guide = kind(view, height, ceiling_relaxed=relaxed, allow_untested=True)
        others = [n for n in guide.names if n != TARGET]
        ask = lambda gone: guide.ask(placement(guide.names, removed=gone), TARGET, goal)
        alone, found = ask(others), []
        for size in range(largest + 1):
            found = [list(s) for s in combinations(others, size) if ask(s).ok] if alone.ok else []
            if found:
                break
        out = row[level] = {"alone": alone.ok, "least": size if found else None, "sets": found}
        if given is not None:
            answer = ask(given)
            out["given"] = {"ok": answer.ok, "stages": answer.stages, "objects": answer.objects}
        env, data = guide.layer.env, mujoco.MjData(guide.layer.env.model)
        heights = []
        for kept in guide.layer.solutions(TARGET).values():
            for q in (q for q in kept if q is not None):
                data.qpos[env.qadr] = q
                mujoco.mj_kinematics(env.model, data)
                heights.append([float(data.body(n).xpos[2]) - height for n in LINKS])
        out["links_above_board"] = np.median(heights, 0).tolist() if heights else None
    return row


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("roots", "pairs", "out"):
        ap.add_argument("--" + name, required=True)
    ap.add_argument("--arm-ceiling", action="store_true")
    ap.add_argument("--sets", action="store_true")
    args = ap.parse_args(argv)
    from ..hv.bank import query_view
    from .motion import warm
    mounts.select(mounts.FLOOR)
    warm()
    with Path(args.out).open("x") as handle:
        for line in Path(args.pairs).read_text().splitlines():
            pair, began = json.loads(line), time.process_time()
            view = query_view(json.loads((Path(args.roots) / (pair["root"] + ".json")).read_text()))
            for row in [clearing(view, pair["h"], not args.arm_ceiling, pair.get("set"))] if args.sets else answers(
                    view, pair["h"], not args.arm_ceiling):
                handle.write(json.dumps({**pair, "arm_ceiling": args.arm_ceiling, **row}) + "\n")
            print(pair["h"], f"{time.process_time() - began:.0f} s", flush=True)


if __name__ == "__main__":
    main()
