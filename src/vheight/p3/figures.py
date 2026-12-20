"""P3-V1 sweep figures F1–F9 (+ F10 frames, offline index) from the P3 placement sweep's records.

    python -m vheight.p3.figures extract --runs RUNS.jsonl --data DIR
    python -m vheight.p3.figures plot --data DIR --scenes SCENES.jsonl --out DIR --code-commit SHA
           [--ik-table CSV] [--frames --runs RUNS.jsonl --roots DIR --store DIR]

All numbers come from `fig_data` (VERIFIED / decided rows, Wilson 95%, tiers never pooled).  X_FAIL / Y_FAIL are
UNKNOWN evidence (non-exhaustive sampler): they are drawn gray/hatched, never red or purple.  Each figure is saved
as PNG + SVG with a CSV of the plotted numbers.  matplotlib only; F10 imports MuJoCo lazily.
"""

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import sys

from ..p2.figures_core import decorate, save, setup_matplotlib
from . import fig_data as fd
from .fig_data import (CATEGORY_ORDER, DECIDED, GROUP_ORDER, K_ORDER, NOMINAL, OUT_OF_DESIGN_K, STEPS, TIERS,
                       TIER_LABEL, TIER_SHORT, axis_rates, axis_value, group, is_verified, on_axis, part_a, rate,
                       wilson)

TIER_COLOR = dict(zip(TIERS, ("#257de0", "#f47230", "#00b894", "#6a4ce2", "#ee7fac", "#7a5c00")))
TIER_MARKER = dict(zip(TIERS, ("o", "s", "D", "^", "v", "P")))
TIER_LS = dict(zip(TIERS, ("-", "-", "--", ":", ":", ":")))
SERIES = ("#257de0", "#f47230", "#00b894", "#6a4ce2", "#ee7fac", "#7a5c00", "#3d3d3d", "#9c6ade")
AXIS_NAME = {"h": "relative shelf height h (cm), lateral u = 0", "u": "lateral position u (cm), height h = 0"}
VER_CF, VER_C = "#2e8b57", "#3a78c2"
CAT_STYLE = {   # category -> (face, hatch, short label)
    "VERIFIED_CONTACT_FREE": (VER_CF, None, "VERIFIED contact-free"),
    "VERIFIED_WITH_CONTACT": (VER_C, None, "VERIFIED with contact"),
    "ABSTAIN": ("#ffffff", None, "ABSTAIN (decision; not executed)"),
    "UNKNOWN": ("#cfcfcf", "xx", "UNKNOWN (runner)"),
    "INVALID_START": ("#f5b942", "oo", "INVALID_START"),
}
_GRAYS = ("#5e5e5e", "#8a8a8a", "#b4b4b4", "#dadada", "#efefef")
for _p, _h in (("X", "////"), ("Y", "\\\\\\\\")):
    for _i, _g in enumerate(GROUP_ORDER):
        CAT_STYLE[f"{_p}: no grasp · {_g}"] = (_GRAYS[_i], _h, f"{_p}_FAIL no grasp · {_g}")
CAT_STYLE["X: execution / connector"] = (_GRAYS[4], "////", "X_FAIL execution / connector")
CAT_STYLE["Y: execution"] = (_GRAYS[4], "\\\\\\\\", "Y_FAIL execution")
NOTE_UNK = "X_FAIL/Y_FAIL = UNKNOWN evidence from a non-exhaustive grasp sampler: not infeasibility."


class Ctx:
    def __init__(self, rows, meta, out, code_commit, scenes=None, banner=None):
        self.rows, self.meta, self.out = rows, meta, Path(out)
        self.code_commit, self.banner, self.scenes = code_commit or "uncommitted", banner, scenes or {}
        self.items = []
        self.tiers = [t for t in TIERS if any(r["tier"] == t and r["dec"] in DECIDED for r in rows)]
        sweep = sorted(meta.get("sweep_git_commits", {}))
        self.sweep_commit = ",".join(c[:12] for c in sweep if c) or "?"

    def footer(self):
        return (f"runs.jsonl sha256 {self.meta['runs_sha256'][:16]} ({self.meta.get('rows', len(self.rows)):,} rows)"
                f" · sweep code {self.sweep_commit} · figure code {self.code_commit[:12]} · vheight.p3.figures")

    def finish(self, fig, name, title, subtitle, caption, table=None, fields=None):
        decorate(fig, None, title, self.banner, subtitle)
        fig.text(0.005, 0.004, self.footer(), fontsize=6.5, color="#444444")
        files = save(fig, self.out, name)
        if table is not None:
            path = self.out / f"{name}.csv"
            with path.open("w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=fields or list(table[0]), extrasaction="ignore")
                w.writeheader()
                w.writerows(table)
            files["csv"] = path.name
        self.items.append({"name": name, "title": title, "caption": caption, "files": files})
        return files


def pct(x):
    return "n/a" if x != x else f"{100 * x:.1f}%"


def n_label(counts):
    lo, hi = min(counts), max(counts)
    return f"n={lo}" if lo == hi else f"n={lo}–{hi}"


def rate_rows(rates, by_name, axis):
    return [{by_name: k[0], axis: k[1], "k": v["k"], "n": v["n"], "rate": round(v["p"], 6),
             "lo95": round(v["lo"], 6), "hi95": round(v["hi"], 6)} for k, v in sorted(rates.items(), key=str)]


def style_axis(ax, axis, ylabel="VERIFIED / decided", ylim=(0, 1.02)):
    ax.set_xticks(STEPS, [f"{s:+g}" for s in STEPS], fontsize=7.5)
    ax.set_xlabel(AXIS_NAME[axis] if axis in AXIS_NAME else axis, fontsize=8.5)
    if ylim:
        ax.set_ylim(*ylim)
    ax.set_ylabel(ylabel, fontsize=8.5)
    ax.grid(axis="y", color="#e6e6e6", lw=0.6)
    ax.axvline(0, color="#222222", lw=0.8, ls=(0, (2, 2)), zorder=0)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)


def line_ci(ax, xs, rs, color, label, marker="o", ls="-", offset=0.0, band=False):
    xs2 = [x + offset for x in xs]
    ps = [r["p"] for r in rs]
    if band:
        ax.fill_between(xs2, [r["lo"] for r in rs], [r["hi"] for r in rs], color=color, alpha=0.15, lw=0)
    else:
        ax.errorbar(xs2, ps, yerr=[[p - r["lo"] for p, r in zip(ps, rs)], [r["hi"] - p for p, r in zip(ps, rs)]],
                    fmt="none", ecolor=color, elinewidth=1, capsize=1.8)
    ax.plot(xs2, ps, color=color, lw=1.8, ls=ls, marker=marker, ms=4.5, mfc=color, mec="white", mew=0.6,
            label=label)


# ------------------------------------------------------------------------------------------- F1 / F2

def sealed_reference(ctx):
    """V3.4 sealed label at nominal, A0 REPAIR scenes (sealed NOOP/ABSTAIN have no X/Y label)."""
    sealed = [s["sealed"] for s in ctx.scenes.values() if s.get("sealed") and s["sealed"]["decision"] == "REPAIR"]
    k = sum(s["outcome"] == "SUCCESS" for s in sealed)
    ours = [r for r in part_a(ctx.rows) if r["tier"] == TIERS[0] and r["dec"] == "REPAIR"
            and (r["u"], r["h"]) == NOMINAL]
    return {"sealed": {"k": k, "n": len(sealed), **dict(zip(("lo", "hi"), wilson(k, len(sealed))))},
            "sweep": rate(ours)}


def fig_rate_axis(ctx, axis, fid):
    plt = setup_matplotlib()
    rates = axis_rates(ctx.rows, axis)
    fig = plt.figure(figsize=(11.5, 5.6))
    ax = fig.add_axes([0.07, 0.13, 0.6, 0.6])
    for i, t in enumerate(ctx.tiers):
        rs = [rates[(t, s)] for s in STEPS]
        line_ci(ax, STEPS, rs, TIER_COLOR[t], f"{TIER_LABEL[t]} ({n_label([r['n'] for r in rs])})",
                TIER_MARKER[t], TIER_LS[t], offset=(i - 2.5) * 0.12)
    style_axis(ax, axis)
    for x in (-10, 10):
        ax.axvline(x, color="#999999", lw=0.6, ls=":", zorder=0)
    ax.text(0.15, 0.02, "nominal\n(P2/V3.4)", fontsize=7, transform=ax.get_xaxis_transform())
    ax.text(10.15, 0.02, "P2 pilot\nrange ±10", fontsize=6.5, color="#666666", transform=ax.get_xaxis_transform())
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0), fontsize=7.5, frameon=False,
              title="tier (n = decided scenes per point)", title_fontsize=7.5)
    ref = sealed_reference(ctx)
    rax = fig.add_axes([0.79, 0.13, 0.17, 0.27])
    vals = [ref["sealed"]["k"] / max(ref["sealed"]["n"], 1), ref["sweep"]["p"]]
    los = [ref["sealed"]["lo"], ref["sweep"]["lo"]]
    his = [ref["sealed"]["hi"], ref["sweep"]["hi"]]
    rax.bar([0, 1], vals, color=["#ffffff", TIER_COLOR[TIERS[0]]], edgecolor="#222222", width=0.6)
    rax.errorbar([0, 1], vals, yerr=[[v - l for v, l in zip(vals, los)], [h - v for v, h in zip(vals, his)]],
                 fmt="none", ecolor="#222222", capsize=3)
    rax.set_xticks([0, 1], [f"V3.4 sealed\nlabel\n{ref['sealed']['k']}/{ref['sealed']['n']}",
                            f"this sweep\nnominal\n{ref['sweep']['k']}/{ref['sweep']['n']}"], fontsize=7)
    rax.set_ylim(0, 1)
    rax.set_title("nominal reference\nA0 REPAIR decisions", fontsize=8)
    for s in ("top", "right"):
        rax.spines[s].set_visible(False)
    table = rate_rows(rates, "tier", axis)
    table.append({"tier": "REF_V34_SEALED_A0_REPAIR", axis: 0.0, "k": ref["sealed"]["k"], "n": ref["sealed"]["n"],
                  "rate": round(vals[0], 6), "lo95": round(los[0], 6), "hi95": round(his[0], 6)})
    table.append({"tier": "SWEEP_NOMINAL_A0_REPAIR", axis: 0.0, "k": ref["sweep"]["k"], "n": ref["sweep"]["n"],
                  "rate": round(vals[1], 6), "lo95": round(los[1], 6), "hi95": round(his[1], 6)})
    what = "relative shelf height" if axis == "h" else "lateral position"
    title = f"{fid} · RIMOR V3.4 X/Y success rate vs {what}, per tier"
    sub = (f"Part A (seed 0, IK seed 7), {'u = 0' if axis == 'h' else 'h = 0'}; VERIFIED (contact-free ∪ with "
           "contact) / decided (REPAIR + NOOP; ABSTAIN excluded); Wilson 95% bars (points offset horizontally for "
           "legibility). Tiers are not pooled; B was seen in V3.4 training, C is outside design (K ≤ 3). " + NOTE_UNK)
    return ctx.finish(fig, f"{fid}_rate_vs_{axis}", title, sub,
                      f"Success rate vs {what} with Wilson 95% CIs per tier; nominal and the V3.4 sealed label marked.",
                      table)


# ------------------------------------------------------------------------------------------- F3

def blue_cmap():
    from matplotlib.colors import LinearSegmentedColormap
    return LinearSegmentedColormap.from_list("vblue", ["#f4f8fd", "#9dc8f7", "#338ced", "#1757ac", "#0e3d7e"])


def fig_cross(ctx):
    plt = setup_matplotlib()
    from matplotlib.patches import Patch, Rectangle
    cmap = blue_cmap()
    nt = len(ctx.tiers)
    ncol = 3
    nrow = (nt + ncol - 1) // ncol
    fig, axes = plt.subplots(nrow, ncol, figsize=(13, 4.6 * nrow + 1.4), squeeze=False)
    sel = [r for r in part_a(ctx.rows) if r["u"] == 0.0 or r["h"] == 0.0]
    rates = {k: rate(v) for k, v in group(sel, "tier", "u", "h").items()}
    table = []
    for ax, t in zip(axes.flat, ctx.tiers):
        for i, u in enumerate(STEPS):
            for j, h in enumerate(STEPS):
                r = rates.get((t, u, h))
                if r is None:
                    ax.add_patch(Rectangle((i, j), 1, 1, fc="white", ec="#d0d0d0", hatch="..", lw=0.3))
                    continue
                ax.add_patch(Rectangle((i, j), 1, 1, fc=cmap(r["p"]), ec="white", lw=0.8))
                ax.text(i + .5, j + .5, f"{100 * r['p']:.0f}", ha="center", va="center", fontsize=6.2,
                        color="white" if r["p"] > 0.55 else "black")
                table.append({"tier": t, "u": u, "h": h, "k": r["k"], "n": r["n"], "rate": round(r["p"], 6),
                              "lo95": round(r["lo"], 6), "hi95": round(r["hi"], 6)})
        ax.add_patch(Rectangle((5, 5), 1, 1, fill=False, ec="black", lw=2))
        ax.set_xlim(0, 11), ax.set_ylim(0, 11), ax.set_aspect("equal")
        ax.set_xticks([i + .5 for i in range(11)], [f"{s:+g}" for s in STEPS], fontsize=6, rotation=90)
        ax.set_yticks([i + .5 for i in range(11)], [f"{s:+g}" for s in STEPS], fontsize=6)
        ax.set_xlabel("lateral u (cm)", fontsize=8), ax.set_ylabel("height h (cm)", fontsize=8)
        n = rates[(t, 0.0, 0.0)]["n"]
        ax.set_title(f"{TIER_LABEL[t]} (n={n} decided scenes per cell)", fontsize=8.5)
        ax.tick_params(length=0)
    for ax in list(axes.flat)[nt:]:
        ax.axis("off")
    sm = plt.cm.ScalarMappable(cmap=cmap)
    cb = fig.colorbar(sm, ax=axes.ravel().tolist(), fraction=0.02, pad=0.02)
    cb.set_label("VERIFIED / decided (cell text = %)", fontsize=8)
    fig.legend(handles=[Patch(fc="white", ec="#b0b0b0", hatch="..", label="not measured (off-axis; no data, "
                                                                           "no interpolation)"),
                        Patch(fc="white", ec="black", lw=2, label="nominal (0, 0)")],
               loc="lower center", ncol=2, frameon=False, fontsize=8, bbox_to_anchor=(0.45, 0.03))
    fig.subplots_adjust(bottom=0.12, right=0.9)
    title = "F3 · Measured cross: the two axial sweeps on the (u, h) plane, per tier"
    sub = ("Only the 21 measured placements (h-sweep at u = 0, u-sweep at h = 0) are filled; the 100 off-axis cells were "
           "not run and are left blank with a dot hatch. No interaction (u × h) effect can be read from this map. "
           "Part A, seed 0; VERIFIED / decided. " + NOTE_UNK)
    return ctx.finish(fig, "F3_cross_map", title, sub,
                      "Cross-shaped (u, h) map: only the 21 measured cells are filled; off-axis cells are not measured.",
                      table)


def fig_k_heatmap(ctx, axis):
    plt = setup_matplotlib()
    cmap = blue_cmap()
    sel = [r for r in part_a(ctx.rows) if on_axis(r, axis)]
    rates = {k: rate(v) for k, v in group(sel, "tier", "K", lambda r: axis_value(r, axis)).items()}
    rowkeys = [(t, k) for t in ctx.tiers for k in K_ORDER if (t, k, 0.0) in rates and rates[(t, k, 0.0)]["n"]]
    fig, ax = plt.subplots(figsize=(12, 0.34 * len(rowkeys) + 2.6))
    fig.subplots_adjust(left=0.2, right=0.95, bottom=0.08)
    table = []
    for j, (t, k) in enumerate(rowkeys):
        for i, s in enumerate(STEPS):
            r = rates[(t, k, s)]
            y = len(rowkeys) - 1 - j
            ax.add_patch(plt.Rectangle((i, y), 1, 1, fc=cmap(r["p"]), ec="white", lw=0.8))
            ax.text(i + .5, y + .5, f"{100 * r['p']:.0f}", ha="center", va="center", fontsize=6.5,
                    color="white" if r["p"] > 0.55 else "black")
            table.append({"tier": t, "K": k, axis: s, "k": r["k"], "n": r["n"], "rate": round(r["p"], 6),
                          "lo95": round(r["lo"], 6), "hi95": round(r["hi"], 6)})
    labels = []
    for t, k in rowkeys:
        flag = " (outside design)" if k in OUT_OF_DESIGN_K else ""
        labels.append(f"{TIER_SHORT[t]} · K={k}{flag} · n={rates[(t, k, 0.0)]['n']}")
    ax.set_yticks([len(rowkeys) - 1 - j + .5 for j in range(len(rowkeys))], labels, fontsize=7)
    ax.set_xticks([i + .5 for i in range(11)], [f"{s:+g}" for s in STEPS], fontsize=7.5)
    ax.set_xlim(0, 11), ax.set_ylim(0, len(rowkeys))
    ax.axvline(5, color="black", lw=1.2), ax.axvline(6, color="black", lw=1.2)
    prev = None
    for j, (t, _) in enumerate(rowkeys):
        if prev and t != prev:
            ax.axhline(len(rowkeys) - j, color="black", lw=1.4)
        prev = t
    ax.set_xlabel(AXIS_NAME[axis], fontsize=8.5)
    ax.tick_params(length=0)
    cb = fig.colorbar(plt.cm.ScalarMappable(cmap=cmap), ax=ax, fraction=0.025, pad=0.01)
    cb.set_label("VERIFIED / decided (cell text = %)", fontsize=8)
    what = "height" if axis == "h" else "lateral"
    title = f"F3{'b' if axis == 'h' else 'c'} · Success rate, {what} × scene K (per tier)"
    sub = ("K = the scene's labelled minimal relocation count (NONE = labelled infeasible-without-repair / no K; None = "
           "unlabelled). Rows grouped by tier (black separators); nominal column framed. Part A, VERIFIED / decided. "
           "n = decided scenes per cell (constant along a row). " + NOTE_UNK)
    return ctx.finish(fig, f"F3{'b' if axis == 'h' else 'c'}_{what}_x_K", title, sub,
                      f"{what.capitalize()} × K success-rate heatmap per tier, counts in CSV.", table)


# ------------------------------------------------------------------------------------------- F4

def fig_strata(ctx, key, fid, label):
    plt = setup_matplotlib()
    nt = len(ctx.tiers)
    fig, axes = plt.subplots(2, nt, figsize=(3.1 * nt + 1, 9.4), squeeze=False, sharey=True)
    table = []
    for row, axis in enumerate(("h", "u")):
        sel = [r for r in part_a(ctx.rows) if on_axis(r, axis)]
        rates = {k: rate(v) for k, v in group(sel, "tier", key, lambda r: axis_value(r, axis)).items()}
        for col, t in enumerate(ctx.tiers):
            ax = axes[row][col]
            vals = [v for v in (K_ORDER if key == "K" else (0, 1, 2, 3)) if (t, v, 0.0) in rates
                    and rates[(t, v, 0.0)]["n"]]
            for i, v in enumerate(vals):
                rs = [rates[(t, v, s)] for s in STEPS]
                out = key == "K" and v in OUT_OF_DESIGN_K
                color = SERIES[(K_ORDER.index(v) if key == "K" else v) % len(SERIES)]
                line_ci(ax, STEPS, rs, color, f"{label}={v}{' ⚠ outside design' if out else ''} (n={rs[5]['n']})",
                        marker="os^Dv<>P"[i % 8], ls="--" if out else "-", band=True)
                table += [{"tier": t, key: v, "axis": axis, "value": s, "k": r["k"], "n": r["n"],
                           "rate": round(r["p"], 6), "lo95": round(r["lo"], 6), "hi95": round(r["hi"], 6)}
                          for s, r in zip(STEPS, rs)]
            style_axis(ax, axis, ylabel="VERIFIED / decided" if col == 0 else "")
            ax.set_xlabel(("h (cm), u=0" if axis == "h" else "u (cm), h=0"), fontsize=8)
            ax.set_xticks(STEPS[::2], [f"{s:+g}" for s in STEPS[::2]], fontsize=7)
            if row == 0:
                ax.set_title(TIER_LABEL[t], fontsize=8)
            ax.legend(fontsize=6, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=1)
    fig.subplots_adjust(hspace=0.75, wspace=0.08, bottom=0.14, left=0.06, right=0.99)
    what = "scene K (labelled minimal relocations)" if key == "K" else "decision length L (RIMOR moves; 0 = NOOP)"
    title = f"{fid} · Success rate stratified by {what}"
    sub = ("Top row: height sweep (u = 0); bottom row: lateral sweep (h = 0). Part A, VERIFIED / decided, Wilson 95% "
           "bands. K4/K5 (dashed, ⚠) are outside RIMOR's design (K_max = 3). Tiers not pooled. " + NOTE_UNK)
    return ctx.finish(fig, f"{fid}_by_{key}", title, sub, f"Success rate vs placement stratified by {what}.", table)


# ------------------------------------------------------------------------------------------- F5

def fig_failures(ctx):
    plt = setup_matplotlib()
    from matplotlib.patches import Patch
    nt = len(ctx.tiers)
    fig, axes = plt.subplots(nt, 2, figsize=(12.5, 2.35 * nt + 2.6), squeeze=False)
    table = []
    cats = [c for c in CATEGORY_ORDER if any(fd.category(r) == c for r in ctx.rows)]
    for row, t in enumerate(ctx.tiers):
        for col, axis in enumerate(("h", "u")):
            ax = axes[row][col]
            sel = [r for r in part_a(ctx.rows) if r["tier"] == t and on_axis(r, axis)]
            counts = {s: Counter(fd.category(r) for r in sel if axis_value(r, axis) == s) for s in STEPS}
            bottom = [0] * len(STEPS)
            for c in cats:
                vals = [counts[s][c] for s in STEPS]
                face, hatch, _ = CAT_STYLE[c]
                ax.bar(range(len(STEPS)), vals, bottom=bottom, color=face, hatch=hatch, edgecolor="#555555",
                       linewidth=0.3, width=0.82)
                bottom = [b + v for b, v in zip(bottom, vals)]
                table += [{"tier": t, "axis": axis, "value": s, "category": c, "count": counts[s][c]} for s in STEPS]
            ax.set_xticks(range(len(STEPS)), [f"{s:+g}" for s in STEPS], fontsize=6.5)
            ax.set_xlim(-0.6, len(STEPS) - 0.4)
            ax.axvline(5, color="black", lw=0.8, ls=(0, (2, 2)))
            ax.set_ylabel(f"{TIER_SHORT[t]}: scenes\n({len(sel) // len(STEPS)}/placement)", fontsize=7.5)
            ax.tick_params(labelsize=6.5)
            for s in ("top", "right"):
                ax.spines[s].set_visible(False)
            if row == 0:
                ax.set_title(AXIS_NAME[axis], fontsize=8.5)
            ax.text(0.005, 0.98, TIER_LABEL[t], fontsize=6.8, ha="left", va="top", transform=ax.transAxes,
                    color="#222222", bbox=dict(fc="white", ec="none", alpha=0.85, pad=1))
    handles = [Patch(facecolor=CAT_STYLE[c][0], hatch=CAT_STYLE[c][1], edgecolor="#555555", label=CAT_STYLE[c][2])
               for c in cats]
    fig.legend(handles=handles, loc="lower center", ncol=4, fontsize=7, frameon=False, bbox_to_anchor=(0.5, 0.02))
    fig.subplots_adjust(hspace=0.45, wspace=0.12, bottom=0.07 + 0.012 * (len(cats) // 4 + 1) * 3 / nt,
                        left=0.06, right=0.99)
    title = "F5 · Outcome categories vs placement (stacked counts), per tier and axis"
    sub = ("X_FAIL / Y_FAIL split by reason class: 'no grasp' failures by the dominant blocking group among the failing "
           "query's rejected grasps (shelf board = arm_ceiling/floor_board/other static; out of reach (or structure) = "
           "grasp/hover/chain out of reach — the teacher's message does not separate reach from structure), and "
           "execution failures (executed but not verified, grasp slipped, connector). Gray + hatch = UNKNOWN evidence, "
           "never infeasible. ABSTAIN = decision only (no execution). Part A, seed 0.")
    return ctx.finish(fig, "F5_failure_categories", title, sub,
                      "Stacked counts of verified / failure classes / ABSTAIN vs placement per tier.", table)


# ------------------------------------------------------------------------------------------- F6

def fig_grasps(ctx):
    plt = setup_matplotlib()
    fig = plt.figure(figsize=(14, 9.6))
    gs = fig.add_gridspec(2, 4, height_ratios=[1, 1.05], hspace=0.42, wspace=0.32)
    table = []
    executed = [r for r in part_a(ctx.rows) if r["dec"] in DECIDED and r["tgt"]]
    for col, axis in enumerate(("h", "u")):
        ax = fig.add_subplot(gs[0, 2 * col])
        ax2 = fig.add_subplot(gs[0, 2 * col + 1])
        for i, t in enumerate(ctx.tiers):
            sel = [r for r in executed if r["tier"] == t and on_axis(r, axis)]
            by = group(sel, lambda r: axis_value(r, axis))
            rs, effort = [], []
            for s in STEPS:
                v = by.get((s,), [])
                k = sum(r["tgt"]["feasible"] > 0 for r in v)
                lo, hi = wilson(k, len(v))
                rs.append({"k": k, "n": len(v), "p": k / len(v) if v else float("nan"), "lo": lo, "hi": hi})
                tried = [r["tgt"]["tried"] for r in v if r["tgt"]["feasible"] > 0]
                effort.append(sum(tried) / len(tried) if tried else float("nan"))
                table.append({"tier": t, "axis": axis, "value": s, "target_queries": len(v), "feasible_found": k,
                              "rate": round(rs[-1]["p"], 6), "lo95": round(lo, 6), "hi95": round(hi, 6),
                              "mean_tried_when_found": round(effort[-1], 4)})
            line_ci(ax, STEPS, rs, TIER_COLOR[t], f"{TIER_SHORT[t]} (n={rs[5]['n']})", TIER_MARKER[t], TIER_LS[t],
                    offset=(i - 2.5) * 0.12)
            ax2.plot(STEPS, effort, color=TIER_COLOR[t], marker=TIER_MARKER[t], ls=TIER_LS[t], lw=1.6, ms=4,
                     label=TIER_SHORT[t])
        style_axis(ax, axis, "target query: feasible grasp found", ylim=(0, 1.02))
        ax.set_xticks(STEPS[::2], [f"{s:+g}" for s in STEPS[::2]], fontsize=7)
        ax.legend(fontsize=6.3, frameon=False, loc="lower left")
        style_axis(ax2, axis, "grasps tried until first feasible (mean)", ylim=None)
        ax2.set_xticks(STEPS[::2], [f"{s:+g}" for s in STEPS[::2]], fontsize=7)
        ax2.set_ylim(bottom=0)
        ax2.legend(fontsize=6.3, frameon=False)
        ax.set_title(f"({'a' if axis == 'h' else 'c'}) Y target query, {axis}-sweep", fontsize=8.5)
        ax2.set_title(f"({'b' if axis == 'h' else 'd'}) search effort, {axis}-sweep", fontsize=8.5)
    polar = [(0.0, -12.5), (0.0, 0.0), (0.0, 12.5), (-12.5, 0.0), (12.5, 0.0)]
    import math
    held = [r for r in executed if r["tier"] in TIERS[:2]]
    trainval = [r for r in executed if r["tier"] == TIERS[2]]
    sub_gs = gs[1, :].subgridspec(1, len(polar), wspace=0.35)
    bins = [i * 22.5 for i in range(16)]
    pax, rmax = [], 0.0
    for i, (u, h) in enumerate(polar):
        ax = fig.add_subplot(sub_gs[0, i], projection="polar")
        ns = []
        for pool, name, color in ((held, "held-out A0∪A1", TIER_COLOR[TIERS[0]]),
                                  (trainval, "train/val B", TIER_COLOR[TIERS[2]])):
            az = [r["tgt"]["az"] % 360 for r in pool if (r["u"], r["h"]) == (u, h) and r["tgt"]["az"] is not None]
            c = Counter(round(a / 22.5) % 16 for a in az)
            frac = [c[j] / max(len(az), 1) for j in range(16)]
            rmax = max(rmax, max(frac))
            th = [math.radians(b) for b in bins] + [0.0]
            ax.plot(th, frac + frac[:1], color=color, lw=1.6, label=name)
            ns.append(len(az))
            table += [{"tier": name, "axis": "polar", "value": f"{u:+g}/{h:+g}", "azimuth_deg": b, "count": c[j],
                       "fraction": round(frac[j], 6)} for j, b in enumerate(bins)]
        ax.set_title(f"u={u:+g}, h={h:+g} cm\nn = {ns[0]} held-out · {ns[1]} B", fontsize=8, pad=12)
        ax.tick_params(labelsize=6)
        ax.set_theta_zero_location("E")
        pax.append(ax)
    for ax in pax:
        ax.set_ylim(0, rmax * 1.05)
    hd, lb = pax[0].get_legend_handles_labels()
    fig.legend(hd, lb, loc="lower center", ncol=2, fontsize=7.5, frameon=False, bbox_to_anchor=(0.5, 0.015))
    fig.text(0.5, 0.455, "(e) azimuth (deg, world frame) of the EXECUTED target grasp (first feasible found), fraction "
             "per 22.5° bin; held-out tiers A0∪A1 vs train/val B (not pooled with each other)", ha="center",
             fontsize=8)
    fig.subplots_adjust(bottom=0.09, left=0.05, right=0.99)
    title = "F6 · Grasp feasibility vs placement (Y target query) and executed-grasp azimuths"
    sub = ("The teacher tries grasps in a fixed order and stops at the first feasible one, so 'feasible found' is 0/1 per "
           "query and 'tried' is search effort, not an exhaustive count of feasible grasps. The Y (target) query runs "
           "for every decided row from the planned endpoint cells, so its denominator is all decided rows. Part A.")
    return ctx.finish(fig, "F6_grasp_feasibility", title, sub,
                      "Target-query grasp found rate, search effort and executed-grasp azimuth polar plots.", table,
                      fields=["tier", "axis", "value", "target_queries", "feasible_found", "rate", "lo95", "hi95",
                              "mean_tried_when_found", "azimuth_deg", "count", "fraction"])


# ------------------------------------------------------------------------------------------- F7

def fig_sensitivity(ctx):
    plt = setup_matplotlib()
    nt = len(ctx.tiers)
    diff = fd.differing_counts(ctx.rows)
    fig = plt.figure(figsize=(3.0 * nt + 1, 9.8))
    gs = fig.add_gridspec(3, nt, hspace=0.55, wspace=0.12)
    table = []
    for col, t in enumerate(ctx.tiers):
        ax = fig.add_subplot(gs[0, col])
        for nom, color, name in ((True, VER_CF, "VERIFIED at nominal"), (False, "#9a9a9a", "not VERIFIED at nominal")):
            c = Counter(n for (tt, v, n) in diff.values() if tt == t and v == nom)
            tot = sum(c.values())
            off = -0.2 if nom else 0.2
            ax.bar([x + off for x in range(21)], [c[x] for x in range(21)], width=0.4, color=color,
                   hatch=None if nom else "////", edgecolor="#555555", lw=0.3, label=f"{name} (n={tot})")
            table += [{"panel": "differing", "tier": t, "nominal_verified": nom, "placements_differing": x,
                       "scenes": c[x]} for x in range(21)]
        ax.set_title(TIER_LABEL[t], fontsize=8)
        ax.set_xlabel("placements (of 20) differing from nominal", fontsize=7.5)
        ax.set_ylabel("scenes" if col == 0 else "", fontsize=8)
        ax.set_xticks(range(0, 21, 4))
        ax.tick_params(labelsize=7)
        ax.legend(fontsize=6, frameon=False)
        for row, axis in ((1, "h"), (2, "u")):
            ax = fig.add_subplot(gs[row, col])
            flips = fd.paired_flips(ctx.rows, t)
            xs = [s for s in STEPS if s != 0.0]
            pls = [(0.0, s) if axis == "h" else (s, 0.0) for s in xs]
            s2f = [-flips[p]["s2f"] for p in pls]
            f2s = [flips[p]["f2s"] for p in pls]
            ax.bar(xs, f2s, width=1.9, color="#257de0", label="not VERIFIED → VERIFIED")
            ax.bar(xs, s2f, width=1.9, color="#f47230", hatch="////", edgecolor="white", lw=0.3,
                   label="VERIFIED → not VERIFIED (UNKNOWN evidence)")
            ax.axhline(0, color="black", lw=0.6)
            style_axis(ax, axis, "scenes (vs nominal)" if col == 0 else "", ylim=None)
            ax.set_xticks(STEPS[::2], [f"{s:+g}" for s in STEPS[::2]], fontsize=7)
            ax.set_xlabel(f"{axis} (cm)", fontsize=7.5)
            if col == 0:
                ax.legend(fontsize=6, frameon=False, loc="lower left")
            table += [{"panel": f"flips_{axis}", "tier": t, "placement": f"{p[0]:+g}/{p[1]:+g}",
                       "n": flips[p]["n"], "s2f": flips[p]["s2f"], "f2s": flips[p]["f2s"]} for p in pls]
    fig.subplots_adjust(top=0.86, bottom=0.06, left=0.06, right=0.99)
    title = "F7 · Per-scene sensitivity to placement (paired against the same scene at nominal)"
    sub = ("Top: distribution of the number of the 20 off-nominal placements whose VERIFIED status differs from the "
           "scene's own nominal status (decided scenes, Part A seed 0). Middle/bottom: paired flips per placement along "
           "h (u = 0) and u (h = 0): up = gains, down = losses. Seed-0 only: single-seed flips include sampler noise "
           "(see F9). " + NOTE_UNK)
    return ctx.finish(fig, "F7_scene_sensitivity", title, sub,
                      "Distribution of placements differing from nominal per scene, and paired flip counts.", table,
                      fields=["panel", "tier", "nominal_verified", "placements_differing", "scenes", "placement", "n",
                              "s2f", "f2s"])


# ------------------------------------------------------------------------------------------- F8

def fig_runtime(ctx):
    plt = setup_matplotlib()
    executed = [r for r in part_a(ctx.rows) if r["dec"] in DECIDED and r["cpu"] is not None]
    fig, axes = plt.subplots(1, 4, figsize=(15, 4.8), gridspec_kw={"width_ratios": [1.2, 1.2, 0.9, 1.0]})
    table = []
    for ax, axis in zip(axes[:2], ("h", "u")):
        for L in (0, 1, 2, 3):
            sel = [r for r in executed if r["L"] == L and on_axis(r, axis)]
            qs = [fd.quantiles([r["cpu"] for r in sel if axis_value(r, axis) == s]) for s in STEPS]
            ns = [sum(axis_value(r, axis) == s for r in sel) for s in STEPS]
            color = SERIES[L]
            ax.fill_between(STEPS, [q[0] for q in qs], [q[2] for q in qs], color=color, alpha=0.15, lw=0)
            ax.plot(STEPS, [q[1] for q in qs], color=color, marker="os^D"[L], lw=1.7, ms=4,
                    label=f"L={L}{' (NOOP)' if L == 0 else ''} (n={ns[5]}/pt)")
            table += [{"panel": f"cpu_vs_{axis}", "group": f"L={L}", "value": s, "n": n, "q25": round(q[0], 4),
                       "median": round(q[1], 4), "q75": round(q[2], 4)} for s, q, n in zip(STEPS, qs, ns)]
        style_axis(ax, axis, "CPU-s per job (median, IQR band)", ylim=None)
        ax.set_xticks(STEPS[::2], [f"{s:+g}" for s in STEPS[::2]], fontsize=7)
        ax.set_ylim(bottom=0)
        ax.legend(fontsize=6.5, frameon=False, loc="upper center")
    ks = [k for k in K_ORDER if any(r["K"] == k for r in executed)]
    data = [[r["cpu"] for r in executed if r["K"] == k] for k in ks]
    axes[2].boxplot(data, showfliers=False, widths=0.6, medianprops={"color": "black"})
    axes[2].set_xticks(range(1, len(ks) + 1), [f"{k}\n{len(d)}" for k, d in zip(ks, data)], fontsize=6.5, rotation=45)
    axes[2].set_xlabel("scene K  /  n jobs (all 21 placements)", fontsize=8)
    axes[2].set_ylabel("CPU-s per job", fontsize=8)
    for k, d in zip(ks, data):
        q = fd.quantiles(d)
        table.append({"panel": "cpu_vs_K", "group": f"K={k}", "n": len(d), "q25": round(q[0], 4),
                      "median": round(q[1], 4), "q75": round(q[2], 4)})
    nobj = sorted({r["nobj"] for r in executed})
    for L in (0, 1, 2, 3):
        qs = [fd.quantiles([r["cpu"] for r in executed if r["nobj"] == n and r["L"] == L]) for n in nobj]
        ns = [sum(1 for r in executed if r["nobj"] == n and r["L"] == L) for n in nobj]
        pts = [(n, q[1]) for n, q, c in zip(nobj, qs, ns) if c >= 20]
        axes[3].plot([p[0] for p in pts], [p[1] for p in pts], color=SERIES[L], marker="os^D"[L], lw=1.6, ms=4,
                     label=f"L={L}")
        table += [{"panel": "cpu_vs_nobj", "group": f"L={L}", "value": n, "n": c, "q25": round(q[0], 4),
                   "median": round(q[1], 4), "q75": round(q[2], 4)} for n, q, c in zip(nobj, qs, ns)]
    axes[3].set_xlabel("objects in scene (points with ≥ 20 jobs)", fontsize=8)
    axes[3].set_ylabel("median CPU-s per job", fontsize=8)
    axes[3].legend(fontsize=6.5, frameon=False)
    for ax in axes[2:]:
        ax.set_ylim(bottom=0)
        ax.grid(axis="y", color="#e6e6e6", lw=0.6)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    total = sum(r["cpu"] or 0 for r in ctx.rows) / 3600
    fig.subplots_adjust(bottom=0.16, left=0.05, right=0.99, wspace=0.28)
    title = "F8 · Runtime: CPU-seconds per job vs placement, scene K and object count"
    sub = (f"Executed (decided) jobs of Part A, all tiers (runtime is a cost measure, not a success statistic). Medians "
           f"with interquartile bands; boxes without outliers. Total recorded CPU over all {len(ctx.rows):,} rows "
           f"(A+B, incl. ABSTAIN T0 checks): {total:.1f} CPU-h. Failing jobs stop early, so cost depends on outcome.")
    return ctx.finish(fig, "F8_runtime", title, sub, "CPU-s per job vs placement (by L), K and object count.", table,
                      fields=["panel", "group", "value", "n", "q25", "median", "q75"])


# ------------------------------------------------------------------------------------------- F9

def fig_seeds(ctx):
    plt = setup_matplotlib()
    robust = [r for r in ctx.rows if r["robust"]]
    tiers = [t for t in ctx.tiers if any(r["tier"] == t for r in robust)]
    agree = fd.seed_agreement(ctx.rows)
    fig, axes = plt.subplots(2, len(tiers), figsize=(3.4 * len(tiers) + 1, 9.2), squeeze=False, sharey="row")
    table = []
    for col, t in enumerate(tiers):
        for row, axis in enumerate(("h", "u")):
            ax = axes[row][col]
            sel = [r for r in robust if r["tier"] == t and on_axis(r, axis)]
            for seed, color, mk in ((0, "#257de0", "o"), (1, "#f47230", "s"), (2, "#00b894", "D")):
                by = group([r for r in sel if r["seed"] == seed], lambda r: axis_value(r, axis))
                rs = [rate(by.get((s,), [])) for s in STEPS]
                line_ci(ax, STEPS, rs, color, f"seed {seed} (n={rs[5]['n']})", mk, offset=(seed - 1) * 0.25)
                table += [{"tier": t, "axis": axis, "value": s, "series": f"seed{seed}", "k": r["k"], "n": r["n"],
                           "rate": round(r["p"], 6), "lo95": round(r["lo"], 6), "hi95": round(r["hi"], 6)}
                          for s, r in zip(STEPS, rs)]
            mixed = []
            for s in STEPS:
                pl = (0.0, s) if axis == "h" else (s, 0.0)
                c = agree.get((t, *pl), Counter())
                lo, hi = wilson(c["mixed"], c["n"])
                mixed.append({"k": c["mixed"], "n": c["n"], "p": c["mixed"] / c["n"] if c["n"] else float("nan"),
                              "lo": lo, "hi": hi})
                table.append({"tier": t, "axis": axis, "value": s, "series": "mixed_seeds", "k": c["mixed"],
                              "n": c["n"], "rate": round(mixed[-1]["p"], 6), "lo95": round(lo, 6),
                              "hi95": round(hi, 6), "all3": c["all3"], "none": c["none"]})
            line_ci(ax, STEPS, mixed, "#3d3d3d", f"seeds disagree (mixed) (n={mixed[5]['n']})", "x", "--")
            style_axis(ax, axis, "fraction" if col == 0 else "")
            ax.set_xticks(STEPS[::2], [f"{s:+g}" for s in STEPS[::2]], fontsize=7)
            ax.set_xlabel(f"{axis} (cm)", fontsize=8)
            if row == 0:
                ax.set_title(f"{TIER_LABEL[t]} · robust subset", fontsize=8)
            ax.legend(fontsize=6, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=2)
    fig.subplots_adjust(hspace=0.7, wspace=0.08, bottom=0.12, left=0.06, right=0.99)
    title = "F9 · Seed robustness: RRT/query seeds 0, 1, 2 on the robust subset"
    sub = ("Robust subset (437 scenes, P3-I1 rule), decided rows; seed 0 = Part A, seeds 1–2 = Part B; IK seed 7 "
           "throughout. Colored: VERIFIED / decided per seed (Wilson 95%). Dark dashed: fraction of scenes whose three "
           "seeds disagree (some but not all VERIFIED) at that placement. " + NOTE_UNK)
    return ctx.finish(fig, "F9_seed_robustness", title, sub,
                      "Per-seed success and seed disagreement per placement (robust subset).", table,
                      fields=["tier", "axis", "value", "series", "k", "n", "rate", "lo95", "hi95", "all3", "none"])


def read_ik_table(path):
    with Path(path).open() as f:
        return list(csv.DictReader(f))


def fig_ik(ctx, ik_rows, source_name):
    """F9b: P3-E2 IK robustness pass (table `ik_pass.csv`: group IK_LOW / IK_NOM, tier, u_cm, h_cm, executed,
    verified_default, verified_ikB4_only, verified_unstable).  Per tier; the pooled 'ALL' rows are not drawn."""
    plt = setup_matplotlib()
    from matplotlib.patches import Patch
    rows = [r for r in ik_rows if r["tier"] in TIERS]
    tiers = [t for t in TIERS if any(r["tier"] == t for r in rows)]
    fig, axes = plt.subplots(1, len(tiers), figsize=(max(2.9 * len(tiers) + 1, 12), 5.6), squeeze=False,
                             sharey=True)
    parts = (("stable", VER_CF, None, "VERIFIED (default IK) and still VERIFIED with IK seed 11"),
             ("unstable", "#9fd3b4", "////", "VERIFIED (default IK) but NOT with IK seed 11 (seed-unstable)"),
             ("b4", VER_C, None, "not VERIFIED by default; VERIFIED with 4× IK budget only"),
             ("rest", "#cfcfcf", "\\\\", "not VERIFIED under either (UNKNOWN evidence, not infeasible)"))
    table = []
    for ax, t in zip(axes[0], tiers):
        sel = sorted((r for r in rows if r["tier"] == t),
                     key=lambda r: (r["group"] != "IK_LOW", float(r["h_cm"])))
        labels = []
        for i, r in enumerate(sel):
            n = int(r["executed"])
            vd, b4, un = int(r["verified_default"]), int(r["verified_ikB4_only"]), int(r["verified_unstable"])
            vals = {"stable": vd - un, "unstable": un, "b4": b4, "rest": n - vd - b4}
            bottom = 0.0
            for key, face, hatch, _ in parts:
                frac = vals[key] / n if n else 0.0
                ax.bar(i, frac, bottom=bottom, color=face, hatch=hatch, edgecolor="#555555", lw=0.3, width=0.7)
                if vals[key] and frac > 0.06:
                    ax.text(i, bottom + frac / 2, str(vals[key]), ha="center", va="center", fontsize=6.5,
                            color="white" if key in ("stable", "b4") else "black")
                bottom += frac
            labels.append(f"h={float(r['h_cm']):+g}\n{'nominal ref.' if r['group'] == 'IK_NOM' else ''}\nn={n}")
            table.append({"tier": t, "group": r["group"], "u": r["u_cm"], "h": r["h_cm"], "executed": n,
                          "verified_default": vd, "verified_unstable": un, "verified_ikB4_only": b4,
                          "verified_union": vd + b4, "default_rate": round(vd / n, 6) if n else None,
                          "union_rate": round((vd + b4) / n, 6) if n else None})
        ax.set_xticks(range(len(sel)), labels, fontsize=6.8)
        if any(r["group"] == "IK_NOM" for r in sel):
            ax.axvline(len(sel) - 1.5, color="black", lw=0.8, ls=(0, (2, 2)))
        ax.set_ylim(0, 1)
        ax.set_xlim(-0.6, 3.6)
        ax.set_title(TIER_LABEL[t], fontsize=8)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
    axes[0][0].set_ylabel("fraction of executed (decided) rows", fontsize=8)
    fig.legend(handles=[Patch(facecolor=f, hatch=h, edgecolor="#555555", label=l) for _, f, h, l in parts],
               loc="lower center", ncol=2, fontsize=7.5, frameon=False, bbox_to_anchor=(0.5, 0.01))
    fig.subplots_adjust(bottom=0.27, left=0.06, right=0.99, wspace=0.08)
    title = "F9b · IK robustness pass (P3-E2): default IK vs IK seed 11 vs 4× IK budget"
    sub = (f"Source: P3-E2 table {source_name}. Low heights h ∈ {{−12.5, −10, −7.5}} cm at u = 0 cover all decided "
           "Part-A rows; the nominal reference covers the robustness-subset scenes only (different population, "
           "separated by the dashed line). Default-VERIFIED rows were re-run with IK seed 11, the rest with the 4× IK "
           "budget (P3-K1 ikB4). Counts in bars; main-protocol outcomes are not replaced.")
    return ctx.finish(fig, "F9b_ik_robustness", title, sub,
                      "IK robustness pass: VERIFIED stable / seed-unstable / 4×-IK-only / neither, per tier.", table)


# ------------------------------------------------------------------------------------------- index

def write_index(ctx, extra=None):
    from html import escape
    css = ("body{font:14px system-ui,sans-serif;margin:1.2rem;max-width:1400px;color:#111;background:#fff}"
           ".fig{border:1px solid #ccc;margin:1rem 0;padding:.6rem}.fig img{max-width:100%;height:auto}"
           "small{color:#444}code{font-size:12px}")
    h = [f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>P3 sweep figures</title><style>{css}</style>"
         "</head><body><h1>P3 placement sweep — figures F1–F10</h1>"]
    h.append(f"<p><small>{escape(ctx.footer())}<br>Definitions: VERIFIED = contact-free ∪ with contact; rate = "
             "VERIFIED / decided (REPAIR + NOOP); Wilson 95%; tiers never pooled. X_FAIL / Y_FAIL are UNKNOWN "
             "evidence (non-exhaustive sampler), never infeasibility. Provenance: <a href='provenance.json'>"
             "provenance.json</a>.</small></p><ol>")
    items = ctx.items + list(extra or [])
    for it in items:
        h.append(f"<li><a href='#{escape(it['name'])}'>{escape(it['title'])}</a></li>")
    h.append("</ol>")
    for it in items:
        files = it["files"]
        links = " · ".join(f"<a href='{escape(v)}'>{escape(k)}</a>" for k, v in files.items())
        img = files.get("png")
        h.append(f"<div class='fig' id='{escape(it['name'])}'><h3>{escape(it['title'])}</h3>"
                 f"<p>{escape(it['caption'])}</p><p><small>{links}</small></p>"
                 + (f"<a href='{escape(img)}'><img src='{escape(img)}' alt='{escape(it['title'])}'></a>" if img else "")
                 + "</div>")
    h.append("</body></html>")
    (ctx.out / "index.html").write_text("\n".join(h))
    prov = {"generator": "vheight.p3.figures", "figure_code_commit": ctx.code_commit, **ctx.meta,
            "figures": [{"name": it["name"], "files": it["files"]} for it in items]}
    (ctx.out / "provenance.json").write_text(json.dumps(prov, indent=1, sort_keys=True) + "\n")


def run_all(ctx, ik_table=None, frames=None):
    fig_rate_axis(ctx, "h", "F1")
    fig_rate_axis(ctx, "u", "F2")
    fig_cross(ctx)
    fig_k_heatmap(ctx, "h")
    fig_k_heatmap(ctx, "u")
    fig_strata(ctx, "K", "F4a", "K")
    fig_strata(ctx, "L", "F4b", "L")
    fig_failures(ctx)
    fig_grasps(ctx)
    fig_sensitivity(ctx)
    fig_runtime(ctx)
    fig_seeds(ctx)
    if ik_table:
        fig_ik(ctx, read_ik_table(ik_table), Path(ik_table).name)
    extra = []
    if frames:
        from .fig_frames import render_f10
        extra = render_f10(ctx, **frames)
    write_index(ctx, extra)
    return ctx.items + extra


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extract")
    e.add_argument("--runs", required=True, type=Path)
    e.add_argument("--data", required=True, type=Path)
    p = sub.add_parser("plot")
    p.add_argument("--data", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--scenes", type=Path, help="scenes.jsonl (sealed V3.4 labels for the nominal reference)")
    p.add_argument("--code-commit", default=None)
    p.add_argument("--banner", default=None)
    p.add_argument("--ik-table", type=Path)
    p.add_argument("--e2-tables", type=Path, help="P3-E2 tables dir: cross-check our aggregates against it")
    p.add_argument("--frames", action="store_true")
    p.add_argument("--runs", type=Path)
    p.add_argument("--roots", type=Path)
    p.add_argument("--store", type=Path, help="sweep witness store dir (the runner's OUT/witnesses)")
    a = ap.parse_args(argv)
    if a.cmd == "extract":
        print(json.dumps(fd.extract(a.runs, a.data), indent=1))
        return 0
    rows, meta = fd.load_compact(a.data)
    scenes = {}
    if a.scenes:
        scenes = {s["scene_hash"]: s for s in map(json.loads, a.scenes.open()) if s}
        meta = {**meta, "scenes_sha256": fd.file_sha256(a.scenes)}
    ctx = Ctx(rows, meta, a.out, a.code_commit, scenes, a.banner)
    frames = dict(runs=a.runs, roots=a.roots, store=a.store) if a.frames else None
    if a.e2_tables:
        check = fd.crosscheck_e2(rows, a.e2_tables)
        ctx.meta = {**ctx.meta, "e2_crosscheck": {k: {"checked": v.get("checked"), "absent": v.get("absent", False),
                                                       "mismatches": len(v.get("mismatches", []))}
                                                   for k, v in check.items()}}
        a.out.mkdir(parents=True, exist_ok=True)
        (a.out / "crosscheck_e2.json").write_text(json.dumps(check, indent=1, default=str) + "\n")
    items = run_all(ctx, a.ik_table, frames)
    print(f"{len(items)} figures -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
