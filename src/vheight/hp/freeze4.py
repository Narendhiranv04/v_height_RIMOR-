"""Frozen input of `rimor-hp-v4`: heights for new scenes, three tracks, one manifest each. Private outputs.

    python -m vheight.hp.freeze4 --build DIR --frozen DIR

``hard``  all dense scenes and those that the generator made for its class "none": one uniform height in each half of
          0.15 to 0.68 m. The primary comparison.
``wide``  all other scenes (random layouts and the generator's classes 0, 1, 2): one uniform height in 0.15 to 0.68 m.
``low``   the scenes of ``wide``: one uniform height in each half of 0.15 to 0.47 m. The 2 x 2 study.

Every accepted layout enters its tracks. Heights come from a salted hash of the scene content. Nothing here plans or
previews anything.
"""

import argparse
from hashlib import sha256
import json
import random

from . import heights, mounts
from .freeze2 import LOW, freeze

SALT = "rimor-hp-v4"
TRACKS = {"hard": True, "wide": True, "low": True}
BANDS = {"hard": 2, "wide": 1, "low": 2}


def draw(track, scene, position):
    low, high = heights.region(mounts.FLOOR, TRACKS[track])
    high = LOW - 1e-4 if track == "low" else high
    rng, n = random.Random(sha256(f"{SALT}|{track}|{scene}".encode()).hexdigest()), BANDS[track]
    return [round(low + (high - low) * (k + rng.random()) / n, 4) for k in range(n)]


def member(track, scene):
    return (scene["stratum"] == "dense" or scene["requested_class"] == "NONE") == (track == "hard")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--build", required=True)
    ap.add_argument("--frozen", required=True)
    args = ap.parse_args(argv)
    print(json.dumps(freeze(args.build, args.frozen, SALT, TRACKS, draw, member), indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
