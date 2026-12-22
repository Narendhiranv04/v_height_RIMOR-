"""Statistics of protocol `rimor-height-v1`, from manifests and rows to tables and verdicts (PA13).

    python -m vheight.hv.stats run --config C --panel P --bank B --manifests M... --rows RUNS... --out OUT
           [--reused R...] [--dev] [--unblind-a0 --lock LOCK --a1-cell-keys FILE]
    python -m vheight.hv.stats lock --config C --panel P --bank B --manifests M... --rows RUNS...
           [--reused R...] --commit SHA --out LOCK
    python -m vheight.hv.stats cells --scenes SCENES --flags MANIFEST_FLAGS --out FILE

`run` writes OUT/tables/*.csv|md, OUT/report.md and OUT/meta.json (public-safe: neutral case labels, no
IDs, scene hashes or paths) and OUT/private/ (the key to the labels and the problem list). It refuses
any sealed-tier file or row unless --unblind-a0 is given with a lock that names this exact analysis
code, its commit and the R schedule chosen on A1. `lock` writes that file from complete A1 rows.
`cells` lists the layout keys of the whole A1 tier (PA19); an unblinded run needs that private file.
"""

import argparse
import json
from pathlib import Path

import numpy as np

from .config import file_sha, load
from .jobs import SEALED, SHORT
from .stats_core import Boot
from .stats_data import (Sealed, analysis_hash, check_lock, leaks, load_inputs, make_lock, markdown, reconcile,
                         tier_cells, write_table)
from .stats_motion import ROUTE, Modified, Motion
from .stats_plans import CONTRASTS, Plans, confirmation
from .stats_policy import Policies, continuity
from .stats_verdict import judge

A1 = "A1_HELDOUT_EVAL"
# names of the route quantities in the order of ROUTE; "P1" is the gap left under ikB4
SEARCH = {"P1": ("P1_default", "P1", "P1_change", "P1_margin", "P1_gain_low", "P1_change_high"),
          "R2": ("R2_default", "R2_left", "R2_change", "R2_margin", "R2_gain_low", "R2_change_high"),
          "BEYOND": ("BEYOND_before", "BEYOND_left", "BEYOND_change", "BEYOND_margin", "BEYOND_gain_low",
                     "BEYOND_change_high")}
SEARCH_LABEL = {"P1": "route 1: ikB4 against default, IK seeds 7 and 11", "R2":
                "route 2: ikB4 + all_branches against default, seeds (7, 0)",
                "BEYOND": "beyond ikB4: ikB4 + all_branches against ikB4, seeds (7, 0); in no verdict"}
PRIMARY = ("P1", "P2", "P3", *SEARCH["P1"][:1], *SEARCH["P1"][2:5], *SEARCH["R2"][:5], "FIXED_MINUS_ORIGINAL",
           "P2_POOLED_TIES", "P2_MATCHED", "S1_STRONGEST_R", "S1_R1", "S2_R2")


def tier_weights(data, tier):
    """Executed length frequencies of the source tier; development tiers use their own panel counts."""
    source = data.cfg["source_tier_executed"].get(tier)
    if source:
        return {int(k): float(v) for k, v in source.items()}
    lengths = [i["L"] for i in data.panel if i["tier"] == tier]
    return {n: float(lengths.count(n)) for n in set(lengths)}


class Booter:
    """Boot objects of one tier: scene bootstrap within strata, or by layout cluster."""

    def __init__(self, data, tier, resamples=None):
        spec = data.cfg["statistics"]["bootstrap"]
        self.data, self.weights = data, tier_weights(data, tier)
        self.seed, self.resamples = int(spec["seed"]), int(resamples or spec["resamples"])
        self.tag = {"A1": 1, "A0": 2}.get(SHORT[tier], 3)
        self.cache = {}

    def __call__(self, scenes, cluster=False):
        name = tuple(scenes), cluster
        if name not in self.cache:
            meta = [self.data.meta[s] for s in scenes]
            keys = [m["cell_key"] for m in meta] if cluster else None
            self.cache[name] = Boot([m["L"] for m in meta], self.weights, self.seed, self.tag, self.resamples, keys)
        return self.cache[name]


def search_values(parts, kind, endpoint, number):
    part = parts.get("A" if kind == "P1" else "F")
    if part is None:
        return None
    values = part.primary(endpoint, "ikB4") if kind == "BEYOND" else part.primary(endpoint)
    return part.scenes, values[ROUTE[number]]


def search_table(parts):
    """Both routes and the step beyond ikB4, every quantity, both endpoints."""
    rows = []
    for kind in SEARCH:
        part = parts.get("A" if kind == "P1" else "F")
        if part is not None:
            rows += part.boot.table([({"tier": part.name, "endpoint": endpoint, "comparison": SEARCH_LABEL[kind],
                                       "quantity": q}, search_values(parts, kind, endpoint, i)[1])
                                     for endpoint in ("CF", "VERIFIED") for i, q in enumerate(ROUTE)])
    return rows


def primary_values(parts, endpoint, name):
    """(scenes, Values) of one primary contrast, or None."""
    motion, plans, policy = (parts.get(k) for k in "ACD")
    for kind, names in SEARCH.items():
        if name in names:
            return search_values(parts, kind, endpoint, names.index(name))
    if name in [n for n, _ in CONTRASTS]:
        return plans and (plans.scenes, plans.values(endpoint)[[n for n, _ in CONTRASTS].index(name)])
    pair = policy and {n: (a, b) for n, a, b in policy.comparisons()}.get(name)
    return pair and (policy.scenes, policy.difference(*pair, endpoint=endpoint))


def variants(data, tier, a1_cells):
    """(label, endpoint, scene filter, cluster) of the main analysis and every sensitivity."""
    meta = data.meta
    out = [("main: scenes within strata", "CF", None, False),
           ("VERIFIED endpoint", "VERIFIED", None, False),
           ("resampled by layout cluster (cell_key)", "CF", None, True),
           ("cell layout not in V3.4 training", "CF", lambda s: not meta[s]["leak_cell_in_v34_train"], False)]
    if tier == SEALED:
        out.append(("without layouts that occur anywhere in the A1 tier (PA6, PA19)", "CF", lambda s: meta[s]["cell_key"] not in a1_cells, False))
    return out


def primary_table(data, tier, parts, booter, a1_cells):
    rows = []
    for label, endpoint, keep, cluster in variants(data, tier, a1_cells):
        for name in PRIMARY:
            got = primary_values(parts, endpoint, name)
            head = {"tier": SHORT[tier], "analysis": label, "contrast": name, "endpoint": endpoint}
            if not got or got[1] is None:
                rows.append({**head, "status": "NOT_IN_MANIFEST"})
                continue
            scenes, value = got
            mask = np.array([keep is None or bool(keep(s)) for s in scenes])
            if not mask.any():
                rows.append({**head, "status": "NO_SCENES"})
                continue
            if not mask.all():
                value = value.take(mask)
                value.plus = value.minus = (None, None)
                value.unknown = int((value.low != value.high).sum())
            boot = booter([s for s, m in zip(scenes, mask) if m], cluster)
            rows += [{**r, "strata_n": "/".join(f"L{k}:{n}" for k, n in boot.sizes.items()),
                      "resamples_dropped": boot.dropped} for r in boot.table([(head, value)])]
    return rows


def sections(data, tier, booter, strongest):
    have = lambda exp: bool(data.index.get((exp, tier)))
    return {**({"A": Motion(data, tier, booter)} if have("A") else {}),
            **({"C": Plans(data, tier, booter, booter.seed)} if have("C") else {}),
            **({"D": Policies(data, tier, booter, strongest)} if have("D") else {}),
            **({"F": Modified(data, tier, booter)} if have("F") else {})}


TABLES = {
    "A": (("A_rates", "rates"), ("A_paired_changes", "pairs"), ("A_seed_instability", "instability"),
          ("A_xy_bits", "bits"), ("A_height_gaps", "gaps"), ("A_union_vs_cpu", "union"), ("A_failure_classes", "failures"),
          ("A_paired_failure_stages", "stage_pairs"), ("A_first_action", "first_action"), ("A_cost", "cost")),
    "C": (("C_slot_rates", "slot_rates"), ("C_held_out_rates", "held_out_rates"), ("C_slot_rule", "slot_rule"),
          ("C_seed_vs_height_variation", "variation"), ("C_common_plan", "common"), ("C_crossover_null", "null")),
    "D": (("D_success", "success"), ("D_contrasts", "contrasts"), ("D_success_vs_cpu", "curve"), ("D_effort", "effort"),
          ("D_decomposition", "decomposition"), ("D_height_interaction", "interaction"), ("D_strongest_R", "rank")),
    "F": (("F_changes", "changes"),)}


def f_facts(rows):
    names = {"gap": "F_GAP", "gap removed": "F_REMOVED", "gap removed minus half the gap": "F_MARGIN",
             "paired gain at -12.5 cm": "F_GAIN"}
    return {f"{names[r['quantity']]}_{'none' if r['modified_check'].startswith('none') else r['modified_check']}": r
            for r in rows if r["quantity"] in names and r["endpoint"] == "CF"}


def analyse(data, strongest=None, resamples=None):
    """{table name: rows}, conditions, verdicts and the strongest R per tier."""
    tables = {"0_reconciliation": reconcile(data)[0], "P_primary_and_sensitivity": []}
    facts, chosen = {}, {}
    tiers = data.tiers()
    main = A1 if A1 in tiers else next((t for t in tiers if t != SEALED), None)
    for tier in sorted(tiers, key=lambda t: t != main):
        booter = Booter(data, tier, resamples)
        parts = sections(data, tier, booter, chosen.get(main) or strongest if tier == SEALED else None)
        if "D" in parts:
            chosen[tier] = parts["D"].strongest
            if tier == main and strongest and chosen[tier] not in (None, strongest):
                raise SystemExit("The locked R schedule is not the strongest one in these A1 rows")
        for exp, methods in TABLES.items():
            for name, method in methods if exp in parts else ():
                tables.setdefault(name, []).extend(getattr(parts[exp], method)())
        if "C" in parts:
            for endpoint in ("CF", "VERIFIED"):
                tables.setdefault("C_contrasts", []).extend(parts["C"].contrasts(endpoint))
            cases, matrix = parts["C"].crossover_tables()
            tables.setdefault("C_crossovers", []).extend(cases)
            tables.setdefault("C_crossover_matrix", []).extend(matrix)
        tables.setdefault("A_F_search_routes", []).extend(search_table(parts))
        rows = primary_table(data, tier, parts, booter, data.a1_cells)
        tables["P_primary_and_sensitivity"].extend(rows)
        fact = {r["contrast"]: r for r in rows if r["analysis"].startswith("main") and r["status"] != "NOT_IN_MANIFEST"}
        if "F" in parts:
            gaps = parts["F"].gaps() + parts["F"].gaps("VERIFIED")
            tables.setdefault("F_gap", []).extend(gaps)
            fact.update(f_facts(gaps))
        facts["A1" if tier == main else SHORT[tier]] = fact
    seed = int(data.cfg["statistics"]["bootstrap"]["seed"])
    tables["C_confirmation"], summary = confirmation(data, tiers, seed)
    tables["C_confirmation_summary"] = summary
    tables["E_agreement"], tables["E_mismatch_stages"], tables["E_runs"] = continuity(data, tiers)
    facts["label"] = SHORT.get(main, "A1")
    facts["confirm"] = summary[0] if summary else None
    conditions, verdicts = judge(facts, float(data.cfg["statistics"]["sesoi_pp"]))
    tables["V_conditions"], tables["V_verdicts"] = conditions, verdicts
    return {k: v for k, v in tables.items() if v}, chosen


def report(tables, meta):
    show = ("analysis", "tier", "contrast", "n_scenes", "estimate", "lo95", "hi95", "lo98", "hi98", "bound_lo", "bound_hi",
            "unknown_cells", "plus_k", "plus_n", "minus_k", "minus_n", "status")
    primary = [r for r in tables["P_primary_and_sensitivity"] if r["analysis"].startswith("main")]
    parts = [f"# Tables of `{meta['protocol']}`", f"**{meta['stamp']}**" if meta["stamp"] else "",
             "Rates in percent, contrasts in percentage points, weighted by decision length. Intervals are percentile "
             f"bootstraps over scenes within strata, {meta['resamples']} resamples, seed {meta['bootstrap_seed']}. "
             "`lo98`/`hi98` are the 98.33% limits. An unknown or missing cell counts as no witness in `estimate`; "
             "`bound_lo`/`bound_hi` are the estimates under the least and most favourable completion, and the `outer_` "
             "limits, which the verdicts use, are the intervals around them. `inner_lo95` is the lower 95% limit under "
             "the most favourable completion, used by the one 'not above 0' condition.",
             "## Verdicts", markdown(tables["V_verdicts"]), "## Conditions", markdown(tables["V_conditions"]),
             "## Primary contrasts", markdown(primary, [c for c in show if any(c in r for r in primary)]),
             "## Reconciliation", markdown(tables["0_reconciliation"]), "## All tables",
             "\n".join(f"- [`{name}`](tables/{name}.md): {len(rows)} rows" for name, rows in sorted(tables.items()))]
    return "\n\n".join(p for p in parts if p) + "\n"


def write(out, data, tables, chosen, args, resamples):
    out = Path(out)
    stamp = "SYNTHETIC / DEVELOPMENT DATA" if data.dev or any(r["synthetic"] for r in data.rows.values()) or any(
        SHORT[t] == "B" for t in data.tiers()) else ""
    d = data.cfg["experiment_D"]
    meta = {"protocol": data.cfg["version"], "stamp": stamp, "tiers": {SHORT[t]: {
        e: len(data.scenes(e, t)) for e in "ACDEF" if data.scenes(e, t)} for t in data.tiers()},
        "resamples": resamples, "bootstrap_seed": data.cfg["statistics"]["bootstrap"]["seed"],
        "base_cpu_s": d.get("base_cpu_s"), "budget_multiples": d["budget_multiples"], "strongest_R": {
            SHORT[t]: v for t, v in chosen.items()}, "analysis_sha256": analysis_hash(),
        "config_sha256": data.cfg.get("config_sha256"), "unblinded_a0": bool(args.unblind_a0),
        "inputs": {kind: [file_sha(p) for p in getattr(args, kind)] for kind in ("manifests", "rows", "reused")},
        "a1_cell_keys_sha256": args.a1_cell_keys and file_sha(args.a1_cell_keys)}
    for name, rows in tables.items():
        write_table(out / "tables", name, rows)
    (out / "report.md").write_text(report(tables, meta))
    (out / "meta.json").write_text(json.dumps(meta, indent=1, sort_keys=True) + "\n")
    private = [{"case": data.label[i["scene_hash"]], "scene_hash": i["scene_hash"], "root_id": i["root_id"]}
               for i in data.panel]
    write_table(out / "private", "case_key", private)
    write_table(out / "private", "problems", reconcile(data)[1] or [{"problem": "none"}])
    found = leaks([out / "report.md", out / "meta.json", *(out / "tables").iterdir()], data.panel, data.banks.values())
    if found:
        raise SystemExit(f"Private identifiers in public files: {found}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    for name in ("run", "lock"):
        a = sp.add_parser(name)
        for option in ("config", "panel", "bank", "out"):
            a.add_argument("--" + option, type=Path, required=True)
        for option in ("manifests", "rows"):
            a.add_argument("--" + option, type=Path, nargs="+", required=True)
        a.add_argument("--reused", type=Path, nargs="*", default=[])
        a.add_argument("--resamples", type=int, help="development only; the protocol fixes 5,000")
        if name == "run":
            a.add_argument("--dev", action="store_true", help="file PILOT rows under the experiment they imitate")
            a.add_argument("--unblind-a0", action="store_true")
            a.add_argument("--lock", type=Path)
            a.add_argument("--a1-cell-keys", type=Path, help="output of `cells`; needed with --unblind-a0")
        else:
            a.add_argument("--commit", required=True)
    a = sp.add_parser("cells")
    for option in ("scenes", "flags", "out"):
        a.add_argument("--" + option, type=Path, required=True)
    args = ap.parse_args(argv)
    if args.cmd == "cells":
        keys, roots = tier_cells(args.scenes, args.flags)
        args.out.write_text("".join(f"{k}\n" for k in keys))
        print(f"{len(keys)} cell layouts of {roots} A1-tier roots")
        return 0
    cfg, unblind, lock = load(args.config), False, None
    if args.cmd == "run" and args.unblind_a0:
        if not args.lock or not args.a1_cell_keys:
            raise Sealed("--unblind-a0 needs --lock and --a1-cell-keys")
        lock, unblind = check_lock(json.loads(args.lock.read_text()), cfg), True
    data = load_inputs(cfg, args.panel, args.bank, args.manifests, args.rows, args.reused,
                       getattr(args, "dev", False), unblind)
    if args.cmd == "lock":
        jobs = data.jobs.get(("D", A1), [])
        missing = sum(j["key"] not in data.rows for j in jobs)
        if not jobs or missing:
            raise SystemExit(f"The R schedule needs complete A1 policy rows ({missing} of {len(jobs)} missing)")
        strongest = Policies(data, A1, Booter(data, A1, 10)).strongest
        value = make_lock(cfg, args.commit, strongest, {k: [file_sha(p) for p in getattr(args, k)]
                                                       for k in ("manifests", "rows")})
        args.out.write_text(json.dumps(value, indent=1, sort_keys=True) + "\n")
        print(json.dumps(value, indent=1, sort_keys=True))
        return 0
    if args.a1_cell_keys:
        whole = set(args.a1_cell_keys.read_text().split())
        if not data.a1_cells <= whole:
            raise SystemExit("--a1-cell-keys does not hold every A1 panel layout; it must list the whole tier")
        data.a1_cells = whole
    tables, chosen = analyse(data, lock and lock["strongest_R"], args.resamples)
    write(args.out, data, tables, chosen, args, args.resamples or cfg["statistics"]["bootstrap"]["resamples"])
    for row in tables["V_verdicts"]:
        print(f"{row['state']:16} at 98.33%: {row['state_98']:14} {row['verdict']}  {row['note']}")
    bad = [r for r in tables["0_reconciliation"] if r["status"] != "OK"]
    print(f"reconciliation: {'OK' if not bad else 'CHECK ' + ', '.join(r['experiment'] + ' ' + r['tier'] for r in bad)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
