"""Frozen plan bank of up to six legal plans per root (protocol §4C). Pure; no MuJoCo import.

    python -m vheight.hv.bank --panel P --roots DIR --decisions D --proposals PRED --out bank.jsonl

Inputs are only the root's objects, cells and goal, the original decision and the V3.4 sampler's
recorded proposals. `query_view` drops everything else (parking, labels, roles, verified_K, ...)
before any bank code sees the root.

Reading of the two choice rules: a new destination comes from the moved object's proposals if any
legal proposal gives a candidate in that category, otherwise from the other legal cells; among the
candidates left, the smallest plan hash wins. Fill slots use the same two-level rule over the union
of the five one-edit categories (edits without a new destination rank with the proposals).
"""

import argparse
from collections import Counter
from itertools import combinations, permutations
import json
from pathlib import Path

from ..p2.protocol import canonical, decode_rimor
from .config import file_sha, normal_sequence, plan_hash, read_jsonl, tagged, write_jsonl

CATEGORIES = ("destination", "order", "object", "shorter", "longer")
MAX_PLANS, MAX_MOVES, SIDE, TARGET = 6, 3, 6, "t0"
OBJECT_FIELDS = ("id", "shape", "size", "height", "color")


def query_view(root):
    """Query-time information only: what a planner sees, plus the root ID used as a hash salt."""
    return {"ids": {"root_id": root["ids"]["root_id"]},
            "objects": [{k: obj[k] for k in OBJECT_FIELDS if k in obj} for obj in root["objects"]],
            "initial_cells": {name: [int(v) for v in cell] for name, cell in root["initial_cells"].items()},
            "goal": [int(v) for v in root["goal"]]}


def violations(view, sequence):
    """Pinned V3 grammar (contracts.v3_grammar) for 1-3 moves; the direct plan is legal by protocol."""
    if not sequence:
        return []
    objects, cells = [obj for obj, _ in sequence], [tuple(cell) for _, cell in sequence]
    known = {obj["id"] for obj in view["objects"]}
    occupied = {tuple(cell) for cell in view["initial_cells"].values()}
    bad = []
    if len(sequence) > MAX_MOVES:
        bad.append("length")
    if not set(objects) <= known:
        bad.append("unknown_object")
    if len(set(objects)) != len(objects):
        bad.append("object_twice")
    if TARGET in objects:
        bad.append("target_moved")
    if len(set(cells)) != len(cells):
        bad.append("shared_destination")
    if any(not (0 <= r < SIDE and 0 <= c < SIDE) for r, c in cells):
        bad.append("not_support_cell")
    if occupied & set(cells):
        bad.append("initially_occupied")
    if tuple(view["goal"]) in cells:
        bad.append("goal_cell")
    return bad


def trace(view, sequence):
    """Occupancy and identity after every step. Raises ValueError at the first illegal step."""
    where = {name: tuple(cell) for name, cell in view["initial_cells"].items()}
    names, steps = set(where), []
    for index, (obj, cell) in enumerate(sequence):
        cell = tuple(cell)
        holder = {c: name for name, c in where.items()}
        if obj not in where or obj == TARGET:
            raise ValueError(f"step {index}: {obj} is not a movable object")
        if cell in holder:
            raise ValueError(f"step {index}: {cell} is occupied by {holder[cell]}")
        if cell == tuple(view["goal"]):
            raise ValueError(f"step {index}: {cell} is the goal cell")
        source, where[obj] = where[obj], cell
        if set(where) != names or len(set(where.values())) != len(names):
            raise ValueError(f"step {index}: object identity or occupancy broken")
        steps.append({"step": index, "object": obj, "from": list(source), "to": list(cell),
                      "legal": True})
    return steps


def legal(view, sequence):
    if violations(view, sequence):
        return False
    try:
        trace(view, sequence)
    except ValueError:
        return False
    return True


def destinations(view, proposals):
    """{object: (cell, "proposal" | "fallback") ...} over legal cells for every movable object."""
    occupied = {tuple(cell) for cell in view["initial_cells"].values()} | {tuple(view["goal"])}
    free = [(r, c) for r in range(SIDE) for c in range(SIDE) if (r, c) not in occupied]
    result = {}
    for obj in view["objects"]:
        name = obj["id"]
        if name != TARGET:
            offered = {tuple(cell) for cell in proposals.get(name, ())}
            result[name] = [(cell, "proposal" if cell in offered else "fallback") for cell in free]
    return result


def neighbourhood(view, original, proposals):
    """Every legal one-edit candidate: {category: {canonical plan: record}}."""
    original = normal_sequence(original)
    choices = destinations(view, proposals)
    moved = {obj for obj, _ in original}
    found = {name: {} for name in CATEGORIES}

    def add(category, sequence, source, edit):
        sequence = normal_sequence(sequence)
        if sequence == original or not legal(view, sequence):
            return
        found[category].setdefault(canonical(sequence), {
            "sequence": sequence, "destination_source": source, "edit": edit})

    for i, (obj, old) in enumerate(original):
        for cell, source in choices[obj]:
            add("destination", original[:i] + [[obj, cell]] + original[i + 1:], source,
                {"op": "destination", "position": i, "object": obj, "from": old, "to": list(cell)})
        for other in sorted(set(choices) - moved):
            for cell, source in choices[other]:
                add("object", original[:i] + [[other, cell]] + original[i + 1:], source,
                    {"op": "object", "position": i, "removed": [obj, old], "added": [other, list(cell)]})
    for order in permutations(range(len(original))):
        add("order", [original[i] for i in order], None, {"op": "order", "permutation": list(order)})
    for size in range(len(original)):
        for keep in combinations(range(len(original)), size):
            add("shorter", [original[i] for i in keep], None, {"op": "shorter", "kept": list(keep)})
    if len(original) < MAX_MOVES:
        for i in range(len(original) + 1):
            for other in sorted(set(choices) - moved):
                for cell, source in choices[other]:
                    add("longer", original[:i] + [[other, cell]] + original[i:], source,
                        {"op": "longer", "position": i, "added": [other, list(cell)]})
    return found


def choice_hash(root_id, encoded):
    return tagged("bank", root_id, encoded)


def build(root, sequence, proposals, max_plans=MAX_PLANS):
    """Bank of one root. ``proposals`` = {object_id: [[row, col], ...]} recorded by the sampler."""
    view = query_view(root)
    root_id, original = view["ids"]["root_id"], normal_sequence(sequence)
    if not original or not legal(view, original):
        raise ValueError(f"Original decision is not a legal repair: {violations(view, original)}")
    candidates = neighbourhood(view, original, proposals)

    def rank(item):
        encoded, record = item
        return record["destination_source"] == "fallback", choice_hash(root_id, encoded)

    chosen, unavailable = [("original", canonical(original), {
        "sequence": original, "destination_source": "original", "edit": None})], []
    taken = {canonical(original)}
    for category in CATEGORIES:
        options = [item for item in candidates[category].items() if item[0] not in taken]
        if not options:
            unavailable.append(category)
        elif len(chosen) < max_plans:
            encoded, record = min(options, key=rank)
            taken.add(encoded)
            chosen.append((category, encoded, record))
    pool = {}
    for category in CATEGORIES:
        for encoded, record in candidates[category].items():
            if encoded not in taken:
                pool.setdefault(encoded, (category, record))
    for encoded, (category, record) in sorted(pool.items(), key=lambda i: rank((i[0], i[1][1]))):
        if len(chosen) >= max_plans:
            break
        taken.add(encoded)
        chosen.append(("fill:" + category, encoded, record))
    plans = [{"slot": slot, "category": category, "plan_hash": plan_hash(record["sequence"]),
              "n_moves": len(record["sequence"]), "choice_hash": choice_hash(root_id, encoded),
              **record, "legality": trace(view, record["sequence"])}
             for slot, (category, encoded, record) in enumerate(chosen)]
    return {"root_id": root_id, "plans": plans, "unavailable": unavailable,
            "n_candidates": {k: len(v) for k, v in candidates.items()}}


def decode_proposals(root, record):
    """Sampler record {object index: [cell id, ...]} -> {object id: [[row, col], ...]}."""
    names = [obj["id"] for obj in root["objects"]]
    return {names[int(index)]: [list(divmod(int(cell), SIDE)) for cell in cells]
            for index, cells in (record.get("proposals") or {}).items()}


def build_all(panel, roots, decisions, predictions):
    """Banks of all REPAIR panel roots. ``roots`` maps a panel row to its verified root JSON."""
    decisions = {d["scene_hash"]: d for d in decisions}
    predictions = {p["root_id"]: p for p in predictions}
    missing = [r["root_id"] for r in panel if r["root_id"] not in predictions]
    if missing:
        raise ValueError(f"{len(missing)} panel roots have no recorded proposals")
    banks = []
    for item in panel:
        if item["decision"] != "REPAIR":
            continue
        root, record = roots(item), predictions[item["root_id"]]
        sequence = decisions[item["scene_hash"]]["seq"]
        if [[m["object_index"], m["destination_cell"]] for m in record["moves"]] != sequence:
            raise ValueError("Sampler record belongs to another decision")
        bank = build(root, decode_rimor(root, sequence), decode_proposals(root, record))
        banks.append({"scene_hash": item["scene_hash"], "root_sha256": item["root_sha256"],
                      "tier": item["tier"], "L": item["L"], **bank})
    return banks


def coverage(banks):
    """Counts by tier and length; no root IDs."""
    out = {}
    for bank in banks:
        cell = out.setdefault(f"{bank['tier']}|L{bank['L']}", {
            "roots": 0, "plans": 0, "single_plan_roots": 0, "sizes": Counter(), "categories": Counter(),
            "sources": Counter(), "unavailable": Counter()})
        cell["roots"] += 1
        cell["plans"] += len(bank["plans"])
        cell["single_plan_roots"] += len(bank["plans"]) == 1
        cell["sizes"][str(len(bank["plans"]))] += 1
        cell["unavailable"].update(bank["unavailable"])
        for plan in bank["plans"][1:]:
            cell["categories"][plan["category"]] += 1
            cell["sources"][str(plan["destination_source"])] += 1
    return out


def root_reader(directory):
    def read(item):
        path = Path(directory) / (item["root_id"] + ".json")
        if file_sha(path) != item["root_sha256"]:
            raise ValueError("Root SHA-256 differs from the panel")
        return json.loads(path.read_text())
    return read


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    for name in ("panel", "roots", "decisions", "proposals", "out"):
        ap.add_argument("--" + name, required=True)
    args = ap.parse_args(argv)
    banks = build_all(read_jsonl(args.panel), root_reader(args.roots), read_jsonl(args.decisions),
                      read_jsonl(args.proposals))
    print(json.dumps({"coverage": coverage(banks), "proposals_sha256": file_sha(args.proposals),
                      "sha256": write_jsonl(args.out, banks)}, indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
