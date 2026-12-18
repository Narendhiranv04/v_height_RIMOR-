"""Record loading, evidence-status styling and shared drawing helpers for the P2 figures.

No MuJoCo import.  Statistics come from gate.py; this module only reads records and styles them.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from hashlib import sha256
import json
from pathlib import Path
import re
import time

from .gate import T1, T4, T5
from .protocol import POSES

T0, T3 = "T0_start", "T3_direct"
FIXTURE_BANNER = "CALIBRATION SMOKE (2 VAL roots, seed 0) — development fixture, not pilot results"
STRATUM_ORDER = {"0": 0, "1": 1, "2": 2, "3": 3, "NONE": 4}
THERMAL_LIMIT_C = 80.0


# ---------------------------------------------------------------- status styling

@dataclass(frozen=True)
class Style:
    key: str
    code: str
    label: str
    color: str
    hatch: str | None
    text: str          # label colour with sufficient contrast
    marker: str | None = None   # A3 overlay marker for VERIFIED


STYLES = {s.key: s for s in (
    Style("VERIFIED_CF", "VER", "VERIFIED, contact-free (A3)", "#2e8b57", None, "white", "o"),
    Style("VERIFIED_C", "VER", "VERIFIED, with contact (A3)", "#3a78c2", None, "white", "^"),
    Style("VERIFIED_STATIC", "VER", "VERIFIED, static check (no A3 audit)", "#8fcfae", None, "black"),
    Style("CERTIFIED_INFEASIBLE", "CERT", "CERTIFIED_INFEASIBLE", "#d64545", "xx", "black"),
    Style("DOMAIN_EXHAUSTED", "DEX", "DOMAIN_EXHAUSTED (finite-domain negative)", "#a78bd0", "\\\\\\", "black"),
    Style("UNKNOWN", "UNK", "UNKNOWN (not infeasible)", "#cfcfcf", "////", "black"),
    Style("INVALID_START", "INV", "INVALID_START / SCENE", "#f5b942", "oo", "black"),
    Style("NOT_RUN", "–", "NOT_RUN", "#ffffff", None, "#555555"),
)}
VERIFIED_KEYS = ("VERIFIED_CF", "VERIFIED_C", "VERIFIED_STATIC")
HATCH_EDGE = "#6e6e6e"


def derived_assurance(row):
    """A3 assurance of a VERIFIED row.  T1/T3/T5 carry the field; T4 is derived (conservatively, from all
    audited actions including unsuccessful attempts) exactly as pilot_report.verify_audit; T0 is a static check."""
    if row.get("assurance"):
        return row["assurance"]
    audit = row.get("contact_audit")
    if audit:
        contact = any(g["pairs"] for a in audit for g in a["groups"].values())
        return "VERIFIED_WITH_CONTACT" if contact else "VERIFIED_CONTACT_FREE"
    return None


def row_status(row):
    out = row.get("outcome", "NOT_RUN")
    if out == "VERIFIED":
        a = derived_assurance(row)
        return {"VERIFIED_CONTACT_FREE": "VERIFIED_CF",
                "VERIFIED_WITH_CONTACT": "VERIFIED_C"}.get(a, "VERIFIED_STATIC")
    return out if out in STYLES else "UNKNOWN"   # unrecognised outcome is never promoted to a negative


def cell_status(rows, prefer_cf=False):
    """Union over seeds/rows.  VERIFIED if any row verified; DOMAIN_EXHAUSTED only if every row is; otherwise
    any non-verified executed row is UNKNOWN.  Default: contact-free only if every verified row is.  With
    ``prefer_cf`` (union over alternative plans): contact-free if ANY verified row is contact-free, with-contact
    only when every verified row has contact."""
    if not rows:
        return "NOT_RUN"
    keys = [row_status(r) for r in rows]
    verified = [k for k in keys if k in VERIFIED_KEYS]
    if verified:
        if prefer_cf and "VERIFIED_CF" in verified:
            return "VERIFIED_CF"
        if "VERIFIED_C" in verified:
            return "VERIFIED_C"
        return "VERIFIED_CF" if "VERIFIED_CF" in verified else "VERIFIED_STATIC"
    if all(k == "NOT_RUN" for k in keys):
        return "NOT_RUN"
    if all(k == "DOMAIN_EXHAUSTED" for k in keys):
        return "DOMAIN_EXHAUSTED"
    if any(k == "CERTIFIED_INFEASIBLE" for k in keys) and all(k == "CERTIFIED_INFEASIBLE" for k in keys):
        return "CERTIFIED_INFEASIBLE"
    if all(k == "INVALID_START" for k in keys):
        return "INVALID_START"
    return "UNKNOWN"


def hue_sat(hexcolor):
    import colorsys
    r, g, b = (int(hexcolor[i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, _, s = colorsys.rgb_to_hls(r, g, b)
    return h, s


# ---------------------------------------------------------------- loading

def sha(path):
    h = sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def pose_key(pose):
    return tuple(round(float(x), 6) + 0.0 for x in pose)


def pose_label(pose):
    return f"{round(pose[0] * 100):+d}/{round(pose[1] * 100):+d}"


def read_rows(path):
    rows = []
    with Path(path).open() as handle:
        for n, line in enumerate(handle):
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:   # a concurrent writer may be finishing the last row
                continue
    return rows


@dataclass
class Records:
    directory: Path
    rows: list
    files: dict                       # file name -> sha256
    candidates: dict                  # root_id -> {candidate_id: {"sequence", "roles", "length"}}
    labels: dict                      # root_id -> display label
    strata: dict                      # root_id -> stratum
    roots: list                       # ordered root ids
    seeds: tuple
    index: dict = field(default_factory=dict)
    run_commit: str | None = None          # execution commit from the run's provenance.json, if present
    candidates_pinned: bool | None = None  # candidates.json sha256 equals candidates.sha256.json

    @property
    def candidates_hash(self):
        return self.files.get("candidates.json")

    def provenance_line(self):
        parts = [f"records sha256 {self.combined_hash[:16]} ({len(self.files)} files)"]
        if self.candidates_hash:
            pin = {True: " (= pinned)", False: " (PIN MISMATCH)", None: ""}[self.candidates_pinned]
            parts.append(f"candidates.json sha256 {self.candidates_hash[:16]}{pin}")
        if self.run_commit:
            parts.append(f"run commit {self.run_commit[:12]}")
        return "  ·  ".join(parts)

    @property
    def combined_hash(self):
        body = "".join(f"{h}  {n}\n" for n, h in sorted(self.files.items()))
        return sha256(body.encode()).hexdigest()

    def rows_at(self, root, pose, *tests, candidate=None):
        return [r for t in tests for r in self.index.get((root, pose, t), ())
                if candidate is None or r.get("candidate") == candidate]

    def by_root(self):
        out = defaultdict(list)
        for r in self.rows:
            out[r["root_id"]].append(r)
        return out

    def candidate_lengths(self, root):
        return {c: v["length"] for c, v in self.candidates[root].items()}


def make_labels(strata, preset=None):
    labels, count = {}, defaultdict(int)
    per = defaultdict(list)
    for rid, s in strata.items():
        per[s].append(rid)
    for s, rids in per.items():
        for i, rid in enumerate(sorted(rids)):
            base = "NONE" if s == "NONE" else f"K{s}"
            labels[rid] = (preset or {}).get(rid) or (f"{base}-{chr(97 + i)}" if len(rids) > 1 else base)
    return labels


def load_records(directory, label_map=None):
    directory = Path(directory)
    paths = sorted(directory.glob("*_pose*_seed*.jsonl"))
    rows, files = [], {}
    for p in paths:
        files[p.name] = sha(p)
        rows.extend(read_rows(p))
    if (directory / "candidates.json").is_file():
        files["candidates.json"] = sha(directory / "candidates.json")
    strata = {r["root_id"]: str(r.get("stratum", "?")) for r in rows}
    cand_file = {}
    if (directory / "candidates.json").is_file():
        raw = json.loads((directory / "candidates.json").read_text())
        for key, entry in raw.items():
            rid = key if key in strata else next((r for r, s in strata.items() if s == key), None)
            if rid is not None:
                cand_file[rid] = entry["candidates"]
    candidates = {}
    for rid in strata:
        entries = {}
        for c in cand_file.get(rid, ()):
            entries[c["candidate"]] = {"sequence": c["sequence"], "roles": c.get("roles", []),
                                       "length": len(c["sequence"])}
        for r in rows:   # candidates seen in records but absent from the file stay visible
            if r["root_id"] == rid and r["test"] == T5 and r.get("candidate") not in entries:
                entries[r["candidate"]] = {"sequence": r.get("sequence", []), "roles": [],
                                           "length": len(r.get("sequence", []))}
        candidates[rid] = entries
    labels = make_labels(strata, label_map)
    roots = sorted(strata, key=lambda r: (STRATUM_ORDER.get(strata[r], 9), labels[r]))
    index = defaultdict(list)
    for r in rows:
        r["pose"] = list(pose_key(r["pose"]))
        index[(r["root_id"], tuple(r["pose"]), r["test"])].append(r)
    seeds = tuple(sorted({r["seed"] for r in rows}))
    run_commit = pinned = None
    if (directory / "provenance.json").is_file():
        try:
            run_commit = json.loads((directory / "provenance.json").read_text()).get("commit")
        except (json.JSONDecodeError, AttributeError):
            run_commit = None
    if "candidates.json" in files and (directory / "candidates.sha256.json").is_file():
        pinned = json.loads((directory / "candidates.sha256.json").read_text()) == files["candidates.json"]
    return Records(directory, rows, files, candidates, labels, strata, roots, seeds, dict(index), run_commit, pinned)


def load_sealed(inputs):
    """RIMOR sealed decisions + manifest-order labels (as rimor_xy.load_inputs) from the frozen inputs dir.
    Returns {root_id: {"label", "decision", "stratum", "K"}} and the file hashes; ({}, {}) if absent."""
    inputs = Path(inputs)
    manifest, sealed = inputs / "P2_root_manifest_FROZEN.json", inputs / "rimor_sealed_pilot.jsonl"
    if not (manifest.is_file() and sealed.is_file()):
        return {}, {}
    decisions = {r["root_id"]: r for r in read_rows(sealed)}
    out = {}
    for stratum, entries in json.loads(manifest.read_text())["pilot"].items():
        for i, entry in enumerate(entries):
            rid = entry["root_id"]
            label = f"{'K' if stratum != 'NONE' else ''}{stratum}-{chr(97 + i)}"
            d = decisions.get(rid, {})
            out[rid] = {"label": label, "decision": d.get("decision"), "stratum": stratum, "K": d.get("K")}
    return out, {"P2_root_manifest_FROZEN.json": sha(manifest), "rimor_sealed_pilot.jsonl": sha(sealed)}


def is_fixture(directory):
    return Path(directory).name == "smoke"


# ---------------------------------------------------------------- reason classes (P2_E1_harness table)

REASON_CLASSES = {      # key -> (code, group, deterministic)
    "FEASIBLE": ("F", "feasible", False),
    "IK_OUT_OF_REACH": ("R", "unreachable IK", False),
    "IK_JUMP": ("J", "unreachable IK", False),
    "ARM_HIT_STRUCTURE": ("S", "collision", False),
    "ARM_HIT_OBJECT": ("O", "collision", False),
    "CARRY_OVERLAP": ("D", "transfer", True),
    "GOAL_OCCUPIED": ("G", "transfer", True),
    "CARRY_ROUTE": ("C", "transfer", False),
    "CARRY_RRT_ENDPOINT": ("E", "transfer", False),
    "TRANSIT_RRT": ("T", "transit planner", False),
    "OTHER": ("?", "other", False),
}
# Substring tests on the (possibly 90-character-truncated) source reason; order matters.
_REASON_TESTS = (
    ("GOAL_OCCUPIED", re.compile(r"goal cell .* is occupied by")),
    ("CARRY_OVERLAP", re.compile(r"hand \(closing axis .* would overlap a neighbour")),
    ("CARRY_ROUTE", re.compile(r"no sideways route")),
    ("TRANSIT_RRT", re.compile(r"free move: RRT-Connect")),
    ("CARRY_RRT_ENDPOINT", re.compile(r"^RRT-Connect")),
    ("IK_JUMP", re.compile(r"IK jumps")),
    ("IK_OUT_OF_REACH", re.compile(r"out of reach")),
    ("ARM_HIT_STRUCTURE", re.compile(r"would hit the ")),
    ("ARM_HIT_OBJECT", re.compile(r"would hit \S")),
)


def reason_class(reason, feasible=None):
    if feasible or reason == "":
        return "FEASIBLE"
    for key, pattern in _REASON_TESTS:
        if pattern.search(reason):
            return key
    return "OTHER"


def hit_objects(reason):
    m = re.search(r"would hit ((?:[a-z]\d+(?:, )?)+)", reason)
    return sorted(set(re.findall(r"[a-z]\d+", m.group(1)))) if m else []


# ---------------------------------------------------------------- thermal guard (laptop limit 88 C)

def cpu_temp_c():
    for d in sorted(Path("/sys/class/hwmon").glob("hwmon*")):
        try:
            if (d / "name").read_text().strip() == "k10temp":
                return int((d / "temp1_input").read_text()) / 1000.0
        except (OSError, ValueError):
            continue
    return None


def cool_down(limit=THERMAL_LIMIT_C, poll=15.0, max_wait=900.0, sleep=time.sleep, read=cpu_temp_c):
    """Block while the k10temp reading is above ``limit``; raise if it does not cool within ``max_wait``."""
    waited = 0.0
    while True:
        t = read()
        if t is None or t <= limit:
            return t
        if waited >= max_wait:
            raise RuntimeError(f"CPU still {t:.1f} C after {waited:.0f} s; stopping")
        sleep(poll)
        waited += poll


# ---------------------------------------------------------------- drawing helpers

def setup_matplotlib():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"hatch.linewidth": 0.7, "font.size": 9, "svg.hashsalt": "vheight-p2",
                         "axes.titlesize": 10, "figure.dpi": 100, "savefig.dpi": 130})
    return plt


def draw_cell(ax, x, y, w, h, key, text=None, fontsize=8, marker=True, lw=1.4):
    from matplotlib.patches import Rectangle
    st = STYLES[key]
    ax.add_patch(Rectangle((x, y), w, h, facecolor=st.color, edgecolor=HATCH_EDGE if st.hatch else st.color,
                           hatch=st.hatch, linewidth=0, zorder=2))
    ax.add_patch(Rectangle((x, y), w, h, fill=False, edgecolor="white", linewidth=lw, zorder=3))
    if text:
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fontsize,
                color=st.text if not st.hatch else "black", zorder=5, linespacing=1.0,
                bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.85) if st.hatch else None)
    if marker and st.marker:
        draw_marker(ax, x + w - min(w, h) * 0.18, y + h - min(w, h) * 0.18, st.marker, size=max(3.5, min(w, h) * 9))


def draw_marker(ax, x, y, kind, size=6):
    if kind == "o":
        ax.plot([x], [y], marker="o", ms=size, mfc="white", mec="black", mew=0.9, zorder=6, ls="none")
    else:
        ax.plot([x], [y], marker="^", ms=size, mfc="black", mec="white", mew=0.7, zorder=6, ls="none")


def status_legend(fig, keys=None, ncol=4, y=0.01, extra=()):
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    keys = keys or ("VERIFIED_CF", "VERIFIED_C", "DOMAIN_EXHAUSTED", "UNKNOWN", "INVALID_START", "NOT_RUN",
                    "CERTIFIED_INFEASIBLE")
    handles = [Patch(facecolor=STYLES[k].color, edgecolor=HATCH_EDGE if STYLES[k].hatch else "#999999",
                     hatch=STYLES[k].hatch, label=f"{STYLES[k].code}  {STYLES[k].label}") for k in keys]
    handles += [Line2D([], [], marker="o", ls="none", mfc="white", mec="black", label="A3: contact-free"),
                Line2D([], [], marker="^", ls="none", mfc="black", mec="white", label="A3: with contact")]
    fig.legend(handles=handles + list(extra), loc="lower center", ncol=ncol, frameon=False, fontsize=7.5,
               bbox_to_anchor=(0.5, y))


def decorate(fig, rec, title, banner=None, subtitle=None):
    """Banner, title, wrapped subtitle (positioned in inches from the top) and provenance footer; then reserve
    the header band by setting the subplot top so axes never collide with it."""
    import textwrap
    H, W = fig.get_figheight(), fig.get_figwidth()
    y = 0.08
    if banner:
        text = banner + (f"  ·  records sha256 {rec.combined_hash[:16]} ({len(rec.files)} files)" if rec else "")
        fig.text(0.5, 1 - y / H, text, ha="center", va="top", fontsize=8, color="white", weight="bold",
                 bbox=dict(boxstyle="square,pad=0.35", fc="black", ec="none"))
        y += 0.42
    fig.text(0.5, 1 - y / H, title, ha="center", va="top", fontsize=12, weight="bold")
    y += 0.38
    if subtitle:
        wrapped = textwrap.fill(subtitle, width=max(60, int(W * 15)))
        fig.text(0.5, 1 - y / H, wrapped, ha="center", va="top", fontsize=8, color="#333333")
        y += 0.17 * (wrapped.count("\n") + 1)
    if rec:
        fig.text(0.005, 0.003, f"source: {rec.directory.name}/  seeds {list(rec.seeds)}  ·  "
                 f"{rec.provenance_line()}  ·  vheight.p2.figures", fontsize=6.5, color="#444444")
    fig.subplots_adjust(top=1 - (y + 0.45) / H)


def save(fig, out, name, formats=("png", "svg")):
    import matplotlib.pyplot as plt
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    files = {}
    for fmt in formats:
        path = out / f"{name}.{fmt}"
        meta = {"Date": None} if fmt == "svg" else ({"Software": None} if fmt == "png" else None)
        fig.savefig(path, format=fmt, metadata=meta)
        files[fmt] = path.name
    plt.close(fig)
    return files


def wilson(k, n, z=1.96):
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    r = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** .5) / d
    return max(0., c - r), min(1., c + r)


def pose_grid_axes(ax, title=None, nominal=True):
    """Common 3x3 (u, h) axes: u horizontal, h vertical (up), cm ticks."""
    ax.set_xlim(0, 3)
    ax.set_ylim(0, 3)
    ax.set_xticks([.5, 1.5, 2.5], ["-10", "0", "+10"])
    ax.set_yticks([.5, 1.5, 2.5], ["-10", "0", "+10"])
    ax.set_xlabel("u (cm)", fontsize=8)
    ax.set_ylabel("h (cm)", fontsize=8)
    ax.tick_params(length=0, labelsize=8)
    ax.set_aspect("equal")
    for s in ax.spines.values():
        s.set_visible(False)
    if title:
        ax.set_title(title, fontsize=9)
    if nominal:
        from matplotlib.patches import Rectangle
        ax.add_patch(Rectangle((1.03, 1.03), .94, .94, fill=False, edgecolor="black", linewidth=2.4, zorder=7))


def cell_xy(pose):
    return POSES_U.index(pose[0]), POSES_U.index(pose[1])


POSES_U = (-0.1, 0.0, 0.1)
ALL_TESTS = (T0, T1, T3, T4, T5)
