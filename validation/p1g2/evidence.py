"""Compare read-only P1 evidence provenance to the pinned Git objects."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess

COMMIT = "898e4e72118db65c94a76171942c94ee4d481740"


def records(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def main(base):
    pinned = {}
    for name in ("__main__", "checks", "cli", "frames", "replay", "scene_adapter", "source", "visuals"):
        module = name + ".py"
        data = subprocess.check_output(["git", "show", f"{COMMIT}:src/vheight/{module}"])
        pinned[module] = sha256(data).hexdigest()

    for manifest in json.loads((base / "calibration_manifest.json").read_text()):
        print(json.dumps({
            "run_id": manifest["run_id"], "commit": manifest["commit"], "status": manifest["status"],
            "different_modules": sorted(name for name, value in pinned.items()
                                        if manifest["adapter_files_sha256"].get(name) != value),
        }))

    figure = base / "final_figures"
    inputs = {key: digest(base / directory / "records.jsonl")
              for key, directory in (("parity_record_sha256", "parity_0"),
                                     ("replay_record_sha256", "final_replay"))}
    current_parity = digest(base / "final_parity" / "records.jsonl")
    manifest = json.loads((figure / "manifest.json").read_text())
    assert manifest["commit"] == COMMIT and manifest["adapter_files_sha256"] == pinned
    assert all(all(row[key] == value for key, value in inputs.items())
               for row in records(figure / "records.jsonl"))
    assert manifest["run_id"][:12] in (figure / "index.html").read_text()
    basis = records(base / "parity_0" / "records.jsonl")[0]
    current = next(row for row in records(base / "final_parity" / "records.jsonl")
                   if row["root"] == basis["root"])
    matched = ["original", "xml_sha256", "compiled_models_equal", "adapter_differences", "stored_differences"]
    assert all(basis[key] == current[key] for key in matched)
    print(json.dumps({"figure_run": manifest["run_id"], **inputs, "final_parity_sha256": current_parity,
                      "early_and_final_parity_metrics_match": True}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("evidence", type=Path)
    main(parser.parse_args().evidence)
