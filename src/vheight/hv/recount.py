"""HV-1: independent recount of the P3 height axis from the raw logs, and early-exit audit.

Pure Python + NumPy. Nothing here simulates, and `vheight.p3.analysis` is deliberately not used.

    python -m vheight.hv.recount extract    --runs RUNS.jsonl --out slim.jsonl [--ik]
    python -m vheight.hv.recount provenance --base RUNS_DIR --listings listings.json --teacher SCENE_DIR --out TABLES
    python -m vheight.hv.recount starts     --slim slim.jsonl --store WITNESS_DIR --out TABLES
    python -m vheight.hv.recount tables     --slim slim.jsonl --ik-slim ik.jsonl --scenes scenes.jsonl
                                            --decisions decisions.jsonl --manifest manifest.jsonl --out TABLES
    python -m vheight.hv.recount render     --tables TABLES --report REPORT.md   (rewrite the marked blocks)
    python -m vheight.hv.recount check      --tables TABLES --report REPORT.md   (fail on any difference)

A failed row means that this plan failed under this protocol. It is never evidence of infeasibility.
"""

import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import re

import numpy as np

HEIGHTS = (-12.5, -10.0, -7.5, -5.0, -2.5, 0.0, 2.5, 5.0, 7.5, 10.0, 12.5)
MAGNITUDES = (2.5, 5.0, 7.5, 10.0, 12.5)
A1, A0 = "A1_HELDOUT_EVAL", "A0_SEALED_BENCH"
TIERS = (A1, A0, "B_V34_TRAIN_VAL", "C_BEYOND_KMAX", "D_OTHER_UNSEEN", "D_UNLABELLED")
SHORT = {A1: "A1", A0: "A0", "B_V34_TRAIN_VAL": "B", "C_BEYOND_KMAX": "C",
         "D_OTHER_UNSEEN": "D", "D_UNLABELLED": "D'"}
CF, VC = "VERIFIED_CONTACT_FREE", "VERIFIED_WITH_CONTACT"
N_GRASPS, N_AZIMUTHS = 32, 16
BOOT, BOOT_SEED = 5000, 20261222

# ------------------------------------------------------------------------------ reason parsing

NEAR = re.compile(r" near \[.*$")
HIT = re.compile(r"^the arm / hand would hit (the )?(.+?)(?: near \[.*)?$")
OBJECT = re.compile(r"^(?:o\d+|t0)$")


def parse_reason(text):
    """Planner reason text -> (kind, names). Kinds follow the raise sites in the pinned planner."""
    if text == "":
        return "FEASIBLE", ()
    if text.startswith("grasp pose ") and "is out of reach (or the arm" in text:
        return "NO_IK_CANDIDATE", ()       # merged: no IK convergence, or every solution hit structure
    if text.startswith("out of reach at"):
        return "CHAIN_REACH", ()
    if text.startswith("IK jumps branch"):
        return "CHAIN_JUMP", ()
    if "would overlap a neighbour at the start" in text:
        return "OVERLAP_START", ()
    if "would overlap a neighbour at the goal" in text:
        return "OVERLAP_GOAL", ()
    if text.startswith("no sideways route"):
        return "CARRY_RRT_CAP", ()
    if text.startswith("goal cell") and "is occupied" in text:
        return "GOAL_OCCUPIED", ()
    if text.startswith("free move: "):
        if "start configuration is in collision" in text:
            return "FREE_START_HIT", ()
        if "goal configuration is in collision" in text:
            return "FREE_GOAL_HIT", ()
        if "found no joint-space route" in text:
            return "FREE_RRT_CAP", ()
    match = HIT.match(text)
    if match:
        names = tuple(sorted(set(match[2].split(", "))))
        if match[1]:
            return ("HIT_SELF" if names == ("itself",) else "HIT_STRUCTURE"), names
        if all(OBJECT.match(name) for name in names):
            return "HIT_OBJECT", names
    return "OTHER", ()


KINDS = ("NO_IK_CANDIDATE", "CHAIN_REACH", "CHAIN_JUMP", "HIT_STRUCTURE", "HIT_SELF", "HIT_OBJECT",
         "OVERLAP_START", "OVERLAP_GOAL", "GOAL_OCCUPIED", "CARRY_RRT_CAP", "FREE_START_HIT",
         "FREE_GOAL_HIT", "FREE_RRT_CAP", "OTHER")
# These raise ReachError: the remaining IK branches of that grasp are not tried.
STOPS_BRANCHES = ("OVERLAP_START", "OVERLAP_GOAL", "CARRY_RRT_CAP")

# ------------------------------------------------------------------------------ extraction


def slim_step(phase, index, step):
    raw = step["raw_grasp_reasons"]
    reasons = {}
    for key, text in raw.items():
        kind, names = parse_reason(text)
        reasons[key] = [kind, list(names), len(text), parse_reason(text[:90])[0]]
    if len(raw) != step["tried"]:
        raise ValueError("tried differs from the number of recorded grasp reasons")
    return {"p": phase, "i": index, "obj": step["object"], "dest": list(step["dest"]), "ok": step["ok"],
            "status": step["status"], "gid": step.get("grasp_id"), "az": step.get("azimuth"),
            "r": reasons, "z_err": step.get("z_err"), "pushed": len(step.get("pushed") or [])}


def slim_events(phase, events):
    out = []
    for event in events:
        pairs = [[group, *sorted(p["geoms"]), p["max_penetration_mm"]]
                 for group, value in sorted(event["groups"].items()) for p in value["pairs"]]
        out.append({"p": phase, "op": event.get("operation", "action"), "gid": event.get("grasp_id"),
                    "n": event["physics_steps"], "pairs": pairs})
    return out


def slim_row(row):
    out = {"key": row["job_key"], "s": row["scene_hash"], "tier": row["tier"], "dec": row["decision"],
           "L": len(row["seq"] or []) if row["decision"] == "REPAIR" else 0, "h": row["placement_cm"][1],
           "out": row["outcome"], "cpu": row.get("cpu_s"), "wall": row.get("wall_s"),
           "start": row["start"]["outcome"], "code": row["provenance"]["code_sha256"],
           "variant": row.get("variant"), "ref": row.get("ref_job_key"), "part": row["part"]}
    xy = row.get("xy")
    if xy is None:
        return out
    x, y = xy["x"], xy["y"]
    connector = x.get("connector")
    out.update(
        x=x["x"], y=y["y"], x_phase=x["phase"], x_status=x["status"], y_status=y["status"],
        steps=[slim_step("x", i, s) for i, s in enumerate(x["steps"])]
        + [slim_step("y", i, s) for i, s in enumerate(y["steps"])],
        conn=None if connector is None else {k: connector.get(k) for k in (
            "ok", "failure", "reason", "direct", "dq_ready", "pushed_mm", "cells_ok",
            "robot_object_contacts", "waypoints")},
        ev=slim_events("x", x["contact_audit"]) + slim_events("y", y["contact_audit"]),
        x_wall=x["wall_s"], y_wall=y["wall_s"], xy_cpu=xy["cpu_s"], assurance=xy.get("assurance"),
        maxpen=row.get("max_penetration_mm"), wx=x["witnesses"], wy=y["witnesses"])
    return out


VOLATILE = ("wall_s", "cpu_s", "peak_rss_kib", "label", "ik")


def stable_digest(value):
    """Digest of a raw xy record without timing, label and the later-added `ik` field."""
    def strip(v):
        if isinstance(v, dict):
            return {k: strip(w) for k, w in v.items() if k not in VOLATILE}
        return [strip(w) for w in v] if isinstance(v, list) else v
    return sha256(json.dumps(strip(value), sort_keys=True).encode()).hexdigest()


def extract(runs, out, ik=False):
    """Stream one raw log. Main log: keep part A, u = 0, seed 0. IK log: keep everything."""
    totals, codes, keys, kept = Counter(), Counter(), set(), 0
    with open(runs) as source, open(out, "w") as sink:
        for line in source:
            row = json.loads(line)
            if row["job_key"] in keys:
                raise ValueError("Duplicate job key")
            keys.add(row["job_key"])
            totals[row["part"], row["outcome"]] += 1
            codes[row["provenance"]["code_sha256"], row["provenance"]["git_commit"],
                  row["ik_hook"], json.dumps(row.get("ik_params"), sort_keys=True)] += 1
            if not ik and (row["part"] != "A" or row["seed"] != 0 or row["placement_cm"][0] != 0):
                continue
            slim = slim_row(row)
            slim["digest"] = stable_digest(row["xy"]) if "xy" in row else None
            sink.write(json.dumps(slim, sort_keys=True) + "\n")
            kept += 1
    summary = {"rows": len(keys), "kept": kept,
               "outcomes": {"|".join(k): v for k, v in sorted(totals.items())},
               "code": [[*k, v] for k, v in sorted(codes.items())]}
    Path(str(out) + ".summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps(summary, indent=1))


# ------------------------------------------------------------------------------ provenance

PINS = {
    "main_runs": ("p3e1/sweep/runs.jsonl", "c5f338c4d3599b0f396a0ff7090b8b90aca31ff918a8cb06648747d9ca81d3a2"),
    "ik_runs": ("p3e2/ikpass/runs.jsonl", "e66913f8d6169bbc2043e29e077a06b34c4f57b501b62d8fed83cd032d715354"),
    "scenes": ("p3e1/scenes.jsonl", "deb637427eeab2b04caefeec127bff28836fade1811f5031d4cf353fb467c337"),
    "decisions": ("p3e1/decisions/decisions.jsonl",
                  "219520242b0fa183f4c26186b29ff9cc22b77027221f1da9a5ae2b489e9538f9"),
}
TEACHER_PINS = {"shelf_scene.py": "440ac53766f8", "rrt_connect.py": "01972f63842d", "rrt_star.py": "bc46b48d5e68"}


def file_sha(path):
    digest = sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def package_hash(base):
    """The runner's `code_sha256`: sorted relative path + NUL + bytes over the package's *.py files."""
    base, digest = Path(base), sha256()
    for path in sorted(base.rglob("*.py")):
        digest.update(str(path.relative_to(base)).encode() + b"\0" + path.read_bytes())
    return digest.hexdigest()


def teacher_id(path):
    """The teacher's own file id: SHA-256 of the JSON string of the file's hex dump, 12 characters."""
    return sha256(json.dumps(Path(path).read_bytes().hex()).encode()).hexdigest()[:12]


def compare_listing(folder, listing):
    """Snapshot folder vs {relative path: sha256} from git: (same, different, missing, extra)."""
    found = {str(p.relative_to(folder)): file_sha(p) for p in sorted(Path(folder).rglob("*")) if p.is_file()}
    same = sorted(p for p in listing if found.get(p) == listing[p])
    different = sorted(p for p in listing if p in found and found[p] != listing[p])
    return same, different, sorted(set(listing) - set(found)), sorted(set(found) - set(listing))


def provenance(base, listings, teacher, out):
    """`listings`: JSON {commit: {"dir": snapshot, "code_sha256": recorded, "files": {path: sha}}}."""
    base, rows = Path(base), []
    for name, (relative, expected) in PINS.items():
        found = file_sha(base / relative)
        rows.append({"item": name, "sha256": found, "expected": expected, "match": found == expected})
    for name, expected in TEACHER_PINS.items():
        path = Path(teacher) / name
        rows.append({"item": f"teacher {name}", "sha256": file_sha(path), "expected": f"source id {expected}",
                     "match": teacher_id(path) == expected})
    write(out, "provenance", rows)
    rows = []
    for commit, info in json.loads(Path(listings).read_text()).items():
        folder = base / info["dir"]
        same, different, missing, extra = compare_listing(folder, info["files"])
        found = package_hash(folder / "src" / "vheight")
        rows.append({"snapshot": commit, "same": len(same), "different": " ".join(different),
                     "missing": " ".join(missing), "extra": " ".join(extra), "code_sha256": found,
                     "recorded": info["code_sha256"], "match": found == info["code_sha256"]})
    write(out, "snapshots", rows)


def starts(slim, store, out):
    """Largest joint deviation from q_ready at the first waypoint of each witnessed query.

    The connector witness ends at q_ready exactly, so q_ready is read from the witnesses themselves.
    """
    def load(name, field):
        with np.load(Path(store) / name[:2] / f"{name}.npz") as data:
            return data[field]

    q_ready, found, after = None, defaultdict(list), []
    for row in read(slim):
        if row.get("x") is None:
            continue
        if row["L"] and row["conn"] and row["conn"]["ok"]:
            after.append(row["conn"]["dq_ready"])
        executed = [s for s in row["steps"] if s["gid"] is not None]
        xs, ys = [s for s in executed if s["p"] == "x"], [s for s in executed if s["p"] == "y"]
        if row["conn"] and row["conn"]["waypoints"]:
            path = load(row["wx"][-1], "connector_q")
            if q_ready is None:
                q_ready = path[-1]
            if not np.array_equal(path[-1], q_ready):
                raise ValueError("q_ready differs between rows")
            kind = "connector, L0 (settled start)" if row["L"] == 0 else "connector, L>=1"
            found[kind].append(path[0])
        for step, name in zip(xs, row["wx"]):
            found["first relocation" if step["i"] == 0 else "later relocation"].append(load(name, "q")[0])
        for step, name in zip(ys, row["wy"]):
            found["target query (Y)"].append(load(name, "q")[0])
    rows = []
    for kind, values in sorted(found.items()):
        deviation = np.abs(np.array(values) - q_ready).max(axis=1)
        rows.append({"start_of": kind, "witnesses": len(values), "min_dev_rad": f"{deviation.min():.2e}",
                     "max_dev_rad": f"{deviation.max():.2e}", "at_ready": int((deviation < 1e-6).sum())})
    after = np.array(after)
    rows.append({"start_of": "logged dq_ready after an executed connector, L>=1", "witnesses": len(after),
                 "min_dev_rad": f"{after.min():.2e}", "max_dev_rad": f"{after.max():.2e}",
                 "at_ready": int((after < 1e-6).sum())})
    write(out, "starts", rows)

# ------------------------------------------------------------------------------ row helpers


def read(path):
    with open(path) as handle:
        for line in handle:
            yield json.loads(line)


def write(folder, name, rows):
    if not rows:
        raise ValueError(f"Empty table {name}")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / f"{name}.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def action(row, phase, index):
    """Outcome of one action: None if it was never attempted (censored), else (ok, contact_free)."""
    steps = [s for s in row["steps"] if s["p"] == phase and s["i"] == index]
    if not steps:
        return None
    if not steps[0]["ok"]:
        return False, False
    events = [e for e in row["ev"] if e["p"] == phase and e["op"] == "action"]
    return True, not events[index]["pairs"]


def first_action(row):
    """The first manipulation from the untouched scene: relocation 0, or the target for direct plans."""
    return action(row, "x", 0) if row["L"] else action(row, "y", 0)


ENDPOINTS = {
    "CF": lambda r: r["out"] == CF,
    "VERIFIED": lambda r: r["out"] in (CF, VC),
    "X": lambda r: r["x"] == 1,
    "Y": lambda r: r["y"] == 1,
    "Y contact-free": lambda r: action(r, "y", 0)[1],
    "First action": lambda r: first_action(r)[0],
    "First action contact-free": lambda r: first_action(r)[1],
}


def stage_of(step):
    return "Y target" if step["p"] == "y" else f"X relocation {step['i'] + 1}"


def starts_at_ready(step):
    """True for queries planned from the settled reference pose (checked against witnesses by `starts`)."""
    return step["p"] == "y" or step["i"] == 0


def failing(row):
    """Every failed stage of a row: X failure and Y failure are independent and may both occur."""
    out = [(stage_of(s), s) for s in row["steps"] if not s["ok"]]
    if row["conn"] and not row["conn"]["ok"]:
        out.append(("X connector", None))
    return out


def structure(names):
    return "+".join(names)


def reason_label(kind, names):
    return f"HIT {structure(names)}" if kind == "HIT_STRUCTURE" else kind


def pct(k, n):
    return round(100. * k / n, 1) if n else ""


def paired(low, high, boot=BOOT, seed=BOOT_SEED):
    """2x2 counts and the scene-bootstrap 95% interval of rate(high) - rate(low), in points."""
    low, high = np.asarray(low, bool), np.asarray(high, bool)
    diff = high.astype(float) - low
    index = np.random.default_rng(seed).integers(0, len(diff), (boot, len(diff)))
    ends = np.percentile(100 * diff[index].mean(axis=1), (2.5, 97.5))
    return {"n": len(diff), "both": int((low & high).sum()), "only_lower": int((low & ~high).sum()),
            "only_higher": int((~low & high).sum()), "neither": int((~low & ~high).sum()),
            "diff_pp": round(100 * float(diff.mean()), 1), "ci_low": round(float(ends[0]), 1),
            "ci_high": round(float(ends[1]), 1)}

# ------------------------------------------------------------------------------ tables


class Data:
    """Rows by tier -> scene -> height, with completeness checks against the scene and decision lists."""

    def __init__(self, slim, scenes, decisions, manifest):
        self.flags = {m["scene_hash"]: m for m in read(manifest)}
        self.by = {t: defaultdict(dict) for t in TIERS}
        self.first = {}        # (tier, cell_key) -> smallest scene hash among executed scenes
        for row in read(slim):
            if row["h"] in self.by[row["tier"]][row["s"]]:
                raise ValueError("Duplicate scene x height row")
            self.by[row["tier"]][row["s"]][row["h"]] = row
        tier_of = {s["scene_hash"]: s["tier"] for s in read(scenes)}
        for tier in TIERS:
            if set(self.by[tier]) != {s for s, t in tier_of.items() if t == tier}:
                raise ValueError("Rows do not cover the scene index")
            for heights in self.by[tier].values():
                if set(heights) != set(HEIGHTS):
                    raise ValueError("A scene lacks a height")
        for row in read(decisions):
            tier = tier_of[row["scene_hash"]]
            length = len(row["seq"] or []) if row["decision"] == "REPAIR" else 0
            if any((r["dec"], r["L"]) != (row["decision"], length)
                   for r in self.by[tier][row["scene_hash"]].values()):
                raise ValueError("A row's decision differs from the decision table")

        for tier in TIERS:
            for scene, heights in sorted(self.by[tier].items()):
                if heights[0.0]["dec"] != "ABSTAIN":
                    self.first.setdefault((tier, self.flags[scene]["cell_key"]), scene)

    def scenes(self, tier, length=None, subset="all"):
        """Executed scenes (list of height -> row), in hash order."""
        out = []
        for scene, heights in sorted(self.by[tier].items()):
            row = heights[0.0]
            if row["dec"] == "ABSTAIN" or (length is not None and row["L"] != length):
                continue
            if self.keep(scene, subset, tier):
                out.append(heights)
        return out

    def keep(self, scene, subset, tier):
        if subset == "one-per-layout":
            return self.first.get((tier, self.flags[scene]["cell_key"])) == scene
        return subset == "all" or not self.flags[scene][
            {"cell-clean": "leak_cell_in_v34_train", "layout-clean": "leak_layout_in_v34_train"}[subset]]


def counts_table(data):
    rows = []
    for tier in TIERS:
        for subset in ("all", "cell-clean", "layout-clean") if tier in (A1, A0) else ("all",):
            members = [hs for s, hs in data.by[tier].items() if data.keep(s, subset, tier)]
            for h in HEIGHTS:
                c = Counter(hs[h]["out"] for hs in members)
                executed = len(members) - c["ABSTAIN"]
                if c["UNKNOWN"] or c["INVALID_START"] or sum(c.values()) != len(members):
                    raise ValueError("Unexpected outcome class")
                ver = c[CF] + c[VC]
                rows.append({"tier": SHORT[tier], "subset": subset, "h_cm": h, "scenes": len(members),
                             "abstain": c["ABSTAIN"], "executed": executed, "cf": c[CF], "contact": c[VC],
                             "verified": ver, "x_fail": c["X_FAIL"], "y_fail": c["Y_FAIL"],
                             "cf_pct_exec": pct(c[CF], executed), "ver_pct_exec": pct(ver, executed),
                             "cf_pct_all": pct(c[CF], len(members)), "ver_pct_all": pct(ver, len(members))})
    return rows


REFERENCE = {  # stated in the task brief / P3-E2
    ("A1", -12.5): (402, 123, 167), ("A1", 0.0): (402, 302, 331), ("A1", 12.5): (402, 237, 246),
    ("A0", -12.5): (344, 104, 145), ("A0", 0.0): (344, 254, 275), ("A0", 12.5): (344, 203, 209),
}


def reference_table(counts):
    rows = []
    for (tier, h), expected in REFERENCE.items():
        row = next(r for r in counts if (r["tier"], r["subset"], r["h_cm"]) == (tier, "all", h))
        found = (row["executed"], row["cf"], row["verified"])
        rows.append({"tier": tier, "h_cm": h, "executed": found[0], "cf": found[1], "verified": found[2],
                     "expected": "/".join(map(str, expected)), "match": found == expected})
    return rows


def repeats_table(data):
    rows = []
    for key in ("cell_key", "layout_hash"):
        for population in ("all", "executed"):
            groups = defaultdict(list)
            for tier in (A1, A0):
                for scene, hs in data.by[tier].items():
                    if population == "all" or hs[0.0]["dec"] != "ABSTAIN":
                        groups[data.flags[scene][key]].append(SHORT[tier])
            for scope in ("A1", "A0", "A1 and A0"):
                if scope == "A1 and A0":
                    hit = [g for g in groups.values() if len(set(g)) == 2]
                    scenes = sum(map(len, groups.values()))
                    clusters = len(groups)
                else:
                    own = [[t for t in g if t == scope] for g in groups.values()]
                    hit = [g for g in own if len(g) > 1]
                    scenes, clusters = sum(map(len, own)), sum(bool(g) for g in own)
                rows.append({"key": key, "population": population, "scope": scope, "scenes": scenes,
                             "distinct": clusters, "repeated_groups": len(hit),
                             "scenes_in_groups": sum(map(len, hit)), "largest": max(map(len, hit), default=0)})
    return rows


def paired_table(data):
    rows = []
    for tier in TIERS:
        cases = [(L, "all") for L in (None, 0, 1, 2, 3)]
        if tier in (A1, A0):
            cases += [(None, "cell-clean"), (None, "one-per-layout"), ("1+", "all")]
        for length, subset in cases:
            scenes = data.scenes(tier, None if length == "1+" else length, subset)
            if length == "1+":
                scenes = [hs for hs in scenes if hs[0.0]["L"]]
            if not scenes:
                continue
            for name, test in ENDPOINTS.items():
                for m in MAGNITUDES:
                    rows.append({"tier": SHORT[tier], "L": "all" if length is None else length,
                                 "subset": subset, "endpoint": name, "magnitude_cm": m,
                                 **paired([test(hs[-m]) for hs in scenes], [test(hs[m]) for hs in scenes])})
    return rows


def rates_table(data):
    """Endpoint counts by height and decision length (every executed scene, no early-exit censoring)."""
    rows = []
    for tier in TIERS:
        for length in (None, 0, 1, 2, 3):
            scenes = data.scenes(tier, length)
            for name, test in ENDPOINTS.items() if scenes else ():
                for h in HEIGHTS:
                    k = sum(map(test, (hs[h] for hs in scenes)))
                    rows.append({"tier": SHORT[tier], "L": "all" if length is None else length,
                                 "endpoint": name, "h_cm": h, "n": len(scenes), "ok": k, "pct": pct(k, len(scenes))})
    return rows


TRANSITION_TESTS = {"X": ENDPOINTS["X"], "Y": ENDPOINTS["Y"], "VERIFIED": ENDPOINTS["VERIFIED"],
                    "CF": ENDPOINTS["CF"], "Any executed contact": lambda r: any(e["pairs"] for e in r["ev"]),
                    "First action": ENDPOINTS["First action"]}


def adjacent_table(data):
    rows = []
    for tier in TIERS:
        for length in (None, 0, 1, 2, 3):
            scenes = data.scenes(tier, length)
            for low, high in zip(HEIGHTS, HEIGHTS[1:]) if scenes else ():
                for name, test in TRANSITION_TESTS.items():
                    c = Counter((bool(test(hs[high])), bool(test(hs[low]))) for hs in scenes)
                    rows.append({"tier": SHORT[tier], "L": "all" if length is None else length, "measure": name,
                                 "from_h": high, "to_h": low, "n": len(scenes), "yes_yes": c[True, True],
                                 "yes_no": c[True, False], "no_yes": c[False, True], "no_no": c[False, False],
                                 "net": c[False, True] - c[True, False]})
    return rows


def outcome_transitions(data, start=-5.0, end=-7.5):
    rows = []
    for tier in TIERS:
        c = Counter((hs[start]["out"], hs[end]["out"]) for hs in data.scenes(tier))
        for a in (CF, VC, "X_FAIL", "Y_FAIL"):
            rows.append({"tier": SHORT[tier], "from_h": start, "to_h": end, "outcome_from": a,
                         **{b: c[a, b] for b in (CF, VC, "X_FAIL", "Y_FAIL")},
                         "total": sum(c[a, b] for b in (CF, VC, "X_FAIL", "Y_FAIL"))})
    return rows


def lost_tables(data, start=-5.0, end=-7.5):
    """Scenes VERIFIED at `start` and not at `end`: where they fail and what happened to the old grasp."""
    stages, grasps = Counter(), Counter()
    for tier in (A1, A0):
        for hs in data.scenes(tier):
            a, b = hs[start], hs[end]
            if not ENDPOINTS["VERIFIED"](a) or ENDPOINTS["VERIFIED"](b):
                continue
            failed = failing(b)
            stages[SHORT[tier], a["L"], " & ".join(name for name, _ in failed)] += 1
            for name, step in failed:
                if step is None:
                    grasps[SHORT[tier], name, "connector", b["conn"]["reason"] or b["conn"]["failure"]] += 1
                    continue
                before = next(s for s in a["steps"] if (s["p"], s["i"]) == (step["p"], step["i"]))
                history = [[s["gid"] for s in r["steps"] if s["p"] == "x" and s["i"] < step["i"]]
                           for r in (a, b)] if step["p"] == "x" else [[], []]
                prefix = "same start" if starts_at_ready(step) else (
                    "same grasp history" if history[0] == history[1] else "different grasp history")
                if step["gid"] is not None:
                    fate = f"planned with {'the same' if step['gid'] == before['gid'] else 'another'} grasp, "                            f"then {step['status'].split(':')[0]}"
                else:
                    fate = reason_label(*step["r"][str(before["gid"])][:2])
                grasps[SHORT[tier], name, prefix, fate] += 1
    return ([{"tier": t, "L": L, "failed_stages": s, "scenes": n} for (t, L, s), n in sorted(stages.items())],
            [{"tier": t, "stage": s, "prefix": p, "fate_of_grasp_used_at_start": f, "queries": n}
             for (t, s, p, f), n in sorted(grasps.items(), key=lambda kv: (kv[0][:3], -kv[1]))])


def lost_summary(rows):
    """Failed queries of the lost scenes: comparable start, and the slab's share of the old grasp's reasons."""
    out = []
    for tier in ("A1", "A0"):
        for stage in ("X relocation 1", "X relocation 2", "X relocation 3", "Y target", "all"):
            c = Counter()
            for r in rows:
                if r["tier"] == tier and stage in (r["stage"], "all"):
                    c["n"] += r["queries"]
                    c[r["prefix"]] += r["queries"]
                    fate = r["fate_of_grasp_used_at_start"]
                    c["slab"] += r["queries"] * ("arm_ceiling" in fate)
                    c["merged"] += r["queries"] * (fate == "NO_IK_CANDIDATE")
                    c["executed"] += r["queries"] * fate.startswith("planned")
            out.append({"tier": tier, "failed_stage": stage, "failed_queries": c["n"], "same_start": c["same start"],
                        "same_grasp_history": c["same grasp history"], "different_history": c["different grasp history"],
                        "old_grasp_hits_slab": c["slab"], "old_grasp_no_ik_candidate": c["merged"],
                        "failed_in_execution": c["executed"],
                        "old_grasp_other": c["n"] - c["slab"] - c["merged"] - c["executed"]})
    return out


def grasp_fates(data, pairs=((-5.0, -7.5), (0.0, -12.5), (0.0, 12.5))):
    """Unselected comparison from the identical start: the grasp accepted at the first height, at the second."""
    rows = []
    for tier in (A1, A0):
        for start, end in pairs:
            for stage in ("First action", "Y target"):
                c = Counter()
                for hs in data.scenes(tier):
                    def pick(r):
                        return next(s for s in r["steps"] if (s["p"], s["i"]) == (
                            ("x", 0) if stage == "First action" and r["L"] else ("y", 0)))
                    before, after = pick(hs[start]), pick(hs[end])
                    if before["gid"] is None:
                        continue
                    reason = after["r"].get(str(before["gid"]))
                    if reason is None:       # an earlier grasp in the order was accepted instead
                        c["not tried: an earlier grasp was accepted"] += 1
                    elif reason[0] == "FEASIBLE":
                        c["accepted again"] += 1
                    else:
                        c[("query failed: " if after["gid"] is None else "other grasp accepted: ")
                          + reason_label(*reason[:2])] += 1
                total = sum(c.values())
                rows += [{"tier": SHORT[tier], "stage": stage, "from_h": start, "to_h": end, "planned_at_from": total,
                          "fate": k, "n": n, "pct": pct(n, total)} for k, n in c.most_common()]
    return rows


def stage_table(data):
    """Attempted, censored and failed counts per stage; required = attempted + censored in every line."""
    rows = []
    for tier in TIERS:
        for h in HEIGHTS:
            members = [hs[h] for hs in data.scenes(tier)]
            for index in range(3):
                required = [r for r in members if r["L"] > index]
                steps = [s for r in required for s in r["steps"] if (s["p"], s["i"]) == ("x", index)]
                rows.append(stage_line(tier, h, f"X relocation {index + 1}", len(required), steps))
            conn = [r["conn"] for r in members if r["conn"]]
            c = Counter("ok" if x["ok"] else "cap" if "found no joint-space route" in (x["reason"] or "")
                        else "start" if "start configuration" in (x["reason"] or "") else "exec" for x in conn)
            rows.append({"tier": SHORT[tier], "h_cm": h, "stage": "X connector", "required": len(members),
                         "attempted": len(conn), "censored": len(members) - len(conn), "ok": c["ok"],
                         "all_grasps_rejected": 0, "grasp_failed": 0, "not_verified": c["exec"],
                         "rrt_cap": c["cap"], "start_in_collision": c["start"],
                         "fail_pct_of_attempted": pct(len(conn) - c["ok"], len(conn))})
            steps = [s for r in members for s in r["steps"] if s["p"] == "y"]
            rows.append(stage_line(tier, h, "Y target", len(members), steps))
    for row in rows:
        failed = sum(row[k] for k in ("all_grasps_rejected", "grasp_failed", "not_verified", "rrt_cap",
                                      "start_in_collision"))
        if row["required"] != row["attempted"] + row["censored"] or row["attempted"] != row["ok"] + failed:
            raise ValueError(f"Stage does not reconcile: {row}")
    return rows


def stage_line(tier, h, stage, required, steps):
    c = Counter("ok" if s["ok"] else "rejected" if s["gid"] is None else
                "grasp" if s["status"].startswith("GRASP_FAILED") else "exec" for s in steps)
    if any(s["gid"] is None and len(s["r"]) != N_GRASPS for s in steps):
        raise ValueError("A rejected query did not try all 32 grasps")
    return {"tier": SHORT[tier], "h_cm": h, "stage": stage, "required": required, "attempted": len(steps),
            "censored": required - len(steps), "ok": c["ok"], "all_grasps_rejected": c["rejected"],
            "grasp_failed": c["grasp"], "not_verified": c["exec"], "rrt_cap": 0, "start_in_collision": 0,
            "fail_pct_of_attempted": pct(len(steps) - c["ok"], len(steps))}


def later_actions(data, pairs=((-12.5, 12.5), (-12.5, 0.0), (0.0, 12.5), (-7.5, -5.0))):
    """Relocations 2-3 and the connector, only where both heights reached them with equal grasp histories."""
    rows = []
    for tier in (A1, A0):
        for low, high in pairs:
            for stage in ("X relocation 2", "X relocation 3", "X connector"):
                required = both = 0
                c = Counter()
                for hs in data.scenes(tier):
                    index = hs[low]["L"] if stage == "X connector" else int(stage[-1]) - 1
                    if hs[low]["L"] == 0 or (stage != "X connector" and hs[low]["L"] <= index):
                        continue
                    required += 1
                    results = []
                    for r in (hs[low], hs[high]):
                        if stage == "X connector":
                            results.append(None if r["conn"] is None else bool(r["conn"]["ok"]))
                        else:
                            a = action(r, "x", index)
                            results.append(None if a is None else a[0])
                    if None in results:
                        continue
                    both += 1
                    history = [[s["gid"] for s in r["steps"] if s["p"] == "x" and s["i"] < index]
                               for r in (hs[low], hs[high])]
                    if history[0] == history[1]:
                        c[tuple(results)] += 1
                rows.append({"tier": SHORT[tier], "low_h": low, "high_h": high, "stage": stage, "required": required,
                             "reached_at_both": both, "prefix_matched": sum(c.values()), "both_ok": c[True, True],
                             "only_low": c[True, False], "only_high": c[False, True], "neither": c[False, False]})
    return rows


def reason_table(data):
    """Recorded (first-branch) reasons of rejected grasps, by height, start type and query result."""
    c, queries = Counter(), Counter()
    for tier in TIERS:
        for hs in data.scenes(tier):
            for h, row in hs.items():
                for s in row["steps"]:
                    group = (SHORT[tier], h, "at ready" if starts_at_ready(s) else "chained",
                             "failed" if s["gid"] is None else "planned")
                    queries[group] += 1
                    for kind, names, _, _ in s["r"].values():
                        if kind != "FEASIBLE":
                            c[(*group, kind, structure(names) if kind == "HIT_STRUCTURE" else "")] += 1
    totals = Counter()
    for key, n in c.items():
        totals[key[:4]] += n
    for group, n in queries.items():
        if group[3] == "failed" and totals[group] != N_GRASPS * n:
            raise ValueError("Failed queries do not account for 32 reasons each")
    return [{"tier": t, "h_cm": h, "start": st, "query": q, "kind": k, "structure": s, "grasps": n,
             "of_rejected_grasps": totals[t, h, st, q], "queries": queries[t, h, st, q]}
            for (t, h, st, q, k, s), n in sorted(c.items())]


def merged_table(data):
    """The merged 'out of reach (or hit structure)' reason and the planner-only ceiling, by height."""
    rows = []
    for tier in TIERS:
        for h in HEIGHTS:
            c = Counter()
            for hs in data.scenes(tier):
                for s in hs[h]["steps"]:
                    q = "failed" if s["gid"] is None else "planned"
                    c[q] += 1
                    kinds = [(int(g), k, names) for g, (k, names, _, _) in s["r"].items() if k != "FEASIBLE"]
                    merged = [g for g, k, _ in kinds if k == "NO_IK_CANDIDATE"]
                    slab = sum("arm_ceiling" in names for _, _, names in kinds)
                    c[q, "rejected"] += len(kinds)
                    c[q, "merged"] += len(merged)
                    c[q, "merged_mid"] += sum(g < N_AZIMUTHS for g in merged)
                    c[q, "slab"] += slab
                    c[q, "slab_queries"] += slab > 0
                    c[q, "all_merged"] += len(merged) == N_GRASPS
                    c[q, "half_merged"] += len(merged) >= N_GRASPS / 2
            for q in ("failed", "planned"):
                rows.append({"tier": SHORT[tier], "h_cm": h, "query": q, "queries": c[q],
                             "rejected_grasps": c[q, "rejected"], "merged": c[q, "merged"],
                             "merged_pct": pct(c[q, "merged"], c[q, "rejected"]),
                             "merged_mid_height": c[q, "merged_mid"],
                             "merged_near_top": c[q, "merged"] - c[q, "merged_mid"],
                             "queries_all_32_merged": c[q, "all_merged"], "queries_half_merged": c[q, "half_merged"],
                             "slab_grasps": c[q, "slab"], "slab_pct": pct(c[q, "slab"], c[q, "rejected"]),
                             "queries_naming_slab": c[q, "slab_queries"],
                             "queries_naming_slab_pct": pct(c[q, "slab_queries"], c[q])})
    return rows


def first_grasp_table(data):
    """Grasp 0 is tried in every query, so its reasons are free of first-success censoring."""
    rows = []
    for tier in (A1, A0):
        for stage in ("First action", "Y target"):
            for h in HEIGHTS:
                c = Counter()
                for hs in data.scenes(tier):
                    r = hs[h]
                    s = next(s for s in r["steps"] if (s["p"], s["i"]) == (
                        ("x", 0) if stage == "First action" and r["L"] else ("y", 0)))
                    kind, names = s["r"]["0"][:2]
                    c["HIT arm_ceiling" if "arm_ceiling" in names else
                      "HIT other structure" if kind == "HIT_STRUCTURE" else kind] += 1
                total = sum(c.values())
                shown = ("FEASIBLE", "NO_IK_CANDIDATE", "HIT arm_ceiling", "HIT other structure", "HIT_SELF",
                         "HIT_OBJECT", "CHAIN_REACH", "CHAIN_JUMP")
                overlap = c["OVERLAP_START"] + c["OVERLAP_GOAL"]
                rows.append({"tier": SHORT[tier], "stage": stage, "h_cm": h, "n": total, **{k: c[k] for k in shown},
                             "OVERLAP": overlap, "other": total - overlap - sum(c[k] for k in shown)})
    return rows


def branch_table(data):
    """Where the 'out of reach at the ready pose' rule stopped a grasp's remaining IK branches."""
    rows = []
    for tier in TIERS:
        for h in HEIGHTS:
            c = Counter()
            for hs in data.scenes(tier):
                for s in hs[h]["steps"]:
                    start = "ready" if starts_at_ready(s) else "chained"
                    kinds = Counter(v[0] for v in s["r"].values())
                    failed = s["gid"] is None
                    c[start, "queries"] += 1
                    c[start, "failed"] += failed
                    if failed:
                        c[start, "reach"] += kinds["CHAIN_REACH"]
                        c[start, "reach_queries"] += kinds["CHAIN_REACH"] > 0
                        c[start, "cap"] += kinds["FREE_RRT_CAP"] + kinds["CARRY_RRT_CAP"]
                        c[start, "cap_queries"] += kinds["FREE_RRT_CAP"] + kinds["CARRY_RRT_CAP"] > 0
                        c[start, "free_cap"] += kinds["FREE_RRT_CAP"]
                        hidden = sum(kinds[k] for k in ("HIT_STRUCTURE", "HIT_SELF", "HIT_OBJECT", "CHAIN_JUMP",
                                                        "FREE_RRT_CAP", "FREE_START_HIT", "FREE_GOAL_HIT"))
                        c[start, "hidden"] += hidden
            for start in ("ready", "chained"):
                rows.append({"tier": SHORT[tier], "h_cm": h, "start": start, "queries": c[start, "queries"],
                             "failed_queries": c[start, "failed"], "grasps_in_failed": N_GRASPS * c[start, "failed"],
                             "first_branch_chain_reach": c[start, "reach"],
                             "failed_queries_with_chain_reach": c[start, "reach_queries"],
                             "later_branches_unlogged": c[start, "hidden"], "rrt_cap_grasps": c[start, "cap"],
                             "of_which_free_move": c[start, "free_cap"], "failed_queries_with_rrt_cap": c[start, "cap_queries"]})
    return rows


def timing_table(data):
    rows = []
    for tier in (A1, A0):
        for h in HEIGHTS:
            groups = defaultdict(list)
            for hs in data.scenes(tier):
                r = hs[h]
                groups["row", r["out"], "cpu_s"].append(r["cpu"])
                groups["row", r["out"], "wall_s"].append(r["wall"])
                y = next(s for s in r["steps"] if s["p"] == "y")
                groups["Y phase", "ok" if y["ok"] else "failed", "wall_s"].append(r["y_wall"])
                if r["L"]:
                    groups["X phase", "ok" if r["x"] else "failed", "wall_s"].append(r["x_wall"])
                for s in r["steps"]:
                    groups[stage_of(s), "ok" if s["ok"] else "failed", "tried_grasps"].append(len(s["r"]))
            for (stage, outcome, quantity), values in sorted(groups.items()):
                rows.append({"tier": SHORT[tier], "h_cm": h, "stage": stage, "outcome": outcome, "quantity": quantity,
                             "n": len(values), "mean": round(float(np.mean(values)), 2),
                             "median": round(float(np.median(values)), 2), "max": round(max(values), 2),
                             "sum": round(float(np.sum(values)), 1)})
    return rows


def part_class(name):
    if name.endswith(("pad_1", "pad_2")):
        return "finger pad"
    if re.match(r"(?:o\d+|t0)(?:_|$)", name):
        return "object"
    return "other hand/arm geom" if name.startswith("geom:") else name


def contact_table(data):
    """Executed-contact pairs by type; `rows` counts scene rows, so one row may appear in several lines."""
    rows = []
    for tier in (A1, A0):
        for h in HEIGHTS:
            depths, members, executed = defaultdict(list), defaultdict(set), 0
            verified = 0
            for number, hs in enumerate(data.scenes(tier)):
                r = hs[h]
                is_verified = ENDPOINTS["VERIFIED"](r)
                verified += is_verified
                executed += bool(r["ev"])
                for e in r["ev"]:
                    where = "connector" if e["op"] == "connector" else "X relocation" if e["p"] == "x" else "Y target"
                    for group, a, b, depth in e["pairs"]:
                        a, b = sorted((part_class(a), part_class(b)))
                        for scope in ("all executed",) + (("VERIFIED",) if is_verified else ()):
                            for place in (where, "any"):
                                depths[scope, place, group, f"{a} / {b}"].append(depth)
                                members[scope, place, group, f"{a} / {b}"].add(number)
            for key in sorted(depths):
                scope, place, group, pair = key
                rows.append({"tier": SHORT[tier], "h_cm": h, "scope": scope, "where": place, "group": group, "pair": pair,
                             "rows": len(members[key]), "of_rows": verified if scope == "VERIFIED" else executed,
                             "median_mm": round(float(np.median(depths[key])), 3), "max_mm": round(max(depths[key]), 3)})
    return rows


def truncation_table(data):
    c = Counter()
    for tier in TIERS:
        for hs in data.scenes(tier):
            for row in hs.values():
                for s in row["steps"]:
                    for kind, _, length, short in s["r"].values():
                        c[kind] += 1
                        c[kind, "long"] += length > 90
                        c[kind, "changed"] += short != kind
    return [{"kind": k, "reasons": c[k], "longer_than_90": c[k, "long"], "class_changed_if_truncated": c[k, "changed"]}
            for k in ("FEASIBLE",) + KINDS if c[k]]


def ik_tables(data, ik_slim):
    """IK pass (u = 0): outcome flips, first-query grasp fates under the larger budget, code parity."""
    flips, fates, parity = Counter(), Counter(), []
    for new in read(ik_slim):
        old = data.by[new["tier"]][new["s"]][new["h"]]
        if old["key"] != new["ref"]:
            raise ValueError("IK row does not point at its main row")
        if new["variant"] == "ik7_repro":
            parity.append((new["digest"] == old["digest"], new["h"], new["L"], new["out"]))
            continue
        tier = SHORT[new["tier"]]
        flips[tier, new["h"], new["variant"], old["out"], new["out"]] += 1
        if new["variant"] != "ikB4":
            continue
        for before in old["steps"]:
            if before["gid"] is not None or not starts_at_ready(before):
                continue
            after = next(s for s in new["steps"] if (s["p"], s["i"]) == (before["p"], before["i"]))
            fates[tier, new["h"], "queries"] += 1
            fates[tier, new["h"], "queries_now_planned"] += after["gid"] is not None
            for g, value in after["r"].items():
                first = before["r"][g][0]
                if first in ("NO_IK_CANDIDATE", "CHAIN_REACH"):
                    fates[tier, new["h"], first] += 1
                    fates[tier, new["h"], first, "same"] += value[0] == first
                    fates[tier, new["h"], first, "feasible"] += value[0] == "FEASIBLE"
    flip_rows = [{"tier": t, "h_cm": h, "variant": v, "main_outcome": a, "ik_outcome": b, "rows": n}
                 for (t, h, v, a, b), n in sorted(flips.items())]
    fate_rows = []
    for tier, h in sorted({k[:2] for k in fates}):
        line = {"tier": tier, "h_cm": h, "failed_at_ready_queries": fates[tier, h, "queries"],
                "now_planned": fates[tier, h, "queries_now_planned"]}
        for kind, name in (("NO_IK_CANDIDATE", "merged"), ("CHAIN_REACH", "chain_reach")):
            line.update({f"{name}_retried": fates[tier, h, kind], f"{name}_same_reason": fates[tier, h, kind, "same"],
                         f"{name}_now_feasible": fates[tier, h, kind, "feasible"]})
        fate_rows.append(line)
    c = Counter((h, L, out, same) for same, h, L, out in parity)
    parity_rows = [{"h_cm": h, "L": L, "outcome": out, "identical_record": same, "rows": n}
                   for (h, L, out, same), n in sorted(c.items())]
    return flip_rows, fate_rows, parity_rows


def tables(args):
    data = Data(args.slim, args.scenes, args.decisions, args.manifest)
    counts = counts_table(data)
    reference = reference_table(counts)
    if not all(r["match"] for r in reference):
        raise SystemExit(f"Reference counts differ: {reference}")
    lost, fates = lost_tables(data)
    flips, retried, parity = ik_tables(data, args.ik_slim)
    result = {
        "counts": counts, "reference": reference, "repeats": repeats_table(data), "paired": paired_table(data),
        "rates": rates_table(data), "adjacent": adjacent_table(data), "step_outcomes": outcome_transitions(data),
        "lost_stages": lost, "lost_grasps": fates, "grasp_fates": grasp_fates(data), "stages": stage_table(data),
        "later_actions": later_actions(data), "reasons": reason_table(data), "merged": merged_table(data),
        "first_grasp": first_grasp_table(data), "branches": branch_table(data), "timing": timing_table(data),
        "contacts": contact_table(data), "truncation": truncation_table(data), "ik_flips": flips,
        "lost_summary": lost_summary(fates), "ik_grasp_fates": retried, "ik_parity": parity,
    }
    for name, rows in result.items():
        write(args.out, name, rows)
    print(f"{len(result)} tables written")


# ------------------------------------------------------------------------------ report blocks


def load(folder, name):
    with (Path(folder) / f"{name}.csv").open(newline="") as handle:
        return list(csv.DictReader(handle))


def grid(header, rows, left=1):
    align = ["---"] * left + ["---:"] * (len(header) - left)
    return ["| " + " | ".join(header) + " |", "| " + " | ".join(align) + " |"] + [
        "| " + " | ".join(map(str, row)) + " |" for row in rows]


def height(value):
    return f"{float(value):+g}" if float(value) else "0"


def columns(rows, names, header=None, left=1):
    return grid(header or names, [[height(r[n]) if n in ("h_cm", "low_h", "high_h", "from_h", "to_h") else r[n]
                                   for n in names] for r in rows], left)


HELD = ("A1", "A0")
OUTCOME_NAMES = {CF: "CF", VC: "with contact", "X_FAIL": "X_FAIL", "Y_FAIL": "Y_FAIL"}


def paired_block(folder, tiers, lengths, subsets, endpoints):
    index = {(r["tier"], r["L"], r["subset"], r["endpoint"], float(r["magnitude_cm"])): r for r in load(folder, "paired")}
    out = []
    for tier in tiers:
        for length in lengths:
            for subset in subsets:
                for endpoint in endpoints:
                    cells = [index.get((tier, length, subset, endpoint, m)) for m in MAGNITUDES]
                    if None in cells:
                        continue
                    name = [tier, "≥1" if length == "1+" else length] + ([subset] if len(subsets) > 1 else [])
                    out.append(name + [endpoint, cells[0]["n"]] + [
                        f"{c['both']}/{c['only_lower']}/{c['only_higher']}/{c['neither']}; "
                        f"{float(c['diff_pp']):+.1f} [{c['ci_low']}, {c['ci_high']}]" for c in cells])
    head = ["Tier", "L"] + (["Subset"] if len(subsets) > 1 else []) + ["Endpoint", "n"]
    return grid(head + [f"±{m:g} cm" for m in MAGNITUDES], out, len(head) - 1)


def block_provenance(d):
    rows = [[r["item"], f"`{r['sha256']}`", "yes" if r["match"] == "True" else "NO"] for r in load(d, "provenance")]
    return grid(["Item", "SHA-256 found", "Matches the pinned value"], rows, 2)


def block_snapshots(d):
    rows = []
    for r in load(d, "snapshots"):
        missing, extra = r["missing"].split(), r["extra"].split()
        rows.append([f"`{r['snapshot']}`", r["same"], len(r["different"].split()),
                     f"{len(missing)}" + (f" (all under `{missing[0].split('/')[0]}/`)" if missing else ""),
                     f"{len(extra)}" + (" (all `.pyc` caches)" if extra and all(e.endswith(".pyc") for e in extra) else ""),
                     f"`{r['code_sha256'][:16]}…`", "yes" if r["match"] == "True" else "NO"])
    return grid(["Launch snapshot", "Files equal to git", "Different", "Missing", "Extra", "Package hash", "Equals the logged `code_sha256`"], rows)


def block_starts(d):
    return columns(load(d, "starts"), ["start_of", "witnesses", "min_dev_rad", "max_dev_rad", "at_ready"],
                   ["Query start", "Records", "Min deviation from q_ready (rad)", "Max deviation (rad)", "Below 1e-6 (`at_ready`)"])


def block_counts(d):
    rows = [r for r in load(d, "counts") if r["tier"] in HELD and r["subset"] == "all"]
    return columns(rows, ["tier", "h_cm", "executed", "cf", "contact", "verified", "x_fail", "y_fail", "cf_pct_exec",
                          "ver_pct_exec", "scenes", "cf_pct_all", "ver_pct_all"],
                   ["Tier", "h (cm)", "Executed", "CF", "With contact", "VERIFIED", "X_FAIL", "Y_FAIL", "CF % exec.",
                    "VER % exec.", "All scenes", "CF % all", "VER % all"])


def block_other_tiers(d):
    rows = [r for r in load(d, "counts") if r["tier"] not in HELD]
    return columns(rows, ["tier", "h_cm", "scenes", "executed", "cf", "verified", "cf_pct_exec", "ver_pct_exec"],
                   ["Tier", "h (cm)", "Scenes", "Executed", "CF", "VERIFIED", "CF % exec.", "VER % exec."])


def block_subsets(d):
    rows = [r for r in load(d, "counts") if r["tier"] in HELD and float(r["h_cm"]) in (-12.5, 0., 12.5)]
    return columns(rows, ["tier", "subset", "h_cm", "scenes", "executed", "cf", "verified", "cf_pct_exec", "ver_pct_exec"],
                   ["Tier", "Subset", "h (cm)", "Scenes", "Executed", "CF", "VERIFIED", "CF % exec.", "VER % exec."], 2)


def block_repeats(d):
    return columns(load(d, "repeats"), ["key", "population", "scope", "scenes", "distinct", "repeated_groups", "scenes_in_groups", "largest"],
                   ["Key", "Scenes counted", "Scope", "Scenes", "Distinct layouts", "Repeated groups", "Scenes in them", "Largest"], 3)


def block_adjacent(d):
    rows = [r for r in load(d, "adjacent") if r["tier"] in HELD and float(r["from_h"]) == -5]
    return columns(rows, ["tier", "L", "measure", "n", "yes_yes", "yes_no", "no_yes", "no_no", "net"],
                   ["Tier", "L", "Measure", "n", "Yes at both", "Lost at −7.5", "Gained at −7.5", "No at both", "Net"], 3)


def block_steps(d):
    rows = [r for r in load(d, "adjacent") if r["tier"] in HELD and r["L"] == "all" and r["measure"] in ("CF", "VERIFIED", "First action", "Y")]
    index = {(r["tier"], r["measure"], float(r["from_h"])): r for r in rows}
    out = [[t, m] + [f"−{r['yes_no']}/+{r['no_yes']} ({int(r['net']):+d})" for h in HEIGHTS[:0:-1] for r in [index[t, m, h]]]
           for t in HELD for m in ("CF", "VERIFIED", "First action", "Y")]
    return grid(["Tier", "Measure"] + [f"{height(a)}→{height(b)}" for a, b in zip(HEIGHTS[:0:-1], HEIGHTS[-2::-1])], out, 2)


def block_step_outcomes(d):
    rows = [r for r in load(d, "step_outcomes") if r["tier"] in HELD]
    return grid(["Tier", "Outcome at −5", *(f"{n} at −7.5" for n in OUTCOME_NAMES.values()), "Total"],
                [[r["tier"], OUTCOME_NAMES[r["outcome_from"]], *(r[k] for k in OUTCOME_NAMES), r["total"]] for r in rows], 2)


def block_lost_stages(d):
    return columns(load(d, "lost_stages"), ["tier", "L", "failed_stages", "scenes"], ["Tier", "L", "Stages that fail at −7.5", "Lost scenes"], 3)


def block_lost_summary(d):
    names = ["tier", "failed_stage", "failed_queries", "same_start", "same_grasp_history", "different_history",
             "old_grasp_hits_slab", "old_grasp_no_ik_candidate", "old_grasp_other", "failed_in_execution"]
    return columns(load(d, "lost_summary"), names, ["Tier", "Failed stage", "Failed queries", "Identical start", "Same grasp history",
                   "Different history", "Old grasp now: `arm_ceiling`", "Old grasp now: no IK candidate", "Old grasp now: other reason",
                   "Planned, failed in execution"], 2)


def block_fates(d):
    totals, planned = defaultdict(Counter), {}
    for r in load(d, "grasp_fates"):
        key = (r["tier"], r["stage"], r["from_h"], r["to_h"])
        planned[key] = r["planned_at_from"]
        fate, n = r["fate"], int(r["n"])
        head, _, reason = fate.partition(": ")
        if head in ("accepted again", "not tried"):
            totals[key][head] += n
        else:
            totals[key][head] += n
            kind = "slab" if "arm_ceiling" in reason else "board" if reason.startswith("HIT ") else \
                "merged" if reason == "NO_IK_CANDIDATE" else "rest"
            totals[key][head, kind] += n
    rows = []
    for (tier, stage, a, b), c in totals.items():
        def split(head):
            return f"{c[head]} ({c[head, 'slab']}/{c[head, 'board']}/{c[head, 'merged']}/{c[head, 'rest']})"
        rows.append([tier, stage, f"{height(a)}→{height(b)}", planned[tier, stage, a, b], c["accepted again"], c["not tried"],
                     split("other grasp accepted"), split("query failed")])
    return grid(["Tier", "Query", "Heights", "Planned at the first height", "Same grasp accepted", "Earlier grasp accepted",
                 "Rejected, another accepted (slab/other structure/no IK candidate/rest)", "Rejected, query failed (same split)"], rows, 3)


def block_stages(d):
    rows = [r for r in load(d, "stages") if r["tier"] in HELD and float(r["h_cm"]) in (-12.5, -7.5, -5., 0., 7.5, 12.5)]
    return columns(rows, ["tier", "h_cm", "stage", "required", "attempted", "censored", "ok", "all_grasps_rejected", "grasp_failed",
                          "not_verified", "rrt_cap", "start_in_collision", "fail_pct_of_attempted"],
                   ["Tier", "h (cm)", "Stage", "Required", "Attempted", "Censored", "OK", "All 32 grasps rejected", "Grasp slipped",
                    "Executed, not verified", "RRT cap", "Start in collision", "Fail % of attempted"], 3)


def block_later(d):
    return columns(load(d, "later_actions"), ["tier", "low_h", "high_h", "stage", "required", "reached_at_both", "prefix_matched",
                                              "both_ok", "only_low", "only_high", "neither"],
                   ["Tier", "Lower h", "Higher h", "Stage", "Required", "Reached at both", "Prefix matched", "Both OK", "Only lower",
                    "Only higher", "Neither"], 4)


def block_merged(d):
    rows = {(r["tier"], r["h_cm"], r["query"]): r for r in load(d, "merged") if r["tier"] in HELD}
    out = []
    for (tier, h, query), r in rows.items():
        if query == "failed":
            p = rows[tier, h, "planned"]
            out.append([tier, height(h), r["queries"], r["rejected_grasps"], f"{r['merged']} ({r['merged_pct']}%)", r["queries_all_32_merged"],
                        f"{r['slab_grasps']} ({r['slab_pct']}%)", f"{r['queries_naming_slab']} ({r['queries_naming_slab_pct']}%)",
                        p["queries"], p["rejected_grasps"], f"{p['merged']} ({p['merged_pct']}%)",
                        f"{p['queries_naming_slab']} ({p['queries_naming_slab_pct']}%)"])
    return grid(["Tier", "h (cm)", "Failed queries", "Grasps in them", "Merged reason", "Queries with all 32 merged", "Grasps naming the slab",
                 "Failed queries naming the slab", "Planned queries", "Rejected grasps in them", "Merged reason", "Planned queries naming the slab"], out, 2)


def block_first_grasp(d):
    rows = [r for r in load(d, "first_grasp") if r["stage"] == "Y target"]
    return columns(rows, ["tier", "h_cm", "n", "FEASIBLE", "NO_IK_CANDIDATE", "HIT arm_ceiling", "HIT other structure", "HIT_SELF",
                          "HIT_OBJECT", "CHAIN_REACH", "CHAIN_JUMP", "OVERLAP", "other"],
                   ["Tier", "h (cm)", "Queries", "Feasible", "No IK candidate", "`arm_ceiling`", "Other structure", "Self", "Object",
                    "Chain out of reach", "IK jump", "Hand overlap", "Other"], 2)


def block_branches(d):
    rows = [r for r in load(d, "branches") if r["tier"] in HELD and float(r["h_cm"]) in (-12.5, -7.5, -5., 0., 5., 7.5, 12.5)]
    return columns(rows, ["tier", "h_cm", "start", "queries", "failed_queries", "grasps_in_failed", "first_branch_chain_reach",
                          "failed_queries_with_chain_reach", "later_branches_unlogged", "rrt_cap_grasps", "failed_queries_with_rrt_cap"],
                   ["Tier", "h (cm)", "Start", "Queries", "Failed", "Grasps in failed", "First branch out of reach on the path",
                    "Failed queries with one", "Later branches' reasons not logged", "Grasps at an RRT cap", "Failed queries with one"], 3)


def block_timing(d):
    index = {(r["tier"], r["h_cm"], r["stage"], r["outcome"], r["quantity"]): r for r in load(d, "timing")}
    rows = []
    wanted = [("row", o, "cpu_s") for o in OUTCOME_NAMES] + [
        (p, o, "wall_s") for p in ("X phase", "Y phase") for o in ("ok", "failed")] + [
        (p, o, "tried_grasps") for p in ("X relocation 1", "X relocation 2", "X relocation 3", "Y target") for o in ("ok", "failed")]
    for stage, outcome, quantity in wanted:
        cells = [index.get(("A1", str(h), stage, outcome, quantity)) for h in (-12.5, -7.5, -5., 0., 12.5)]
        rows.append([stage, OUTCOME_NAMES.get(outcome, outcome), quantity] + [
            f"{c['median']} / {c['mean']} / {c['max']} (n={c['n']})" if c else "–" for c in cells])
    return grid(["Stage", "Outcome", "Quantity (median / mean / max)", "−12.5", "−7.5", "−5", "0", "+12.5"], rows, 3)


def block_contacts(d):
    rows = [r for r in load(d, "contacts") if r["scope"] == "VERIFIED" and r["where"] == "any"]
    return columns(rows, ["tier", "h_cm", "group", "pair", "rows", "of_rows", "median_mm", "max_mm"],
                   ["Tier", "h (cm)", "Group", "Pair", "VERIFIED rows with it", "VERIFIED rows", "Median depth (mm)", "Max depth (mm)"], 4)


def block_truncation(d):
    return columns(load(d, "truncation"), ["kind", "reasons", "longer_than_90", "class_changed_if_truncated"],
                   ["Reason kind (all tiers, 11 heights)", "Logged reasons", "Longer than 90 characters", "Class lost by truncation"])


def block_ik(d):
    c = Counter()
    for r in load(d, "ik_flips"):
        key, verified = (r["tier"], r["h_cm"], r["variant"]), r["ik_outcome"] in (CF, VC)
        c[key] += int(r["rows"])
        c[(*key, "verified")] += int(r["rows"]) * verified
        c[(*key, "cf")] += int(r["rows"]) * (r["ik_outcome"] == CF)
    fates = {(r["tier"], r["h_cm"]): r for r in load(d, "ik_grasp_fates")}
    rows = []
    for tier in HELD:
        for h in ("-12.5", "-10.0", "-7.5"):
            b, s, f = (tier, h, "ikB4"), (tier, h, "ik11"), fates[tier, h]
            rows.append([tier, height(h), c[b], f"{c[(*b, 'verified')]} ({c[(*b, 'cf')]} CF)", c[s], c[s] - c[(*s, "verified")],
                         f"{f['now_planned']}/{f['failed_at_ready_queries']}", f"{f['merged_same_reason']}/{f['merged_retried']}",
                         f["merged_now_feasible"], f"{f['chain_reach_same_reason']}/{f['chain_reach_retried']}"])
    return grid(["Tier", "h (cm)", "Failed rows re-run with ikB4", "Now VERIFIED", "VERIFIED rows re-run with IK seed 11", "Now failed",
                 "First/target queries now planned", "Merged grasps still merged", "Merged grasps now feasible", "Path out-of-reach grasps unchanged"], rows, 2)


def block_parity(d):
    rows = load(d, "ik_parity")
    same = sum(int(r["rows"]) for r in rows if r["identical_record"] == "True")
    by_l = Counter()
    for r in rows:
        by_l[r["L"]] += int(r["rows"])
    return [f"- Default-IK rows re-run with `4c191e6`: {same} of {sum(by_l.values())} have an identical `xy` record "
            f"(timing, label and the added `ik` field excluded). By length: " + ", ".join(f"L{k} {v}" for k, v in sorted(by_l.items())) + "."
            f" Heights covered: {', '.join(height(h) for h in sorted({float(r['h_cm']) for r in rows}))} cm."]


BLOCKS = {
    "provenance": block_provenance, "snapshots": block_snapshots, "parity": block_parity, "starts": block_starts,
    "counts": block_counts, "other_tiers": block_other_tiers, "subsets": block_subsets, "repeats": block_repeats,
    "paired": lambda d: paired_block(d, HELD, ("all", "0", "1", "2", "3"), ("all",), ("CF", "VERIFIED")),
    "paired_other": lambda d: paired_block(d, [SHORT[t] for t in TIERS[2:]], ("all",), ("all",), ("CF", "VERIFIED")),
    "paired_subsets": lambda d: paired_block(d, HELD, ("all",), ("cell-clean", "one-per-layout"), ("CF", "VERIFIED")),
    "alone": lambda d: paired_block(d, HELD, ("all", "1+"), ("all",), ("X", "Y", "Y contact-free", "First action", "First action contact-free")),
    "y_by_length": lambda d: paired_block(d, HELD, ("1", "2", "3"), ("all",), ("Y", "Y contact-free")),
    "steps": block_steps, "adjacent": block_adjacent, "step_outcomes": block_step_outcomes, "lost_stages": block_lost_stages,
    "lost_summary": block_lost_summary, "fates": block_fates, "stages": block_stages, "later": block_later, "merged": block_merged,
    "first_grasp": block_first_grasp, "branches": block_branches, "timing": block_timing, "contacts": block_contacts,
    "truncation": block_truncation, "ik": block_ik,
}
MARKED = re.compile(r"<!-- BEGIN:(\w+) -->\n(.*?)<!-- END:\1 -->", re.S)


def render(folder, text):
    """Replace every marked block of the report by the block generated from the tables."""
    return MARKED.sub(lambda m: f"<!-- BEGIN:{m[1]} -->\n" + "\n".join(BLOCKS[m[1]](folder)) + f"\n<!-- END:{m[1]} -->", text)


def check(folder, text):
    """Names of report blocks that are missing or differ from the tables."""
    found = {m[1] for m in MARKED.finditer(text)}
    fresh = {m[1]: m[2] for m in MARKED.finditer(render(folder, text))}
    return sorted(set(BLOCKS) - found) + sorted(m[1] for m in MARKED.finditer(text) if m[2] != fresh[m[1]])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)

    def command(name, *required):
        a = sp.add_parser(name)
        for option in required:
            a.add_argument(f"--{option}", required=True)
        return a

    command("extract", "runs", "out").add_argument("--ik", action="store_true")
    command("provenance", "base", "listings", "teacher", "out")
    command("starts", "slim", "store", "out")
    command("tables", "slim", "ik-slim", "scenes", "decisions", "manifest", "out")
    command("render", "tables", "report")
    command("check", "tables", "report")
    args = ap.parse_args(argv)
    if args.cmd == "extract":
        extract(args.runs, args.out, args.ik)
    elif args.cmd == "provenance":
        provenance(args.base, args.listings, args.teacher, args.out)
    elif args.cmd == "starts":
        starts(args.slim, args.store, args.out)
    elif args.cmd == "tables":
        tables(args)
    else:
        report = Path(args.report)
        if args.cmd == "render":
            report.write_text(render(args.tables, report.read_text()))
        problems = check(args.tables, report.read_text())
        print(f"{len(BLOCKS)} blocks, {len(problems)} missing or different: {problems}")
        return 1 if problems else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
