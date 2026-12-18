"""Access the read-only teacher export using its own provenance checks."""

from functools import lru_cache
from importlib import import_module
import json
import os
from pathlib import Path
import sys

SOURCE_FILES = {
    "shelf_scene.py": "440ac53766f8",
    "rrt_connect.py": "01972f63842d",
    "rrt_star.py": "bc46b48d5e68",
}
PROTOCOL = "XARM7_SHELF66_LEVELGRASP_V1:cd7f78f44022"
SOURCE_COMMIT = "8fe96075"
ROOTS = (
    "3ds66-srv-w0024-s000", "3ds66-lap-w0021-s012",
    "3ds66-lap-w0011-s001", "3ds66-srv3-w0061-s003",
)


@lru_cache(maxsize=1)
def snapshot():
    value = os.environ.get("RIMOR_TEACHER_SNAPSHOT")
    if not value:
        raise RuntimeError("Set RIMOR_TEACHER_SNAPSHOT to the pinned teacher export")
    return Path(value).expanduser().resolve(strict=True)


@lru_cache(maxsize=1)
def teacher():
    code = snapshot() / "code" / "shelf66_v3"
    expected = code / "bd_shelf.py"
    if not expected.is_file():
        raise RuntimeError(f"Missing pinned teacher entry point {expected}")
    sys.path.insert(0, str(code))
    binding = import_module("bd_shelf")
    a = binding.A
    source = a.env()
    if (Path(binding.__file__).resolve() != expected.resolve()
            or Path(a.__file__).resolve() != (code / "bd_3dt.py").resolve()
            or Path(source["TS"].__file__).resolve()
            != (code / "shelf_scene_6x6" / "shelf_scene.py").resolve()
            or source["source_files"] != SOURCE_FILES or source["protocol"] != PROTOCOL):
        raise RuntimeError("Pinned teacher source/protocol mismatch")
    import mujoco
    import numpy
    if (mujoco.__version__, numpy.__version__) != ("3.16.0", "2.2.6"):
        raise RuntimeError("Teacher requires MuJoCo 3.16.0 and NumPy 2.2.6")
    return binding


def read_root(root_id):
    if root_id not in ROOTS:
        raise ValueError(f"Root is outside P1 parity set: {root_id}")
    path = snapshot() / "raw" / "roots" / f"{root_id}.json"
    record = json.loads(path.read_text())
    if (record["source_files"] != SOURCE_FILES or record["ids"]["robot_protocol"] != PROTOCOL
            or record["ids"]["root_id"] != root_id):
        raise RuntimeError(f"Root provenance mismatch: {root_id}")
    return record
