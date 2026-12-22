"""Load manifests and rows, keep the sealed tier closed, and reconcile (protocol §2, §5, PA13).

The manifest, never the log, defines which cells exist. A cell is looked up by its job key, so a key
that two experiments share is found whichever experiment's row was written.
"""

from collections import Counter, defaultdict
import csv
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

import numpy as np

from ..p2.protocol import canonical
from .config import CF, VERIFIED, VERSION, file_sha, read_jsonl, sha
from .jobs import SEALED, SHORT

R_POLICIES = ("R3_strong_order", "R2_strong", "R1_seeds")  # tie order of the strongest-R rule
NOT_SEPARATED = "NO_PLAN_CAP_NOT_LOGGED"
QUERY_COUNTS = ("grasp_plans", "ik_poses", "ik_solutions", "rrt_free", "rrt_carry", "rrt_free_cap",
                "rrt_carry_cap")

# ---------------------------------------------------------------------------- blinding


class Sealed(SystemExit):
    """Raised instead of reading a sealed-tier outcome."""


def analysis_files():
    here = Path(__file__).resolve().parent
    return sorted([*here.glob("stats*.py"), *here.glob("figures.py"), *here.glob("fig_*.py"),
                   here / "jobs.py", here / "config.py"])


def analysis_hash():
    return sha("".join(f"{p.name}:{file_sha(p)}\n" for p in analysis_files()))


def committed_hash(commit):
    """The analysis hash of a commit, or None where git or the commit is not available."""
    here = Path(__file__).resolve().parent
    parts = []
    for path in analysis_files():
        done = subprocess.run(["git", "show", f"{commit}:./{path.name}"], cwd=here, capture_output=True)
        if done.returncode:
            return None
        parts.append(f"{path.name}:{sha256(done.stdout).hexdigest()}\n")
    return sha("".join(parts))


def make_lock(cfg, commit, strongest, inputs):
    if committed_hash(commit) != analysis_hash():
        raise SystemExit("The analysis files differ from that commit (or git is not available here)")
    return {"protocol": VERSION, "analysis_commit": commit, "analysis_sha256": analysis_hash(),
            "config_sha256": cfg.get("config_sha256"), "strongest_R": strongest, "a1_inputs": inputs}


def check_lock(lock, cfg):
    """The committed analysis and the R schedule must be fixed before sealed rows are read."""
    if not isinstance(lock, dict) or lock.get("protocol") != VERSION:
        raise Sealed("Lock file is not for this protocol")
    if not re.fullmatch(r"[0-9a-f]{40}", str(lock.get("analysis_commit"))):
        raise Sealed("Lock file names no analysis commit")
    if lock.get("analysis_sha256") != analysis_hash():
        raise Sealed("The analysis files differ from the locked ones")
    if lock.get("config_sha256") != cfg.get("config_sha256"):
        raise Sealed("The config differs from the locked one")
    if lock.get("strongest_R") not in R_POLICIES:
        raise Sealed("Lock file names no R schedule")
    if committed_hash(lock["analysis_commit"]) not in (None, analysis_hash()):
        raise Sealed("The locked commit holds other analysis files")
    return lock


def open_sealed(path):
    raise Sealed(f"{Path(path).name}: sealed-tier data need --unblind-a0 and --lock")


def guard_path(path, unblind):
    """Refuse from names and markers alone, before the file is opened."""
    path = Path(path)
    if not unblind and ("A0" in re.split(r"[^A-Za-z0-9]+", path.name) or (path.parent / "BLIND").exists()):
        open_sealed(path)


def stream(path, unblind):
    """Rows of a JSONL file; stops at the first sealed row unless unblinded."""
    guard_path(path, unblind)
    with open(path) as handle:
        for line in handle:
            if line.strip():
                row = json.loads(line)
                if row.get("tier") == SEALED and not unblind:
                    open_sealed(path)
                yield row

# ---------------------------------------------------------------------------- rows


def stage_of(row):
    """(stage, class) of a trial. P3 rows did not count capped RRT calls, so their class says so."""
    outcome = row["outcome"]
    if outcome in VERIFIED:
        return ("CONTACT_FREE" if outcome == CF else "CONTACT"), None
    if outcome not in ("X_FAIL", "Y_FAIL"):
        return outcome, row.get("failure_class")
    detail = row["x_fail" if outcome == "X_FAIL" else "y_fail"]
    phase = detail["phase"]
    if phase == "connector":
        return "X:connector", "CONNECTOR"
    stage = "Y:target" if outcome == "Y_FAIL" else f"X:move{int(detail['step']) + 1}"
    if row.get("failure_class"):
        return stage, row["failure_class"]
    executed = detail["reason"] == "EXECUTION_NOT_VERIFIED" or str(detail["reason"]).startswith("GRASP_FAILED")
    return stage, "EXECUTION" if executed else NOT_SEPARATED


def slim_attempt(a):
    total = (a.get("counters") or {}).get("total", {})
    return {k: a.get(k) for k in ("attempt", "slot", "budget", "outcome", "cpu_end_s", "wall_end_s",
                                  "cpu_start_s", "failure_class")} | {
        "queries": total.get("queries", 0), "grasp_plans": total.get("grasp_plans", 0)}


def slim(row):
    """Only what the tables need; the raw record is dropped at once."""
    out = {k: row.get(k) for k in ("key", "kind", "exp", "tier", "scene_hash", "L", "outcome", "x_bit", "y_bit",
                                   "cpu_s", "wall_s", "failure_class", "unknown_reason", "max_penetration_mm")}
    out["reused"] = row.get("reused_from") is not None
    out["synthetic"] = bool((row.get("provenance") or {}).get("synthetic"))
    if row["kind"] == "trial":
        out["stage"], out["class"] = stage_of(row)
        grasps, queries = row.get("grasps") or [], (row.get("counters") or {}).get("queries") or []
        if grasps:
            out["first"] = {"tried": grasps[0]["tried"], "ok": int(bool(grasps[0]["ok"])),
                            "planned": int(grasps[0]["grasp_id"] is not None),
                            "blocked": dict(grasps[0]["blocked"]),
                            "counts": {k: queries[0].get(k, 0) for k in QUERY_COUNTS} if queries else None}
    elif row["kind"] == "policy" and "attempts" in row:
        out.update({k: row.get(k) for k in ("stop", "used_cpu_s", "used_wall_s", "cf_within", "verified_within",
                                            "base_cpu_s", "limit_cpu_s")})
        out["attempts"] = [slim_attempt(a) for a in row["attempts"]]
    elif row["kind"] == "continuity" and "continuous" in row:
        out.update({k: row.get(k) for k in ("agree", "agree_verified", "agree_y_all_branches", "mismatch_stage",
                                            "same_target_grasp", "same_target_grasp_all_branches", "arm_error_rad")})
        drift = list((row.get("drift") or {}).values())
        out.update(reset_outcome=row["reset"]["outcome"], reset_y=row["reset"].get("y_bit"),
                   all_branches_y=(row.get("reset_all_branches") or {}).get("y_bit"),
                   continuous_y=row["continuous"].get("y_bit"), at_ready=(row.get("ready") or {}).get("at_ready"),
                   drift_xy_mm=max((d["xy_mm"] for d in drift), default=0.),
                   drift_z_mm=max((abs(d["z_mm"]) for d in drift), default=0.),
                   drift_deg=max((d["rotation_deg"] for d in drift), default=0.))
    return out


def budget_problems(row):
    """Stored `*_within` flags must follow from completed attempts alone."""
    if "attempts" not in row:
        return 0
    bad = 0
    for name, accepted in (("cf_within", (CF,)), ("verified_within", VERIFIED)):
        first = first_witness(row["attempts"], accepted)
        for m, stored in (row[name] or {}).items():
            bad += stored != (first is not None and first <= float(m) * row["base_cpu_s"])
    return bad


def first_witness(attempts, accepted):
    """End of the first completed attempt with an accepted outcome (a truncated attempt has none)."""
    return next((a["cpu_end_s"] for a in attempts if a["outcome"] in accepted), None)

# ---------------------------------------------------------------------------- outcome fields


def cf(row):
    return None if row["outcome"] == "UNKNOWN" else row["outcome"] == CF


def verified(row):
    return None if row["outcome"] == "UNKNOWN" else row["outcome"] in VERIFIED


ENDPOINT = {"CF": cf, "VERIFIED": verified}


@lru_cache(maxsize=None)
def bit(name):
    return lambda row: row[name]


def within(multiple, endpoint="CF"):
    """Success inside multiple × B. Unknown if an attempt crashed and no witness came in time."""
    accepted = (CF,) if endpoint == "CF" else VERIFIED

    def value(row):
        if "attempts" not in row:
            return None if row["outcome"] == "UNKNOWN" else False
        limit = multiple * row["base_cpu_s"]
        first = first_witness(row["attempts"], accepted)
        if first is not None and first <= limit:
            return True
        crashed = any(a["outcome"] == "UNKNOWN" and a["cpu_end_s"] <= limit for a in row["attempts"])
        return None if crashed else False
    return value


# ---------------------------------------------------------------------------- data set


def coordinate(job):
    """Position of a job inside its experiment."""
    h = float(job["h_cm"])
    if job["kind"] == "policy":
        return h, job["policy"]
    where = (h, job["slot"], job["budget"], int(job["ik"]["ik_seed"]), int(job["rrt_seed"]))
    return where if job["kind"] == "continuity" else (*where, job["modified"])


def dev_experiments(job, bank_scenes):
    """Smoke rows are all tagged PILOT; file them under the experiment they imitate."""
    if job["exp"] != "PILOT":
        return (job["exp"],)
    if job["kind"] != "trial":
        return {"policy": ("D",), "continuity": ("E",)}[job["kind"]]
    if job["modified"]:
        return ("F",)
    names = ("A",) if job["slot"] == 0 else ()
    return names + (("C",) if job["budget"] == "default" and job["scene_hash"] in bank_scenes else ())


class Data:
    """Manifest cells of every (experiment, tier), with their rows."""

    def __init__(self, cfg, panel, banks, dev=False):
        self.cfg, self.dev = cfg, dev
        self.panel = sorted(panel, key=lambda i: (i["tier"], i["panel_hash"]))
        self.meta = {i["scene_hash"]: i for i in self.panel}
        self.banks = {b["scene_hash"]: b for b in banks}
        self.index, self.jobs = defaultdict(dict), defaultdict(list)
        self.confirm_given = False       # a confirmation manifest was read, even an empty one
        self.rows, self.seen, self.conflicts = {}, defaultdict(Counter), set()
        self.label, count = {}, Counter()
        for item in self.panel:
            count[item["tier"]] += 1
            self.label[item["scene_hash"]] = f"{SHORT[item['tier']]}-{count[item['tier']]:03d}"

    def add_manifest(self, jobs):
        jobs = list(jobs)
        wide = {j["scene_hash"] for j in jobs if j["kind"] == "trial" and j["slot"]} if self.dev else ()
        for job in jobs:
            for exp in dev_experiments(job, wide) if self.dev else (job["exp"],):
                tier = self.meta[job["scene_hash"]]["tier"]
                spot = (job["scene_hash"], *coordinate(job))
                if exp in ("E", "CONFIRM"):
                    spot += (job.get("role"),)
                if self.index[exp, tier].setdefault(spot, job["key"]) != job["key"]:
                    raise ValueError(f"Two {exp} jobs share one cell")
                if exp == job["exp"] or self.dev:
                    self.jobs[exp, tier].append({**{k: job.get(k) for k in ("key", "scene_hash", "role", "h_cm",
                                                 "plan_hash", "slot", "reuse", "budget")}, "exp": exp})

    def add_rows(self, rows, reused=False):
        for raw in rows:
            row = slim(raw)
            key = row["key"]
            origin = f"reused:{row['exp']}" if row["reused"] else "new"
            if row["reused"] != reused:
                raise ValueError("Reused rows belong in a reused file, new rows in runs.jsonl")
            self.seen[key][origin] += 1
            old = self.rows.setdefault(key, row)
            if old is not row and (old["outcome"], old["x_bit"], old["y_bit"]) != (
                    row["outcome"], row["x_bit"], row["y_bit"]):
                self.conflicts.add(key)

    def tiers(self):
        return sorted({t for _, t in self.index}, key=lambda t: ("B" in SHORT[t], SHORT[t] != "A1", t))

    def scenes(self, exp, tier):
        """Scenes with a job in this experiment, in panel hash order."""
        have = {spot[0] for spot in self.index.get((exp, tier), {})}
        return [i["scene_hash"] for i in self.panel if i["scene_hash"] in have]

    def get(self, exp, tier, spot):
        """(planned, row or None). Rows that contradict each other count as unknown."""
        key = self.index.get((exp, tier), {}).get(spot)
        return key is not None, None if key in self.conflicts else self.rows.get(key)

    def grid(self, exp, tier, scenes, spots, value):
        """scenes × spots: 0/1, NaN = missing or unknown, inf = not in the manifest."""
        out = np.full((len(scenes), len(spots)), np.inf)
        for i, scene in enumerate(scenes):
            for j, spot in enumerate(spots):
                planned, row = self.get(exp, tier, (scene, *spot))
                if planned:
                    got = None if row is None else value(row)
                    out[i, j] = np.nan if got is None else float(got)
        return out

# ---------------------------------------------------------------------------- reconciliation


def is_duplicate(seen):
    """More than one new row, a new and a reused row, or two reused rows from one experiment."""
    new = seen["new"]
    old = [n for origin, n in seen.items() if origin != "new"]
    return new > 1 or (new and old) or any(n > 1 for n in old)


def reconcile(data):
    """One row per experiment and tier, and the private list of problem keys."""
    table, problems, claimed = [], [], set()
    owners = Counter(k for jobs in data.jobs.values() for k in {j["key"] for j in jobs})
    for (exp, tier), jobs in sorted(data.jobs.items()):
        count = Counter()
        for job in jobs:
            key, seen = job["key"], data.seen.get(job["key"], Counter())
            claimed.add(key)
            row = data.rows.get(key)
            count["jobs"] += 1
            count["shared_with_other_experiment"] += owners[key] > 1
            flags = []
            if row is None:
                flags.append("missing")
            else:
                count["reused" if row["reused"] else "new"] += 1
                if is_duplicate(seen):
                    flags.append("duplicate")
                if key in data.conflicts:
                    flags.append("conflicting")
                if bool(job["reuse"]) != row["reused"]:
                    flags.append("reuse_flag_differs")
                if row["tier"] != tier or row["L"] != data.meta[job["scene_hash"]]["L"]:
                    flags.append("metadata_differs")
                if budget_problems(row):
                    flags.append("budget_flag_wrong")
                if row["outcome"] == "UNKNOWN":
                    flags.append("unknown:" + str(row["failure_class"] or "UNCLASSED"))
                if row["outcome"] == "INVALID_START":
                    flags.append("invalid_start")
                crashed = sum(a["outcome"] == "UNKNOWN" for a in row.get("attempts", ()))
                count["policy_attempts_crashed"] += crashed
            for flag in flags:
                count[flag] += 1
                problems.append({"exp": exp, "tier": SHORT[tier], "problem": flag, "case":
                                 data.label[job["scene_hash"]], "key": key})
        fixed = ("jobs", "new", "reused", "missing", "duplicate", "conflicting", "invalid_start",
                 "reuse_flag_differs", "metadata_differs", "budget_flag_wrong", "policy_attempts_crashed",
                 "shared_with_other_experiment")
        unknown = {k: n for k, n in count.items() if k.startswith("unknown:")}
        problem = any(count[k] for k in fixed[3:10]) or unknown
        table.append({"experiment": exp, "tier": SHORT[tier], **{k: count[k] for k in fixed},
                      "unknown": sum(unknown.values()),
                      "unknown_by_class": "; ".join(f"{k[8:]}={n}" for k, n in sorted(unknown.items())) or "none",
                      "status": "CHECK" if problem else "OK"})
    extra = [k for k in data.rows if k not in claimed]
    table.append({"experiment": "rows without a manifest job", "tier": "all", "jobs": 0,
                  "new": sum(not data.rows[k]["reused"] for k in extra),
                  "reused": sum(data.rows[k]["reused"] for k in extra), "status": "CHECK" if extra else "OK"})
    problems += [{"exp": data.rows[k]["exp"], "tier": SHORT[data.rows[k]["tier"]], "problem": "no_manifest_job",
                  "key": k} for k in extra]
    return table, problems

# ---------------------------------------------------------------------------- output


def text(value):
    if value is None:
        return ""
    if isinstance(value, (bool, np.bool_)):
        return "yes" if value else "no"
    if isinstance(value, (float, np.floating)):
        return "" if value != value else f"{value:.6f}".rstrip("0").rstrip(".") if abs(value) >= 5e-7 else "0"
    return str(value)


def columns(rows):
    return list(dict.fromkeys(k for row in rows for k in row))


def markdown(rows, cols=None):
    def cell(v):
        return f"{v:.1f}" if isinstance(v, (float, np.floating)) and v == v else text(v)
    cols = cols or columns(rows)
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    return "\n".join(lines + ["| " + " | ".join(cell(r.get(c)) for c in cols) + " |" for r in rows]) + "\n"


def write_table(out, name, rows):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with (out / f"{name}.csv").open("w", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(columns(rows))
        writer.writerows([text(row.get(c)) for c in columns(rows)] for row in rows)
    (out / f"{name}.md").write_text(markdown(rows))


def read_table(path):
    with open(path, newline="") as handle:
        return list(csv.DictReader(handle))


def leaks(paths, panel, banks=()):
    """Private identifiers found in public files: IDs, hashes, plan hashes, home paths, addresses."""
    private = {i[k] for i in panel for k in ("root_id", "scene_hash", "root_sha256", "cell_key", "panel_hash")
               if i.get(k)} | {p["plan_hash"] for b in banks for p in b["plans"]}
    prefixes = {v[:12] for v in private if len(v) == 64}
    found = []
    for path in paths:
        body = Path(path).read_bytes().decode("utf8", "ignore")
        words = set(re.findall(r"[A-Za-z0-9_\-]{8,}", body))
        found += [Path(path).name for w in words if w in private or w[:12] in prefixes]
        pattern = r"/home/|/tmp/" + (r"|\b\d+\.\d+\.\d+\.\d+\b|@" if Path(path).suffix != ".svg" else "")
        found += [Path(path).name] if re.search(pattern, body) else []
    return sorted(set(found))


def load_inputs(cfg, panel_path, bank_path, manifests, rows, reused, dev=False, unblind=False):
    """Everything the tables need. Refuses sealed data before looking at an outcome."""
    panel = [i for i in read_jsonl(panel_path) if unblind or i["tier"] != SEALED]
    known = {i["scene_hash"] for i in panel}
    banks = [b for b in read_jsonl(bank_path) if b["scene_hash"] in known]
    data = Data(cfg, panel, banks, dev)
    data.a1_cells = {i["cell_key"] for i in panel if SHORT[i["tier"]] == "A1"}     # replaced by the whole tier
    for path in [*manifests, *rows, *reused]:
        guard_path(path, unblind)
    data.confirm_given = any(Path(p).stem.startswith("CONFIRM") for p in manifests)
    data.add_manifest(job for path in manifests for job in stream(path, unblind))
    for path in rows:
        data.add_rows(stream(path, unblind))
    for path in reused:
        data.add_rows(stream(path, unblind), reused=True)
    return data


def tier_cells(scenes_path, flags_path, tier="A1_HELDOUT_EVAL"):
    """Sorted layout keys of every root of a tier, executed or not (PA19). No outcome field is read."""
    flags = {f["scene_hash"]: f["cell_key"] for f in read_jsonl(flags_path)}
    roots = [s["scene_hash"] for s in read_jsonl(scenes_path) if s["tier"] == tier]
    if not roots or any(not flags.get(s) for s in roots):
        raise SystemExit(f"{sum(not flags.get(s) for s in roots)} of {len(roots)} {SHORT[tier]} roots have no cell_key")
    return sorted({flags[s] for s in roots}), len(roots)


def config_digest(value):
    return sha(canonical(value))[:16]
