"""P2-A1 checks 1 (paired design), 4 (T1 confound), 6 (RIMOR rows), 7 (counts) and the
deterministic selections for checks 2, 3 and 5. No MuJoCo.

python3 validation/p2a1/analyze.py --pilot P --rimor RUNS.jsonl --d1 D1 --manifest M --out OUT
"""

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
from statistics import median
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from vheight.p2.gate import gate_statistics, jaccard  # noqa: E402
from vheight.p2.protocol import POSES  # noqa: E402
from common import (CLASSES, T0, T1, T2, T3, T4, T5, labels, lengths, load_pilot,  # noqa: E402
                    pose_key, show)

POSES = tuple(pose_key(p) for p in POSES)


def ptype(p, q):
    lat, ht = p[0] != q[0], p[1] != q[1]
    return "diagonal" if lat and ht else "lateral" if lat else "height"


def h(text):
    return sha256(("p2a1:" + text).encode()).hexdigest()


def counts(rows, lab):
    table = defaultdict(Counter)
    for rid, items in rows.items():
        stratum = lab[rid].split("-")[0]
        for row in items:
            table[(stratum, row["test"])][row["outcome"]] += 1
            table[("All", row["test"])][row["outcome"]] += 1
    other = Counter(row["outcome"] for items in rows.values() for row in items
                    if row["outcome"] not in CLASSES)
    return {f"{s}|{t}": "/".join(str(c[k]) for k in CLASSES) for (s, t), c in sorted(table.items())}, other


def paired(rows, frozen):
    problems = []
    for rid, items in rows.items():
        expected = {c["candidate"] for c in frozen[rid]["candidates"]}
        hashes = {json.dumps(r["input_hashes"], sort_keys=True) for r in items}
        commits = {r["commit"] for r in items}
        if len(hashes) != 1 or len(commits) != 1:
            problems.append((rid, "hash/commit not constant", len(hashes), len(commits)))
        for pose in POSES:
            for seed in (0, 1, 2):
                got = [r["candidate"] for r in items if r["pose"] == pose and r["seed"] == seed
                       and r["test"] == T5]
                if sorted(got) != sorted(expected):
                    problems.append((rid, pose, seed, "T5 set", len(got), len(expected)))
                for test in (T1, T3, T4):
                    n = sum(r["pose"] == pose and r["seed"] == seed and r["test"] == test for r in items)
                    if n != 1:
                        problems.append((rid, pose, seed, test, n))
    cand = {json.loads(h_)["candidates"] for items in rows.values()
            for h_ in {json.dumps(r["input_hashes"], sort_keys=True) for r in items}}
    return problems, sorted(cand)


def with_eligibility(rows, rule):
    """Rewrite T1 rows so that gate.py's T1-eligibility follows `rule(rid, pose) -> bool`."""
    out = {}
    for rid, items in rows.items():
        new = []
        for row in items:
            if row["test"] == T1:
                row = {**row, "outcome": "VERIFIED" if rule(rid, row["pose"]) else "UNKNOWN"}
            new.append(row)
        out[rid] = new
    return out


def summarize(stats, lab):
    roots = {lab[rid]: len({frozenset(i["poses"]) for i in r["criteria"]["c"]})
             for rid, r in stats["roots"].items()}
    return {"c_roots": stats["root_counts"]["c"], "c_pairs": stats["pair_counts"]["c"],
            "roots_with_c": sorted(k for k, v in roots.items() if v), "pairs_by_root": roots}


def main():
    ap = argparse.ArgumentParser()
    for name in ("pilot", "rimor", "d1", "manifest", "out"):
        ap.add_argument("--" + name, type=Path, required=True)
    args = ap.parse_args()
    lab = labels(args.manifest)
    frozen = json.loads((args.pilot / "candidates.json").read_text())
    rows = load_pilot(args.pilot)
    L = lengths(frozen)
    result = {}

    # ---- check 7: counts
    table, other = counts(rows, lab)
    result["counts"] = table
    result["non_class_outcomes"] = dict(other)
    result["n_rows"] = sum(map(len, rows.values()))
    result["domain_exhausted_rows"] = sum(r["outcome"] == "DOMAIN_EXHAUSTED" for v in rows.values() for r in v)
    result["certified_infeasible_rows"] = sum(r["outcome"] == "CERTIFIED_INFEASIBLE" for v in rows.values() for r in v)
    result["legacy_kind_certified_rows"] = sum(r.get("legacy_kind") == "CERTIFIED" for v in rows.values() for r in v)
    seeds = defaultdict(Counter)
    for v in rows.values():
        for r in v:
            seeds[r["test"]][r["seed"]] += r["outcome"] == "VERIFIED"
    result["verified_by_seed"] = {t: dict(c) for t, c in seeds.items()}

    # ---- check 1: paired design
    problems, cand_hashes = paired(rows, frozen)
    result["paired_problems"] = problems[:20]
    result["paired_problem_count"] = len(problems)
    result["row_candidate_hashes"] = cand_hashes

    # ---- gate recompute (frozen rule)
    base = gate_statistics(rows, L)
    cf = gate_statistics(rows, L, contact_free=True)
    result["gate"] = {name: {"roots": s["root_counts"], "pairs": s["pair_counts"], "noise": s["noise"],
                             "adjacent": s["adjacent"], "extreme": s["extreme"],
                             "median_t4": s["median_t4_seed0_wall_s"], "n_t4": s["t4_seed0_wall_n"]}
                      for name, s in (("primary", base), ("contact_free", cf))}
    result["gate_primary_by_root"] = summarize(base, lab)

    # ---- check 4: T1 confound
    def verified_at(rid, pose, tests):
        return any(r["pose"] == pose and r["test"] in tests and r["outcome"] == "VERIFIED" for r in rows[rid])
    t1_any = {(rid, p): verified_at(rid, p, {T1}) for rid in rows for p in POSES}
    retrieval = {(rid, p): verified_at(rid, p, {T3, T4, T5}) for rid in rows for p in POSES}
    t1_all = {(rid, p): sum(r["pose"] == p and r["test"] == T1 and r["outcome"] == "VERIFIED"
                            for r in rows[rid]) == 3 for rid in rows for p in POSES}
    t1_s0 = {(rid, p): any(r["pose"] == p and r["test"] == T1 and r["seed"] == 0 and r["outcome"] == "VERIFIED"
                           for r in rows[rid]) for rid in rows for p in POSES}
    rules = {
        "frozen (T1 any seed)": lambda rid, p: t1_any[rid, p],
        "loose: T1 OR any verified retrieval (T3/T4/T5)": lambda rid, p: t1_any[rid, p] or retrieval[rid, p],
        "no T1 filter (all poses eligible)": lambda rid, p: True,
        "strict: T1 VERIFIED under all 3 seeds": lambda rid, p: t1_all[rid, p],
        "strict: T1 seed 0 only (protocol's original T1)": lambda rid, p: t1_s0[rid, p],
        "strict: T1 AND verified retrieval at the pose": lambda rid, p: t1_any[rid, p] and retrieval[rid, p],
    }
    sens = {}
    for name, rule in rules.items():
        s = gate_statistics(with_eligibility(rows, rule), L)
        sens[name] = summarize(s, lab)
        sens[name]["eligible_poses"] = sum(rule(rid, p) for rid in rows for p in POSES)
    result["t1_sensitivity"] = sens
    result["t1_fail_but_retrieval"] = sorted(f"{lab[rid]} {show(p)}" for (rid, p), ok in t1_any.items()
                                             if not ok and retrieval[rid, p])

    # empty-V pairs
    empty, nonempty_roots, pairs_by_type = 0, set(), Counter()
    total = 0
    for rid, r in base["roots"].items():
        seen = set()
        for item in r["criteria"]["c"]:
            key = frozenset(item["poses"])
            if key in seen:
                continue
            seen.add(key)
            total += 1
            p, q = (pose_key(x) for x in item["poses"])
            if not r["v"][p] or not r["v"][q]:
                empty += 1
            else:
                nonempty_roots.add(lab[rid])
                pairs_by_type[ptype(p, q)] += 1
    result["c_pairs_total"] = total
    result["c_pairs_one_empty"] = empty
    result["c_roots_excluding_empty_pairs"] = len(nonempty_roots)
    result["c_roots_excluding_empty_pairs_list"] = sorted(nonempty_roots)
    result["c_nonempty_pairs_by_type"] = dict(pairs_by_type)
    # combined: loose T1 and exclude empty-V
    loose = gate_statistics(with_eligibility(rows, rules["loose: T1 OR any verified retrieval (T3/T4/T5)"]), L)
    comb = set()
    for rid, r in loose["roots"].items():
        for item in r["criteria"]["c"]:
            p, q = (pose_key(x) for x in item["poses"])
            if r["v"][p] and r["v"][q]:
                comb.add(lab[rid])
    result["c_roots_loose_T1_and_nonempty"] = sorted(comb)

    # ---- selections for checks 2 and 3
    examples = []
    for rid, r in base["roots"].items():
        ss = r["single_seed"]
        seen = set()
        for item in r["criteria"]["c"]:
            p, q = (pose_key(x) for x in item["poses"])
            if frozenset((p, q)) in seen:
                continue
            seen.add(frozenset((p, q)))
            for good, bad in ((p, q), (q, p)):
                for c in sorted(r["v"][good] - r["v"][bad]):
                    if all(c in ss[good][s] for s in (0, 1, 2)):
                        # failing at `bad` under all 3 seeds: c not in V(bad) means no seed verified it
                        examples.append({"root_id": rid, "label": lab[rid], "candidate": c,
                                         "verified_at": list(good), "failing_at": list(bad),
                                         "pair_type": ptype(good, bad),
                                         "key": h(f"{rid}|{good}|{bad}|{c}")})
    examples.sort(key=lambda e: e["key"])
    result["n_c_examples_all_seed"] = len(examples)
    chosen, roots_used, cells = [], Counter(), set()
    for kind in ("lateral", "height", "diagonal", "lateral", "height", "diagonal"):
        pool = [e for e in examples if e["pair_type"] == kind
                and (e["root_id"], tuple(e["failing_at"]), e["candidate"]) not in cells]
        pool.sort(key=lambda e: (roots_used[e["root_id"]], e["key"]))
        if pool:
            pick = pool[0]
            chosen.append(pick)
            roots_used[pick["root_id"]] += 1
            cells.add((pick["root_id"], tuple(pick["failing_at"]), pick["candidate"]))
    extra = []
    pool = sorted((e for e in examples
                   if (e["root_id"], tuple(e["failing_at"]), e["candidate"]) not in cells),
                  key=lambda e: e["key"])
    while len(extra) < 6 and pool:
        pool.sort(key=lambda e: (roots_used[e["root_id"]], e["key"]))
        pick = pool.pop(0)
        cell = (pick["root_id"], tuple(pick["failing_at"]), pick["candidate"])
        if cell in cells:
            continue
        extra.append(pick)
        roots_used[pick["root_id"]] += 1
        cells.add(cell)
    result["selection_check2"] = chosen
    result["selection_check3_extra"] = extra

    # add sequence and recorded seed-0 outcomes / failure reason
    index = {(r["root_id"], r["pose"], r["seed"], r["test"], r["candidate"]): r
             for v in rows.values() for r in v}
    seqs = {rid: {c["candidate"]: c["sequence"] for c in fr["candidates"]} for rid, fr in frozen.items()}
    for e in chosen + extra:
        e["sequence"] = seqs[e["root_id"]][e["candidate"]]
        for side in ("verified_at", "failing_at"):
            for s in (0, 1, 2):
                r = index[e["root_id"], tuple(e[side]), s, T5, e["candidate"]]
                e.setdefault("recorded", {})[f"{side}|{s}"] = {
                    "outcome": r["outcome"], "witnesses": r.get("witnesses", []),
                    "failed_step": r.get("failed_step"), "reason": r.get("reason")}

    # ---- check 6: RIMOR rows
    rim = [json.loads(line) for line in args.rimor.read_text().splitlines()]
    teacher_ok = {(rid, p) for rid in rows for p in POSES if retrieval[rid, p]}
    rim_ok = defaultdict(set)
    rim_status = Counter()
    for r in rim:
        rim_status[(r["decision"], r["xy_status"], r["outcome"])] += 1
        if r["outcome"] == "VERIFIED" and r["decision"] == "REPAIR":
            rim_ok[r["root_id"]].add(pose_key(r["pose"]))
    viol = sorted(f"{lab[rid]} {show(p)}" for rid, ps in rim_ok.items() for p in ps if (rid, p) not in teacher_ok)
    result["rimor_rows"] = len(rim)
    result["rimor_status"] = {"|".join(k): v for k, v in rim_status.items()}
    result["rimor_success_without_teacher"] = viol
    cells = defaultdict(list)
    for r in rim:
        if r["decision"] == "REPAIR":
            cells[(r["root_id"], pose_key(r["pose"]))].append(r["outcome"] == "VERIFIED")
    tab = Counter()
    for (rid, p), oks in cells.items():
        kind = "all" if all(oks) else "some" if any(oks) else "none"
        tab[f"{kind}|teacher={'yes' if (rid, p) in teacher_ok else 'no'}"] += 1
    result["rimor_cells"] = dict(tab)
    s_pick = sorted((r for r in rim if r["xy_status"] == "SUCCESS" and r["decision"] == "REPAIR"),
                    key=lambda r: h(f"{r['root_id']}|{r['pose']}|{r['seed']}"))[0]
    f_pick = sorted((r for r in rim if r["decision"] == "REPAIR" and r["outcome"] != "VERIFIED"
                     and (r["root_id"], pose_key(r["pose"])) in teacher_ok),
                    key=lambda r: h(f"{r['root_id']}|{r['pose']}|{r['seed']}"))[0]
    result["selection_check6"] = [{k: r[k] for k in ("root_id", "label", "pose", "seed", "sequence",
                                                    "xy_status", "outcome", "decision")}
                                  for r in (s_pick, f_pick)]

    # ---- check 5: D1 selection (2 FAIL, 2 OK relocation actions)
    report = json.loads((args.d1 / "report.json").read_text())
    planned = json.loads((args.d1 / "plan.json").read_text())
    iso = [json.loads(line) for line in (args.d1 / "isolated.jsonl").read_text().splitlines()]
    by_key = defaultdict(list)
    for r in iso:
        by_key[r["key"]].append(r)
    acts = [a for a in planned["actions"] if not a["target"]]
    verdict = {a["key"]: ("OK" if any(r["outcome"] == "VERIFIED" for r in by_key[a["key"]]) else "FAIL") for a in acts}
    result["d1_counts"] = dict(Counter(verdict.values()))
    split = Counter((verdict[a["key"]], a["ceiling_lowered_in_isolation"]) for a in acts)
    result["d1_ceiling"] = {f"{v}|lowered={low}": n for (v, low), n in split.items()}
    d1 = []
    for want in ("FAIL", "OK"):
        pool = sorted((a for a in acts if verdict[a["key"]] == want), key=lambda a: h(a["key"]))
        picked, rset = [], set()
        for a in pool:
            if a["root_id"] in rset:
                continue
            picked.append(a)
            rset.add(a["root_id"])
            if len(picked) == 2:
                break
        for a in picked:
            d1.append({**a, "label": lab[a["root_id"]], "verdict": want,
                       "recorded": [{"seed": r["seed"], "outcome": r["outcome"],
                                     "witnesses": [s.get("witness") for s in r.get("steps", []) if s.get("witness")]}
                                    for r in sorted(by_key[a["key"]], key=lambda r: r["seed"])]})
    result["selection_check5"] = d1
    result["d1_report_keys"] = sorted(report)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "analysis.json").write_text(json.dumps(result, indent=1, default=str) + "\n")
    print(json.dumps({k: v for k, v in result.items() if not k.startswith("selection") and k != "counts"},
                     indent=1, default=str)[:6000])


if __name__ == "__main__":
    main()
