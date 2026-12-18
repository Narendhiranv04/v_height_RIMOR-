"""P2 figures V03–V09 rendered from machine-readable run records (matplotlib only, no MuJoCo).

    python -m vheight.p2.figures --records DIR [--rimor DIR] --out DIR

Every statistic (V(p), Jaccard, noise floor, adjacent/extreme means, best-found K) goes through gate.py.
UNKNOWN is drawn gray + hatch, never red or purple; best-found K is always an upper bound ("<=k").
"""

import argparse
from collections import Counter, defaultdict
import csv
from itertools import combinations
import json
import math
from pathlib import Path
import sys

from . import figures_core as fc
from .figures_core import (STYLES, T0, T3, T1, T4, T5, VERIFIED_KEYS, REASON_CLASSES, cell_status,
                           cell_xy, decorate, draw_cell, draw_marker, pose_grid_axes, pose_label,
                           reason_class, hit_objects, row_status, save, setup_matplotlib, status_legend, wilson)
from .gate import gate_statistics, jaccard, root_statistics, best_k
from .protocol import POSES

SEED_CODE = {"VERIFIED": "V", "DOMAIN_EXHAUSTED": "D", "UNKNOWN": "U", "INVALID_START": "I",
             "NOT_RUN": "–", "CERTIFIED_INFEASIBLE": "C"}
CAUSES = ("unreachable IK", "collision", "transfer", "transit planner", "unknown/timeout")
CAUSE_HATCH = {"unreachable IK": "////", "collision": "\\\\\\\\", "transfer": "++", "transit planner": "..",
               "unknown/timeout": "xx"}


def render_witness_frames(rec, examples, inputs, store, out, banner=None):
    """V06 witness frame grids (MuJoCo EGL; compute host only).  Imported lazily so the rest of this module
    never imports MuJoCo."""
    from .witness_frames import render_examples
    return render_examples(rec, examples, inputs, store, out, banner)


# ------------------------------------------------------------------ V06 example selection (pure)

SELECTION_RULE = (
    "Seeds = all of the record's seeds (0, 1, 2). A pose 'passes T1' if every seed's T1 row is VERIFIED. "
    "POSITIVE (root, candidate, p, q): the T5 row is VERIFIED for every seed at p and not VERIFIED for every seed at q, "
    "and T1 passes at p and q. Ranked by (no-op candidate last, larger (u, h) distance |p - q| first, shorter "
    "candidate first, root label, candidate id, p, q); the top 2 with distinct roots are taken. "
    "CONTROL: a candidate VERIFIED for every seed at both p and q, searched first on positive #1's root and pose "
    "pair, then any root and pair, ranked the same way. FAILED/UNKNOWN: a candidate UNKNOWN for every seed at both p "
    "and q, searched in the same order, preferring one that executed >= 1 relocation before failing. "
    "Frames always show the lowest seed's row at each pose.")


def _all_seeds(rec, root, pose, test, candidate, pred):
    rows = {r["seed"]: r for r in rec.rows_at(root, pose, test, candidate=candidate)}
    return bool(rec.seeds) and all(s in rows and pred(rows[s]) for s in rec.seeds)


def select_v06_examples(rec):
    """Deterministic V06 picks under SELECTION_RULE.  Returns a list of dicts
    {"kind", "root", "label", "candidate", "p", "q", "sequence"}; kinds may be missing if nothing qualifies."""
    ver = lambda r: r["outcome"] == "VERIFIED"
    nonver = lambda r: r["outcome"] != "VERIFIED" and r["outcome"] != "NOT_RUN"
    unk = lambda r: r["outcome"] == "UNKNOWN"
    t1 = {(root, p): _all_seeds(rec, root, p, T1, None, ver) for root in rec.roots for p in POSES}
    pairs = [(p, q) for p in POSES for q in POSES if p != q]

    def key(root, cid, p, q):
        n = rec.candidates[root][cid]["length"]
        return (n == 0, -round(pose_dist_cm(p, q), 6), n, rec.labels[root], cid, p, q)

    def ex(kind, root, cid, p, q):
        return {"kind": kind, "root": root, "label": rec.labels[root], "candidate": cid, "p": p, "q": q,
                "sequence": rec.candidates[root][cid]["sequence"]}

    pos = sorted(key(root, cid, p, q) + (root,) for root in rec.roots for cid in rec.candidates[root]
                 for p, q in pairs if t1[root, p] and t1[root, q]
                 and _all_seeds(rec, root, p, T5, cid, ver) and _all_seeds(rec, root, q, T5, cid, nonver))
    picked, seen = [], set()
    for k in pos:
        root, cid, p, q = k[-1], k[4], k[5], k[6]
        if root not in seen:
            picked.append(ex(f"positive_{len(picked) + 1}", root, cid, p, q))
            seen.add(root)
        if len(picked) == 2:
            break
    anchor = picked[0] if picked else None

    def search(kind, pred_both, extra=lambda root, cid, p, q: 0):
        scopes = []
        if anchor:
            scopes.append([(anchor["root"], anchor["p"], anchor["q"])])
        scopes.append([(root, p, q) for root in rec.roots for p, q in pairs if p < q])
        for scope in scopes:
            hits = sorted((extra(root, cid, p, q),) + key(root, cid, p, q) + (root,) for root, p, q in scope
                          for cid in rec.candidates[root]
                          if _all_seeds(rec, root, p, T5, cid, pred_both) and _all_seeds(rec, root, q, T5, cid, pred_both))
            if hits:
                h = hits[0]
                return ex(kind, h[-1], h[5], h[6], h[7])
        return None

    def no_reloc(root, cid, p, q):
        rows = [r for pose in (p, q) for r in seed_rows(rec, root, pose, T5, cid)[:1]]
        return int(not all(isinstance(r.get("failed_step"), int) and r["failed_step"] >= 1
                           or r.get("failed_step") == "target" and len(r.get("sequence") or []) >= 1 for r in rows))

    control = search("control", ver)
    failed = search("failed_unknown", unk, no_reloc)
    return picked + [e for e in (control, failed) if e]


# ------------------------------------------------------------------ shared record queries

def k_label(k):
    """Best-found K is only ever an upper bound: '≤k', or 'UNK' when nothing verified."""
    return "UNK" if k is None else f"≤{k}"


def pose_dist_cm(p, q):
    return math.hypot(p[0] - q[0], p[1] - q[1]) * 100


def best_found(rec, root, pose):
    """Best-found K upper bound at (root, pose) and its A3 kind ('CF', 'C', 'NA'); (None, None) if no witness.
    Sources: T3 verified (K=0), T4 verified_K via gate.best_k, T4 executed_K_upper_bound, verified T5 candidates."""
    found = []
    for r in rec.rows_at(root, pose, T3):
        if r["outcome"] == "VERIFIED":
            found.append((0, "CF" if r.get("assurance") == "VERIFIED_CONTACT_FREE" else "C"))
    t4 = rec.rows_at(root, pose, T4)
    k = best_k(t4)
    if k is not None:
        found.append((k, "CF" if best_k(t4, contact_free=True) == k else "C"))
    for r in t4:
        if r.get("executed_K_upper_bound") is not None:
            found.append((r["executed_K_upper_bound"], "NA"))
    for r in rec.rows_at(root, pose, T5):
        if r["outcome"] == "VERIFIED":
            found.append((r["sequence"] and len(r["sequence"]) or 0,
                          "CF" if r.get("assurance") == "VERIFIED_CONTACT_FREE" else "C"))
    if not found:
        return None, None
    k = min(v for v, _ in found)
    kinds = {kind for v, kind in found if v == k}
    return k, "CF" if "CF" in kinds else ("C" if "C" in kinds else "NA")


def failing_step(row):
    steps = row.get("steps") or []
    return steps[-1] if steps and isinstance(steps[-1], dict) and steps[-1].get("ok") is False else None


def row_failure(row):
    """Failure mode of a row from per-step grasp reasons (P2_E1_harness classification table).
    Returns None for VERIFIED rows, else {'phase', 'category', 'classes'}; every cause category is an UNKNOWN
    cause unless 'scoped negative' (all 32 grasps deterministic) or 'invalid start'."""
    out = row.get("outcome")
    if out == "VERIFIED":
        return None
    if out == "NOT_RUN":
        return {"phase": None, "category": "not run", "classes": {}}
    if out == "INVALID_START":
        return {"phase": None, "category": "invalid start", "classes": {}}
    fs = row.get("failed_step")
    phase = "target" if fs == "target" else ("relocation" if isinstance(fs, int) else "n/a")
    if out == "DOMAIN_EXHAUSTED":
        category = "scoped negative"
    else:
        category = None
    step = failing_step(row)
    reasons = (step or {}).get("raw_grasp_reasons") or row.get("grasp_reasons") or {}
    if not isinstance(reasons, dict):
        reasons = {}
    classes = Counter(reason_class(v) for v in reasons.values())
    classes.pop("FEASIBLE", None)
    if category is None:
        if row.get("reason") == "ADMIN_WALL" or not classes:
            category = "unknown/timeout"
        else:
            groups = Counter()
            for k, n in classes.items():
                groups[REASON_CLASSES[k][1]] += n
            order = {"collision": 0, "unreachable IK": 1, "transfer": 2, "transit planner": 3, "other": 4}
            top = sorted(groups.items(), key=lambda kv: (-kv[1], order[kv[0]]))[0][0]
            category = "unknown/timeout" if top == "other" else top
    return {"phase": phase, "category": category, "classes": dict(classes)}


def seed_rows(rec, root, pose, test, candidate=None):
    return sorted(rec.rows_at(root, pose, test, candidate=candidate), key=lambda r: r["seed"])


def short_seq(seq):
    return "(no-op)" if not seq else " · ".join(f"{o}→{c[0]},{c[1]}" for o, c in seq)


def ordered_candidates(rec, root):
    return sorted(rec.candidates[root].items(), key=lambda kv: (kv[1]["length"], kv[0]))


def csv_write(path, rows, fields=None):
    rows = list(rows)
    fields = fields or (list(rows[0]) if rows else ["empty"])
    with Path(path).open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return Path(path).name


# ------------------------------------------------------------------ V03

V03_PANELS = (("T0 start (static check)", (T0,)), ("T1 empty-shelf target", (T1,)),
              ("T3 cluttered direct (K=0)", (T3,)), ("Full retrieval: T4 ∪ T5 (any verified)", (T4, T5)))


def fig_v03(rec, root, out, banner=None):
    plt = setup_matplotlib()
    fig, axes = plt.subplots(1, 4, figsize=(16, 5.6))
    for ax, (title, tests) in zip(axes, V03_PANELS):
        pose_grid_axes(ax, title)
        for pose in POSES:
            x, y = cell_xy(pose)
            rows = rec.rows_at(root, pose, *tests)
            key = cell_status(rows, prefer_cf=T5 in tests)
            text = STYLES[key].code
            if T5 in tests:
                cands = {r["candidate"] for r in rows if r["test"] == T5}
                if cands:
                    nv = len({r["candidate"] for r in rows if r["test"] == T5 and row_status(r) in VERIFIED_KEYS})
                    text += f"\nT5 {nv}/{len(cands)}"
            draw_cell(ax, x, y, 1, 1, key, text, fontsize=9)
        ax.text(1.06, 1.94, "nominal", ha="left", va="top", fontsize=6.5, weight="bold", zorder=8,
                bbox=dict(fc="white", ec="none", pad=0.5, alpha=0.8))
    fig.subplots_adjust(left=0.04, right=0.99, top=0.73, bottom=0.2, wspace=0.28)
    decorate(fig, rec, f"V03 · root {rec.labels[root]} (stratum {rec.strata[root]}) · (u, h) evidence status maps",
             banner, "Cell = union over seeds present; thick frame = nominal pose; no interpolation. "
             "UNK is not infeasibility. T0 is a static check (no A3 audit). Full retrieval: contact-free (green ○) if ANY "
             "verified T4/T5 row there is contact-free; blue ▲ only if every verified row has contact.")
    status_legend(fig, ncol=5)
    return save(fig, out, f"V03_status_maps_{rec.labels[root]}")


# ------------------------------------------------------------------ V04

PAIR_CATS = (("equal", "both bounded, equal ≤k", "#9db4c9", None),
             ("differ", "both bounded, ≤k differ (bounds, not minima)", "#2b5f8a", None),
             ("one", "one pose bounded, other UNKNOWN", "#cfcfcf", "////"),
             ("none", "neither pose bounded (UNKNOWN)", "#e6e6e6", "++"))


def kbest_table(rec):
    out = {}
    for root in rec.roots:
        for pose in POSES:
            has_rows = bool(rec.rows_at(root, pose, T0, T1, T3, T4, T5))
            out[root, pose] = (best_found(rec, root, pose) if has_rows else (None, None), has_rows)
    return out


def pair_transitions(rec, root, table=None):
    table = table or kbest_table(rec)
    res = {"all": Counter(), "adjacent": Counter(), "excluded": 0}
    for p, q in combinations(POSES, 2):
        (kp, _), rp = table[root, p]
        (kq, _), rq = table[root, q]
        if not (rp and rq):
            res["excluded"] += 1
            continue
        cat = ("equal" if kp == kq else "differ") if kp is not None and kq is not None else (
            "one" if kp is not None or kq is not None else "none")
        res["all"][cat] += 1
        if round(sum(abs(a - b) for a, b in zip(p, q)) / .1) == 1:
            res["adjacent"][cat] += 1
    return res


def fig_v04(rec, out, banner=None):
    plt = setup_matplotlib()
    from matplotlib.patches import Rectangle
    table = kbest_table(rec)
    n = len(rec.roots)
    ncol = min(4, n)
    nrow = math.ceil(n / ncol)
    fig, axes = plt.subplots(nrow, ncol, figsize=(max(12.0, 4.0 * ncol), 3.9 * nrow + 3.0), squeeze=False)
    for ax in axes.flat[n:]:
        ax.axis("off")
    for ax, root in zip(axes.flat, rec.roots):
        pose_grid_axes(ax, f"{rec.labels[root]} (stratum {rec.strata[root]})")
        for pose in POSES:
            x, y = cell_xy(pose)
            (k, kind), has_rows = table[root, pose]
            if k is None:
                key = cell_status(rec.rows_at(root, pose, T3, T4, T5))
                draw_cell(ax, x, y, 1, 1, key, STYLES[key].code, fontsize=9)
                continue
            base = {"CF": "#2e8b57", "C": "#3a78c2", "NA": "#8fcfae"}[kind]
            f = min(k, 3) * 0.16
            rgb = [int(base[i:i + 2], 16) for i in (1, 3, 5)]
            col = "#%02x%02x%02x" % tuple(round(c + (255 - c) * f) for c in rgb)
            ax.add_patch(Rectangle((x, y), 1, 1, fc=col, ec="white", lw=1.4, zorder=2))
            ax.text(x + .5, y + .5, k_label(k), ha="center", va="center", fontsize=13, weight="bold",
                    color="black" if f > .3 else "white", zorder=5)
            if kind != "NA":
                draw_marker(ax, x + .84, y + .84, "o" if kind == "CF" else "^", size=6)
    fig.subplots_adjust(left=0.05, right=0.99, top=0.80 if nrow == 1 else 0.88, bottom=1.25 / fig.get_figheight(),
                        hspace=0.35, wspace=0.28)
    decorate(fig, rec, "V04 · best-found relocation count K — UPPER BOUND (≤k), never a minimum", banner,
             "Min over verified witnesses (T3→0, T4 verified_K via gate.best_k / executed_K_upper_bound, verified T5 "
             "candidate lengths). Shade lightens as k grows. UNK = nothing verified; DEX/INV/– as in legend.")
    status_legend(fig, keys=("VERIFIED_CF", "VERIFIED_C", "DOMAIN_EXHAUSTED", "UNKNOWN", "INVALID_START", "NOT_RUN"), ncol=3,
                  y=0.25 / fig.get_figheight())
    csv_name = csv_write(Path(out) / "V04_kbest.csv", (
        {"root": rec.labels[root], "u_m": p[0], "h_m": p[1], "best_found_K_upper_bound": table[root, p][0][0],
         "a3_kind": table[root, p][0][1], "has_rows": table[root, p][1]} for root in rec.roots for p in POSES))
    return {**save(fig, out, "V04_kbest_heatmaps"), "csv": csv_name}


def fig_v04_pairs(rec, out, banner=None):
    plt = setup_matplotlib()
    from matplotlib.patches import Patch
    table = kbest_table(rec)
    per = {root: pair_transitions(rec, root, table) for root in rec.roots}
    n = len(rec.roots)
    H = 2.4 + 0.42 * (n + 2) + 1.2
    fig = plt.figure(figsize=(14, H))
    gs = fig.add_gridspec(2, 2, height_ratios=[1.3, n], hspace=0.12, wspace=0.08,
                          left=0.11, right=0.97, top=1 - 1.45 / H, bottom=1.25 / H)

    def bars(ax, items, scope):
        for i, (name, c) in enumerate(items):
            den = sum(c.values())
            left = 0
            for key, label, color, hatch in PAIR_CATS:
                w = c[key]
                if w:
                    ax.barh(i, w, left=left, color=color, hatch=hatch, edgecolor="#6e6e6e" if hatch else "white",
                            linewidth=0, height=.7)
                    if w >= 0.06 * max(1, den):   # small segments stay unlabeled; exact counts in the CSV
                        ax.text(left + w / 2, i, str(w), ha="center", va="center", fontsize=8,
                                bbox=dict(fc="white", ec="none", pad=.6, alpha=.8))
                left += w
            ax.text(left * 1.01 + .1, i, f"n={den}", va="center", fontsize=8)
        ax.set_yticks(range(len(items)), [name for name, _ in items])
        ax.invert_yaxis()

    for col, (scope, title, full) in enumerate((("all", "All 36 pose pairs", 36),
                                                ("adjacent", "Adjacent pose pairs (grid L1 = 1, 12 pairs)", 12))):
        pooled = Counter()
        for r in rec.roots:
            pooled.update(per[r][scope])
        axp, axr = fig.add_subplot(gs[0, col]), fig.add_subplot(gs[1, col])
        bars(axp, [("ALL (pooled)", pooled)], scope)
        bars(axr, [(rec.labels[r], per[r][scope]) for r in rec.roots], scope)
        axp.set_xlim(0, full * n * 1.18)
        axr.set_xlim(0, full * 1.18)
        axp.set_title(title, fontsize=9)
        axr.set_xlabel("pose pairs (denominator n = pairs with both poses run)")
        if col:
            axp.set_yticklabels([]), axr.set_yticklabels([])
    decorate(fig, rec, "V04 · paired best-found-K transitions (root-wise, with denominators)", banner,
             "Pairs are within one root; poses are replicates, not independent roots. 'differ' compares upper bounds only.")
    fig.legend(handles=[Patch(fc=c, ec="#6e6e6e" if h else c, hatch=h, label=l) for _, l, c, h in PAIR_CATS],
               loc="lower center", ncol=2, frameon=False, fontsize=8, bbox_to_anchor=(0.5, 0.25 / H))
    csv_name = csv_write(Path(out) / "V04_pair_transitions.csv", (
        {"root": rec.labels[r], "scope": s, "category": k, "pairs": per[r][s][k], "excluded_not_run_pairs": per[r]["excluded"]}
        for r in rec.roots for s in ("all", "adjacent") for k, *_ in PAIR_CATS))
    return {**save(fig, out, "V04_paired_transitions"), "csv": csv_name}


# ------------------------------------------------------------------ V05

GRASP_STYLE = {   # class -> (fill, hatch, code)
    "FEASIBLE": ("#bfe6f0", None, "F"),
}


def grasp_cell_style(cls):
    code, group, det = REASON_CLASSES[cls]
    if cls == "FEASIBLE":
        return "#bfe6f0", None, "F"
    if det:
        return STYLES["DOMAIN_EXHAUSTED"].color, STYLES["DOMAIN_EXHAUSTED"].hatch, code
    return STYLES["UNKNOWN"].color, STYLES["UNKNOWN"].hatch, code


def grasp_records(rec, root):
    """Rows for the pose x grasp reason maps, from T1/T3 all_grasps of the lowest seed present."""
    for test in (T1, T3):
        for pose in POSES:
            rows = [r for r in seed_rows(rec, root, pose, test) if r.get("all_grasps")]
            for r in rows[:1]:
                for g in r["all_grasps"]:
                    cls = reason_class(g["reason"], g["feasible"])
                    yield {"root": rec.labels[root], "test": test, "u_m": pose[0], "h_m": pose[1], "seed": r["seed"],
                           "grasp_id": g["grasp_id"], "height": g["height"], "azimuth": g["azimuth"],
                           "feasible": g["feasible"], "reason_class": cls, "hit_objects": " ".join(hit_objects(g["reason"]))}


def fig_v05(rec, root, out, banner=None):
    plt = setup_matplotlib()
    from matplotlib.patches import Patch, Rectangle
    fig, axes = plt.subplots(2, 1, figsize=(15, 9.6))
    for ax, (test, title) in zip(axes, ((T1, "T1 empty-shelf target (static reach)"), (T3, "T3 cluttered direct (target pick)"))):
        sample = next((g for pose in POSES for r in seed_rows(rec, root, pose, test) if r.get("all_grasps")
                       for g in [r["all_grasps"]]), None)
        order = sorted(sample, key=lambda g: (g["height"] != "middle", g["azimuth"])) if sample else []
        ids = [g["grasp_id"] for g in order]
        ax.set_xlim(0, len(ids) + 3.2)
        ax.set_ylim(0, len(POSES))
        for i, pose in enumerate(POSES):
            y = len(POSES) - 1 - i
            rows = [r for r in seed_rows(rec, root, pose, test) if r.get("all_grasps")]
            if not rows:
                draw_cell(ax, 0, y, len(ids) or 1, 1, "NOT_RUN", "no grasp-level record", fontsize=7)
                continue
            r = rows[0]
            by = {g["grasp_id"]: g for g in r["all_grasps"]}
            executed = (r.get("steps") or [{}])[0].get("grasp_id") if r["outcome"] == "VERIFIED" else None
            for j, gid in enumerate(ids):
                g = by[gid]
                cls = reason_class(g["reason"], g["feasible"])
                fill, hatch, code = grasp_cell_style(cls)
                ax.add_patch(Rectangle((j, y), 1, 1, fc=fill, ec="#6e6e6e" if hatch else fill, hatch=hatch, lw=0, zorder=2))
                ax.add_patch(Rectangle((j, y), 1, 1, fill=False, ec="white", lw=1, zorder=3))
                ax.text(j + .5, y + .5, code, ha="center", va="center", fontsize=6.5, zorder=5, weight="bold",
                        bbox=dict(fc="white", ec="none", pad=0.2, alpha=0.7) if hatch else None)
                if gid == executed:
                    ax.plot([j + .5], [y + .86], marker="*", ms=6, mfc="gold", mec="black", mew=.5, zorder=6, ls="none")
            nfeas = sum(g["feasible"] for g in r["all_grasps"])
            ax.text(len(ids) + .15, y + .5, f"{nfeas}/{len(r['all_grasps'])} feas.  s{r['seed']}", va="center", fontsize=7.5)
            key = row_status(r)
            if STYLES[key].marker:
                draw_marker(ax, len(ids) + 2.9, y + .5, STYLES[key].marker, size=6)
        ax.set_yticks([len(POSES) - 1 - i + .5 for i in range(len(POSES))], [f"u/h {pose_label(p)}" + ("  (nominal)" if p == (0., 0.) else "") for p in POSES], fontsize=8)
        ax.set_xticks([j + .5 for j in range(len(ids))], [f"{order[j]['azimuth']:g}" for j in range(len(ids))], rotation=90, fontsize=6.5)
        ax.tick_params(length=0)
        nmid = sum(g["height"] == "middle" for g in order)
        if order:
            ax.axvline(nmid, color="black", lw=1.6, zorder=8)
            ax.text(nmid / 2, len(POSES) + .1, "grasp height: middle", ha="center", fontsize=8)
            ax.text(nmid + (len(ids) - nmid) / 2, len(POSES) + .1, "grasp height: top", ha="center", fontsize=8)
        ax.set_xlabel("grasp azimuth (deg)", fontsize=8)
        ax.set_title(title, fontsize=9, pad=16)
        for s in ax.spines.values():
            s.set_visible(False)
    fig.subplots_adjust(left=0.1, right=0.98, top=0.82, bottom=0.17, hspace=0.62)
    decorate(fig, rec, f"V05 · root {rec.labels[root]} · pose × grasp reachability / failure maps (grasp-level reasons)",
             banner, "Planner-level reasons from all_grasps on an independent reset (lowest seed shown). F = planner-feasible "
             "(not itself a verified witness). Gray hatch = UNKNOWN reasons; purple = deterministic finite-grasp reasons. No MuJoCo scene render.")
    handles = [Patch(fc="#bfe6f0", ec="#999999", label="F  planner-feasible grasp")]
    for cls, (code, group, det) in REASON_CLASSES.items():
        if cls == "FEASIBLE":
            continue
        fill, hatch, _ = grasp_cell_style(cls)
        handles.append(Patch(fc=fill, ec="#6e6e6e", hatch=hatch, label=f"{code}  {cls.replace('_', ' ').lower()}"
                             + (" (deterministic)" if det else " (UNKNOWN)")))
    from matplotlib.lines import Line2D
    handles += [Line2D([], [], marker="*", ls="none", mfc="gold", mec="black", label="executed grasp (verified row)"),
                Line2D([], [], marker="o", ls="none", mfc="white", mec="black", label="A3 contact-free"),
                Line2D([], [], marker="^", ls="none", mfc="black", mec="white", label="A3 with contact")]
    fig.legend(handles=handles, loc="lower center", ncol=4, frameon=False, fontsize=7, bbox_to_anchor=(.5, .005))
    return save(fig, out, f"V05_grasp_reasons_{rec.labels[root]}")


# ------------------------------------------------------------------ V06

def sequence_cards(rec):
    cards = []
    for root in rec.roots:
        for pose in POSES:
            for test in (T3, T5):
                for r in seed_rows(rec, root, pose, test):
                    steps = [{"object": s.get("object"), "dest": s.get("dest"), "grasp_id": s.get("grasp_id"),
                              "ok": s.get("ok")} for s in (r.get("steps") or []) if isinstance(s, dict)]
                    total = len(r.get("sequence") or []) + 1
                    fail = row_failure(r)
                    cards.append({"root": rec.labels[root], "pose": pose_label(pose), "u_m": pose[0], "h_m": pose[1],
                                  "seed": r["seed"], "test": test, "candidate": r.get("candidate") or "",
                                  "roles": " ".join(rec.candidates[root].get(r.get("candidate"), {}).get("roles", [])),
                                  "sequence": short_seq(r.get("sequence")), "class": r["outcome"],
                                  "assurance": row_status(r), "steps_ok": sum(bool(s["ok"]) for s in steps),
                                  "steps_total": total, "failed_step": "" if r.get("failed_step") is None else r["failed_step"],
                                  "failure_category": (fail or {}).get("category", ""),
                                  "grasp_ids": " ".join(str(s["grasp_id"]) for s in steps if s["grasp_id"] is not None),
                                  "step_detail": " | ".join(
                                      f"{s['object']}→{s['dest'][0]},{s['dest'][1]}"
                                      f"{'' if s['grasp_id'] is None else ' g' + str(s['grasp_id'])} {'ok' if s['ok'] else 'FAIL'}"
                                      if isinstance(s["dest"], list) else f"{s['object']} {'ok' if s['ok'] else 'FAIL'}"
                                      for s in steps),
                                  "witnesses": " ".join(r.get("witnesses") or [])})
    return cards


def fig_v06(rec, root, out, banner=None):
    plt = setup_matplotlib()
    cands = ordered_candidates(rec, root)
    n = len(cands)
    fig, ax = plt.subplots(figsize=(17, 0.3 * (n + 2) + 3.6))
    ax.set_xlim(-6.2, len(POSES))
    ax.set_ylim(-1, n)
    for j, pose in enumerate(POSES):
        ax.text(j + .5, n + .15, pose_label(pose) + ("\nnominal" if pose == (0., 0.) else ""), ha="center", fontsize=7.5, weight="bold")
    for i, (cid, info) in enumerate(cands):
        y = n - 1 - i
        ax.text(-.1, y + .5, f"{cid[:6]}  {' '.join(info['roles'])}  {short_seq(info['sequence'])}", ha="right", va="center", fontsize=6.8)
        for j, pose in enumerate(POSES):
            rows = seed_rows(rec, root, pose, T5, cid)
            key = cell_status(rows)
            rep = next((r for r in rows if row_status(r) in VERIFIED_KEYS), rows[0] if rows else None)
            text = STYLES[key].code
            if rep:
                steps = [s for s in rep.get("steps") or [] if isinstance(s, dict)]
                ok = sum(bool(s.get("ok")) for s in steps)
                text += f" {ok}/{len(rep.get('sequence') or []) + 1}"
                if key == "UNKNOWN" and rep.get("failed_step") is not None:
                    text += f"\nfail@{rep['failed_step']}"
            draw_cell(ax, j, y, 1, 1, key, text, fontsize=6.5, lw=1)
    ax.axis("off")
    fig.subplots_adjust(left=0.02, right=0.995, top=1 - 2.5 / fig.get_figheight(), bottom=1.3 / fig.get_figheight())
    decorate(fig, rec, f"V06 · root {rec.labels[root]} · sequence cards: candidate × pose (T5)", banner,
             "Cell: class, steps completed / steps planned (relocations + target extraction), failed step (relocation index or 'target') "
             "for UNKNOWN. Seed shown = first verified seed else seed 0. Per-step grasp ids/destinations: V06_sequence_cards.csv and index.html. "
             "Witness replay frames for selected examples: V06_frames_*.png.")
    status_legend(fig, keys=("VERIFIED_CF", "VERIFIED_C", "DOMAIN_EXHAUSTED", "UNKNOWN", "NOT_RUN"), ncol=4,
                  y=0.25 / fig.get_figheight())
    return save(fig, out, f"V06_sequence_cards_{rec.labels[root]}")


def frames_todo(rec):
    items = []
    for r in rec.rows:
        if r["outcome"] == "VERIFIED" and r.get("witnesses") and r["test"] in (T1, T3, T4, T5):
            items.append({"root": rec.labels[r["root_id"]], "pose": pose_label(r["pose"]), "seed": r["seed"],
                          "test": r["test"], "candidate": r.get("candidate"), "witnesses": r["witnesses"],
                          "status": "frames rendered only for V06_selection.json examples"})
    return items


# ------------------------------------------------------------------ V07

def unresolved(rec, root, pose, candidate):
    rows = rec.rows_at(root, pose, T5, candidate=candidate)
    return not rows or cell_status(rows) in ("UNKNOWN", "NOT_RUN")


def unknown_coverage(rec, root, pose):
    cands = list(rec.candidates[root])
    if not cands:
        return None
    return sum(unresolved(rec, root, pose, c) for c in cands) / len(cands)


def fig_v07_matrix(rec, root, out, banner=None):
    plt = setup_matplotlib()
    cands = ordered_candidates(rec, root)
    n, seeds = len(cands), list(rec.seeds) or [0]
    fig, ax = plt.subplots(figsize=(15, 0.3 * (n + 3) + 3.6))
    ax.set_xlim(-6.4, len(POSES))
    ax.set_ylim(-1.2, n)
    for j, pose in enumerate(POSES):
        ax.text(j + .5, n + .15, pose_label(pose) + ("\nnominal" if pose == (0., 0.) else ""), ha="center", fontsize=7.5, weight="bold")
    w = 1 / len(seeds)
    for i, (cid, info) in enumerate(cands):
        y = n - 1 - i
        ax.text(-.1, y + .5, f"{cid[:6]}  {' '.join(info['roles'])}  {short_seq(info['sequence'])}", ha="right", va="center", fontsize=6.8)
        for j, pose in enumerate(POSES):
            by = {r["seed"]: r for r in rec.rows_at(root, pose, T5, candidate=cid)}
            for s, seed in enumerate(seeds):
                key = row_status(by[seed]) if seed in by else "NOT_RUN"
                draw_cell(ax, j + s * w, y, w, 1, key, SEED_CODE[by[seed]["outcome"] if seed in by else "NOT_RUN"],
                          fontsize=5.5, lw=.8, marker=False)
                if STYLES[key].marker:
                    draw_marker(ax, j + (s + 1) * w - w * .2, y + .8, STYLES[key].marker, size=3.2)
    for j, pose in enumerate(POSES):
        cov = unknown_coverage(rec, root, pose)
        draw_cell(ax, j, -1.15, 1, .9, "UNKNOWN" if cov else "NOT_RUN",
                  "n/a" if cov is None else f"{round(cov * n)}/{n} unres.", fontsize=6.5, lw=1)
    ax.text(-.1, -.7, "unknown coverage", ha="right", va="center", fontsize=7, weight="bold")
    ax.axis("off")
    fig.subplots_adjust(left=0.02, right=0.995, top=1 - 2.5 / fig.get_figheight(), bottom=1.3 / fig.get_figheight())
    decorate(fig, rec, f"V07 · root {rec.labels[root]} · frozen candidate × pose matrix (seeds as sub-cells {seeds})", banner,
             "Same frozen candidate ids at every pose. Sub-cell letters V/D/U/I/– = VERIFIED/DOMAIN_EXHAUSTED/UNKNOWN/INVALID/not run. "
             "A failed witness at one pose does not rule out the discrete plan.")
    status_legend(fig, keys=("VERIFIED_CF", "VERIFIED_C", "DOMAIN_EXHAUSTED", "UNKNOWN", "NOT_RUN"), ncol=4,
                  y=0.25 / fig.get_figheight())
    return save(fig, out, f"V07_candidate_pose_{rec.labels[root]}")


def jaccard_pairs(rec, contact_free=False):
    rows_by_root = rec.by_root()
    out = []
    for root in rec.roots:
        lengths = rec.candidate_lengths(root)
        st = root_statistics(rows_by_root.get(root, []), lengths, contact_free)
        for p, q in combinations(POSES, 2):
            vp, vq = st["v"][p], st["v"][q]
            elig = p in st["complete_poses"] and q in st["complete_poses"] and p in st["empty_ok"] and q in st["empty_ok"]
            out.append({"root": rec.labels[root], "p": pose_label(p), "q": pose_label(q), "distance_cm": pose_dist_cm(p, q),
                        "jaccard": jaccard(vp, vq), "union": len(vp | vq), "gate_eligible": elig,
                        "contact_free_only": contact_free,
                        "unknown_cov_p": unknown_coverage(rec, root, p), "unknown_cov_q": unknown_coverage(rec, root, q)})
    return out


def fig_v07_jaccard(rec, out, banner=None):
    plt = setup_matplotlib()
    lengths = {r: rec.candidate_lengths(r) for r in rec.roots}
    by_root = rec.by_root()
    stats = gate_statistics(by_root, lengths)
    stats_cf = gate_statistics(by_root, lengths, contact_free=True)
    prim, cf = jaccard_pairs(rec), jaccard_pairs(rec, True)
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(15, 8.0), gridspec_kw={"width_ratios": [1.25, 1]})
    # categorical root colours; no red/orange/amber/purple (reserved for status classes)
    palette = ["#1f77b4", "#2ca02c", "#17becf", "#e377c2", "#7f7f7f", "#000000", "#0b5394", "#bcbd22", "#8c564b",
               "#00695c", "#6baed6", "#5b5b00"]
    cmap = {rec.labels[r]: palette[i % len(palette)] for i, r in enumerate(rec.roots)}
    for series, marker, name in ((prim, "o", "V(p): primary VERIFIED"), (cf, "D", "V(p): VERIFIED_CONTACT_FREE only (A3 sensitivity)")):
        for elig in (True, False):
            pts = [d for d in series if d["gate_eligible"] == elig]
            if not pts:
                continue
            ax.scatter([d["distance_cm"] + (0.4 if marker == "D" else 0) for d in pts], [d["jaccard"] for d in pts], marker=marker,
                       s=34, facecolors=([cmap[d["root"]] for d in pts] if elig else "none"),
                       edgecolors=[cmap[d["root"]] for d in pts], linewidths=1.2, alpha=.85,
                       label=f"{name}; {'gate-eligible (3 seeds, T1 ok)' if elig else 'partial seeds / T1 — not gate-eligible'}")
    box = dict(fc="white", ec="none", alpha=.85, pad=1)
    ax.axhline(.5, color="black", ls="--", lw=1)
    ax.text(0.5, .515, "A4 (c): Jaccard ≤ 0.5", fontsize=7.5, ha="left", bbox=box)
    nz = stats["noise"]
    if nz["n"]:
        ax.axhline(nz["mean"], color="#555555", ls=":", lw=2)
        ax.text(0.5, nz["mean"] - .035, f"A4 noise floor (within-pose cross-seed) = {nz['mean']:.3f}, n={nz['n']}",
                fontsize=7.5, ha="left", bbox=box)
    else:
        ax.text(0.5, 1.02 + 0.0, "A4 noise floor: n/a — needs ≥2 seeds per pose (records have seeds " + str(list(rec.seeds)) + ")",
                fontsize=7.5, ha="left", color="#333333")
    for kind in ("adjacent", "extreme"):
        a = stats[kind]
        ax.text(0.5, 1.14 if kind == "adjacent" else 1.08, f"gate {kind} mean Jaccard: " + (f"{a['mean']:.3f} (n={a['n']})" if a["n"] else "n/a (no complete 3-seed pose pairs)"),
                fontsize=7.5)
    ax.set_xlim(0, 30)
    ax.set_ylim(-.05, 1.22)
    ax.set_xlabel("offset distance between poses (cm, Euclidean in (u, h))")
    ax.set_ylabel("Jaccard(V(p), V(q)); empty/empty = 1")
    ax.set_title("Verified-set overlap vs offset (each point = one pose pair of one root; replicates not independent)", fontsize=8.5)
    from matplotlib.lines import Line2D
    h0, l0 = ax.get_legend_handles_labels()
    h0 += [Line2D([], [], marker="s", ls="none", color=c, label=f"root {n}") for n, c in cmap.items()]
    ax.legend(handles=h0, fontsize=6.5, loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=3, frameon=False)
    ax.grid(alpha=.25)
    # unknown coverage heat (root x pose): fraction of frozen candidates unresolved (never shown as infeasible)
    for i, root in enumerate(rec.roots):
        for j, pose in enumerate(POSES):
            cov = unknown_coverage(rec, root, pose)
            shade = "#ffffff" if cov is None else "#%02x%02x%02x" % ((int(235 - 70 * cov),) * 3)
            draw_cell(ax2, j, len(rec.roots) - 1 - i, 1, 1, "UNKNOWN" if cov else "NOT_RUN",
                      "n/a" if cov is None else (f"{cov:.0%}" if cov else "0%"), fontsize=7.5, lw=1)
    ax2.set_xlim(0, len(POSES))
    ax2.set_ylim(0, len(rec.roots))
    ax2.set_xticks([j + .5 for j in range(len(POSES))], [pose_label(p) for p in POSES], rotation=60, fontsize=7)
    ax2.set_yticks([len(rec.roots) - 1 - i + .5 for i in range(len(rec.roots))], [rec.labels[r] for r in rec.roots], fontsize=8)
    ax2.tick_params(length=0)
    for s in ax2.spines.values():
        s.set_visible(False)
    ax2.set_title("UNKNOWN coverage: share of frozen candidates unresolved (no VERIFIED, not all exhausted;\nwhite 0% = every candidate resolved)", fontsize=8.5)
    fig.subplots_adjust(left=0.06, right=0.99, bottom=2.4 / fig.get_figheight(), wspace=0.18)
    decorate(fig, rec, "V07 · Jaccard of V(p) vs offset distance, A4 noise floor, UNKNOWN coverage", banner,
             "Statistics from gate.py. Open markers = not gate-eligible (fewer than 3 seeds or T1 unverified at a pose). "
             f"Gate (c) roots: {stats['root_counts']['c']} (primary), {stats_cf['root_counts']['c']} (contact-free).")
    csv_a = csv_write(Path(out) / "V07_jaccard_pairs.csv", prim + cf)
    return {**save(fig, out, "V07_jaccard_vs_offset"), "csv": csv_a}


# ------------------------------------------------------------------ V08 (RIMOR X/Y)

def load_rimor(directory, inputs=None):
    """RIMOR X/Y rows plus, when ``inputs`` (frozen inputs dir) is given, the sealed decision of every pilot root
    so that ABSTAIN roots (no execution rows by design) are distinguished from roots that were not run."""
    d = Path(directory)
    runs = fc.read_rows(d / "runs.jsonl") if (d / "runs.jsonl").is_file() else []
    view = json.loads((d / "view3d_sha256.json").read_text()) if (d / "view3d_sha256.json").is_file() else {}
    files = {n: fc.sha(d / n) for n in ("runs.jsonl", "view3d_sha256.json") if (d / n).is_file()}
    sealed, sealed_files = fc.load_sealed(inputs) if inputs else ({}, {})
    files.update({f"inputs/{n}": h for n, h in sealed_files.items()})
    return {"dir": d, "runs": runs, "view3d": view, "files": files, "sealed": sealed}


def rimor_decisions(rim):
    """label -> sealed decision.  Sealed file first; executed rows second; roots with neither are unknown."""
    out = {v["label"]: v["decision"] for v in rim.get("sealed", {}).values() if v.get("decision")}
    for r in rim["runs"]:
        out.setdefault(r["label"], r["decision"])
    return out


def decision_text(decision):
    if decision == "ABSTAIN":
        return "ABSTAIN (no execution)"
    return decision or "no exec rows (decision unknown)"


def rimor_status(row):
    """Row style key: VERIFIED by contact assurance; DOMAIN_EXHAUSTED/UNKNOWN from outcome (X rejection ≠ infeasible)."""
    return row_status(row)


def fig_v08(rec, rim, out, banner=None):
    plt = setup_matplotlib()
    runs = rim["runs"]
    labels = list(dict.fromkeys([r["label"] for r in runs] + list(rim["view3d"])))
    by = defaultdict(dict)
    decision = rimor_decisions(rim)
    labels = list(dict.fromkeys(labels + sorted(decision)))
    for r in runs:
        by[r["label"], fc.pose_key(r["pose"])][r["seed"]] = r
    seeds = sorted({r["seed"] for r in runs}) or [0]
    fig, ax = plt.subplots(figsize=(15, 2.6 + .55 * len(labels) + 1.2))
    ax.set_xlim(-2.2, len(POSES))
    ax.set_ylim(-.2, len(labels))
    w = 1 / len(seeds)
    for j, pose in enumerate(POSES):
        ax.text(j + .5, len(labels) + .12, pose_label(pose) + ("\nnominal" if pose == (0., 0.) else ""), ha="center", fontsize=7.5, weight="bold")
    for i, lab in enumerate(labels):
        y = len(labels) - 1 - i
        ax.text(-.08, y + .5, f"{lab}  {decision_text(decision.get(lab))}", ha="right", va="center", fontsize=8)
        if decision.get(lab) == "ABSTAIN" and not any(by.get((lab, p)) for p in POSES):
            draw_cell(ax, 0, y + .08, len(POSES), .84, "NOT_RUN",
                      "sealed decision ABSTAIN: no plan to execute at any pose (not a failure, not infeasible)", fontsize=7.5, lw=.8)
            continue
        for j, pose in enumerate(POSES):
            cell = by.get((lab, pose), {})
            for s, seed in enumerate(seeds):
                row = cell.get(seed)
                key = rimor_status(row) if row else "NOT_RUN"
                tag = "–" if not row else {"FAIL_X": "X", "FAIL_Y": "Y"}.get(row["xy_status"], SEED_CODE.get(row["outcome"], "U"))
                if row and row["outcome"] == "VERIFIED":
                    tag = "V"
                draw_cell(ax, j + s * w, y, w, 1, key, tag, fontsize=6.5, lw=.8, marker=False)
                if row and STYLES[key].marker:
                    draw_marker(ax, j + (s + 1) * w - w * .2, y + .8, STYLES[key].marker, size=3.5)
    ax.axis("off")
    fig.subplots_adjust(left=0.02, right=0.995, top=0.80, bottom=1.25 / fig.get_figheight())
    decorate(fig, rec, f"V08 · RIMOR sealed decisions, X/Y protocol: root × pose (seeds {seeds} as sub-cells)", banner,
             "Letters: V verified, X = rejected in X phase, Y = rejected in Y phase, U unknown, D domain-exhausted, – not run. "
             "X/Y rejection is UNKNOWN unless deterministic. ABSTAIN roots have no execution rows by design; decisions from the "
             "sealed RIMOR file" + (f" (sha256 {rim['files'].get('inputs/rimor_sealed_pilot.jsonl', '')[:12]})." if rim.get("sealed") else
                                    " were NOT supplied (--inputs), so empty roots are 'decision unknown'."))
    status_legend(fig, keys=("VERIFIED_CF", "VERIFIED_C", "DOMAIN_EXHAUSTED", "UNKNOWN", "NOT_RUN"), ncol=4, y=0.25 / fig.get_figheight())
    rows = [{"label": lab, "decision": "ABSTAIN", "u_m": "", "h_m": "", "seed": "", "outcome": "NOT_RUN (no execution by design)",
             "xy_status": "", "assurance": "", "wall_s": ""} for lab, dec in decision.items() if dec == "ABSTAIN"]
    rows += [{"label": r["label"], "decision": r["decision"], "u_m": r["pose"][0], "h_m": r["pose"][1], "seed": r["seed"],
             "outcome": r["outcome"], "xy_status": r["xy_status"], "assurance": r.get("assurance", ""),
             "wall_s": r.get("wall_s")} for r in runs]
    csv_name = csv_write(Path(out) / "V08_rimor_grid.csv", rows, ["label", "decision", "u_m", "h_m", "seed", "outcome", "xy_status", "assurance", "wall_s"])
    return {**save(fig, out, "V08_rimor_outcome_grid"), "csv": csv_name}


def fig_v08_view3d(rec, rim, out, banner=None):
    plt = setup_matplotlib()
    view = rim["view3d"]
    fig, ax = plt.subplots(figsize=(15, 2.8))
    ax.axis("off")
    labels = list(view)
    cell = [[view[l][:10] for l in labels]] if labels else [["no view3d_sha256.json"]]
    tbl = ax.table(cellText=cell, colLabels=labels or [""], rowLabels=["view3d sha256[:10]"], loc="center", cellLoc="center")
    tbl.auto_set_font_size(False)
    tbl.set_fontsize(8)
    tbl.scale(1, 1.9)
    fig.subplots_adjust(top=0.60, bottom=0.05, left=0.14, right=0.99)
    decorate(fig, rec, "V08 · RIMOR input (view3d) hashes — one row, stored once per root, identical at all 9 poses", banner,
             "view3d() takes the root JSON only and has no pose argument, so its serialized input is pose-invariant by construction; "
             "hashes are recorded per root, not per pose.")
    return save(fig, out, "V08_view3d_hashes")


def fig_v08_compare(rec, rim, out, banner=None):
    """RIMOR vs teacher at matched (root, pose); relations from rimor_xy.compare (not re-implemented)."""
    plt = setup_matplotlib()
    from .rimor_xy import compare
    runs = {(r["root_id"], fc.pose_key(r["pose"]), r["seed"]): r for r in rim["runs"]}
    roots = {}
    for rid, v in sorted(rim.get("sealed", {}).items(), key=lambda kv: kv[1]["label"]):
        if v["decision"] == "ABSTAIN":
            roots[rid] = (None, {"decision": "ABSTAIN", "sequence": [], "label": v["label"], "root_id": rid})
    for r in rim["runs"]:
        roots[r["root_id"]] = (None, {"decision": r["decision"], "sequence": r["sequence"], "label": r["label"], "root_id": r["root_id"]})
    roots = dict(sorted(roots.items(), key=lambda kv: (kv[1][1]["decision"] == "ABSTAIN",)))
    teacher_rows = [r for r in rec.rows if r["root_id"] in roots and r["test"] in (T3, T4, T5)] if rec else []
    have_t4 = {(r["root_id"], tuple(r["pose"])) for r in teacher_rows if r["test"] == T4}
    comp = {(row["root"], fc.pose_key((row["u_m"], row["h_m"]))): row
            for row in compare(roots, runs, teacher_rows)} if teacher_rows else {}
    labels = [d["label"] for _, d in roots.values()]
    rid_of = {d["label"]: rid for rid, (_, d) in roots.items()}
    fig, ax = plt.subplots(figsize=(15, 2.6 + .62 * max(1, len(labels)) + 1.2))
    ax.set_xlim(-2.2, len(POSES))
    ax.set_ylim(0, max(1, len(labels)))
    for j, pose in enumerate(POSES):
        ax.text(j + .5, len(labels) + .1, pose_label(pose), ha="center", fontsize=7.5, weight="bold")
    out_rows = []
    for i, lab in enumerate(labels):
        y = len(labels) - 1 - i
        ax.text(-.08, y + .5, lab, ha="right", va="center", fontsize=8)
        for j, pose in enumerate(POSES):
            row = comp.get((lab, pose))
            ok = row is not None and (rid_of[lab], pose) in have_t4
            seeds = [runs.get((rid_of[lab], pose, s)) for s in (0, 1, 2)]
            key = cell_status([r for r in seeds if r])
            if row is not None and row["decision"] == "ABSTAIN":
                draw_cell(ax, j, y, 1, 1, "NOT_RUN", f"ABSTAIN (no execution)\nteacher: {row['comparison']}", fontsize=5.8)
                out_rows.append(row)
                continue
            if not ok:
                draw_cell(ax, j, y, 1, 1, "NOT_RUN", "N/A\nno teacher row", fontsize=6)
                continue
            tk = row["teacher_T4_K_upper_bound"]
            text = (f"R={row['sealed_relocations']} vs T {k_label(tk)}\n"
                    f"{row['comparison'] or 'no teacher bound (' + row['decision'] + ')'}")
            draw_cell(ax, j, y, 1, 1, key, text, fontsize=5.8)
            out_rows.append(row)
    ax.axis("off")
    fig.subplots_adjust(left=0.02, right=0.995, top=0.80, bottom=1.25 / fig.get_figheight())
    decorate(fig, rec, "V08 · RIMOR vs teacher at matched poses (relation text from rimor_xy.compare)", banner,
             "Fill = RIMOR execution status (union over seeds; blue if any seed had contact). R = sealed relocations; "
             "T≤k = teacher T4 verified_K (best-found upper bound, not a minimum; T UNK = no verified T4 row). "
             "Relations are conditional on the teacher rows present; N/A where no T4 row exists. ABSTAIN: 'contradicted at p' "
             "= the teacher verified some plan there.")
    status_legend(fig, keys=("VERIFIED_CF", "VERIFIED_C", "DOMAIN_EXHAUSTED", "UNKNOWN", "NOT_RUN"), ncol=4, y=0.25 / fig.get_figheight())
    csv_name = csv_write(Path(out) / "V08_rimor_vs_teacher.csv", out_rows) if out_rows else None
    return {**save(fig, out, "V08_rimor_vs_teacher"), **({"csv": csv_name} if csv_name else {})}


# ------------------------------------------------------------------ V09

V09_ORDER = ("VERIFIED_CF", "VERIFIED_C", "scoped negative", "invalid start") + CAUSES


def v09_category(row):
    key = row_status(row)
    if key in ("VERIFIED_CF", "VERIFIED_C"):
        return key
    if key == "VERIFIED_STATIC":
        return "VERIFIED_C"   # an execution row without audit never claims contact-free
    f = row_failure(row)
    return f["category"]


def v09_counts(rec, test):
    out = {}
    for root in rec.roots:
        rows = [r for p in POSES for r in rec.rows_at(root, p, test)]
        out[root] = Counter(v09_category(r) for r in rows)
    return out


def fig_v09(rec, out, banner=None):
    plt = setup_matplotlib()
    from matplotlib.patches import Patch
    tests = (T1, T3, T5)
    bars = [(root, t) for root in rec.roots for t in tests]
    counts = {t: v09_counts(rec, t) for t in tests}
    fig = plt.figure(figsize=(16, 2.6 + .33 * len(bars) + 2.2))
    gs = fig.add_gridspec(1, 3, width_ratios=[1.5, 1, 1], wspace=0.35, left=0.14, right=0.99, top=1 - 1.45 / (2.6 + .33 * len(bars) + 2.2), bottom=1.3 / (2.6 + .33 * len(bars) + 2.2))
    axA, axB, axC = (fig.add_subplot(g) for g in gs)

    def style(cat):
        if cat in STYLES or cat == "VERIFIED_CF":
            pass
        mapping = {"VERIFIED_CF": ("VERIFIED_CF", None), "VERIFIED_C": ("VERIFIED_C", None),
                   "scoped negative": ("DOMAIN_EXHAUSTED", None), "invalid start": ("INVALID_START", None)}
        if cat in mapping:
            s = STYLES[mapping[cat][0]]
            return s.color, s.hatch
        return STYLES["UNKNOWN"].color, CAUSE_HATCH[cat]

    for i, (root, t) in enumerate(bars):
        c = counts[t][root]
        n = sum(c.values()) - c["not run"]
        left = 0
        for cat in V09_ORDER:
            w = c[cat]
            if w:
                color, hatch = style(cat)
                axA.barh(i, w, left=left, color=color, hatch=hatch, edgecolor="#6e6e6e" if hatch else "white", linewidth=0, height=.72)
                axA.text(left + w / 2, i, str(w), ha="center", va="center", fontsize=7, bbox=dict(fc="white", ec="none", pad=.4, alpha=.8))
            left += w
        nr = c["not run"]
        axA.text(left + 3, i, f"  n={n}" + (f" (+{nr} not run)" if nr else ""), va="center", fontsize=7)
    axA.set_yticks(range(len(bars)), [f"{rec.labels[r]} · {t.split('_')[0]}" for r, t in bars], fontsize=7.5)
    axA.invert_yaxis()
    axA.set_xlabel("rows (pose × seed [× candidate]); n excludes NOT_RUN")
    axA.set_title("A · outcome and UNKNOWN-cause breakdown per root and test", fontsize=9)

    # B: failures by step phase among non-verified executed rows (T3 + T5)
    phases = ("relocation", "target")
    for i, root in enumerate(rec.roots):
        rows = [r for p in POSES for t in (T3, T5) for r in rec.rows_at(root, p, t)]
        for j, ph in enumerate(phases):
            left = 0
            c = Counter(row_failure(r)["category"] for r in rows if (f := row_failure(r)) and f["phase"] == ph)
            for cat in V09_ORDER:
                w = c[cat]
                if w:
                    color, hatch = style(cat)
                    axB.barh(i * 2.2 + j, w, left=left, color=color, hatch=hatch, edgecolor="#6e6e6e" if hatch else "white", linewidth=0, height=.9)
                    axB.text(left + w / 2, i * 2.2 + j, str(w), ha="center", va="center", fontsize=7, bbox=dict(fc="white", ec="none", pad=.4, alpha=.8))
                left += w
            axB.text(left + 2.5, i * 2.2 + j, f"  n={sum(c.values())}", va="center", fontsize=7)
    axB.set_yticks([i * 2.2 + j for i in range(len(rec.roots)) for j in range(2)],
                   [f"{rec.labels[r]} · {'reloc' if ph == 'relocation' else ph}" for r in rec.roots for ph in phases], fontsize=7.5)
    axB.invert_yaxis()
    axB.set_xlabel("non-verified T3+T5 rows")
    axB.set_title("B · failed at relocation step vs target extraction", fontsize=9)

    # C: root-level counts (independent denominator = roots)
    R = len(rec.roots)
    cats = ("VERIFIED_CF", "VERIFIED_C") + ("scoped negative", "invalid start") + CAUSES
    for i, cat in enumerate(cats):
        k = sum(any(v09_category(r) == cat for p in POSES for t in (T1, T3, T5) for r in rec.rows_at(root, p, t)) for root in rec.roots)
        lo, hi = wilson(k, R) or (0, 0)
        color, hatch = style(cat)
        axC.barh(i, k, color=color, hatch=hatch, edgecolor="#6e6e6e" if hatch else "white", linewidth=0, height=.7)
        axC.errorbar([k], [i], xerr=[[k - lo * R], [hi * R - k]], color="black", capsize=2, lw=1)
        axC.text(R * 1.18 + .1, i, f"{k}/{R} roots", va="center", fontsize=7.5)
    axC.set_yticks(range(len(cats)), [c.replace("VERIFIED_CF", "verified, contact-free").replace("VERIFIED_C", "verified, with contact") for c in cats], fontsize=7.5)
    axC.invert_yaxis()
    axC.set_xlim(0, R * 1.7)
    axC.set_xlabel("roots with ≥1 row (Wilson 95%, descriptive)", fontsize=8)
    axC.set_title(f"C · root-level occurrence (denominator = {R} roots)", fontsize=9)
    decorate(fig, rec, "V09 · failure-mode breakdown from per-step grasp reasons", banner,
             "Gray hatched = UNKNOWN causes (IK sampler, collision hit at sampled IK, planner) — none is an infeasibility proof. "
             "Purple = scoped negative (all 32 grasps deterministic). Panels A/B count pose×seed replicates; panel C uses roots as the unit.")
    handles = [Patch(fc=style(c)[0], ec="#6e6e6e", hatch=style(c)[1], label=("UNKNOWN cause: " if c in CAUSES else "") +
                     {"VERIFIED_CF": "verified, contact-free (A3)", "VERIFIED_C": "verified, with contact (A3)"}.get(c, c)) for c in V09_ORDER]
    fig.legend(handles=handles, loc="lower center", ncol=5, frameon=False, fontsize=7.5, bbox_to_anchor=(.5, .25 / fig.get_figheight()))
    rows = [{"root": rec.labels[r], "test": t, "category": cat, "rows": counts[t][r][cat]} for r in rec.roots for t in tests for cat in V09_ORDER]
    csv_name = csv_write(Path(out) / "V09_failure_modes.csv", rows)
    return {**save(fig, out, "V09_failure_modes"), "csv": csv_name}


# ------------------------------------------------------------------ orchestration

def run_all(rec, out, rimor=None, banner=None, guard=None, inputs=None, frames_store=None):
    """Render every figure; ``guard()`` is called between figures (thermal pause).  Returns the registry."""
    guard = guard or (lambda: None)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    reg = []

    def add(fid, title, desc, files, root="all", needs=()):
        reg.append({"id": fid, "title": title, "desc": desc, "root": root, "files": files, "needs": list(needs)})
        guard()

    for root in rec.roots:
        add("V03", f"V03 status maps · {rec.labels[root]}", "T0/T1/T3/full-retrieval (u, h) status maps; A3 markers.",
            fig_v03(rec, root, out, banner), rec.labels[root])
    add("V04", "V04 best-found K upper-bound heatmaps", "≤k per root/pose; UNKNOWN where nothing verified.", fig_v04(rec, out, banner))
    add("V04", "V04 paired transitions", "Pose-pair transitions of best-found bounds with denominators.", fig_v04_pairs(rec, out, banner))
    for root in rec.roots:
        add("V05", f"V05 grasp reasons · {rec.labels[root]}", "Pose × grasp maps from T1/T3 all_grasps.", fig_v05(rec, root, out, banner), rec.labels[root])
    for root in rec.roots:
        add("V06", f"V06 sequence cards · {rec.labels[root]}", "Candidate × pose cards from records; frames deferred.", fig_v06(rec, root, out, banner), rec.labels[root])
    cards = sequence_cards(rec)
    csv_write(out / "V06_sequence_cards.csv", cards)
    (out / "V06_frames_todo.json").write_text(json.dumps(frames_todo(rec), indent=1) + "\n")
    for root in rec.roots:
        add("V07", f"V07 candidate × pose · {rec.labels[root]}", "Frozen candidates × poses, seeds as sub-cells.", fig_v07_matrix(rec, root, out, banner), rec.labels[root])
    add("V07", "V07 Jaccard vs offset", "gate.py Jaccard, A4 noise floor, UNKNOWN coverage.", fig_v07_jaccard(rec, out, banner))
    csv_write(out / "V05_grasp_reasons.csv", [g for root in rec.roots for g in grasp_records(rec, root)])
    if rimor is not None:
        rim = load_rimor(rimor, inputs)
        add("V08", "V08 RIMOR outcome grid", "RIMOR X/Y root × pose × seed.", fig_v08(rec, rim, out, banner))
        add("V08", "V08 view3d hashes", "Pose-invariant RIMOR input hashes, one row.", fig_v08_view3d(rec, rim, out, banner))
        add("V08", "V08 RIMOR vs teacher", "Sealed K vs teacher best-found bound.", fig_v08_compare(rec, rim, out, banner))
    else:
        reg.append({"id": "V08", "title": "V08 RIMOR X/Y", "desc": "N/A — no --rimor records supplied; not rendered.", "root": "all", "files": {}, "needs": ["--rimor"]})
    add("V09", "V09 failure modes", "Per-step reason breakdown; root-level denominators.", fig_v09(rec, out, banner))
    examples = select_v06_examples(rec)
    sel = {"rule": SELECTION_RULE, "examples": [{**{k: v for k, v in e.items() if k != "root"},
                                                 "p": pose_label(e["p"]), "q": pose_label(e["q"])} for e in examples]}
    (out / "V06_selection.json").write_text(json.dumps(sel, indent=1) + "\n")
    if frames_store is not None:
        for item in render_witness_frames(rec, examples, inputs, frames_store, out, banner):
            add("V06", item["title"], item["desc"], item["files"], item["label"])
    return reg


def main(argv=None):
    from .figures_html import write_index
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--records", required=True, type=Path)
    ap.add_argument("--rimor", type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--inputs", type=Path, help="frozen P2 inputs dir (manifest labels, sealed RIMOR decisions, roots)")
    ap.add_argument("--frames", action="store_true",
                    help="render V06 witness frames with MuJoCo EGL (compute host; needs --inputs, the run's store/ "
                         "and RIMOR_TEACHER_SNAPSHOT)")
    ap.add_argument("--banner", help="override the banner (default: fixture banner when --records is a 'smoke' dir)")
    ap.add_argument("--no-thermal", action="store_true", help="skip the k10temp pause (tests only)")
    args = ap.parse_args(argv)
    banner = args.banner or (fc.FIXTURE_BANNER if fc.is_fixture(args.records) else None)
    label_map = None
    rim = None
    if args.inputs:
        label_map = {rid: v["label"] for rid, v in fc.load_sealed(args.inputs)[0].items()} or None
    if args.rimor:
        rim = load_rimor(args.rimor, args.inputs)
        label_map = {**(label_map or {}), **{r["root_id"]: r["label"] for r in rim["runs"]}}
    if args.frames and not args.inputs:
        sys.exit("--frames needs --inputs")
    rec = fc.load_records(args.records, label_map)
    if not rec.rows:
        sys.exit("no records found")
    guard = (lambda: None) if args.no_thermal else fc.cool_down
    t0 = fc.cpu_temp_c()
    reg = run_all(rec, args.out, args.rimor, banner, guard, args.inputs,
                  args.records / "store" if args.frames else None)
    write_index(rec, rim, args.out, reg, banner, sequence_cards(rec), args.records, args.rimor,
                {"temp_before_c": t0, "temp_after_c": fc.cpu_temp_c()})
    print(f"wrote {len(reg)} figure entries to {args.out}")


if __name__ == "__main__":
    main()
