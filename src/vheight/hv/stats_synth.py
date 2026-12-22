"""Synthetic manifests and rows in the real layouts, for tests and dummy figures. Never evidence.

    python -m vheight.hv.stats_synth --config C --out DIR [--seed 0] [--interaction 1.0] [--unknown 0.0]

Jobs come from the real builders in `hv.jobs`; policy rows from the real schedules. Every outcome is a
draw from a stated logistic model, seeded by the job key, and every row is marked synthetic.
"""

import argparse
import json
from pathlib import Path

import numpy as np

from .config import CF, VWC, load, normal_sequence, plan_hash, sha, write_jsonl
from . import geometry as G
from . import jobs as J
from .panel import rank_hash
from .policies import TRUNCATED, schedule, summarize
from .stats_data import ROW_PINS

CATEGORIES = ("original", "destination", "order", "object", "shorter", "longer")
MODEL = {"base": 1.2, "scene_sd": 1.0, "plan_sd": .6, "low": -1.6, "high": -.5, "strong": .7, "all_branches": .1,
         "ceiling": 1.2, "interaction": 0., "share": .4, "same_motion": .3}


PINS = {k: "synthetic" for k in ROW_PINS}


def rng_of(*parts):
    return np.random.default_rng(int(sha("|".join(map(str, parts)))[:15], 16))


def make_panel(sizes, seed, tiers):
    panel, banks = [], []
    for tier in tiers:
        for length, n in sorted((int(k), int(v)) for k, v in sizes[tier].items()):
            for rank in range(n):
                root = f"synthetic-{seed}-{tier[:2]}-{length}-{rank:03d}"
                scene = sha(root)
                clone = rank % 9 == 8          # some layouts repeat, as in the real tiers
                panel.append({"scene_hash": scene, "root_id": root, "root_sha256": sha("file" + root), "tier": tier,
                              "L": length, "decision": "REPAIR" if length else "NOOP", "n_objects": 4,
                              "stratum_rank": rank, "panel_hash": rank_hash(root), "sub_B": rank < 5,
                              "cell_key": sha(f"cell-{seed}-{length}-{rank - clone}" + (
                                  f"-{tier}" if (rank - clone) % 4 else "")),  # a quarter occurs in both tiers
                              "leak_cell_in_v34_train": rank % 4 == 1, "leak_layout_in_v34_train": False,
                              "leak_exact_eval_in_v34_train": False})
                if length:
                    sequences = [[[f"o{i:02d}", [slot % 6, (slot + i) % 6]] for i in range(moves)] for slot, moves in
                                 enumerate((length, length, length, length, length - 1, min(3, length + 1)))]
                    if length == 3:                                   # keep six different plans
                        sequences[5] = [[f"o{i + 1:02d}", [5, i]] for i in range(3)]
                    plans = [{"slot": k, "category": CATEGORIES[k], "sequence": normal_sequence(s),
                              "plan_hash": plan_hash(s), "n_moves": len(s)} for k, s in enumerate(sequences)]
                    banks.append({"scene_hash": scene, "root_id": root, "tier": tier, "L": length, "plans": plans})
    return panel, banks


class World:
    """Success probability of every trial. Subclass or replace ``logit`` to plant something else."""

    def __init__(self, seed=0, **model):
        self.seed, self.model, self.pins = seed, {**MODEL, **model}, PINS

    def logit(self, scene, plan, h, strong, modified):
        m, plan_key = self.model, plan_hash(plan)
        x = m["base"] + m["scene_sd"] * rng_of(self.seed, "scene", scene).normal()
        x += m["plan_sd"] * rng_of(self.seed, scene, plan_key).normal()
        x += (m["low"] if h < 0 else m["high"]) * min(1., abs(h) / 12.5) ** .5 * (h != 0)
        x += m["strong"] * strong
        names = (modified or "").split("+")
        x += m["all_branches"] * ("all_branches" in names) + m["ceiling"] * ("ceiling_relaxed" in names) * (h < 0)
        if m["interaction"] and rng_of(self.seed, "special", scene).random() < m["share"]:
            x += m["interaction"] * np.sign(h) * (1 if int(plan_key[:8], 16) % 2 else -1)
        return x

    def trial(self, token, scene, plan, h, ik, modified, order="-"):
        """(outcome, detail fields, CPU seconds) of one attempt."""
        strong = ik["ik_branches"] > 4
        rng = rng_of(self.seed, token)
        good = rng.random() < 1 / (1 + np.exp(-self.logit(scene, plan, h, strong, modified)))
        cpu = float(rng.lognormal(2.6, .5) * (1 if good else 1.8) * (2.2 if strong else 1))
        grasp = {"object": "o00" if plan else "t0", "azimuth": 180., "dest": [0, 0], "phase": "x" if plan else "y",
                 "status": "VERIFIED", "step": 0 if plan else "target", "grasp_id": 3, "ok": True, "feasible": 1,
                 "tried": int(rng.integers(1, 12)), "blocked": {}}
        grasp["blocked"] = {"arm_ceiling" if h < 0 else "floor_board": int(rng.integers(0, grasp["tried"]))}
        out = {"x_fail": None, "y_fail": None, "failure_class": None, "unknown_reason": None, "x_bit": 1, "y_bit": 1,
               "max_penetration_mm": 0.}
        if good:
            out["outcome"] = VWC if h < 0 and rng.random() < .12 else CF
        else:
            kind = ["CANDIDATES_EXHAUSTED", "RRT_CAP_REACHED", "EXECUTION"][int(rng.choice(3, p=(.75, .2, .05)))]
            reason = "EXECUTION_NOT_VERIFIED" if kind == "EXECUTION" else "no feasible side grasp"
            on_x = bool(plan) and rng.random() < .4
            out.update(outcome="X_FAIL" if on_x else "Y_FAIL", failure_class=kind, max_penetration_mm=None)
            if on_x and rng.random() < .1:
                out.update(failure_class="CONNECTOR", x_bit=0, y_bit=int(rng.random() < .5),
                           x_fail={"phase": "connector", "step": None, "reason": "CONNECTOR_NO_PLAN"})
            elif on_x:
                step = int(rng.integers(len(plan)))
                out.update(x_bit=0, y_bit=int(rng.random() < .5),
                           x_fail={"phase": f"relocation:{step}", "step": str(step), "reason": reason})
                if step == 0:
                    grasp.update(ok=False, status=reason, tried=32, grasp_id=None, blocked={"object_collision": 32})
            else:
                out.update(y_bit=0, y_fail={"phase": "target", "reason": reason})
                if not plan:
                    grasp.update(ok=False, status=reason, tried=32, grasp_id=None, blocked={"arm_ceiling": 32})
        # one query per action reached: the moves up to a failure, then the target from its own reset
        moves = int(out["x_fail"]["step"]) + 1 if out["x_fail"] and out["x_fail"]["step"] else len(plan)
        grasps = [grasp] if grasp["phase"] == "x" else []
        grasps += [{**grasp, "step": k, "object": f"o{k:02d}", "tried": int(rng.integers(1, 12)), "blocked": {}, "ok":
                    k < moves - 1 or not out["x_fail"] or out["x_fail"]["phase"] == "connector"} for k in range(1, moves)]
        grasps += [{**grasp, "phase": "y", "step": "target", "object": "t0", "ok": bool(out["y_bit"])} if plan else grasp]
        calls = [{"grasp_plans": g["tried"], "ik_poses": g["tried"], "ik_solutions": 9, "rrt_free": 2, "rrt_carry": 1,
                  **({"rrt_carry_cap": 1} if out["failure_class"] == "RRT_CAP_REACHED" and not g["ok"] else {})}
                 for g in grasps]
        spent = rng.dirichlet(np.ones(len(grasps))) * cpu * .8
        total = {k: sum(c.get(k, 0) for c in calls) for k in calls[0]}
        out.update(grasps=grasps, counters={"total": {"queries": len(calls), **total}, "queries": [
            {**c, "planned": g["ok"], "cpu_s": float(s), "wall_s": float(1.02 * s)} for c, g, s in zip(calls, grasps, spent)]})
        # some cells give the same motion for every seed, as the real sampler does
        shared = rng_of(self.seed, "same", scene, h, plan_hash(plan)).random() < self.model["same_motion"]
        motion = f"{scene}{h}{plan_hash(plan)}" if shared else token
        out["witnesses"] = [sha(f"{motion}|{k}")[:16] for k, g in enumerate(grasps) if g["ok"]]
        return out, cpu


def policy_row(world, job, cfg, root_id):
    base, limit, used, log = job["base_cpu_s"], job["base_cpu_s"] * max(job["multiples"]), 0., []
    stop = "SCHEDULE_EXHAUSTED"
    for number, spec in enumerate(schedule(job["policy"], job["plans"], cfg, root_id)):
        token = f"{job['scene_hash']}|{job['h_cm']}|{spec['plan_hash']}|{spec['ik']}|{spec['rrt_seed']}|{spec['grasp_order']}"
        got, cpu = world.trial(token, job["scene_hash"], spec["sequence"], job["h_cm"], spec["ik"], None)
        cut = used + cpu > limit
        entry = {"attempt": number, **spec, **got, "cpu_start_s": used, "cpu_end_s": min(limit, used + cpu)}
        entry.update(wall_start_s=used * 1.02, wall_end_s=entry["cpu_end_s"] * 1.02)
        if cut:
            entry.update(outcome=TRUNCATED, failure_class=None)
        log.append(entry)
        used = entry["cpu_end_s"]
        if cut or entry["outcome"] == CF:
            stop = "BUDGET" if cut else "CF_FOUND"
            break
    return {**summarize(log, base, job["multiples"]), "attempts": log, "stop": stop, "limit_cpu_s": limit,
            "used_cpu_s": used, "used_wall_s": used * 1.02, "cpu_s": used, "wall_s": used * 1.02}


def probe_row(world, job):
    """32 grasps with a plausible mix of reasons, in the layout of `geometry.run`."""
    h, check = job["h_cm"], job["modified"]
    grasps = []
    for gid in range(G.N_GRASPS):
        draw = rng_of(world.seed, "grasp", job["scene_hash"], job["probe"], job.get("prefix"), gid).random(3)
        slab = h < 0 and draw[0] < -h / 25 and check != "ceiling_relaxed"
        floor = h > 0 and draw[0] < h / 25 or draw[1] < .15
        good = {"first_fail": None, "stages": {}}
        bad = {"first_fail": ["lift", "structure"], "stages": {"lift": {"ok": False, "kind": "structure", "contacts": [
            [G.SLAB if slab else "floor_board", "link5", .4]]}}}
        kept = [] if floor else [0, 1]
        branches = {"0": bad if slab or draw[2] < .2 else good, "1": bad if slab else good} if kept else {}
        why = {"class": "plan_found"} if kept else {"class": "ik_not_converged"} if draw[1] < .1 else {
            "class": "ik_converged_structure_hit", "converged": 2, "parts": {"floor_board": 2}, "slab_only_solution": False}
        every = bool(kept) and branches["1"]["first_fail"] is None
        source = every and branches["0"]["first_fail"] is None
        grasps.append({"grasp_id": gid, "branches": branches, "solutions": [], "ik_control": None, "verdicts": {
            b: {"feasible": source, "kept": kept, "mechanism": why} for b in job["budgets"]},
            "verdicts_all_branches": {b: {"feasible": every} for b in job["budgets"]}})
    count = lambda rule: {b: sum(g[rule][b]["feasible"] for g in grasps) for b in job["budgets"]}
    out = {"outcome": "PROBED", "grasps": grasps, "n_grasps": len(grasps), "n_feasible": count("verdicts"),
           "all_branches": {b: {"n_feasible": n} for b, n in count("verdicts_all_branches").items()},
           "state": "reconstructed" if job.get("prefix") else "initial_scene", "trace_cpu_s": 30., "cpu_s": 31., "wall_s": 32.}
    if job.get("verify"):
        out["verified"] = {b: {"query_equal": True} for b in job["budgets"]}
    if job.get("execute"):
        out["executed"] = [{"budget": "default", "grasp_id": 0, "status": "VERIFIED", "ok": True, "plan_equal": True,
                            "assurance": CF}]
    return out


def exp_B(part, plans, cfg):
    """The real probe jobs of the Experiment B scenes, one tenth of them replayed at every height."""
    jobs = []
    for item in [i for i in part if i["sub_B"]]:
        heights, plan = cfg["experiment_B"]["heights_cm"], plans[item["scene_hash"]]
        jobs += G.probe_jobs(cfg, item, plan, heights)[0]
        jobs += G.reconstructed_jobs(cfg, item, plan, heights)
    primary = G.flag_matched([j for j in jobs if j["modified"] is None and j["probe"] != G.RECONSTRUCTED], .1, "execute",
                             execute=2, verify="query")
    rest = [j for j in jobs if j["modified"] is not None or j["probe"] == G.RECONSTRUCTED]
    return [{**j, "key": J.key_of(j)} for j in primary + rest]


def row_of(world, job, item, cfg, reused=False, unknown=0.):
    row = {k: v for k, v in job.items() if k != "reuse"}
    row.update({k: item[k] for k in ("root_id", "root_sha256", "tier", "L", "n_objects")},
               provenance={"synthetic": True, "shared_import_cpu_s": 2.5, **world.pins}, reused_from={"log": "main", "key": "stored"} if reused else None)
    if unknown and not reused and rng_of(world.seed, "unknown", job["key"]).random() < unknown:
        return {**row, "outcome": "UNKNOWN", "failure_class": "ADMIN_WALL", "unknown_reason": "ADMIN_WALL",
                "cpu_s": 3600., "wall_s": 3600.}
    if job["kind"] == "probe":
        return {**row, **probe_row(world, job)}
    if job["kind"] == "policy":
        return {**row, **policy_row(world, job, cfg, item["root_id"])}
    token = f"{job['scene_hash']}|{job['h_cm']}|{job['plan_hash']}|{job['ik']}|{job['rrt_seed']}|None" + (
        f"|{job['modified']}" if job.get("modified") else "")
    got, cpu = world.trial(token, job["scene_hash"], job["sequence"], job["h_cm"], job["ik"], job.get("modified"))
    witnesses, moved = got.pop("witnesses"), len(got["grasps"]) - 1
    row.update(got, cpu_s=cpu, wall_s=cpu * 1.02, xy={"x": {"witnesses": witnesses[:moved]},
                                                      "y": {"witnesses": witnesses[moved:]}})
    if reused:                                       # P3 rows never had these two fields
        del row["failure_class"], row["counters"]
    if job["kind"] == "continuity":
        flip = rng_of(world.seed, "flip", job["key"]).random() < .1
        good = row["outcome"] == CF
        after = (CF if not good else "Y_FAIL") if flip else row["outcome"]
        row.update(reset={"outcome": row["outcome"], "y_bit": row["y_bit"]}, outcome=after, y_bit=int(after == CF),
                   continuous={"outcome": after, "y_bit": None if row["x_bit"] == 0 else int(after == CF)},
                   agree=not flip, agree_verified=not flip, mismatch_stage="Y:PLAN" if flip else None,
                   reset_all_branches={"y_bit": int(after == CF)},
                   agree_y_all_branches=None if row["x_bit"] == 0 else True, same_target_grasp=not flip,
                   same_target_grasp_all_branches=True, arm_error_rad=1e-4, ready={"at_ready": False},
                   drift={"o00": {"xy_mm": 1.5, "z_mm": .01, "rotation_deg": .1}})
    return row


def build(out, cfg, sizes=None, seed=0, unknown=0., tiers=("A1_HELDOUT_EVAL",), confirm=True, world=None,
          reuse=False, probes=True, **model):
    """Write a complete synthetic study, with ``reuse`` one with stored rows; returns {"panel", "bank", "manifests", "rows", "reused"} paths."""
    out, world = Path(out), world or World(seed, **model)
    panel, banks = make_panel(sizes or cfg["panel"], seed, tiers)
    meta, by_scene = {i["scene_hash"]: i for i in panel}, {b["scene_hash"]: b for b in banks}
    plans = {i["scene_hash"]: by_scene[i["scene_hash"]]["plans"][0]["sequence"] if i["L"] else [] for i in panel}
    world.pins = {**PINS, "panel_sha256": write_jsonl(out / "panel.jsonl", panel), "config_sha256": cfg["config_sha256"]}
    write_jsonl(out / "bank.jsonl", banks)
    (out / "a1_cell_keys.txt").write_text("".join(f"{k}\n" for k in sorted(
        {i["cell_key"] for i in panel if i["tier"].startswith("A1")})))
    paths = {"panel": out / "panel.jsonl", "bank": out / "bank.jsonl", "manifests": [], "rows": [], "reused": []}
    base = cfg["experiment_D"]["base_cpu_s"]
    for tier in tiers:
        part, short, fresh = [i for i in panel if i["tier"] == tier], J.SHORT[tier], {}
        for exp, made in (("A", J.exp_A(part, plans, cfg)), ("C", J.exp_C(part, by_scene, cfg)),
                          ("D", J.exp_D(part, by_scene, cfg, base)), ("F", J.exp_F(part, plans, cfg)),
                          ("B", exp_B(part, plans, cfg) if probes and short == "A1" else [])):
            if not made:
                continue
            stored = []
            for job in made:
                if reuse and job["kind"] == "trial" and not job["modified"] and job["slot"] == 0 and job["budget"] == "default" and (
                        job["ik"]["ik_seed"], job["rrt_seed"]) == (7, 0):
                    job["reuse"] = {"log": "main", "key": "stored"}
                    stored.append(row_of(world, job, meta[job["scene_hash"]], cfg, reused=True))
                else:
                    fresh.setdefault(job["key"], job)
            paths["manifests"].append(out / f"{exp}_{short}.jsonl")
            write_jsonl(paths["manifests"][-1], made)
            if stored:
                paths["reused"].append(out / f"{exp}_{short}.reused.jsonl")
                write_jsonl(paths["reused"][-1], stored)
        rows = [row_of(world, j, meta[j["scene_hash"]], cfg, unknown=unknown) for j in fresh.values()]
        paths["rows"].append(out / f"run_{short.lower()}" / "runs.jsonl")
        write_jsonl(paths["rows"][-1], rows)
    if confirm:
        source = [json.loads(line) for p in [*paths["rows"], *paths["reused"]] for line in p.read_text().splitlines()]
        trials, replay, _ = J.exp_confirm(source, panel, by_scene, cfg)
        for name, made in (("CONFIRM", trials), ("E", replay)):
            if made:
                paths["manifests"].append(out / f"{name}.jsonl")
                write_jsonl(paths["manifests"][-1], made)
        paths["rows"].append(out / "run_after" / "runs.jsonl")
        write_jsonl(paths["rows"][-1], [row_of(world, j, meta[j["scene_hash"]], cfg) for j in trials + replay])
    return paths


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--config", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--seed", type=int, default=0)
    for name in ("interaction", "unknown"):
        ap.add_argument("--" + name, type=float, default=0.)
    args = ap.parse_args(argv)
    paths = build(args.out, load(args.config), seed=args.seed, unknown=args.unknown, interaction=args.interaction)
    print(json.dumps({k: [str(p) for p in v] if isinstance(v, list) else str(v) for k, v in paths.items()}, indent=1))


if __name__ == "__main__":
    main()
