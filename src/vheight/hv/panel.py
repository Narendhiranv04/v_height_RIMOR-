"""Deterministic scene panel (protocol §3) and the Experiment B sub-panel. No MuJoCo import.

    python -m vheight.hv.panel --config C --scenes S --decisions D --manifest M --out panel.jsonl
    python -m vheight.hv.panel ... --pilot 0:0,1:5,2:13,3:22 --tier B_V34_TRAIN_VAL --out pilot.jsonl

Selection reads only the root ID, the tier and the executed decision length; no outcome.
"""

import argparse
from collections import Counter, defaultdict
import json

from .config import counts, load, read_jsonl, sha, write_jsonl, PREFIX

FLAGS = ("cell_key", "leak_cell_in_v34_train", "leak_layout_in_v34_train", "leak_exact_eval_in_v34_train")


def rank_hash(root_id):
    return sha(PREFIX + root_id)


def strata(scenes, decisions):
    """{(tier, L): scenes in panel hash order}; ABSTAIN roots execute nothing and are excluded."""
    groups = defaultdict(list)
    for scene in scenes:
        decision = decisions[scene["scene_hash"]]
        if decision["decision"] == "ABSTAIN":
            continue
        length = len(decision["seq"] or []) if decision["decision"] == "REPAIR" else 0
        groups[scene["tier"], length].append(scene)
    for group in groups.values():
        group.sort(key=lambda s: rank_hash(s["root_id"]))
    return groups


def row(scene, decision, length, rank, manifest):
    flags = manifest.get(scene["scene_hash"], {})
    return {"scene_hash": scene["scene_hash"], "root_id": scene["root_id"],
            "root_sha256": scene["root_sha256"], "tier": scene["tier"], "L": length,
            "decision": decision["decision"], "n_objects": scene["n_objects"], "stratum_rank": rank,
            "panel_hash": rank_hash(scene["root_id"]), "sub_B": False,
            **{k: flags.get(k) for k in FLAGS}}


def select(scenes, decisions, wanted, manifest=()):
    """First n of each requested (tier, L) stratum. ``wanted`` = {tier: {L: n}}."""
    decisions = {d["scene_hash"]: d for d in decisions}
    manifest = {m["scene_hash"]: m for m in manifest}
    groups, rows = strata(scenes, decisions), []
    for tier, by_length in sorted(wanted.items()):
        for length, n in sorted(counts(by_length).items()):
            group = groups[tier, length]
            if len(group) < n:
                raise ValueError(f"Stratum {tier} L={length} has {len(group)} roots, needs {n}")
            rows += [row(s, decisions[s["scene_hash"]], length, i, manifest)
                     for i, s in enumerate(group[:n])]
    return rows


def build(scenes, decisions, cfg, manifest=()):
    """The frozen panel. Raises if the source strata differ from the configured weights."""
    groups = strata(scenes, {d["scene_hash"]: d for d in decisions})
    for tier, weights in cfg["source_tier_executed"].items():
        found = {length: len(groups[tier, length]) for length in counts(weights)}
        if found != counts(weights) or any(t == tier and l not in found for t, l in groups):
            raise ValueError(f"Source strata of {tier} are {found}, config says {weights}")
    rows = select(scenes, decisions, cfg["panel"], manifest)
    sub = cfg["experiment_B"]["roots"]
    limits = counts(sub["counts"])
    for item in rows:
        item["sub_B"] = item["tier"] == sub["tier"] and item["stratum_rank"] < limits[item["L"]]
    if manifest and any(item["cell_key"] is None for item in rows):
        raise ValueError("Panel root without a layout cluster key")
    return rows


def summary(rows):
    table = Counter((r["tier"], r["L"]) for r in rows)
    return {"rows": len(rows), "strata": {f"{t}|L{l}": n for (t, l), n in sorted(table.items())},
            "sub_B": sum(r["sub_B"] for r in rows),
            "layout_clusters": len({r["cell_key"] for r in rows}),
            "leak_cell_in_v34_train": sum(bool(r["leak_cell_in_v34_train"]) for r in rows),
            "leak_layout_in_v34_train": sum(bool(r["leak_layout_in_v34_train"]) for r in rows)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    for name in ("config", "scenes", "decisions", "out"):
        ap.add_argument("--" + name, required=True)
    ap.add_argument("--manifest")
    ap.add_argument("--pilot", help="L:n,L:n,... from --tier instead of the frozen panel")
    ap.add_argument("--tier", default="B_V34_TRAIN_VAL")
    args = ap.parse_args(argv)
    cfg = load(args.config)
    scenes, decisions = read_jsonl(args.scenes), read_jsonl(args.decisions)
    manifest = read_jsonl(args.manifest) if args.manifest else ()
    if args.pilot:
        if args.tier in cfg["panel"]:
            raise SystemExit("Pilot roots must not come from an evaluation tier")
        wanted = {args.tier: dict(item.split(":") for item in args.pilot.split(","))}
        rows = select(scenes, decisions, wanted, manifest)
    else:
        rows = build(scenes, decisions, cfg, manifest)
    print(json.dumps({**summary(rows), "sha256": write_jsonl(args.out, rows)}, indent=1))


if __name__ == "__main__":
    main()
