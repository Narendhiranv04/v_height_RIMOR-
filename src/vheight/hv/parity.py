"""Matched parity with both P3 logs, and checks that every hook changes what it claims (host only).

    python -m vheight.hv.parity jobs --config C --scenes S --decisions D --main M --ik I --out DIR
    python -m vheight.hv.parity compare --config C --runs OUT/runs.jsonl --main M --ik I --out FILE
    python -m vheight.hv.parity legacy --config C --panel P --runs OUT/runs.jsonl --main M --ik I --out FILE
    python -m vheight.hv.parity hooks --config C --panel P --roots DIR --bank B --out FILE

`compare` is exact: the whole rimor_xy record without its three timing fields, witness IDs included,
plus the P3 row's derived fields. The only difference allowed is a field the older log never had.
"""

import argparse
from collections import Counter
import json
from pathlib import Path

from .config import evaluator_files, file_sha, ik_params, load, teacher_files, read_jsonl, tagged, write_jsonl
from .jobs import finish, index_rows, job_inputs, stored_inputs, trial
from .panel import row as panel_row
from .trial import strip_timing

DERIVED = ("outcome", "x_bit", "y_bit", "xy_status", "v34_outcome", "grasps", "max_penetration_mm",
           "x_fail", "y_fail", "start", "pose_m")
NEW_FIELDS = {"main": {"ik"}, "ik": set()}  # f1b203c did not write xy["ik"]
HEIGHTS = (-12.5, 0.0, 12.5)
BETWEEN = (-7.5, -5.0, 2.5, 5.0, 7.5, 10.0)  # main log, one row per length, any outcome

# ---------------------------------------------------------------------------- matched rows


def cell_of(row, log):
    """Stratum of the parity set, or None: log, variant, length, height, pass or fail."""
    h = row["placement_cm"][1]
    if row["placement_cm"][0] != 0 or "xy" not in row or h not in HEIGHTS + BETWEEN:
        return None
    if h in BETWEEN:
        return ("main", "rrt0", len(row["sequence"]), h, None) if log == "main" and row["seed"] == 0 else None
    variant = row.get("variant") if log == "ik" else ("rrt0" if row["seed"] == 0 else "rrt12")
    if variant == "ik7_repro":
        return None
    passed = row["outcome"].startswith("VERIFIED")
    if variant == "rrt12":  # extra RRT seeds: one row per length and height, any outcome
        return log, variant, len(row["sequence"]), h, None
    return log, variant, len(row["sequence"]), h, passed


def scan(path, log, cfg):
    """{stratum: (hash, row)}: the first matching row of each stratum in hash order."""
    best = {}
    with open(path) as handle:
        for line in handle:
            row = json.loads(line)
            cell = cell_of(row, log)
            if cell is None or stored_inputs(row, log, cfg) is None:
                continue
            rank = tagged("parity", row["job_key"])
            if cell not in best or rank < best[cell][0]:
                best[cell] = rank, row
    return best


def parity_jobs(paths, scenes, decisions, cfg):
    """Jobs, their panel rows, and the reference key of each job."""
    scenes = {s["scene_hash"]: s for s in scenes}
    decisions = {d["scene_hash"]: d for d in decisions}
    jobs, items = [], {}
    for log, path in paths.items():
        for cell, (_, row) in sorted(scan(path, log, cfg).items(), key=lambda kv: str(kv[0])):
            scene = scenes[row["scene_hash"]]
            item = panel_row(scene, decisions[row["scene_hash"]], len(row["sequence"]), None, {})
            items[item["scene_hash"]] = item
            ik = {**ik_params(cfg, "default", row["ik_seed"]), **(row.get("ik") or {})}
            jobs.append(trial("PARITY", item, {"slot": 0, "sequence": row["sequence"]},
                              row["placement_cm"][1], ik, row["seed"], cell[1],
                              note={"log": log, "key": row["job_key"], "cell": list(cell)}))
    return finish(jobs), list(items.values())


def differences(new, old, log):
    """Fields of a new row that differ from the stored P3 row."""
    a, b = strip_timing(new["xy"]), strip_timing(old["xy"])
    allowed = NEW_FIELDS[log]
    bad = [f"xy.{k}" for k in sorted(a.keys() | b.keys())
           if (k not in b and k not in allowed) or (k in b and a.get(k) != b[k])]
    return bad + [k for k in DERIVED if new.get(k) != old.get(k)]


def compare(rows, paths, cfg):
    wanted = {(r["note"]["log"], r["note"]["key"]): r for r in rows if r["exp"] == "PARITY"}
    checks = []
    for log, path in paths.items():
        with open(path) as handle:
            for line in handle:
                old = json.loads(line)
                new = wanted.get((log, old["job_key"]))
                if new is None or (log == "ik" and old.get("variant") == "ik7_repro"):
                    continue
                diff = differences(new, old, log) if new.get("xy") else ["NO_RECORD"]
                checks.append({"cell": new["note"]["cell"], "outcome": old["outcome"], "exact": not diff,
                               "differing": diff, "cpu_ratio": (new["cpu_s"] or 0) / old["cpu_s"],
                               "witnesses": len(old["xy"]["x"]["witnesses"] + old["xy"]["y"]["witnesses"])})
    exact = sum(c["exact"] for c in checks)
    lengths = {c["cell"][2] for c in checks}
    heights = {c["cell"][3] for c in checks}
    outcomes = {c["outcome"].startswith("VERIFIED") for c in checks}
    logs = {c["cell"][0] for c in checks}
    per_length = Counter(c["cell"][2] for c in checks)
    covered = (len(checks) >= 24 and lengths == {0, 1, 2, 3} and min(per_length.values()) >= 5
               and heights == set(HEIGHTS + BETWEEN)
               and outcomes == {True, False} and logs == set(paths) == {"main", "ik"})
    return {"n": len(checks), "exact": exact, "covered": covered,
            "passed": covered and exact == len(checks) == len(wanted),
            "by_variant": dict(Counter(f"{c['cell'][0]}/{c['cell'][1]}" for c in checks)),
            "by_length": dict(Counter(f"L{c['cell'][2]}" for c in checks)),
            "by_height": dict(Counter(f"{c['cell'][3]:+g}" for c in checks)),
            "by_outcome": dict(Counter(c["outcome"] for c in checks)),
            "witness_ids_compared": sum(c["witnesses"] for c in checks), "checks": checks,
            "evaluator_files": evaluator_files(), "teacher_files": teacher_files(),
            "logs_sha256": {log: file_sha(path) for log, path in paths.items()}}


def legacy(rows, panel, paths, cfg):
    """Every fresh A or C row against every stored P3 row with the same inputs (protocol PA25).

    Only agreement is reported, never an outcome, so it can be used on a blind run."""
    meta = {i["scene_hash"]: i["root_sha256"] for i in panel}
    fresh = {job_inputs(r, meta[r["scene_hash"]]): r for r in rows if r["kind"] == "trial" and r["exp"] in ("A", "C")}
    result = {"fresh_rows": len(fresh)}
    for log, path in paths.items():
        fields, n, exact = Counter(), 0, 0
        for inputs, old in index_rows(path, log, cfg).items():
            new = fresh.get(inputs)
            if new is not None:
                diff = differences(new, old, log) if new.get("xy") else ["NO_RECORD"]
                n, exact = n + 1, exact + (not diff)
                fields.update(diff)
        result[log] = {"compared": n, "exact": exact, "differing_fields": dict(fields)}
    result["passed"] = all(result[log]["compared"] == result[log]["exact"] > 0 for log in paths)
    return result

# ---------------------------------------------------------------------------- hooks


def ik_probe(root, h_cm, params):
    """Every target grasp pose of a fresh environment: starts used, solutions kept, their hash."""
    import numpy as np
    from .. import ik
    from ..p2.teacher import build_env
    from ..p3.calibrate import placement_m
    from ..scene_adapter import BaseEnv, S
    from .trial import patched

    with ik.sampler(**params):
        env = build_env(root, placement_m((0.0, h_cm)))
    target = env.objects[env.obj_id("t0")]
    target["pos"] = env.obj_pos("t0")
    starts, solve = [], BaseEnv.ik

    def spy(self, p, R, q0, iters=100, tol=1e-4):
        if iters == 250:
            starts.append(np.array(q0, float))
        return solve(self, p, R, q0, iters, tol)

    rows = []
    with patched(BaseEnv, "ik", spy):
        for grasp in S.grasp_poses(target, env.table_z):
            starts.clear()
            kept = env.ik_candidates(grasp["position"], grasp["R"], env.q_ready)
            rows.append({"starts": len(starts), "kept": len(kept),
                         "first_random": starts[5].tolist() if len(starts) > 5 else None,
                         "solutions": [q.tobytes().hex() for q in kept]})
    return rows, env


def summarize_ik(rows):
    return {"grasp_poses": len(rows), "starts_max": max(r["starts"] for r in rows),
            "poses_with_random_starts": sum(r["starts"] > 5 for r in rows),
            "poses_stopped_before_random": sum(r["starts"] <= 5 for r in rows),
            "kept_max": max(r["kept"] for r in rows), "kept_total": sum(r["kept"] for r in rows)}


def seed_spy(root, plan, h_cm, params, rrt_seed, store):
    """Seeds that reach each RRT planner and each shortcut call during one real trial."""
    from .. import scene_adapter
    from .trial import patched, run_trial

    scene, seen = scene_adapter.S, Counter()
    init = scene.RRTConnect.__init__
    shortcuts = {}

    def spy_init(self, is_free, edge_free, lower, upper, **kwargs):
        seen["free_move" if len(lower) == 7 else "carry", kwargs.get("seed")] += 1
        return init(self, is_free, edge_free, lower, upper, **kwargs)

    # `plan_carry_xy` is an adapted copy with its own globals, so both namespaces are watched.
    spaces = {"free_move_shortcut": vars(scene),
              "carry_shortcut": scene_adapter.PoseEnv.plan_carry_xy.__globals__}
    for name, space in spaces.items():
        def spy(path, edge_free, *args, _name=name, _source=space["shortcut"], **kwargs):
            seen[_name, kwargs.get("seed")] += 1
            return _source(path, edge_free, *args, **kwargs)
        shortcuts[name] = space["shortcut"]
        space["shortcut"] = spy
    connector = scene_adapter.PoseEnv.plan_free_move

    def spy_free(self, qa, qb, seed=0, max_time=3.0):
        if not getattr(self, "_in_free", False) and qb is self.q_ready:
            seen["connector", seed] += 1
        return connector(self, qa, qb, seed, max_time)

    try:
        with patched(scene.RRTConnect, "__init__", spy_init), \
                patched(scene_adapter.PoseEnv, "plan_free_move", spy_free):
            result = run_trial(root, "hooks", plan, h_cm, params, rrt_seed, None, store)
    finally:
        for name, space in spaces.items():
            space["shortcut"] = shortcuts[name]
    seeds = {}
    for (name, seed), n in seen.items():
        seeds.setdefault(name, {})[str(seed)] = n
    return seeds, result


def hooks(cfg, panel, roots, banks, store):
    """Direct evidence for every knob, on non-evaluation roots."""
    from .. import ik, scene_adapter
    from .trial import guard, hook_points, record_hash, run_trial

    item = next(i for i in panel if i["L"] == 2)
    root, plan = roots(item), banks[item["scene_hash"]]["plans"][0]["sequence"]
    default = {s: ik_params(cfg, "default", s) for s in (7, 11, 17)}
    strong = ik_params(cfg, "ikB4", 7)
    out = {"ik": {}, "ik_seed_effect": {}, "rrt_seed": {}, "grasp_order": {}, "isolation": {}}
    probes = {}
    for h in HEIGHTS:
        for name, params in [(f"seed{s}", p) for s, p in default.items()] + [("ikB4", strong)]:
            rows, env = ik_probe(root, h, params)
            probes[h, name] = rows
            out["ik"][f"{h:+g}/{name}"] = {**summarize_ik(rows), "env_branches": env.n_branches}
        base = probes[h, "seed7"]
        out["ik_seed_effect"][f"{h:+g}"] = {
            "random_starts_differ": len({str([r["first_random"] for r in probes[h, f"seed{s}"]
                                              if r["first_random"]]) for s in default}) == len(default),
            "poses_same_solutions_7_vs_11": sum(a["solutions"] == b["solutions"] for a, b in
                                                zip(base, probes[h, "seed11"])),
            "ikB4_first_random_equals_default": all(
                a["first_random"] == b["first_random"] for a, b in zip(base, probes[h, "ikB4"])
                if a["first_random"] and b["first_random"]),
            "poses": len(base)}
    clean = [(o, n, vars(o).get(n)) for o, n in hook_points()]
    reference = None
    for seed in (0, 1):
        with guard():
            seen, result = seed_spy(root, plan, 0.0, default[7], seed, store)
        out["rrt_seed"][str(seed)] = {"seeds_seen": seen, "counters": result["counters"]["total"],
                                      "record": record_hash(result["xy"])}
        reference = reference or record_hash(result["xy"])
    # Grasp order: same IDs and geometry, other order; source order restored afterwards.
    env = scene_adapter.build_at(root["objects"], root["initial_cells"], (0., 0.))
    target = env.objects[env.obj_id("t0")]
    from .trial import grasp_order

    source = scene_adapter.S.grasp_poses(target, env.table_z)
    with grasp_order(5):
        moved = scene_adapter.S.grasp_poses(target, env.table_z)
        again = scene_adapter.S.grasp_poses(target, env.table_z)
    with grasp_order(6):
        other = scene_adapter.S.grasp_poses(target, env.table_z)
    same = {g["id"]: (g["azimuth_deg"], g["position"].tobytes(), g["R"].tobytes(), g["open_width"])
            for g in source}
    ids = [g["id"] for g in moved]
    out["grasp_order"] = {
        "n": len(source), "ids_kept": sorted(ids) == list(range(len(source))),
        "order_changed": ids != sorted(ids), "deterministic": ids == [g["id"] for g in again],
        "seeds_differ": ids != [g["id"] for g in other],
        "geometry_unchanged": all(same[g["id"]] == (g["azimuth_deg"], g["position"].tobytes(),
                                                    g["R"].tobytes(), g["open_width"]) for g in moved),
        "restored": [g["id"] for g in scene_adapter.S.grasp_poses(target, env.table_z)] == sorted(ids)}
    # Isolation: a trial repeated after different trials in the same process is identical.
    with guard():
        run_trial(root, "hooks", plan, 12.5, ik_params(cfg, "ikB4", 11), 3, 99, store)
    with guard():
        repeat = run_trial(root, "hooks", plan, 0.0, default[7], 0, None, store)
    out["isolation"] = {
        "same_record_after_other_trials": record_hash(repeat["xy"]) == reference,
        "hook_points_clean": all(vars(o).get(n) is v for o, n, v in clean),
        "ik_params_clean": ik.current() == ik.DEFAULT,
        "at_ready_offset_rad": float(max(abs(env.q_now() - env.q_ready)))}
    out["passed"] = bool(
        all(v["random_starts_differ"] and v["ikB4_first_random_equals_default"]
            for v in out["ik_seed_effect"].values())
        and all(out["ik"][f"{h:+g}/ikB4"]["starts_max"] == 68 and out["ik"][f"{h:+g}/ikB4"]["env_branches"] == 16
                and out["ik"][f"{h:+g}/ikB4"]["kept_total"] > out["ik"][f"{h:+g}/seed7"]["kept_total"]
                for h in HEIGHTS)
        and all(set(seeds) == {seed} for seed, r in out["rrt_seed"].items()
                for seeds in r["seeds_seen"].values())
        and all(v for k, v in out["grasp_order"].items())
        and out["isolation"]["same_record_after_other_trials"] and out["isolation"]["hook_points_clean"]
        and out["isolation"]["ik_params_clean"])
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    options = {"jobs": ("scenes", "decisions", "main", "ik"), "compare": ("runs", "main", "ik"),
               "legacy": ("panel", "runs", "main", "ik"),
               "hooks": ("panel", "roots", "bank")}
    for name, extra in options.items():
        a = sp.add_parser(name)
        for option in ("config", "out") + extra:
            a.add_argument("--" + option, type=Path, required=True)
    args = ap.parse_args(argv)
    cfg = load(args.config)
    if args.cmd == "jobs":
        jobs, items = parity_jobs({"main": args.main, "ik": args.ik}, read_jsonl(args.scenes),
                                  read_jsonl(args.decisions), cfg)
        args.out.mkdir(parents=True, exist_ok=True)
        print(json.dumps({"jobs": len(jobs), "panel_sha256": write_jsonl(args.out / "panel.jsonl", items),
                          "jobs_sha256": write_jsonl(args.out / "jobs.jsonl", jobs)}, indent=1))
        return 0
    if args.cmd == "compare":
        report = compare(read_jsonl(args.runs), {"main": args.main, "ik": args.ik}, cfg)
    elif args.cmd == "legacy":
        report = legacy(read_jsonl(args.runs), read_jsonl(args.panel), {"main": args.main, "ik": args.ik}, cfg)
    else:
        from .bank import root_reader

        report = hooks(cfg, read_jsonl(args.panel), root_reader(args.roots),
                       {b["scene_hash"]: b for b in read_jsonl(args.bank)}, args.out.parent / "hook_store")
    args.out.write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "checks"}, indent=1, sort_keys=True))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
