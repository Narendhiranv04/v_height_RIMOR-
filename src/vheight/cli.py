"""P1 commands and append-only run evidence."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import resource
import signal
import sys
import time
import uuid

from . import ik
from .source import ROOTS, SOURCE_COMMIT, teacher


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="New run directory outside the repository")
    parser.add_argument("--commit", required=True, help="Git commit of the synced worktree")
    ik.add_cli_options(parser)
    commands = parser.add_subparsers(dest="command", required=True)
    parity = commands.add_parser("parity")
    parity.add_argument("--roots", choices=ROOTS, nargs="+", default=ROOTS)
    for name in ("transform-check", "render", "replay"):
        command = commands.add_parser(name)
        command.add_argument("--root", default=ROOTS[0], choices=ROOTS)
        if name == "render":
            command.add_argument("--parity-record", type=Path)
            command.add_argument("--replay-record", type=Path)
    calibration = commands.add_parser("calibrate-range")
    calibration.add_argument("--ranges", nargs="+", type=float, choices=(0.05, 0.075, 0.1),
                             default=(0.05, 0.075, 0.1))
    calibration.add_argument("--pose-index", type=int, choices=range(9))
    from .p2 import run as p2

    p2.register(commands)
    args = parser.parse_args()
    ik.apply_cli(args)
    if args.command.startswith("p2-"):
        p2.dispatch(args)
        return

    def terminate(signum, frame):
        raise TimeoutError(f"Run interrupted by signal {signum}")

    signal.signal(signal.SIGTERM, terminate)
    wall, cpu = time.monotonic(), time.process_time()
    args.out.mkdir(parents=True, exist_ok=False)
    manifest = {"run_id": uuid.uuid4().hex, "commit": args.commit, "source_commit": SOURCE_COMMIT,
                "host": platform.node(), "python": platform.python_version(),
                "command": [sys.executable, "-B", "-m", "vheight", *sys.argv[1:]],
                "gl_backend": os.environ.get("MUJOCO_GL"), "seeds": {"teacher": 0, "ik": ik.current()["ik_seed"]}, "ik": ik.current(),
                "poses": [], "status": "failed"}
    manifest["adapter_files_sha256"] = {
        path.name: sha256(path.read_bytes()).hexdigest()
        for path in sorted(Path(__file__).parent.glob("*.py"))
    }
    poses = set()

    with (args.out / "records.jsonl").open("x") as file:
        def emit(row):
            if "pose" in row:
                poses.add(tuple(row["pose"]))
            print(json.dumps(row, allow_nan=False), file=file, flush=True)

        try:
            binding = teacher()
            import mujoco
            import numpy as np
            from . import checks
            from .scene_adapter import cache_reference

            metadata = binding.A.env()
            manifest.update(mujoco=mujoco.__version__, numpy=np.__version__,
                            protocol=metadata["protocol"], source_files=metadata["source_files"],
                            config_hash=metadata["config_hash"])
            manifest.update(cache_reference(args.out / "q_ref.json"))
            if args.command == "parity":
                checks.parity(args.roots, args.out, emit)
            elif args.command == "transform-check":
                checks.transform_check(args.root, emit)
            elif args.command == "calibrate-range":
                checks.calibrate(args.ranges, emit, args.pose_index)
            elif args.command == "replay":
                from .replay import replay_examples
                replay_examples(args.root, emit)
            elif args.command == "render":
                from .visuals import render
                render(args.root, args.out, manifest, emit, args.parity_record, args.replay_record)
            manifest["status"] = "completed"
        except BaseException as error:
            manifest["error"] = f"{type(error).__name__}: {error}"
            raise
        finally:
            manifest.update(poses=sorted(poses), wall_s=time.monotonic() - wall,
                            cpu_s=time.process_time() - cpu,
                            peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
            (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
