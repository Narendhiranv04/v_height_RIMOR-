"""Frozen input of `p1b-final-v1`: which scene is asked at which heights. Private outputs.

    python -m vheight.p1b.final_freeze --build DIR --frozen DIR

Heights come from a salted hash of the scene content and from the rank of the scene in hash order, never from a planner.

``crowded``   9 to 12 other objects. Four bands of height, two of them per scene: the six pairs of bands and the two densities
              (9 or 10, 11 or 12 others) are crossed and equally frequent. Uniform inside a band.
``easy``      3 to 8 other objects, one height, the bands in turn.
``transfer``  crowded scenes of their own, one height, the bands in turn. Asked again with another shelf and another arm.
``held``      scenes of the upstream generator that were built to need several relocations: at 0.55 m, for which they were built,
              and at one other height.
"""

import argparse
from hashlib import sha256
from itertools import combinations
import json
import random

from ..hp import heights
from ..hp.freeze2 import freeze
from ..hp.generate import ledger_rows

SALT = "rimor-p1b-final-v1"
BANDS = {"low": (.15, .30), "reference": (.30, .47), "nominal": (.47, .63), "high": (.63, .68)}
TWO = list(combinations(BANDS, 2))
TRACKS = {"crowded": True, "easy": True, "transfer": True, "held": True}
KINDS = {"crowded": ("fc",), "easy": ("fe",), "transfer": ("ft",), "held": ("fh",)}            # how the names of the builds begin


def dense(n):
    return "11-12" if n > 10 else "9-10"


def ranks(rows, salt=SALT):
    """{scene: rank in hash order among the scenes of its build}, and the build of each."""
    out, groups = {}, {}
    for e in rows:
        groups.setdefault(e["name"], []).append(e["scene_hash"])
    for name, scenes in groups.items():
        for k, s in enumerate(sorted(scenes, key=lambda s: sha256(f"{salt}|rank|{s}".encode()).hexdigest())):
            out[s] = name, k
    return out


def draw(track, scene, rank, salt=SALT):
    rng = random.Random(sha256(f"{salt}|{track}|{scene}".encode()).hexdigest())
    if track == "held":
        low = rng.choice([b for b in BANDS if b != "nominal"])
        return [heights.NOMINAL, round(rng.uniform(*BANDS[low]), 4)]
    names = TWO[rank % len(TWO)] if track == "crowded" else [list(BANDS)[rank % len(BANDS)]]
    return [min(round(rng.uniform(*BANDS[b]), 4), 0.68) for b in names]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--build", required=True)
    ap.add_argument("--frozen", required=True)
    ap.add_argument("--salt", default=SALT, help="a study of its own has a salt of its own")
    a = ap.parse_args(argv)
    at = ranks([e for e in ledger_rows(a.build) if e["accepted"]], a.salt)
    print(json.dumps(freeze(a.build, a.frozen, a.salt, TRACKS, lambda track, scene, _: draw(track, scene, at[scene][1], a.salt),
                            lambda track, s: at[s["scene_hash"]][0].startswith(KINDS[track])), indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
