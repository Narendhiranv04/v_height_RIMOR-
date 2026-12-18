"""P3-E1 RIMOR V3.4 decisions: public inputs, sealed-parity comparison and the decision table.

Inference itself is the pinned `benchmark.py predict` (V3.4 commit c72eb1ef); this module only
prepares its input with the pinned `contracts.view3d` and collects its output.

    python -m vheight.p3.decide public  --scenes S --roots DIR --code CODE --out PUBLIC [--only IDS]
    python -m vheight.p3.decide compare --sealed SEALED_PRED --new PRED [--only IDS]
    python -m vheight.p3.decide collect --scenes S --pred PRED --public PUBLIC --bundle B --out DECISIONS
"""

import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys

from .scenes import file_sha

V34_COMMIT = "c72eb1ef"


def jsonl(path):
    with open(path) as handle:
        return [json.loads(line) for line in handle if line.strip()]


def load_contracts(code):
    spec = importlib.util.spec_from_file_location("contracts", Path(code) / "contracts.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def public_row(contracts, root_id, root):
    # benchmark.py public(): {"root_id", "domain", "inputs": view3d}, json.dumps(sort_keys=True).
    return json.dumps({"root_id": root_id, "domain": "3d", "inputs": contracts.view3d(root)},
                      sort_keys=True)


def write_public(scenes, roots, code, out, only=None):
    contracts = load_contracts(code)
    lines = []
    for scene in scenes:
        if only is not None and scene["root_id"] not in only:
            continue
        path = Path(roots) / (scene["root_id"] + ".json")
        if file_sha(path) != scene["root_sha256"]:
            raise ValueError("Staged root differs from index")
        lines.append((scene["root_id"], public_row(contracts, scene["root_id"],
                                                   json.loads(path.read_text()))))
    lines.sort()
    tmp = Path(str(out) + ".tmp")
    tmp.write_text("".join(line + "\n" for _, line in lines))
    os.replace(tmp, out)
    return len(lines)


def compare(sealed, new, only=None):
    """Field-by-field comparison of predictions on the roots present in both (or in `only`)."""
    ref = {r["root_id"]: r for r in sealed}
    out = {r["root_id"]: r for r in new}
    keys = sorted((set(ref) & set(out)) if only is None else set(only))
    result = {"n": len(keys), "missing": [k for k in keys if k not in out or k not in ref]}
    keys = [k for k in keys if k in out and k in ref]
    for field in ("decision", "moves", "proposals", "n_scored"):
        result[f"{field}_equal"] = sum(ref[k][field] == out[k][field] for k in keys)
    result["max_abs_dp11"] = max((abs((ref[k]["score_p11"] or 0) - (out[k]["score_p11"] or 0))
                                  for k in keys), default=0.)
    result["max_abs_dpnoop"] = max((abs(ref[k]["p_noop"] - out[k]["p_noop"]) for k in keys),
                                   default=0.)
    result["decision_mismatches"] = sum(ref[k]["decision"] != out[k]["decision"]
                                        or ref[k]["moves"] != out[k]["moves"] for k in keys)
    return result


def collect(scenes, pred, provenance):
    """Decision per scene: the sealed V3.4 decision where one exists, else the new prediction."""
    by_root = {r["root_id"]: r for r in pred}
    table = []
    for scene in scenes:
        new = by_root.get(scene["root_id"])
        sealed = scene["sealed"]
        if sealed:
            source, decision = "SEALED_V34", sealed["decision"]
            seq = sealed["seq"] or []
        elif new is not None:
            source, decision = "P3E1_PREDICT", new["decision"]
            seq = [[m["object_index"], m["destination_cell"]] for m in new["moves"]]
        else:
            source, decision, seq = "MISSING", None, None
        table.append({
            "scene_hash": scene["scene_hash"], "root_id": scene["root_id"], "source": source,
            "decision": decision, "seq": seq if decision == "REPAIR" else [] if decision else None,
            "score_p11": (new or {}).get("score_p11"), "p_noop": (new or {}).get("p_noop"),
            "reproduced": None if not (sealed and new) else (
                new["decision"] == sealed["decision"]
                and [[m["object_index"], m["destination_cell"]] for m in new["moves"]]
                == (sealed["seq"] or [])),
            "device": (new or {}).get("device"), "device_name": (new or {}).get("device_name"),
            "torch": (new or {}).get("torch"), **provenance,
        })
    return table


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("public")
    a.add_argument("--scenes", required=True)
    a.add_argument("--roots", required=True)
    a.add_argument("--code", required=True)
    a.add_argument("--out", required=True)
    a.add_argument("--only")
    a = sp.add_parser("compare")
    a.add_argument("--sealed", required=True)
    a.add_argument("--new", required=True)
    a.add_argument("--only")
    a = sp.add_parser("collect")
    a.add_argument("--scenes", required=True)
    a.add_argument("--pred", required=True)
    a.add_argument("--public", required=True)
    a.add_argument("--bundle", required=True)
    a.add_argument("--out", required=True)
    args = ap.parse_args()
    only = set(json.loads(Path(args.only).read_text())) if getattr(args, "only", None) else None
    if args.cmd == "public":
        n = write_public(jsonl(args.scenes), args.roots, args.code, args.out, only)
        print(json.dumps({"n": n, "sha256": file_sha(args.out)}))
    elif args.cmd == "compare":
        print(json.dumps(compare(jsonl(args.sealed), jsonl(args.new), only), indent=1))
    else:
        manifest = json.loads((Path(args.bundle) / "MANIFEST.json").read_text())
        provenance = {"v34_commit": V34_COMMIT, "bundle": manifest["version"],
                      "checkpoint_sha256": {k: v for k, v in manifest["files"].items()
                                            if k.startswith("3d/")},
                      "proposal_seed": manifest["config"]["proposal_seed"], "scorer_seed": 0,
                      "input_sha256": file_sha(args.public), "pred_sha256": file_sha(args.pred)}
        table = collect(jsonl(args.scenes), jsonl(args.pred), provenance)
        tmp = Path(args.out + ".tmp")
        tmp.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in table))
        os.replace(tmp, args.out)
        counts = {}
        for r in table:
            counts[f"{r['source']}:{r['decision']}"] = counts.get(f"{r['source']}:{r['decision']}", 0) + 1
        print(json.dumps({"n": len(table), "counts": counts, "sha256": file_sha(args.out)}),
              file=sys.stdout)


if __name__ == "__main__":
    main()
