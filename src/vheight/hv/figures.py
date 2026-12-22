"""Figures of `rimor-height-v1`, drawn only from the tables that `hv.stats run` wrote (PA13).

    python -m vheight.hv.figures --tables OUT --out DIR [--refmap refmap_identities.csv]

Every figure is a PNG and an SVG with the plotted numbers beside it as CSV; captions.md states n, tier,
endpoint, seeds and interval type. Development or synthetic tables get a visible stamp. Case labels are
neutral; their key stays in OUT/private. Blue marks witnesses, orange failures; an unknown cell is white,
hatched and marked "?", so it cannot be read as a failure.
"""

import argparse
import csv
import json
from pathlib import Path
import textwrap

import numpy as np

from .stats_data import markdown, read_table, text

INK, SOFT, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
BLUE, ORANGE, AQUA, YELLOW, MAGENTA = "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"
PALE_BLUE, PALE_ORANGE, NEUTRAL = "#9dc8f7", "#f9c4a6", "#8a8a8a"
SEQUENTIAL = ("#ffffff", "#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e")
POLICY = {"S1_switch": (BLUE, "-", "S1 switch plans"), "S2_switch_strong": (ORANGE, "-", "S2 switch, strong IK"),
          "R1_seeds": (AQUA, "--", "R1 new seeds"), "R2_strong": (YELLOW, "--", "R2 strong IK"),
          "R3_strong_order": (MAGENTA, "--", "R3 strong IK, new order")}
BUDGET = {"default": (AQUA, "o", "default search"), "ikB4": (BLUE, "s", "ikB4 (stronger search)")}
CHECK = {"none (ikB4)": "unmodified", "all_branches": "all IK branches", "ceiling_relaxed": "planner slab removed",
         "all_branches+ceiling_relaxed": "both changes"}
STAGES = ("CONTACT_FREE", "CONTACT", "X:move1", "X:move2", "X:move3", "X:connector", "Y:target", "INVALID_START",
          "UNKNOWN", "MISSING")
STAGE_NAME = {"CONTACT_FREE": "contact-free", "CONTACT": "with contact", "X:move1": "move 1 fails",
              "X:move2": "move 2 fails", "X:move3": "move 3 fails", "X:connector": "connector fails",
              "Y:target": "target fails", "INVALID_START": "invalid start", "UNKNOWN": "UNKNOWN", "MISSING": "MISSING"}
INTERVAL = "95% percentile bootstrap over scenes within decision-length strata"
STAMP = "SYNTHETIC / DEVELOPMENT DATA"


def number(value):
    return float(value) if value not in ("", None) else np.nan


def cm(value):
    return "nominal" if number(value) == 0 else f"{number(value):+g} cm"


def pyplot():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 9, "axes.edgecolor": AXIS, "axes.labelcolor": SOFT, "xtick.color": SOFT,
                         "ytick.color": SOFT, "text.color": INK, "axes.titlesize": 10, "axes.titlecolor": INK,
                         "axes.spines.top": False, "axes.spines.right": False, "axes.axisbelow": True,
                         "hatch.linewidth": .8, "svg.hashsalt": "rimor-height-v1", "svg.fonttype": "none"})
    return plt


class Book:
    """Tables in, figures and captions out."""

    def __init__(self, tables, out):
        self.dir, self.out = Path(tables), Path(out)
        self.meta = json.loads((self.dir / "meta.json").read_text())
        self.captions = []
        self.out.mkdir(parents=True, exist_ok=True)

    def table(self, name, **where):
        path = self.dir / "tables" / f"{name}.csv"
        rows = read_table(path) if path.exists() else []
        return [r for r in rows if all(r[k] == str(v) for k, v in where.items())]

    def tiers(self):
        return list(self.meta["tiers"])

    def finish(self, fig, name, title, caption, rows, top=None):
        """Title above, caption below, stamp across the top edge, numbers to CSV."""
        import matplotlib.pyplot as plt
        width, height = fig.get_size_inches()
        lines = textwrap.wrap(caption, int(width * 15.5))
        stamp = self.meta["stamp"]
        fig.text(.012, 1 - .12 / height - (.32 / height if stamp else 0), title, fontsize=12, weight="bold", va="top")
        if stamp:
            fig.text(.5, 1 - .05 / height, stamp, ha="center", va="top", fontsize=9, weight="bold", color="white",
                     bbox={"boxstyle": "square,pad=0.3", "fc": "#191919", "ec": "none"}, zorder=20)
            fig.text(.5, .5, stamp, ha="center", va="center", fontsize=min(30, 3.2 * width), color="#000000", alpha=.07,
                     rotation=18, weight="bold", zorder=19)
        fig.text(.012, .08 / height, "\n".join(lines), fontsize=7.5, color=SOFT, va="bottom", linespacing=1.3)
        for kind in ("png", "svg"):
            fig.savefig(self.out / f"{name}.{kind}", dpi=150, facecolor="white",
                        metadata={"Date": None} if kind == "svg" else {"Software": None})
        plt.close(fig)
        fields = list(dict.fromkeys(k for r in rows for k in r))
        with (self.out / f"{name}.csv").open("w", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(fields)
            writer.writerows([text(r.get(f)) for f in fields] for r in rows)
        self.captions.append(f"## {name}\n\n**{title}**" + (f" **[{stamp}]**" if stamp else "") + f"\n\n{caption}\n")


def layout(plt, width, height, columns, left=.75, right=.3, wspace=.12, bottom=1.12, rows=1, hspace=.35, **kwargs):
    """Axes grid with margins in inches; the bottom margin holds the axis title and the caption."""
    fig, axes = plt.subplots(rows, columns, figsize=(width, height), squeeze=False, **kwargs)
    fig.subplots_adjust(left=left / width, right=1 - right / width, top=1 - 1.15 / height, bottom=bottom / height,
                        wspace=wspace, hspace=hspace)
    return fig, axes


def spread(values, gap):
    """Move label positions apart so that neighbours differ by at least ``gap``."""
    order = np.argsort(values, kind="stable")
    placed = np.array(values, float)
    for a, b in zip(order, order[1:]):
        placed[b] = max(placed[b], placed[a] + gap)
    return placed - (placed.mean() - np.mean(values))


def whisker(ax, x, y, lo, hi, color, marker="o", vertical=True, hollow=False, size=7):
    line = ([x, x], [lo, hi]) if vertical else ([lo, hi], [y, y])
    ax.plot(*line, color=color, lw=2, solid_capstyle="round", zorder=3)
    ax.plot([x], [y], marker, ms=size, mfc="white" if hollow else color, mec=color if hollow else "white",
            mew=1.5, zorder=4)

# ---------------------------------------------------------------------------- 1 height curves


def height_curves(book, plt, tier):
    rows = [r for r in book.table("A_rates", tier=tier) if r["status"] != "NOT_IN_MANIFEST"]
    mean = [r for r in rows if r["ik_seed"].startswith("mean")]
    single = not mean        # development rows may hold one IK seed only
    use = [r for r in rows if r["rrt_seed"] == "0"] if single else mean
    if not use:
        return False
    fig, axes = layout(plt, 9.2, 5.1, 2, sharey=True, right=.95)
    seeds = [r for r in rows if r["rrt_seed"] == "0" and not r["ik_seed"].startswith("mean")]
    for ax, endpoint, title in zip(axes[0], ("CF", "VERIFIED"), ("Contact-free (primary)", "Verified, contact allowed")):
        for shift, (budget, (color, marker, label)) in zip((-.18, .18), BUDGET.items()):
            line = sorted((r for r in use if (r["endpoint"], r["budget"]) == (endpoint, budget)),
                          key=lambda r: number(r["h_cm"]))
            if not line:
                continue
            x = [number(r["h_cm"]) + shift for r in line]
            ax.plot(x, [number(r["estimate"]) for r in line], color=color, lw=2, zorder=2)
            for a, r in zip(x, line):
                whisker(ax, a, number(r["estimate"]), number(r["lo95"]), number(r["hi95"]), color, marker)
            if not single:
                part = [r for r in seeds if (r["endpoint"], r["budget"]) == (endpoint, budget)]
                ax.plot([number(r["h_cm"]) + shift for r in part], [number(r["estimate"]) for r in part], "_",
                        color=color, ms=9, mew=1.2, alpha=.75, zorder=3)
            if endpoint == "VERIFIED":
                last = line[-1]
                other = [number(r["estimate"]) for r in use if r["endpoint"] == endpoint and r["h_cm"] == last["h_cm"]
                         and r["budget"] != budget]
                y = number(last["estimate"])
                if other and abs(other[0] - y) < 9:
                    y = (other[0] + y) / 2 + (4.5 if y >= other[0] else -4.5)
                ax.annotate("ikB4" if budget == "ikB4" else "default", (x[-1] + .9, y), va="center", fontsize=9,
                            annotation_clip=False)
        ax.set(title=title, ylim=(0, 100), xlabel="shelf height against nominal (cm)")
        ax.set_xticks(sorted({number(r["h_cm"]) for r in use}))
        ax.tick_params(axis="x", labelsize=7.5)
        ax.grid(axis="y", color=GRID, lw=.8)
        ax.axvline(0, color=AXIS, lw=1, zorder=0)
    axes[0, 0].set_ylabel("plan verified (% of scenes, weighted)")
    handles = [plt.Line2D([], [], color=c, marker=m, lw=2, mec="white", label=l) for c, m, l in BUDGET.values()]
    if not single:
        handles.append(plt.Line2D([], [], color=SOFT, marker="_", ls="", ms=9, label="single IK seed"))
    fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(.08, 1 - .62 / 5.1), ncol=3, frameon=False, fontsize=8)
    names = sorted({r["ik_seed"] for r in use})
    book.finish(fig, f"height_curves_{tier}", "Verified rate by shelf height, before and after the stronger IK search",
                f"Tier {tier}, n = {use[0]['n_scenes']} scenes, baseline plan. Points: IK seeds {', '.join(names)} at RRT "
                f"seed 0. Bars: {INTERVAL}. Rates are weighted by the source tier's decision lengths. A trial "
                "without a witness is not shown to be infeasible.", use + ([] if single else seeds))
    return True

# ---------------------------------------------------------------------------- 2 paired failure stages


def failure_stages(book, plt, tier):
    rows = book.table("A_paired_failure_stages", tier=tier, ik_seed="7", rrt_seed="0")
    rows = [r for r in rows if number(r["abs_h_cm"]) == 12.5]
    budgets = [b for b in BUDGET if any(r["budget"] == b for r in rows)]
    if not rows:
        return False
    used = [s for s in STAGES if any(s in (r["stage_at_lower"], r["stage_at_higher"]) for r in rows)]
    fig, axes = layout(plt, 5.0 * len(budgets) + 1.2, 5.7, len(budgets), left=1.55, bottom=1.75, wspace=.08, sharey=True)
    top = max(int(r["k"]) for r in rows)
    from matplotlib.colors import LinearSegmentedColormap
    blues = LinearSegmentedColormap.from_list("blues", SEQUENTIAL[1:])
    for ax, budget in zip(axes[0], budgets):
        cells = {(r["stage_at_lower"], r["stage_at_higher"]): int(r["k"]) for r in rows if r["budget"] == budget}
        n = sum(cells.values())
        for i, low in enumerate(used):
            for j, high in enumerate(used):
                k = cells.get((low, high), 0)
                odd = {"UNKNOWN", "MISSING"} & {low, high}
                ax.add_patch(plt.Rectangle((j - .48, i - .48), .96, .96, lw=0 if not odd else .5, ec=NEUTRAL,
                                           fc="white" if odd else blues(k / top) if k else "#f6f6f6",
                                           hatch="////" if odd else None))
                if low == high:
                    ax.add_patch(plt.Rectangle((j - .45, i - .45), .9, .9, fc="none", ec=SOFT, lw=1.2, zorder=3))
                if k:
                    ax.text(j, i, k, ha="center", va="center", fontsize=10, color="white" if k / top > .55 and not odd
                            else INK, bbox={"fc": "white", "ec": "none", "pad": 1} if odd else None)
        ax.set(xlim=(-.5, len(used) - .5), ylim=(len(used) - .5, -.5), title=f"{BUDGET[budget][2]}, n = {n}",
               xlabel="same scene at +12.5 cm")
        ax.set_xticks(range(len(used)), [STAGE_NAME[s] for s in used], rotation=35, ha="right")
        ax.set_yticks(range(len(used)), [STAGE_NAME[s] for s in used])
        ax.tick_params(length=0)
        ax.spines[["left", "bottom"]].set_visible(False)
    axes[0, 0].set_ylabel("at −12.5 cm")
    book.finish(fig, f"failure_stages_{tier}", "Where the same plan stops at −12.5 cm and at +12.5 cm",
                f"Tier {tier}, baseline plan, IK seed 7, RRT seed 0. Counts of scenes, unweighted, no interval. Each "
                "scene is in one cell; outlined cells mean the same result at both heights. A failed stage "
                "means that the finite search found no witness there, not that none exists. Hatched: unknown.",
                [r for r in rows if r["budget"] in budgets])
    return True

# ---------------------------------------------------------------------------- 3 grasp overlap (HV-3 table)


def read_refmap(path):
    """{(check, budget, row, col): {height: set of (azimuth, level)}}; needs only the identity columns."""
    table, heights = {}, []
    with open(path, newline="") as handle:
        reader = csv.DictReader(handle)
        need = {"check", "budget", "row", "col", "azimuth", "level"}
        if not need <= set(reader.fieldnames or ()):
            return None, []
        names = {f: float(f[2:]) for f in reader.fieldnames if f.startswith("h=")}
        heights = sorted(names.values())
        for r in reader:
            cell = table.setdefault((r["check"], r["budget"], int(r["row"]), int(r["col"])), {h: set() for h in heights})
            for f, h in names.items():
                if r[f] == "reachable":
                    cell[h].add((r["azimuth"], r["level"]))
    return table, heights


def grasp_overlap(book, plt, path, budget="default"):
    table, heights = read_refmap(path)
    if not table or not {-12.5, 12.5} <= set(heights):
        return False
    checks = [c for c in ("primary", "ceiling_relaxed") if any(k[:2] == (c, budget) for k in table)]
    from matplotlib.colors import LinearSegmentedColormap
    blues = LinearSegmentedColormap.from_list("blues", SEQUENTIAL)
    fig, axes = layout(plt, 8.6, 2.75 * len(checks) + 2.1, 3, rows=len(checks), left=1.5, bottom=1.25, wspace=.1, hspace=.28)
    parts = (("low", "only at −12.5 cm"), ("both", "at both heights"), ("high", "only at +12.5 cm"))
    out = []
    for i, check in enumerate(checks):
        for j, (part, title) in enumerate(parts):
            grid = np.zeros((6, 6), int)
            for (c, b, row, col), by_height in table.items():
                if (c, b) == (check, budget):
                    low, high = by_height[-12.5], by_height[12.5]
                    grid[row, col] = len({"low": low - high, "both": low & high, "high": high - low}[part])
                    out.append({"check": check, "budget": budget, "row": row, "col": col, "part": part,
                                "grasps": grid[row, col], "of": 32})
            ax = axes[i, j]
            ax.imshow(grid, cmap=blues, vmin=0, vmax=32)
            for r in range(6):
                for c in range(6):
                    ax.text(c, r, grid[r, c], ha="center", va="center", fontsize=8,
                            color="white" if grid[r, c] > 15 else INK)
            ax.set_title(f"{title}: {grid.sum()}", fontsize=9.5)
            ax.set_xticks(range(6)), ax.set_yticks(range(6))
            ax.tick_params(length=0, labelsize=7.5)
            ax.spines[:].set_visible(False)
            if i == len(checks) - 1:
                ax.set_xlabel("shelf column")
        axes[i, 0].set_ylabel(f"{'original checks' if check == 'primary' else CHECK[check]}\n\nshelf row")
    book.finish(fig, "grasp_overlap", "Reference-cylinder grasps reachable at −12.5 cm, at +12.5 cm, or at both",
                f"Cells show grasps out of 32 (azimuth × level); panel titles give totals out of {36 * 32}. One reference "
                f"cylinder, no other objects, IK budget {budget}, IK seed 7. Deterministic map, not a scene sample, so no "
                "interval. It tests reach and approach only, not a complete transfer. 'Planner slab removed' is a "
                "modified check.", out)
    return True

# ---------------------------------------------------------------------------- 4 crossover matrices


def crossover_matrices(book, plt, tier, limit=12):
    rows = book.table("C_crossover_matrix", tier=tier)
    cases = list(dict.fromkeys(r["case"] for r in rows))
    if not cases:
        return False
    shown = cases[:limit]
    columns = min(4, len(shown))
    lines = int(np.ceil(len(shown) / columns))
    fig, axes = layout(plt, max(7.6, 2.75 * columns + 1.2), 2.05 * lines + 2.45, columns, rows=lines, left=1.0,
                       bottom=1.3, wspace=.42, hspace=.42)
    style = {"VERIFIED_CONTACT_FREE": (BLUE, ""), "VERIFIED_WITH_CONTACT": (PALE_BLUE, "c")}
    for ax in axes.flat[len(shown):]:
        ax.set_visible(False)
    for ax, case in zip(axes.flat, shown):
        part = [r for r in rows if r["case"] == case]
        heights = sorted({number(r["h_cm"]) for r in part})
        pairs = list(dict.fromkeys((r["ik_seed"], r["rrt_seed"]) for r in part))
        slots = sorted({int(r["slot"]) for r in part})
        for r in part:
            x = heights.index(number(r["h_cm"])) * (len(pairs) + .5) + pairs.index((r["ik_seed"], r["rrt_seed"]))
            y = slots.index(int(r["slot"]))
            unknown = r["outcome"] in ("UNKNOWN", "MISSING", "NOT_RUN")
            color, mark = ("white", "?") if unknown else style.get(r["outcome"], (PALE_ORANGE, "×"))
            ax.add_patch(plt.Rectangle((x - .46, y - .46), .92, .92, fc=color, ec=NEUTRAL if unknown else "white",
                                       lw=.6, hatch="////" if unknown else None))
            if mark:
                ax.text(x, y, mark, ha="center", va="center", fontsize=8, color=INK, bbox={
                    "fc": "white", "ec": "none", "pad": .5} if unknown else None)
        roles = {int(r["slot"]): r["role"] for r in part}
        ax.set_yticks(range(len(slots)), [f"{roles[s] + '  ' if roles[s] else ''}P{s}" for s in slots], fontsize=8)
        for label, s in zip(ax.get_yticklabels(), slots):
            label.set_fontweight("bold" if roles[s] else "normal")
            label.set_color(INK if roles[s] else SOFT)
        ax.set_xticks([k * (len(pairs) + .5) + (len(pairs) - 1) / 2 for k in range(len(heights))],
                      [f"{h:+g}" if h else "0" for h in heights], fontsize=8)
        ax.set(xlim=(-.6, len(heights) * (len(pairs) + .5) - 1), ylim=(len(slots) - .4, -.6))
        ax.set_title(f"case {case} · {part[0]['L']} move{'s' if part[0]['L'] != '1' else ''}", fontsize=8.5)
        ax.tick_params(length=0)
        ax.spines[:].set_visible(False)
    fig.supxlabel("shelf height (cm); one column per seed pair", fontsize=9, color=SOFT, y=.85 / fig.get_figheight())
    keys = [plt.Rectangle((0, 0), 1, 1, fc=c, ec=e, hatch=h, label=l) for c, e, h, l in (
        (BLUE, "white", None, "contact-free witness"), (PALE_BLUE, "white", None, "c  verified with contact"),
        (PALE_ORANGE, "white", None, "×  no witness found"), ("white", NEUTRAL, "////", "?  unknown or missing"))]
    fig.legend(handles=keys, loc="upper left", bbox_to_anchor=(.005, 1 - .62 / fig.get_figheight()), ncol=4,
               frameon=False, fontsize=8)
    null = {r["quantity"]: r for r in book.table("C_crossover_null", tier=tier)}
    chance = null.get("scenes with a crossover, primary rule")
    extra = (f" If a plan's success did not depend on height, {number(chance['null_mean']):.1f} of {chance['n_scenes']} "
             f"scenes would show a crossover by chance; {number(chance['observed']):.0f} do." if chance else "")
    book.finish(fig, f"crossover_matrices_{tier}", "Every trial of the scenes selected as plan crossovers",
                f"Tier {tier}. {len(shown)} of {len(cases)} selected scenes, first in the fixed hash order. P0 is the original "
                "plan; bold A and B are the selected pair. Default search, seed pairs "
                + ", ".join(f"({a}, {b})" for a, b in dict.fromkeys((r['ik_seed'], r['rrt_seed']) for r in rows))
                + ". Single trials, no interval. These scenes were selected for this pattern." + extra,
                [r for r in rows if r["case"] in shown])
    return True

# ---------------------------------------------------------------------------- 5 success against CPU


def success_cpu(book, plt, tier):
    rows = book.table("D_success_vs_cpu", tier=tier)
    if not rows:
        return False
    heights = [h for h in dict.fromkeys(r["h_cm"] for r in rows) if h != "mean"]
    panels = heights + ["mean"]
    fig, axes = layout(plt, 3.1 * len(panels) + 2.3, 4.9, len(panels), sharey=True, right=1.95, wspace=.1)
    base = number(book.meta["base_cpu_s"])
    for ax, h in zip(axes[0], panels):
        ends = {}
        for policy, (color, dash, label) in POLICY.items():
            line = [r for r in rows if (r["policy"], r["h_cm"]) == (policy, h)]
            if line:
                ax.step([number(r["cpu_s"]) for r in line], [number(r["success_pct"]) for r in line], where="post",
                        color=color, lw=2, ls=dash)
                ends[label] = number(line[-1]["success_pct"])
        for m in book.meta["budget_multiples"]:
            ax.axvline(m * base, color=AXIS, lw=1, zorder=0)
            ax.text(m * base, 101, f"{m}×B", ha="center", fontsize=7.5, color=SOFT)
        ax.set(xlim=(0, None), ylim=(0, 100), xlabel="process CPU (s)")
        ax.set_title("mean of heights" if h == "mean" else cm(h), pad=14)
        ax.grid(axis="y", color=GRID, lw=.8)
        if h == "mean":
            right = ax.get_xlim()[1]
            for (label, y), at in zip(ends.items(), spread(list(ends.values()), 6.5)):
                ax.plot([right, right * 1.03], [y, at], color=AXIS, lw=.8, clip_on=False)
                ax.text(right * 1.045, at, label, va="center", fontsize=8.5, clip_on=False)
    axes[0, 0].set_ylabel("scenes with a contact-free witness (%)")
    fig.legend(handles=[plt.Line2D([], [], color=c, ls=d, lw=2, label=l) for c, d, l in POLICY.values()],
               loc="upper left", bbox_to_anchor=(.04, 1 - .58 / 4.9), ncol=5, frameon=False, fontsize=8)
    n = sum(1 for _ in rows) and int(rows[0]["n"])
    book.finish(fig, f"success_vs_cpu_{tier}", "Contact-free success against CPU for the five retry policies",
                f"Tier {tier}, n = {n} REPAIR scenes per height, weighted. B = {base:g} s. Only attempts finished inside the "
                "budget count; failed and interrupted attempts are charged. Curves carry no interval; paired "
                "differences with intervals are in D_contrasts. Solid: policies that switch plans. Seed pairs follow "
                "the frozen cycle.", rows)
    return True

# ---------------------------------------------------------------------------- 6 modified checks


def modified_gap(book, plt, tier):
    rows = [r for r in book.table("F_gap", tier=tier, endpoint="CF") if r["quantity"] in ("gap", "gap removed")
            and r["status"] != "NOT_IN_MANIFEST"]
    changes = [r for r in book.table("F_changes", tier=tier, endpoint="CF")
               if r["population"].startswith("all") and r["status"] != "NOT_IN_MANIFEST"]
    if not rows:
        return False
    fig, axes = plt.subplots(1, 2, figsize=(10.2, 4.7), gridspec_kw={"width_ratios": (1.25, 1)})
    fig.subplots_adjust(left=1.65 / 10.2, right=.98, top=1 - 1.15 / 4.7, bottom=1.12 / 4.7, wspace=.2)
    names = [n for n in CHECK if any(r["modified_check"] == n for r in rows)]
    ax = axes[0]
    for i, name in enumerate(names):
        r = next(r for r in rows if r["modified_check"] == name and r["quantity"] == "gap")
        whisker(ax, number(r["estimate"]), i, number(r["lo95"]), number(r["hi95"]), NEUTRAL if i == 0 else BLUE,
                vertical=False)
        ax.text(number(r["estimate"]), i - .22, f"{number(r['estimate']):.1f}", ha="center", fontsize=8.5, zorder=5,
                bbox={"fc": "white", "ec": "none", "pad": .8})
        if i == 0:
            ax.axvline(number(r["estimate"]) / 2, color=ORANGE, lw=1.5, ls="--", zorder=1)
            ax.text(number(r["estimate"]) / 2, len(names) - .42, "half of the\nunmodified gap", fontsize=7.5, color=SOFT,
                    ha="center", va="top", bbox={"fc": "white", "ec": "none", "pad": .8})
    ax.set_yticks(range(len(names)), [CHECK[n] for n in names])
    ax.set(ylim=(len(names) + .15, -.6), title="Gap between +12.5 and −12.5 cm", xlabel="percentage points")
    ax.axvline(0, color=AXIS, lw=1, zorder=0)
    ax.grid(axis="x", color=GRID, lw=.8)
    ax, colors = axes[1], dict(zip(list(CHECK)[1:], (AQUA, BLUE, ORANGE)))
    for j, name in enumerate(names[1:]):
        part = sorted((r for r in changes if r["modified_check"] == name), key=lambda r: number(r["h_cm"]))
        for i, r in enumerate(part):
            whisker(ax, i + .2 * (j - 1), number(r["estimate"]), number(r["lo95"]), number(r["hi95"]), colors[name],
                    "osD"[j], size=6.5)
        ax.set_xticks(range(len(part)), [cm(r["h_cm"]) for r in part])
    ax.axhline(0, color=AXIS, lw=1, zorder=0)
    ax.grid(axis="y", color=GRID, lw=.8)
    ax.margins(y=.28)
    ax.set_title("Paired change of the rate (pp)")
    ax.legend(handles=[plt.Line2D([], [], color=colors[n], marker="osD"[j], lw=2, mec="white", label=CHECK[n])
                       for j, n in enumerate(names[1:])], frameon=False, fontsize=7.5, loc="upper right")
    n = rows[0]["n_scenes"]
    book.finish(fig, f"modified_check_gap_{tier}", "What the modified checks change",
                f"Tier {tier}, n = {n} scenes, baseline plan, contact-free endpoint, ikB4, IK seed 7, RRT seed 0. Bars: "
                f"{INTERVAL}. Modified checks break a rule of the planner or its search and never enter a primary rate. "
                "'Planner slab removed' keeps every physical check.", rows + changes)
    return True

# ---------------------------------------------------------------------------- 7 each height against nominal


def against_nominal(book, plt, tier):
    """The low and the high side apart: a small gap between them is not a small effect of height (PA23)."""
    sweep = [r for r in book.table("A_against_nominal", tier=tier, outcome="CF", stratum="weighted")]
    mean = [r for r in sweep if r["seeds"].startswith("mean")]
    sweep = mean or [r for r in sweep if r["seeds"] == "(7, 0)"]
    checks = [r for r in book.table("F_against_nominal", tier=tier, outcome="CF", stratum="weighted")
              if r["scenes"].startswith("all")]
    if not sweep:
        return False
    fig, axes = plt.subplots(1, 2, figsize=(10.2, 4.9), sharey=True, gridspec_kw={"width_ratios": (1.5, 1)})
    fig.subplots_adjust(left=.75 / 10.2, right=.98, top=1 - 1.15 / 4.9, bottom=1.32 / 4.9, wspace=.06)
    ax = axes[0]
    for k, (budget, (color, marker, label)) in enumerate(BUDGET.items()):
        part = sorted((r for r in sweep if r["budget"] == budget), key=lambda r: number(r["h_cm"]))
        for side in (-1, 1):
            half = [r for r in part if side * number(r["h_cm"]) > 0]
            x = [number(r["h_cm"]) + .22 * (2 * k - 1) for r in half]
            ax.plot(x, [number(r["estimate"]) for r in half], color=color, lw=1.5, zorder=2)
            for a, r in zip(x, half):
                whisker(ax, a, number(r["estimate"]), number(r["lo95"]), number(r["hi95"]), color, marker, size=6)
        ax.plot([], [], color=color, marker=marker, mec="white", lw=1.5, label=label)
    ax.set(title="Shelf-height sweep (Experiment A)", xlabel="relative shelf height (cm)",
           ylabel="change against nominal height (pp)")
    ax.legend(frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(.5, -.17), ncol=2)
    ax, names = axes[1], [n for n in CHECK if any(r["modified_check"] == n for r in checks)]
    heights = sorted({number(r["h_cm"]) for r in checks})
    for j, (name, color) in enumerate(zip(names, (NEUTRAL, AQUA, BLUE, ORANGE))):
        for r in (r for r in checks if r["modified_check"] == name):
            whisker(ax, heights.index(number(r["h_cm"])) + .16 * (j - 1.5), number(r["estimate"]), number(r["lo95"]),
                    number(r["hi95"]), color, "Dos^"[j], size=6.5)
        ax.plot([], [], color=color, marker="Dos^"[j], mec="white", lw=2, label=CHECK[name])
    ax.set_xticks(range(len(heights)), [cm(h) for h in heights])
    ax.set(title="Modified checks, each against its own nominal", xlim=(-.6, max(len(heights), 1) - .4))
    if names:
        ax.legend(frameon=False, fontsize=7.5, loc="upper center", bbox_to_anchor=(.5, -.1), ncol=2)
    for ax in axes:
        ax.axhline(0, color=AXIS, lw=1.2, zorder=1)
        ax.grid(axis="y", color=GRID, lw=.8)
    n = sweep[0]["n_scenes"]
    book.finish(fig, f"against_nominal_{tier}", "Change of success at each height against nominal height",
                f"Tier {tier}, n = {n} scenes, baseline plan, contact-free endpoint, paired by scene and weighted by decision "
                f"length. Left: {'mean of IK seeds 7 and 11' if mean else 'IK seed 7'}, RRT seed 0. Right: ikB4, IK seed 7, RRT "
                f"seed 0, n = {checks[0]['n_scenes'] if checks else 0}. Bars: {INTERVAL}. If both sides are below 0, the gap between +12.5 and −12.5 cm can be near 0 although "
                "height matters.", sweep + checks)
    return True

# ---------------------------------------------------------------------------- 8 held-out gains


GAINS = (("FIXED_MINUS_ORIGINAL", "Best single plan − original", BLUE), ("ALTERNATIVE_MINUS_ORIGINAL",
         "Best single alternative − original", BLUE), ("P2", "Plan per height − best single plan (P2)", ORANGE),
         ("P2_POOLED_TIES", "  same, ties use all heights", ORANGE), ("P2_MATCHED",
         "Height-specific information in the trials", NEUTRAL), ("IN_SAMPLE", "In-sample gap (optimistic)", NEUTRAL))


def held_out_gain(book, plt, tier):
    rows = {r["contrast"]: r for r in book.table("C_contrasts", tier=tier, endpoint="CF") if r["status"] != "NOT_IN_MANIFEST"}
    if not rows:
        return False
    fig, axes = layout(plt, 8.6, 4.9, 1, left=2.75, bottom=1.35)
    ax = axes[0, 0]
    ax.axvspan(-5, 5, color="#f3f3f3", zorder=0)
    ax.axvline(0, color=AXIS, lw=1.2, zorder=1)
    for i, (name, _, color) in enumerate(GAINS):
        r = rows[name]
        x = number(r["estimate"])
        whisker(ax, x, i, number(r["lo95"]), number(r["hi95"]), color, vertical=False, hollow=name == "IN_SAMPLE")
        ax.text(number(r["hi95"]) + .5, i, f"{x:+.1f}", va="center", fontsize=8.5)
        if r["status"] == "BOUNDED":
            ax.plot([number(r["outer_lo95"]), number(r["outer_hi95"])], [i + .24] * 2, color=color, lw=1, ls=":")
    ax.set_yticks(range(len(GAINS)), [label for _, label, _ in GAINS])
    ax.set(ylim=(len(GAINS) - .4, -.6), xlabel="difference in contact-free success (percentage points)")
    ax.grid(axis="x", color=GRID, lw=.8)
    ax.tick_params(axis="y", length=0, labelcolor=INK)
    first = rows["P2"]
    book.finish(fig, f"held_out_gain_{tier}", "Gain from choosing plans, measured on a seed pair not used for the choice",
                f"Tier {tier}, n = {first['n_scenes']} REPAIR scenes, up to six plans, three heights. Each choice uses two of the "
                f"seed pairs (7, 0), (11, 1), (17, 2) and is scored on the third, over all three folds. Bars: {INTERVAL}. "
                "Dotted lines: intervals that also cover every completion of unknown cells. Grey band: ±5 pp, the smallest "
                "relevant difference. 'Height-specific information' (P2-matched) can be above 0 without any change of plan "
                "ranking, so it is no evidence of one. The hollow point reuses the trials it was chosen on and is not evidence.",
                list(rows.values()))
    return True


def build(tables, out, refmap=None):
    """All figures that the tables support; returns {name: drawn}."""
    book, plt, done = Book(tables, out), pyplot(), {}
    for tier in book.tiers():
        for draw in (height_curves, failure_stages, crossover_matrices, success_cpu, modified_gap,
                     against_nominal, held_out_gain):
            done[f"{draw.__name__}:{tier}"] = draw(book, plt, tier)
    if refmap:
        done["grasp_overlap"] = grasp_overlap(book, plt, refmap)
    (book.out / "captions.md").write_text("# Figure captions\n\n" + "\n".join(book.captions))
    check_public(book)
    return done


def check_public(book):
    """No label key entry (root ID or scene hash) may appear in a figure, its CSV or a caption."""
    key = book.dir / "private" / "case_key.csv"
    secrets = [v for r in (read_table(key) if key.exists() else ()) for k, v in r.items() if k != "case" and v]
    for path in book.out.iterdir():
        if path.suffix in (".svg", ".csv", ".md"):
            body = path.read_text()
            if any(s in body for s in secrets) or "/home/" in body:
                raise SystemExit(f"Private identifier in {path.name}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--tables", type=Path, required=True, help="output directory of hv.stats run")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--refmap", type=Path, help="refmap_identities.csv of hv.refmap")
    args = ap.parse_args(argv)
    done = build(args.tables, args.out, args.refmap)
    print(markdown([{"figure": k, "drawn": bool(v)} for k, v in done.items()]))


if __name__ == "__main__":
    main()
