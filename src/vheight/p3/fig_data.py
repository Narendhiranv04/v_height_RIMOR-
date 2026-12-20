"""P3-V1 data layer: stream the sweep's runs.jsonl into compact rows, aggregate with explicit denominators.

No matplotlib, no MuJoCo.  Definitions (shared with the P3-E2 report):

* VERIFIED = VERIFIED_CONTACT_FREE ∪ VERIFIED_WITH_CONTACT.
* "decided" rows are REPAIR and NOOP decisions (ABSTAIN rows are not executed).  The success rate is
  VERIFIED / decided unless stated otherwise; ``rate(..., denominator="all")`` counts ABSTAIN as not VERIFIED.
* Wilson 95% intervals.  Tiers are never pooled: every statistic is keyed by tier.
* X_FAIL / Y_FAIL carry evidence class UNKNOWN in this sweep (non-exhaustive grasp sampler): a failure is not an
  infeasibility proof and is never styled as one.
"""

from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

VERIFIED = ("VERIFIED_CONTACT_FREE", "VERIFIED_WITH_CONTACT")
DECIDED = ("REPAIR", "NOOP")
STEPS = (-12.5, -10.0, -7.5, -5.0, -2.5, 0.0, 2.5, 5.0, 7.5, 10.0, 12.5)
HEIGHT = [(0.0, h) for h in STEPS]          # (u, h) cm, u = 0
LATERAL = [(u, 0.0) for u in STEPS]         # h = 0
NOMINAL = (0.0, 0.0)
TIERS = ("A0_SEALED_BENCH", "A1_HELDOUT_EVAL", "B_V34_TRAIN_VAL", "C_BEYOND_KMAX", "D_OTHER_UNSEEN",
         "D_UNLABELLED")
TIER_LABEL = {"A0_SEALED_BENCH": "A0 sealed bench (held-out)", "A1_HELDOUT_EVAL": "A1 held-out eval",
              "B_V34_TRAIN_VAL": "B V3.4 train/val (seen in training)", "C_BEYOND_KMAX": "C K4/K5 (outside design)",
              "D_OTHER_UNSEEN": "D other unseen", "D_UNLABELLED": "D′ unlabelled"}
TIER_SHORT = {"A0_SEALED_BENCH": "A0", "A1_HELDOUT_EVAL": "A1", "B_V34_TRAIN_VAL": "B", "C_BEYOND_KMAX": "C",
              "D_OTHER_UNSEEN": "D", "D_UNLABELLED": "D′"}
K_ORDER = ("0", "1", "2", "3", "NONE", "4", "5", "None")
OUT_OF_DESIGN_K = ("4", "5")

# Blocking reason classes (sweep.REASON_CLASSES) → coarse groups for failure attribution.
BLOCK_GROUP = {
    "arm_ceiling": "shelf board (ceiling/floor)", "floor_board": "shelf board (ceiling/floor)",
    "other_static": "shelf board (ceiling/floor)",
    "grasp_pose_unreachable": "out of reach (or structure)", "hover_unreachable": "out of reach (or structure)",
    "chain_out_of_reach": "out of reach (or structure)",
    "object_collision": "objects / neighbour", "neighbour_overlap": "objects / neighbour",
    "goal_occupied": "objects / neighbour",
    "self_collision": "other", "ik_branch_jump": "other", "no_sideways_route": "other", "rrt_no_route": "other",
    "other": "other",
}
GROUP_ORDER = ("shelf board (ceiling/floor)", "out of reach (or structure)", "objects / neighbour", "other")
FAIL_CLASSES = tuple(f"{p}: no grasp · {g}" for p in ("X", "Y") for g in GROUP_ORDER) + (
    "X: execution / connector", "Y: execution")
CATEGORY_ORDER = ("VERIFIED_CONTACT_FREE", "VERIFIED_WITH_CONTACT") + tuple(
    c for c in FAIL_CLASSES if c.startswith("X")) + tuple(c for c in FAIL_CLASSES if c.startswith("Y")) + (
    "ABSTAIN", "UNKNOWN", "INVALID_START")


def file_sha256(path):
    h = sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def dominant_group(blocked):
    """Group with the most rejected grasps in the failing query; ties broken by GROUP_ORDER."""
    totals = Counter()
    for cls, n in (blocked or {}).items():
        totals[BLOCK_GROUP.get(cls, "other")] += n
    if not totals:
        return "other"
    best = max(totals.values())
    return next(g for g in GROUP_ORDER if totals[g] == best)


def fail_class(row, grasps):
    """Failure category of an X_FAIL / Y_FAIL row (None otherwise)."""
    out = row["outcome"]
    if out not in ("X_FAIL", "Y_FAIL"):
        return None
    detail = row["x_fail"] if out == "X_FAIL" else row["y_fail"]
    phase = "X" if out == "X_FAIL" else "Y"
    if detail.get("reason") != "no feasible side grasp":
        return f"{phase}: execution / connector" if phase == "X" else "Y: execution"
    want = "x" if phase == "X" else "y"
    step = detail.get("step")
    query = next((g for g in grasps if g["phase"] == want and not g.get("ok")
                  and (want == "y" or str(g["step"]) == str(step))), None)
    return f"{phase}: no grasp · {dominant_group(query and query.get('blocked'))}"


def query_summary(g):
    if g is None:
        return None
    return {"feasible": g.get("feasible", 0), "tried": g.get("tried", 0), "az": g.get("azimuth"),
            "blocked": g.get("blocked") or {}, "ok": bool(g.get("ok"))}


def compact(row):
    """One compact record per sweep row (all fields used by F1–F9)."""
    grasps = row.get("grasps") or []
    target = next((g for g in grasps if g["phase"] == "y"), None)
    first = next((g for g in grasps if g["phase"] == "x" and str(g["step"]) == "0"), None)
    xstep = None
    if row["outcome"] == "X_FAIL":
        xstep = row["x_fail"].get("step")
        xstep = "connector" if row["x_fail"].get("phase") == "connector" else xstep
    return {
        "key": row["job_key"], "scene": row["scene_hash"], "tier": row["tier"], "split": row["split"],
        "K": str(row["K"]), "cat": row["category"], "nobj": row["n_objects"], "robust": bool(row["robust"]),
        "part": row["part"], "u": float(row["placement_cm"][0]), "h": float(row["placement_cm"][1]),
        "seed": row["seed"], "ik_seed": row["ik_seed"], "dec": row["decision"],
        "src": row.get("decision_source"), "L": len(row.get("seq") or []), "out": row["outcome"],
        "fcls": fail_class(row, grasps), "xstep": xstep, "xbit": row.get("x_bit"), "ybit": row.get("y_bit"),
        "v34": row.get("v34_outcome"), "cpu": row.get("cpu_s"), "wall": row.get("wall_s"),
        "tgt": query_summary(target), "rel0": query_summary(first),
        "az": [g["azimuth"] for g in grasps if g.get("azimuth") is not None and g.get("ok")],
        "nw": len((row.get("xy") or {}).get("x", {}).get("witnesses", []))
        + len((row.get("xy") or {}).get("y", {}).get("witnesses", [])),
    }


def extract(runs, out):
    """Stream runs.jsonl → compact.jsonl + extract_meta.json.  Returns the meta dict."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    n, commits, outcomes = 0, Counter(), Counter()
    tmp = out / "compact.jsonl.tmp"
    with Path(runs).open() as src, tmp.open("w") as dst:
        for line in src:
            if not line.strip():
                continue
            row = json.loads(line)
            commits[(row.get("provenance") or {}).get("git_commit")] += 1
            c = compact(row)
            outcomes[c["out"]] += 1
            dst.write(json.dumps(c, sort_keys=True) + "\n")
            n += 1
    tmp.replace(out / "compact.jsonl")
    meta = {"runs_sha256": file_sha256(runs), "rows": n, "sweep_git_commits": dict(commits),
            "outcomes": dict(outcomes), "compact_sha256": file_sha256(out / "compact.jsonl")}
    (out / "extract_meta.json").write_text(json.dumps(meta, indent=1, sort_keys=True) + "\n")
    return meta


def load_compact(directory):
    directory = Path(directory)
    with (directory / "compact.jsonl").open() as f:
        rows = [json.loads(l) for l in f if l.strip()]
    meta = json.loads((directory / "extract_meta.json").read_text())
    return rows, meta


# ------------------------------------------------------------------------------------------- statistics

def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    r = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** .5) / d
    return (max(0., c - r), min(1., c + r))


def is_verified(r):
    return r["out"] in VERIFIED


def rate(rows, denominator="decided"):
    """{'k', 'n', 'p', 'lo', 'hi'} for VERIFIED over decided (default) or all rows."""
    pool = [r for r in rows if denominator == "all" or r["dec"] in DECIDED]
    k = sum(map(is_verified, pool))
    n = len(pool)
    lo, hi = wilson(k, n)
    return {"k": k, "n": n, "p": k / n if n else float("nan"), "lo": lo, "hi": hi}


def part_a(rows):
    """Part A (seed 0, every scene, one row per scene × placement)."""
    return [r for r in rows if r["part"] == "A"]


def on_axis(r, axis):
    return (r["u"] == 0.0) if axis == "h" else (r["h"] == 0.0)


def axis_value(r, axis):
    return r["h"] if axis == "h" else r["u"]


def group(rows, *keys):
    out = defaultdict(list)
    for r in rows:
        out[tuple(f(r) if callable(f) else r[f] for f in keys)].append(r)
    return out


def axis_rates(rows, axis, by="tier", denominator="decided"):
    """{(by_value, axis_value): rate} along one axis (Part A rows)."""
    sel = [r for r in part_a(rows) if on_axis(r, axis)]
    return {k: rate(v, denominator) for k, v in group(sel, by, lambda r: axis_value(r, axis)).items()}


def category(r):
    if r["out"] in ("X_FAIL", "Y_FAIL"):
        return r["fcls"]
    return r["out"]


def scene_pattern(rows):
    """Part A: scene → {(u, h): verified bool} (decided scenes only)."""
    out = defaultdict(dict)
    for r in part_a(rows):
        if r["dec"] in DECIDED:
            out[r["scene"]][(r["u"], r["h"])] = is_verified(r)
    return out


def paired_flips(rows, tier=None):
    """Per placement: counts of (nominal V → not V) and (nominal not V → V), Part A, decided scenes."""
    tiers = {r["scene"]: r["tier"] for r in rows}
    pats = scene_pattern(rows)
    out = defaultdict(Counter)
    for scene, pat in pats.items():
        if tier and tiers[scene] != tier or NOMINAL not in pat:
            continue
        nom = pat[NOMINAL]
        for pl, v in pat.items():
            if pl == NOMINAL:
                continue
            out[pl]["n"] += 1
            out[pl]["s2f" if nom and not v else "f2s" if v and not nom else "same"] += 1
    return out


def differing_counts(rows):
    """Per scene: number of the 20 non-nominal placements whose VERIFIED status differs from nominal."""
    tiers = {r["scene"]: r["tier"] for r in rows}
    out = {}
    for scene, pat in scene_pattern(rows).items():
        if NOMINAL in pat and len(pat) == 21:
            out[scene] = (tiers[scene], pat[NOMINAL], sum(v != pat[NOMINAL] for pl, v in pat.items()
                                                          if pl != NOMINAL))
    return out


def seed_agreement(rows):
    """Robust subset: per placement, scenes with all three seeds present → counts of 3/3, 0/3, mixed."""
    by = defaultdict(dict)
    for r in rows:
        if r["robust"] and r["dec"] in DECIDED:
            by[(r["scene"], r["u"], r["h"])][r["seed"]] = is_verified(r)
    tiers = {r["scene"]: r["tier"] for r in rows}
    out = defaultdict(Counter)
    for (scene, u, h), seeds in by.items():
        if set(seeds) != {0, 1, 2}:
            continue
        k = sum(seeds.values())
        tag = "all3" if k == 3 else "none" if k == 0 else "mixed"
        out[(tiers[scene], u, h)][tag] += 1
        out[(tiers[scene], u, h)]["n"] += 1
    return out


def quantiles(values, qs=(0.25, 0.5, 0.75)):
    v = sorted(x for x in values if x is not None)
    if not v:
        return [float("nan")] * len(qs)
    out = []
    for q in qs:
        i = q * (len(v) - 1)
        lo = int(i)
        hi = min(lo + 1, len(v) - 1)
        out.append(v[lo] + (v[hi] - v[lo]) * (i - lo))
    return out


# ------------------------------------------------------------------------------------------- F10 selection

SELECTION_RULE = {
    "pool": "Part A (seed 0) rows of decided (REPAIR) scenes with decision length L >= 1; tiers searched in "
            "order A0 sealed, then A1 held-out; within a tier smallest L first, then smallest scene hash.",
    "height_failure": "VERIFIED_CONTACT_FREE at nominal (0, 0) and X_FAIL or Y_FAIL at (u, h) = (0, -12.5) cm.",
    "lateral_failure": "VERIFIED_CONTACT_FREE at nominal and X_FAIL or Y_FAIL at (+12.5, 0) cm; if no scene "
                       "qualifies, (-12.5, 0) cm.",
    "robust_success": "robust-subset scene VERIFIED (either assurance) at all 21 placements for all three seeds "
                      "(0, 1, 2) and VERIFIED_CONTACT_FREE at nominal and at (0, -12.5) for seed 0; largest L "
                      "first instead of smallest; shown at nominal and (0, -12.5).",
    "frames": "seed-0 rows; kinematic replay of stored witness waypoints (X phase from the initial cells, Y "
              "phase from the planned endpoint cells, as the evaluator resets them).",
    "declared": "rule fixed in code before any frame was rendered or inspected",
}


def select_examples(rows):
    """Deterministic F10 picks (see SELECTION_RULE).  Returns a list of dicts or raises if a kind is empty."""
    a = part_a(rows)
    by_scene = defaultdict(dict)
    meta = {}
    for r in a:
        by_scene[r["scene"]][(r["u"], r["h"])] = r
        meta[r["scene"]] = r
    seeds = defaultdict(lambda: defaultdict(dict))
    for r in rows:
        if r["robust"]:
            seeds[r["scene"]][(r["u"], r["h"])][r["seed"]] = r

    def ordered(longest=False):
        pool = [s for s, m in meta.items() if m["tier"] in TIERS[:2] and m["dec"] == "REPAIR" and m["L"] >= 1]
        return sorted(pool, key=lambda s: (TIERS.index(meta[s]["tier"]), -meta[s]["L"] if longest else meta[s]["L"], s))

    def fails(r):
        return r is not None and r["out"] in ("X_FAIL", "Y_FAIL")

    picks = []
    nominal_cf = [s for s in ordered() if by_scene[s].get(NOMINAL, {}).get("out") == "VERIFIED_CONTACT_FREE"]
    h = next((s for s in nominal_cf if fails(by_scene[s].get((0.0, -12.5)))), None)
    picks.append({"kind": "height_failure", "scene": h, "placements": [NOMINAL, (0.0, -12.5)]})
    lat = None
    for u in (12.5, -12.5):
        lat = next((s for s in nominal_cf if fails(by_scene[s].get((u, 0.0)))), None)
        if lat:
            picks.append({"kind": "lateral_failure", "scene": lat, "placements": [NOMINAL, (u, 0.0)]})
            break
    if not lat:
        picks.append({"kind": "lateral_failure", "scene": None, "placements": [NOMINAL, (12.5, 0.0)]})
    rob = None
    for s in ordered(longest=True):
        pat = seeds.get(s)
        if not pat or len(pat) != 21:
            continue
        if all(set(v) == {0, 1, 2} and all(is_verified(x) for x in v.values()) for v in pat.values()) and \
                by_scene[s][NOMINAL]["out"] == by_scene[s][(0.0, -12.5)]["out"] == "VERIFIED_CONTACT_FREE":
            rob = s
            break
    picks.append({"kind": "robust_success", "scene": rob, "placements": [NOMINAL, (0.0, -12.5)]})
    for p in picks:
        if p["scene"]:
            m = meta[p["scene"]]
            p.update(tier=m["tier"], K=m["K"], L=m["L"], nobj=m["nobj"],
                     outcomes={f"{u:+.1f}/{hh:+.1f}": by_scene[p["scene"]][(u, hh)]["out"]
                               for u, hh in p["placements"]},
                     keys={f"{u:+.1f}/{hh:+.1f}": by_scene[p["scene"]][(u, hh)]["key"]
                           for u, hh in p["placements"]})
    return picks


# ------------------------------------------------------------------------------------------- P3-E2 cross-check

def _csv(path):
    import csv
    with Path(path).open() as f:
        return list(csv.DictReader(f))


def crosscheck_e2(rows, tables):
    """Compare our aggregates with the P3-E2 tables (independent code path).  Returns
    {table: {"checked", "mismatches": [...]}}; a missing table is reported as absent, never as agreement."""
    tables = Path(tables)
    a = [r for r in part_a(rows) if r["dec"] in DECIDED]
    out = {}

    def check(name, recs, key, mine):
        if not (tables / name).is_file():
            out[name] = {"absent": True}
            return
        res = {"checked": 0, "mismatches": []}
        for rec in _csv(tables / name):
            if not recs(rec):
                continue
            k, theirs = key(rec)
            ours = mine(k)
            res["checked"] += 1
            if ours != theirs:
                res["mismatches"].append({"key": k, "theirs": theirs, "ours": ours})
        out[name] = res

    by_pl = group(a, "tier", "u", "h")
    check("success_curves.csv", lambda r: r["denominator"] == "non_abstain",
          lambda r: ((r["tier"], float(r["u_cm"]), float(r["h_cm"])), (int(r["n"]), int(r["verified"]))),
          lambda k: (len(by_pl.get(k, [])), sum(map(is_verified, by_pl.get(k, [])))))
    for col, name in (("K", "success_by_K.csv"), ("L", "success_by_L.csv")):
        by = group(a, "tier", col, "u", "h")
        cast = str if col == "K" else int
        check(name, lambda r: True,
              lambda r, col=col, cast=cast: ((r["tier"], cast(r[col]), float(r["u_cm"]), float(r["h_cm"])),
                                             (int(r["n"]), int(r["verified"]))),
              lambda k, by=by: (len(by.get(k, [])), sum(map(is_verified, by.get(k, [])))))
    flips = {}

    def flip(k):
        t, u, h = k
        if t not in flips:
            flips[t] = paired_flips(rows, t)
        c = flips[t][(u, h)]
        return (c["n"], c["s2f"], c["f2s"])
    check("paired_vs_nominal.csv", lambda r: (float(r["u_cm"]), float(r["h_cm"])) != NOMINAL,
          lambda r: ((r["tier"], float(r["u_cm"]), float(r["h_cm"])),
                     (int(r["n"]), int(r["success_to_fail"]), int(r["fail_to_success"]))), flip)
    hist = Counter((t, n) for t, _, n in differing_counts(rows).values())
    check("sensitivity_hist.csv", lambda r: True,
          lambda r: ((r["tier"], int(r["changed_placements"])), int(r["scenes"])), lambda k: hist[k])
    agree = seed_agreement(rows)
    check("seed_agreement_by_tier.csv", lambda r: True,
          lambda r: ((r["tier"], float(r["u_cm"]), float(r["h_cm"])),
                     (int(r["n"]), int(r["verified_agree_all3"]))),
          lambda k: (agree[k]["n"], agree[k]["all3"] + agree[k]["none"]))
    allpl = group(part_a(rows), "tier", "u", "h")
    check("outcome_counts.csv", lambda r: True,
          lambda r: ((r["tier"], float(r["u_cm"]), float(r["h_cm"])),
                     tuple(int(r[o]) for o in ("VERIFIED_CONTACT_FREE", "VERIFIED_WITH_CONTACT", "X_FAIL", "Y_FAIL",
                                               "ABSTAIN"))),
          lambda k: tuple(sum(r["out"] == o for r in allpl.get(k, [])) for o in (
              "VERIFIED_CONTACT_FREE", "VERIFIED_WITH_CONTACT", "X_FAIL", "Y_FAIL", "ABSTAIN")))
    return out
