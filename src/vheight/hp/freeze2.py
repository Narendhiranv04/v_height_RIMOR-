"""Frozen input of `rimor-hp-v2`: heights for new scenes, two tracks, one manifest each. Private outputs.

    python -m vheight.hp.freeze2 --build DIR --frozen DIR

``main``  cabinet on the floor, no arm ceiling: one uniform height per third of the usable region, and 0.55 m as
          a control for every fifth scene.
``slab``  the same scenes with the arm ceiling of the first study: one uniform height below ``LOW``.

Every accepted layout enters, whatever any planner may make of it. Heights come from a salted hash of the scene
content, so they depend on nothing but the scene. No method proposes anything here: the plan bank that the runner
asks for holds the direct plan only and is read by M1 and M2 alone.
"""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import random

from . import heights, mounts
from .generate import ledger_rows

SALT = "rimor-hp-v2"
LOW = 0.47                         # below this the first study lost its front step; "low shelf" in both
CONTROL_EVERY = 5
TRACKS = {"main": True, "slab": False}        # {name: arm ceiling removed}


def draw(track, scene, position):
    """Heights of one scene to 0.1 mm. ``position``: rank of the scene in hash order, for the controls."""
    rng = random.Random(sha256(f"{SALT}|{track}|{scene}".encode()).hexdigest())
    low, high = heights.region(mounts.FLOOR, TRACKS[track])
    if track == "slab":
        return [round(rng.uniform(low, LOW - 1e-4), 4)]
    drawn = [round(low + (high - low) * (k + rng.random()) / 3, 4) for k in range(3)]
    return drawn + [heights.NOMINAL] * (position % CONTROL_EVERY == 0 and heights.NOMINAL not in drawn)


def freeze(build, frozen, salt=SALT, tracks=TRACKS, draw=draw, member=lambda track, scene: True):
    """``salt``, ``tracks``, ``draw`` and ``member`` (does a scene belong to a track?): changed by ``freeze3``."""
    build, frozen = Path(build), Path(frozen)
    accepted = [e for e in ledger_rows(build) if e["accepted"]]
    if len({e["cell_key"] for e in accepted}) != len(accepted):
        raise ValueError("Two scenes share a layout")
    accepted.sort(key=lambda e: sha256(f"{salt}|order|{e['scene_hash']}".encode()).hexdigest())
    (frozen / "roots").mkdir(parents=True)                       # fails if it exists
    texts = {}
    for e in accepted:
        texts[e["root_id"]] = (build / "roots" / (e["root_id"] + ".json")).read_text()
        (frozen / "roots" / (e["root_id"] + ".json")).write_text(texts[e["root_id"]])
    manifests = {}
    for track, relaxed in tracks.items():
        scenes = [{"root_id": e["root_id"], "scene_hash": e["scene_hash"], "cell_key": e["cell_key"],
                   "stratum": e["stratum"], "requested_class": json.loads(texts[e["root_id"]])["requested_class"],
                   "n_objects": e["n_objects"], "root_sha256": sha256(texts[e["root_id"]].encode()).hexdigest(),
                   "heights": draw(track, e["scene_hash"], k)} for k, e in enumerate(accepted)]
        scenes = [s for s in scenes if member(track, s)]
        bank = [{"root_id": s["root_id"], "plans": [{"slot": 0, "sequence": []}]} for s in scenes]
        folder = frozen / track
        folder.mkdir()
        for name, rows in (("scenes.jsonl", scenes), ("bank.jsonl", bank)):
            (folder / name).write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
        manifests[track] = {
            "protocol": salt, "track": track, "mount": mounts.FLOOR, "ceiling_relaxed": relaxed,
            "region_m": list(heights.region(mounts.FLOOR, relaxed)), "scenes": len(scenes),
            "pairs": sum(len(s["heights"]) for s in scenes), "strata": dict(Counter(s["stratum"] for s in scenes)),
            "classes": dict(Counter(str(s["requested_class"]) for s in scenes)),
            "sha256": {n: sha256((folder / n).read_bytes()).hexdigest() for n in ("scenes.jsonl", "bank.jsonl")}}
        (folder / "MANIFEST.json").write_text(json.dumps(manifests[track], indent=1, sort_keys=True) + "\n")
    for path in frozen.rglob("*.json*"):
        path.chmod(0o440)
    return manifests


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--build", required=True)
    ap.add_argument("--frozen", required=True)
    args = ap.parse_args(argv)
    print(json.dumps(freeze(args.build, args.frozen), indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
