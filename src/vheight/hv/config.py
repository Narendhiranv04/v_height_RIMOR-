"""Protocol configuration and the few hash helpers every hv module shares. No MuJoCo import.

    python -m vheight.hv.config --yaml configs/height_verification_v1.yaml --out config.json

The compute host has no YAML parser, so the config is compiled once to JSON; the JSON keeps the
SHA-256 of the YAML file it came from.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from ..p2.protocol import canonical

VERSION = "rimor-height-v1"
PREFIX = VERSION + "|"
IK_FIELDS = ("ik_seed", "ik_random_seeds", "ik_limit", "ik_branches")
CF, VWC = "VERIFIED_CONTACT_FREE", "VERIFIED_WITH_CONTACT"
VERIFIED = (CF, VWC)
EVALUATOR_FILES = ("ik.py", "scene_adapter.py", "frames.py", "source.py", "p2/rimor_xy.py",
                   "p2/teacher.py", "p2/contact.py", "p2/protocol.py")


def sha(text):
    return sha256(text.encode()).hexdigest()


def tagged(*parts):
    """SHA-256 of ``rimor-height-v1|part|part|...``."""
    return sha(PREFIX + "|".join(str(p) for p in parts))


def plan_hash(sequence):
    return sha(canonical(normal_sequence(sequence)))


def normal_sequence(sequence):
    return [[str(obj), [int(cell[0]), int(cell[1])]] for obj, cell in sequence]


def file_sha(path):
    digest = sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def read_jsonl(path):
    with open(path) as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_jsonl(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row, sort_keys=True, allow_nan=False) + "\n" for row in rows))
    return file_sha(path)


def evaluator_files():
    """SHA-256 of every file that defines how a plan is evaluated (protocol PA4)."""
    base = Path(__file__).resolve().parents[1]
    return {name: file_sha(base / name) if (base / name).exists() else None for name in EVALUATOR_FILES}


def teacher_files():
    """SHA-256 of the pinned teacher code and robot model used on this machine."""
    from ..source import snapshot

    code = snapshot() / "code"
    scene = code / "shelf66_v3" / "shelf_scene_6x6"
    files = {name: code / name for name in ("shelf66_v3/bd_shelf.py", "shelf66_v3/bd_3dt.py",
                                            "dataset-bd/bd_core.py")}
    files.update({name: scene / name for name in ("shelf_scene.py", "rrt_connect.py", "rrt_star.py")})
    result = {name: file_sha(path) for name, path in files.items()}
    model = sorted(p for p in (scene / "mujoco_menagerie").rglob("*") if p.is_file())
    result["robot_model"] = sha("".join(f"{p.relative_to(scene)}:{file_sha(p)}\n" for p in model))
    return result


def load(path):
    """Load the YAML config or its compiled JSON form (mapping keys are strings in both).

    Without a YAML parser the JSON file next to the YAML is used, if it was compiled from it."""
    path = Path(path)
    if path.suffix == ".json":
        data = json.loads(path.read_text())
    else:
        try:
            import yaml
        except ImportError:
            data = json.loads(path.with_suffix(".json").read_text())
            if data["config_sha256"] != file_sha(path):
                raise ValueError("Compiled config is stale") from None
        else:
            data = json.loads(json.dumps(yaml.safe_load(path.read_text())))
            data["config_sha256"] = file_sha(path)
    if data["version"] != VERSION or data["hash_prefix"] != PREFIX:
        raise ValueError("Config is for another protocol")
    return data


def counts(mapping):
    return {int(k): int(v) for k, v in mapping.items()}


def ik_params(cfg, budget, ik_seed):
    """All four sampler parameters of a named budget."""
    return {"ik_seed": int(ik_seed), **{k: int(v) for k, v in cfg["ik_budgets"][budget].items()}}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--yaml", required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    args.out.write_text(json.dumps(load(args.yaml), indent=1, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
