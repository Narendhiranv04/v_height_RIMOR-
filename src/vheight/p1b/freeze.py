"""Frozen input of `p1b-joint-v1` and `p1b-clearance-v1`: heights for new scenes. Private outputs.

    python -m vheight.p1b.freeze --build DIR --frozen DIR

``crowded``  9 to 12 other objects: one uniform height in each half of 0.15 to 0.68 m.
``error``    3 to 8 other objects: one uniform height in 0.17 to 0.66 m, room for errors of 16 mm.
"""

import argparse
from hashlib import sha256
import json
import random

from ..hp import heights, mounts
from ..hp.freeze2 import freeze

SALT, TRACKS = "rimor-p1b-joint-v1", {"crowded": True, "error": True}


def draw(track, scene, position):
    low, high = heights.region(mounts.FLOOR, True)
    rng, n = random.Random(sha256(f"{SALT}|{track}|{scene}".encode()).hexdigest()), 2 if track == "crowded" else 1
    low, high = (low, high) if track == "crowded" else (low + .02, high - .02)
    return [round(low + (high - low) * (k + rng.random()) / n, 4) for k in range(n)]


def member(track, scene):
    return (scene["stratum"] == "dense") == (track == "crowded")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--build", required=True)
    ap.add_argument("--frozen", required=True)
    a = ap.parse_args(argv)
    print(json.dumps(freeze(a.build, a.frozen, SALT, TRACKS, draw, member), indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
