"""Frozen candidate selection and conservative evidence mapping."""

from hashlib import sha256
from itertools import permutations, product
import json
import re

POSES = tuple(product((-0.10, 0., 0.10), repeat=2))
NOMINAL = (0., 0.)
CAP = 40
CARRY_OVERLAP = re.compile(
    r"the hand \(closing axis -?\d+ deg\) would overlap a neighbour at the (?:start|goal)"
)
OCCUPIED = re.compile(r"goal cell \([0-5], [0-5], 0\) is occupied by \w+")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def deterministic(reason):
    return bool(CARRY_OVERLAP.fullmatch(reason) or OCCUPIED.fullmatch(reason))


def classify(result):
    """Classify a completed execution record, or a failed finite grasp query."""
    if result.get("y") == 1:
        return "VERIFIED"
    steps = result.get("steps", [])
    reasons = (steps[-1].get("raw_grasp_reasons", {}) if steps
               else result.get("grasp_reasons", {}))
    if len(reasons) == 32 and all(map(deterministic, reasons.values())):
        return "DOMAIN_EXHAUSTED"
    return "UNKNOWN"


def decode_rimor(root, sequence):
    ids = [obj["id"] for obj in root["objects"]]
    result = []
    for index, cell in sequence:
        if type(index) is not int or not 0 <= index < len(ids):
            raise ValueError("Invalid sealed object index")
        if type(cell) is not int or not 0 <= cell < 36:
            raise ValueError("Invalid sealed cell index")
        result.append([ids[index], list(divmod(cell, 6))])
    return result


def minimal(root):
    return next((row for row in root["labels"]["B"] if row["role"] == "minimal"), None)


def pool_cap(root):
    return 8 if root["spec"]["K"] >= 4 else 6


def candidates(root, sealed=None):
    rank = {"distractor:near_path": 0, "distractor:near_T": 1, "distractor:near_goal": 2}
    parking = {obj: cells[0] for obj, cells in root["parking"].items() if cells}
    movable = [obj for obj in root["roles"] if obj in parking]
    pool = (
        [obj for obj in root["intended_blockers"] if obj in parking]
        + sorted((obj for obj in movable if root["roles"][obj] in rank),
                 key=lambda obj: rank[root["roles"][obj]])
    )[:pool_cap(root)]
    nominal = root["verified_K"]
    horizon = 3 if nominal is None else min(3, nominal + 1)
    mandatory = {"no_op": []}
    entry = minimal(root)
    if entry is not None:
        mandatory["minimal"] = entry["sequence"]
    if sealed is not None:
        mandatory["rimor"] = decode_rimor(root, sealed)
    required = {canonical(seq) for seq in mandatory.values()}
    all_sequences = required | {
        canonical([[obj, parking[obj]] for obj in order])
        for length in range(1, horizon + 1) for order in permutations(pool, length)
    }
    prefix = "vheight-p2-cand-v1:" + root["ids"]["root_id"] + ":"

    def candidate_id(encoded):
        return sha256((prefix + encoded).encode()).hexdigest()

    optional = sorted(all_sequences - required, key=candidate_id)
    selected = required | set(optional[:CAP - len(required)])
    return {
        "pool": pool, "horizon": horizon, "domain_size": len(all_sequences),
        "coverage": "enumerated" if len(selected) == len(all_sequences) else "sampled",
        "candidates": [
            {"candidate": candidate_id(seq), "sequence": json.loads(seq),
             "roles": [role for role, value in mandatory.items() if canonical(value) == seq]}
            for seq in sorted(selected, key=candidate_id)
        ],
    }
