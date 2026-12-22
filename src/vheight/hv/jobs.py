"""Job manifests, canonical keys, evidence reuse and cost estimates (protocol §2, §4). No MuJoCo import.

    python -m vheight.hv.jobs build --config C --panel P --bank B --base-cpu-s S --out DIR
           [--main MAIN_RUNS --ik IK_RUNS --parity PARITY.json --reused REUSED.jsonl]
    python -m vheight.hv.jobs confirm --config C --panel P --bank B --rows RUNS... --out DIR
    python -m vheight.hv.jobs pilot --config C --panel PILOT --bank B --out FILE

`build` writes one manifest per experiment and tier (A, C, D, F × A1, A0). A job whose evaluation inputs
match a stored P3 row in every field gets ``reuse``; the matching rows are copied to REUSED with their
original cost, provenance and key. Nothing is reused without a passing parity report.
"""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from ..p2.protocol import canonical
from ..p3.calibrate import placement_m
from .config import (CF, IK_FIELDS, evaluator_files, file_sha, ik_params, load, normal_sequence,
                     plan_hash, read_jsonl, sha, tagged, teacher_files, write_jsonl)
from .panel import rank_hash

SHORT = {"A1_HELDOUT_EVAL": "A1", "A0_SEALED_BENCH": "A0", "B_V34_TRAIN_VAL": "B"}
SEALED = "A0_SEALED_BENCH"
# Evaluator files of the two P3 launches (protocol PA4). The IK pass ran the present files. The main
# sweep predates the IK hook: three files differ, and only the exact parity rows show that the hook's
# defaults reproduce it.
IK_LAUNCH = {
    "ik.py": "d64b24e936f58a5f9b9f4997328917b1c926b30295fdca2ad59b0d72f46f1aa7",
    "scene_adapter.py": "5de2946ac32468f520e455304bb16cbfdb380b210b304f299bc49fff92485231",
    "frames.py": "59dd6c8037706043f12e54d31f13dd8aae3202129eac052a80c75eb68dd88154",
    "source.py": "92ec1f927fe81abdc55331ce53348d099316c71f8b6ea621f877eac8787619df",
    "p2/rimor_xy.py": "540b4deac4cfca16578390d0bddfe95923ff7b4c7af63b79332af1e3d0042f41",
    "p2/teacher.py": "8624dc78f3ef4b2eb657ea2443106af13af5d60a0020b7bebdf8b0613cf5ba1f",
    "p2/contact.py": "64e4f14ed07966f57be3f8f63ef8cd4da3678e2f49da2eb009a842d88d752fa6",
    "p2/protocol.py": "cb9074a30c67554e19b76c1a46058f23035e9c95598b6f1bff56ffe60266ad90"}
LAUNCH_EVALUATOR = {"ik": IK_LAUNCH, "main": {
    **IK_LAUNCH, "ik.py": None,
    "scene_adapter.py": "db73ab9762d11d5ce232f8068ce7f61ecd1c7aecc76fab9d0337099d4a8743fb",
    "p2/rimor_xy.py": "3dff7dc5d51408c4ef85b73dc876df86ca8fdaba804677f5608f3aa5950a17ba"}}
META = ("key", "exp", "tier", "slot", "budget", "reuse", "note", "role")  # never change an outcome

# ---------------------------------------------------------------------------- jobs and keys


def key_of(job):
    """Canonical key: every job field that can change an outcome, and nothing else."""
    head = f"{job['kind']}|{job['scene_hash']}|h={float(job['h_cm']):+.2f}"
    if job["kind"] in ("trial", "continuity"):
        ik = ",".join(str(int(job["ik"][f])) for f in IK_FIELDS)
        key = f"{head}|plan={job['plan_hash']}|ik={ik}|rrt={int(job['rrt_seed'])}"
        if job["kind"] == "trial":
            key += f"|order={job['grasp_order'] if job['grasp_order'] is not None else '-'}"
            key += f"|mod={job['modified'] or '-'}"
        return key
    if job["kind"] == "policy":
        plans = sha(canonical([[p["slot"], p["plan_hash"]] for p in job["plans"]]))[:16]
        times = ",".join(str(m) for m in job["multiples"])
        return f"{head}|{job['policy']}|B={float(job['base_cpu_s']):.6f}|x={times}|bank={plans}|sched={job['schedule']}"
    rest = {k: v for k, v in job.items() if k not in META + ("kind", "scene_hash", "h_cm")}
    return f"{head}|{sha(canonical(rest))}"


def exp_F(panel, plans, cfg):
    """PA2: the baseline plan end to end under labelled modified checks; direct plans included."""
    f, jobs = cfg["experiment_F"], []
    seed, rrt = f["seed_pair"]
    for item in panel:
        cells = [(h, name) for h in f["heights_cm"] for name in f["modified"]]
        if item["sub_B"]:
            cells += [(h, name) for h in f["extra_heights_cm_B_roots"] for name in f["modified"]
                      if "ceiling_relaxed" in name.split("+")]
        jobs += [trial("F", item, original_plan(item, plans), h, ik_params(cfg, f["budget"], seed), rrt,
                       f["budget"], modified=name) for h, name in cells]
    return finish(jobs)


def schedule_hash(cfg):
    """Everything outside the job that shapes a policy: seed pairs and the two IK budgets."""
    return sha(canonical([cfg["experiment_D"]["seed_cycle"], cfg["ik_budgets"]]))[:16]


def order_key(job):
    """Hash order over all arms; the five policies of one query share a group and stay adjacent."""
    if job["kind"] == "policy":
        return tagged("order", "policy", job["scene_hash"], job["h_cm"]), tagged("order", job["key"])
    return tagged("order", job["key"]), ""


def finish(jobs):
    for job in jobs:
        job["key"] = key_of(job)
    keys = Counter(job["key"] for job in jobs)
    if len(keys) != len(jobs):
        raise ValueError(f"{len(jobs) - len(keys)} duplicate job keys")
    return sorted(jobs, key=order_key)


def trial(exp, item, plan, h_cm, ik, rrt_seed, budget, **extra):
    sequence = normal_sequence(plan["sequence"])
    return {"kind": "trial", "exp": exp, "tier": item["tier"], "scene_hash": item["scene_hash"],
            "h_cm": float(h_cm), "slot": plan["slot"], "sequence": sequence,
            "plan_hash": plan_hash(sequence), "ik": ik, "budget": budget, "rrt_seed": int(rrt_seed),
            "grasp_order": None, "modified": None, **extra}


def original_plan(item, decisions):
    """Slot 0: the executed V3.4 decision; the direct plan for NOOP roots."""
    return {"slot": 0, "sequence": normal_sequence(decisions[item["scene_hash"]])}


def exp_A(panel, plans, cfg):
    a, jobs = cfg["experiment_A"], []
    for item in panel:
        plan = original_plan(item, plans)
        for part, heights in ((a["cross"], a["heights_cm"]), (a["rrt_extra"], a["rrt_extra"]["heights_cm"])):
            jobs += [trial("A", item, plan, h, ik_params(cfg, budget, seed), rrt, budget)
                     for h in heights for budget in part["budget"] for seed in part["ik_seed"]
                     for rrt in part["rrt_seed"]]
    return finish(jobs)


def exp_C(panel, banks, cfg):
    c, jobs = cfg["experiment_C"], []
    for item in panel:
        if item["decision"] == "REPAIR":
            jobs += [trial("C", item, plan, h, ik_params(cfg, c["budget"], seed), rrt, c["budget"])
                     for plan in banks[item["scene_hash"]]["plans"] for h in c["heights_cm"]
                     for seed, rrt in c["seed_pairs"]]
    return finish(jobs)


def exp_D(panel, banks, cfg, base_cpu_s, exp="D", heights=None):
    d, jobs = cfg["experiment_D"], []
    for item in panel:
        if item["decision"] == "REPAIR":
            plans = [{k: p[k] for k in ("slot", "plan_hash", "sequence")}
                     for p in banks[item["scene_hash"]]["plans"]]
            jobs += [{"kind": "policy", "exp": exp, "tier": item["tier"], "scene_hash": item["scene_hash"],
                      "h_cm": float(h), "policy": policy, "plans": plans,
                      "base_cpu_s": float(base_cpu_s), "multiples": d["budget_multiples"],
                      "schedule": schedule_hash(cfg)}
                     for h in heights or d["heights_cm"] for policy in d["policies"]]
    return finish(jobs)


def pilot(panel, banks, cfg):
    """Timing pilot on non-evaluation roots: original plan, three heights, both budgets."""
    if any(item["tier"] in cfg["panel"] for item in panel):
        raise ValueError("Pilot roots must not come from an evaluation tier")
    return finish([trial("PILOT", item, banks[item["scene_hash"]]["plans"][0], h,
                         ik_params(cfg, budget, 7), 0, budget)
                   for item in panel for h in cfg["experiment_C"]["heights_cm"]
                   for budget in ("default", "ikB4")])

# ---------------------------------------------------------------------------- crossovers


def success_table(rows, panel, banks, cfg):
    """{scene: {plan_hash: {h: {seed pair: True, False or None}}}} for the cells of Experiment C (CF endpoint).

    Rows are matched by job identity, whichever arm logged them (PA19): A and C share the original plan
    at (7, 0) and `runner.merge` keeps A's copy. A decided rerun replaces an UNKNOWN row. None = still
    UNKNOWN, or two decided rows that differ in outcome, bits or witnesses."""
    cells = {job["key"]: job for job in exp_C([i for i in panel if i["scene_hash"] in banks], banks, cfg)}
    results = defaultdict(set)
    for row in rows:
        key = key_of(row) if row["kind"] == "trial" else None
        if key in cells:
            xy = row.get("xy") or {}
            witnesses = tuple(str(w) for part in "xy" for w in (xy.get(part) or {}).get("witnesses", ()))
            results[key].add((row["outcome"], row.get("x_bit"), row.get("y_bit"), witnesses))
    table = defaultdict(lambda: defaultdict(lambda: defaultdict(dict)))
    for key, found in results.items():
        decided = {r for r in found if r[0] != "UNKNOWN"}       # a rerun may replace an UNKNOWN row (PA30)
        job = cells[key]
        table[job["scene_hash"]][job["plan_hash"]][job["h_cm"]][job["ik"]["ik_seed"], job["rrt_seed"]] = (
            next(iter(decided))[0] == CF if len(decided) == 1 else None)
    return table


def rates(table, plan, heights, n):
    """Successes of a plan per height, or None unless every cell is present and known."""
    cells = [table[plan].get(h, {}) for h in heights]
    complete = all(len(cell) == n and None not in cell.values() for cell in cells)
    return [sum(cell.values()) for cell in cells] if complete else None


def crossovers(table, root_ids, cfg):
    """The best crossing pair of every scene that has one, in panel hash order."""
    heights = [float(h) for h in cfg["experiment_C"]["heights_cm"]]
    n, found = len(cfg["experiment_C"]["seed_pairs"]), []
    for scene, plans in table.items():
        done = {p: r for p in plans if (r := rates(plans, p, heights, n)) is not None}
        pairs = []
        for a, (a_low, *_, a_high) in done.items():
            for b, (b_low, *_, b_high) in done.items():
                if a_low >= 2 and a_high <= 1 and b_low <= 1 and b_high >= 2:
                    contrast = (a_low - a_high) + (b_high - b_low)
                    pairs.append((-contrast, tagged("crossover", root_ids[scene], a, b), a, b))
        if pairs:
            contrast, _, a, b = min(pairs)
            found.append({"scene_hash": scene, "A": a, "B": b, "contrast": -contrast,
                          "strict": -contrast == 2 * n})
    return sorted(found, key=lambda f: rank_hash(root_ids[f["scene_hash"]]))


def controls(table, chosen, crossing, panel, cfg):
    """One matched stable control per chosen scene: same tier and length, a plan passing every cell."""
    heights = [float(h) for h in cfg["experiment_C"]["heights_cm"]]
    n, meta = len(cfg["experiment_C"]["seed_pairs"]), {i["scene_hash"]: i for i in panel}
    pool = []
    for scene, plans in table.items():
        stable = [p for p in plans if rates(plans, p, heights, n) == [n] * len(heights)]
        if stable and scene not in crossing:
            pool.append((meta[scene]["panel_hash"], scene,
                         min(stable, key=lambda p: tagged("control", meta[scene]["root_id"], p))))
    pool.sort()
    used, out = set(), []
    for item in chosen:
        want = meta[item["scene_hash"]]
        pick = next(((s, p) for _, s, p in pool if s not in used
                     and (meta[s]["tier"], meta[s]["L"]) == (want["tier"], want["L"])), None)
        if pick:
            used.add(pick[0])
        out.append({"for": item["scene_hash"], "scene_hash": pick and pick[0], "plan": pick and pick[1]})
    return out


def exp_confirm(rows, panel, banks, cfg):
    """CONFIRM trials and Experiment E jobs, built only from the Experiment C cells of both tiers."""
    meta = {i["scene_hash"]: i for i in panel}
    table = success_table(rows, panel, banks, cfg)
    root_ids = {s: i["root_id"] for s, i in meta.items()}
    found = crossovers(table, root_ids, cfg)
    rule = cfg["experiment_C"]["confirm"]
    chosen = found[:rule["max_scenes"]]
    matched = controls(table, chosen, {f["scene_hash"] for f in found}, panel, cfg)
    heights = cfg["experiment_C"]["heights_cm"]

    def plan_of(scene, digest):
        return next(p for p in banks[scene]["plans"] if p["plan_hash"] == digest)

    confirm = [trial("CONFIRM", meta[f["scene_hash"]], plan_of(f["scene_hash"], f[side]), h,
                     ik_params(cfg, rule["budget"], seed), rrt, rule["budget"], role=side)
               for f in chosen for side in "AB" for h in heights for seed, rrt in rule["seed_pairs"]]
    seed, rrt = cfg["experiment_C"]["seed_pairs"][0]
    cases = [(f["scene_hash"], f[side], "crossover_" + side) for f in chosen for side in "AB"]
    cases += [(m["scene_hash"], m["plan"], "control") for m in matched if m["scene_hash"]]
    replay = []
    for scene, digest, role in cases:
        for h in heights:
            job = trial("E", meta[scene], plan_of(scene, digest), h,
                        ik_params(cfg, "default", seed), rrt, "default", role=role)
            replay.append({k: v for k, v in {**job, "kind": "continuity"}.items()
                           if k not in ("grasp_order", "modified")})
    return finish(confirm), finish(replay), {"crossovers": found, "controls": matched}

# ---------------------------------------------------------------------------- reuse


def stored_inputs(row, log, cfg):
    """All evaluation inputs of a P3 row, or None if it is not an executed trial at u = 0."""
    if row["placement_cm"][0] != 0 or "xy" not in row or row["outcome"] == "UNKNOWN":
        return None
    xy, origin = row["xy"], row["provenance"]
    declared = {**ik_params(cfg, "default", row["ik_seed"]), **(row.get("ik") or {})}
    actual = row.get("ik_params")
    if actual is None:  # launch commit f1b203c had no IK hook: only the pinned source sampler existed
        if log != "main" or row["ik_hook"] != "source_default" or declared != ik_params(cfg, "default", 7):
            return None
        actual = declared
    if "ik" in xy and xy["ik"] != actual:
        return None
    pins = cfg["pins"]
    launch = pins["launch_code"][{"main": "main", "ik": "ik_pass"}[log]]
    ok = (actual == declared and origin["git_commit"].startswith(launch)
          and origin["teacher_commit"] == pins["teacher_commit"] == xy["source_commit"]
          and origin["v34_commit"] == pins["v34_commit"]
          and origin["scenes_sha256"] == pins["scenes_sha256"]
          and origin["decisions_sha256"] == pins["decisions_sha256"]
          and xy["root_id"] == row["root_id"] and xy["seed"] == row["seed"]
          and normal_sequence(xy["sequence"]) == normal_sequence(row["sequence"])
          and xy["decision"] == ("REPAIR" if row["sequence"] else "NOOP")
          and list(xy["pose"]) == list(row["pose_m"]) == list(placement_m(row["placement_cm"]))
          and row["start"]["outcome"] == "VERIFIED" and xy["x"]["x"] in (0, 1) and xy["y"]["y"] in (0, 1))
    if not ok:
        return None
    return canonical({"scene_hash": row["scene_hash"], "root_sha256": row["root_sha256"],
                      "h_cm": float(row["placement_cm"][1]), "ik": actual, "rrt_seed": row["seed"],
                      "sequence": normal_sequence(row["sequence"]), "grasp_order": None, "modified": None})


def job_inputs(job, root_sha256):
    return canonical({"root_sha256": root_sha256, **{k: job[k] for k in (
        "scene_hash", "h_cm", "ik", "rrt_seed", "sequence", "grasp_order", "modified")}})


def index_rows(path, log, cfg):
    """{inputs: row} of a pinned P3 log. The first row wins (the IK log repeats 24 main rows)."""
    pin = cfg["pins"]["main_runs_sha256" if log == "main" else "ik_runs_sha256"]
    if file_sha(path) != pin:
        raise ValueError(f"{log} log differs from its pinned SHA-256")
    found = {}
    with open(path) as handle:
        for line in handle:
            row = json.loads(line)
            inputs = stored_inputs(row, log, cfg)
            if inputs is not None:
                found.setdefault(inputs, row)
    return found


def reused_row(job, item, stored, log):
    """A P3 row in the hv row layout, with its own cost and provenance."""
    keep = ("start", "pose_m", "outcome", "x_bit", "y_bit", "x_fail", "y_fail", "xy_status",
            "v34_outcome", "grasps", "max_penetration_mm", "cpu_s", "wall_s", "peak_rss_kib", "xy")
    return {**{k: v for k, v in job.items() if k != "reuse"},
            **{k: item[k] for k in ("root_id", "root_sha256", "tier", "L", "n_objects")},
            **{k: stored[k] for k in keep if k in stored}, "ik_actual": job["ik"],
            "reused_from": {"log": log, "key": stored["job_key"]}, "provenance": stored["provenance"]}


def check_reuse(parity, evaluator, teacher):
    """Evaluator and teacher files of this code, of the parity run and of the P3 launches agree (PA4)."""
    if not parity or not parity.get("passed"):
        raise ValueError("Reuse needs a passing parity report")
    if evaluator != IK_LAUNCH:
        raise ValueError("Evaluator files differ from the P3 IK launch")
    if parity["evaluator_files"] != evaluator or parity["teacher_files"] != teacher:
        raise ValueError("Parity was measured with other evaluator or teacher files")


def apply_reuse(jobs, panel, logs):
    """Mark reusable trial jobs of A and C and return their rows. ``logs`` = {name: index_rows(...)}"""
    meta, rows = {i["scene_hash"]: i for i in panel}, []
    for job in jobs:
        if job["kind"] != "trial" or job["exp"] not in ("A", "C"):
            continue
        item = meta[job["scene_hash"]]
        inputs = job_inputs(job, item["root_sha256"])
        for name, index in logs.items():
            if inputs in index:
                job["reuse"] = {"log": name, "key": index[inputs]["job_key"]}
                rows.append(reused_row(job, item, index[inputs], name))
                break
    return rows

# ---------------------------------------------------------------------------- CLI


def original_sequences(panel, banks, decisions, roots):
    """Decoded original decision per panel scene ([] for NOOP)."""
    from ..p2.protocol import decode_rimor

    out, by_scene = {}, {d["scene_hash"]: d for d in decisions}
    for item in panel:
        scene = item["scene_hash"]
        out[scene] = [] if item["decision"] == "NOOP" else decode_rimor(roots(item), by_scene[scene]["seq"])
        if scene in banks and banks[scene]["plans"][0]["sequence"] != normal_sequence(out[scene]):
            raise ValueError("Bank slot 0 is not the original decision")
    return out


def by_scene(rows):
    return {row["scene_hash"]: row for row in rows}


def main(argv=None):
    from .bank import root_reader

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    for name in ("build", "confirm", "pilot"):
        a = sp.add_parser(name)
        for option in ("config", "panel", "bank", "out"):
            a.add_argument("--" + option, required=True)
        if name == "build":
            for option in ("decisions", "roots"):
                a.add_argument("--" + option, required=True)
            a.add_argument("--base-cpu-s", type=float, required=True)
            for option in ("main", "ik", "parity"):
                a.add_argument("--" + option)
        if name == "confirm":
            a.add_argument("--rows", nargs="+", required=True)
            a.add_argument("--lock", required=True, help="analysis lock; the rows include sealed outcomes")
    args = ap.parse_args(argv)
    cfg, panel, banks = load(args.config), read_jsonl(args.panel), by_scene(read_jsonl(args.bank))
    out, report = Path(args.out), {}
    if args.cmd == "pilot":
        jobs = pilot(panel, banks, cfg)
        report["pilot"] = {"jobs": len(jobs), "sha256": write_jsonl(out, jobs)}
    elif args.cmd == "confirm":
        from .stats_data import check_lock

        check_lock(json.loads(Path(args.lock).read_text()), cfg)
        rows = [row for path in args.rows for row in read_jsonl(path)]
        confirm, replay, detail = exp_confirm(rows, panel, banks, cfg)
        for name, jobs in (("CONFIRM", confirm), ("E", replay)):
            report[name] = {"jobs": len(jobs), "sha256": write_jsonl(out / f"{name}.jsonl", jobs)}
        (out / "confirm_selection.json").write_text(json.dumps(detail, indent=1, sort_keys=True) + "\n")
    else:
        plans = original_sequences(panel, banks, read_jsonl(args.decisions), root_reader(args.roots))
        logs = {name: index_rows(path, name, cfg) for name, path in (("main", args.main), ("ik", args.ik))
                if path}
        if logs:
            check_reuse(json.loads(Path(args.parity).read_text()) if args.parity else None,
                        evaluator_files(), teacher_files())
        for tier in cfg["panel"]:
            part = [i for i in panel if i["tier"] == tier]
            for name, jobs in (("A", exp_A(part, plans, cfg)), ("C", exp_C(part, banks, cfg)),
                               ("D", exp_D(part, banks, cfg, args.base_cpu_s)),
                               ("F", exp_F(part, plans, cfg))):
                label = f"{name}_{SHORT[tier]}"
                reused = apply_reuse(jobs, part, logs) if logs else []
                report[label] = {"jobs": len(jobs), "reused": len(reused),
                                 "reused_by_log": dict(Counter(r["reused_from"]["log"] for r in reused)),
                                 "to_run": len(jobs) - len(reused),
                                 "sha256": write_jsonl(out / f"{label}.jsonl", jobs)}
                if reused:
                    report[label]["reused_sha256"] = write_jsonl(out / f"{label}.reused.jsonl", reused)
        (out / "manifest_report.json").write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    print(json.dumps(report, indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
