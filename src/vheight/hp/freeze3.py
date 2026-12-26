"""Frozen input of `rimor-hp-v3`: heights for new scenes, three tracks, one manifest each. Private outputs.

    python -m vheight.hp.freeze3 --build DIR --frozen DIR

``main``     scenes of the generator and random ones; cabinet on the floor, no arm ceiling: one uniform height per
             third of 0.15 to 0.68 m, and 0.55 m as a control for every fifth scene. The recipe of `rimor-hp-v2`.
``low``      the heights of ``main`` below ``LOW``: the 2 x 2 study of what the guidance knows.
``ceiling``  the scenes of ``main`` with the planner's arm ceiling, the only part of the geometry besides the height
             that was seen to change which objects must move (docs/reports/HP3_mounting.md): one uniform height in
             0.305 to 0.68 m.
``deep``     difficult scenes for a grammar with more relocations: all dense scenes and those that the generator made
             for its class "none" (no plan with up to three relocations at 0.55 m under its own rules): one height per third.

Every accepted layout enters its tracks. Heights come from a salted hash of the scene content. Nothing here plans or
previews anything.
"""

import argparse
from hashlib import sha256
import json
import random

from . import heights, mounts
from .freeze2 import CONTROL_EVERY, LOW, freeze

SALT = "rimor-hp-v3"
TRACKS = {"main": True, "low": True, "ceiling": False, "deep": True}


def draw(track, scene, position):
    low, high = heights.region(mounts.FLOOR, TRACKS[track])
    rng = random.Random(sha256(f"{SALT}|{'main' if track in ('low', 'deep') else track}|{scene}".encode()).hexdigest())
    if track == "ceiling":
        return [round(rng.uniform(low, high), 4)]
    drawn = [round(low + (high - low) * (k + rng.random()) / 3, 4) for k in range(3)]
    if track == "low":
        return [h for h in drawn if h < LOW]
    if track == "deep":
        return drawn
    return drawn + [heights.NOMINAL] * (position % CONTROL_EVERY == 0 and heights.NOMINAL not in drawn)


def member(track, scene):
    dense = scene["stratum"] == "dense"
    return dense or scene["requested_class"] == "NONE" if track == "deep" else not dense


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--build", required=True)
    ap.add_argument("--frozen", required=True)
    args = ap.parse_args(argv)
    print(json.dumps(freeze(args.build, args.frozen, SALT, TRACKS, draw, member), indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
