"""Does it pay to choose a plan for the range of heights at which it works? Protocol `p1b-margin-v1`. Simulation host only.

    python -m vheight.p1b.margin trajectory|sequence --roots DIR --rows ROWS --out FILE [--pairs N] [--part K/N]      private output

**trajectory**, millimetres: the recorded joint trajectory of a verified plan is run unchanged with the shelf a little higher
or lower than assumed. ``checked`` is the same sequence of objects and cells, replanned step by step until its trajectory also
runs at ``CHECK`` above and below: a step that touches something there loses its grasp and branch, and the next one is tried.

**sequence**, centimetres: for a scene and a height h: candidate sequences of the guided search at h, of the smallest size and one more. Each gets a
*margin*: the largest d in ``SCORED`` such that the sampled motions allow the sequence at h - d', h + d' for all d' <= d. Then

    first     the first candidate, what the planner would do
    wide      the largest margin among the candidates with as many relocations
    wider     the largest margin with up to one relocation more

are tried by the executor, with motions chosen again, at h and at heights h + e, e in ``TRIED``, that were not used for the
margin. A failure is a failure within the budget, not a proof. Nothing is certified between heights.
"""

import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import time

from ..hp.streams import TARGET

SALT = "p1b-margin-v1"
SCORED = (.02, .04)                          # m
TRIED = (-.03, -.01, .01, .03)               # m
CHECK = .010                                 # m, trajectory level
SHIFTED = (-.012, -.008, -.006, -.004, -.002, .002, .004, .006, .008, .012)      # m, not used by the check
ROUNDS, TRIES, CHECK_S = 12, 12, 90.0                   # of the check: replanned steps, CPU seconds
ROOM = (.20, .63)                            # m: heights with room for all of this
PER_SIZE, SETS, MOVES, TRY_S = 10, 5, 5, 25.0


def chosen(rows, count):
    """Solved pairs with a relocation, one height per scene, in the order of a hash."""
    turn = lambda r: sha256(f"{SALT}|{r['root_id']}|{r['h']}".encode()).hexdigest()
    out, seen = [], set()
    for r in sorted(rows, key=turn):
        if r["method"] == "M7S" and r["solved"] and r["relocations"] and ROOM[0] <= r["h"] <= ROOM[1] and r["root_id"] not in seen:
            seen.add(r["root_id"])
            out.append((r["root_id"], r["h"]))
    return out[:count]


def candidates(search, per_size=PER_SIZE, sets=SETS):
    """[[(object, cell), ...], ...], the planner's first one first; sizes: the smallest that gives one, and one more."""
    out, smallest = [], None
    for size in range(search.limit + 1):
        if smallest is not None and size > smallest + 1:
            break
        found, good = [], 0
        for subset in search._as_found(size, 0):             # most sets have no order at all
            if good >= sets:
                break
            for number in range(per_size // sets):           # other random order of cells, larger limits
                sequence = search._place(subset, number)
                if sequence is None:
                    break
                good += not number
                if sequence not in found:
                    found.append(sequence)
        if found and smallest is None:
            smallest = size
        out += found
    return out


def margin(works):
    """Largest scored distance up to which the sequence works on both sides; ``works`` {offset: bool}."""
    best = 0.0
    for d in SCORED:
        if not (works[-d] and works[d]):
            break
        best = d
    return best


def pick(scored, extra=0):
    """Index of the largest margin, then the most heights, then the planner's order; at most ``extra`` more relocations."""
    size = len(scored[0]["sequence"])
    some = [k for k, s in enumerate(scored) if len(s["sequence"]) <= size + extra]
    return min(some, key=lambda k: (-scored[k]["margin"], -sum(scored[k]["works"].values()), len(scored[k]["sequence"]), k))


def shifted(view, h, trace):
    """Run the joint trajectory of ``trace`` unchanged with the shelf at ``h``. -> steps done and why it ended."""
    from ..hp.execute import Execution
    from ..hp.motion import Motion
    run = Execution(Motion(view, h, ceiling_relaxed=trace["ceiling_relaxed"]))
    if run.failed:
        return {"works": False, "steps": 0, "why": "start"}
    for k, step in enumerate(trace["steps"]):
        try:
            record = run.ready(step["q"]) if step["op"] == "ready" else run.do(
                {"name": step["object"], "goal": tuple(step["dest"]), "grasp_id": step["grasp"], "azimuth": step["azimuth"], "level": step["level"],
                 "branch": step["branch"], "segments": [{**s} for s in step["segments"]]})
        except ValueError as error:
            return {"works": False, "steps": k, "why": str(error)[:60]}
        if not record["ok"]:
            return {"works": False, "steps": k, "why": record["status"].split(":")[0]}
        if not record["contact_free"]:
            return {"works": False, "steps": k, "why": "contact", "with": sorted({"|".join(sorted(map(str, pair["geoms"]))) for pairs in record["contacts"].values() for pair in pairs})[:6],
                    "groups": sorted(record["contacts"]), "level": step.get("level"), "depth_mm": record["max_penetration_mm"]}
    return {"works": True, "steps": len(trace["steps"]), "why": None}


def checked(view, h, sequence, trace):
    """The same sequence with motions that also run at h - CHECK and h + CHECK. -> (trace or None, report)."""
    from ..hp import plan
    from ..hp.clock import Clock, Deadline
    began, clock = time.process_time(), Clock(CHECK_S)
    report = {"rounds": 0, "refused": [], "ended": "tolerant"}

    def fault(t):
        """(step, why) of the first contact or failure with the shelf at either side, or None."""
        ends = [e for s in (-CHECK, CHECK) if not (e := shifted(view, h + s, t))["works"]]
        return min(((e["steps"], e["why"]) for e in ends), default=None)

    def done(t, why):
        return t, {**report, "ended": why, "cpu_s": time.process_time() - began}

    bad = fault(trace)
    if bad is None:
        return done(trace, "tolerant as it was")
    use = plan.parts()
    layer = use.Planned(view, h, clock, plan.IK_SEED, True)
    use.tune(layer.env)
    layer.smoothing, layer.footprint_first = plan.SMOOTHING, True
    layer.fields = use.Fields(view, layer)
    run = use.Execution(layer)
    executor, tries = plan.Executor(view, layer, run, 0, use.more), 0
    hints = [[(m["grasp"], m["branch"])] for m in trace["steps"] if m["op"] == "move"]      # begin with the motions of the plan
    keep = plan.State.__init__

    def note(state, r, edge=None, used=None):
        keep(state, r, edge, used)
        if edge is not None:
            edge.last = used
    plan.State.__init__ = note
    try:
        while report["rounds"] < ROUNDS:
            clock.check()
            last = executor.attempt(sequence, hints)
            if not last["solved"]:
                report["stage"], tries = f"{last['depth']}:{last['stage']}:{last['needs']}", tries + 1
                if tries >= TRIES:
                    return done(None, "no other motion found")
                continue
            now = run.trace()
            bad = fault(now)
            if bad is None:
                return done(now, "tolerant")
            report["rounds"] += 1
            report["refused"].append(bad[1])
            moves = [k for k, s in enumerate(now["steps"]) if s["op"] == "move"]
            step = min(sum(k < bad[0] for k in moves), len(moves) - 1)              # an inserted free move counts for the move after it
            state = executor.root
            for name, cell in [*sequence, [TARGET, executor.goal]][:step]:
                state = executor.edges[state.key, name, tuple(cell)].child
            name, cell = [*sequence, [TARGET, executor.goal]][step]
            edge = executor.edges[state.key, name, tuple(cell)]
            edge.child = None
            edge.avoid.add(edge.last)
        return done(None, "limit of rounds")
    except Deadline:
        return done(None, "limit of time")
    finally:
        plan.State.__init__ = keep


def trajectory(view, h, row, trace):
    out = {"relocations": row["relocations"], "ordinary": {}, "checked": {}}
    tests = lambda t: {e: shifted(view, h + e, t) for e in SHIFTED}
    out["ordinary"] = tests(trace)
    out["ordinary_at_check"] = {s: shifted(view, h + s, trace) for s in (-CHECK, CHECK)}
    t, out["check"] = checked(view, h, row["sequence"], trace)
    if t is not None:
        out["changed"] = t is not trace
        out["checked"] = tests(t) if t is not trace else out["ordinary"]
        out["at_h"] = shifted(view, h, t)["works"]
        out["levels"] = [[s.get("level") for s in x["steps"] if s["op"] == "move"] for x in (trace, t)]
    return out


def study(view, h):
    from ..hp import plan
    from ..hp.critical import allowed, layer_at
    from ..hp.obstruct import Search
    began = time.process_time()
    fields = layer_at(view, h).fields
    search = Search(view, fields, 0, MOVES, lessons=False, entry=False)
    plans = candidates(search)
    row = {"candidates": len(plans), "search_s": time.process_time() - began}
    if not plans:
        return row
    began, levels = time.process_time(), {}
    for d in SCORED:
        for s in (-d, d):
            levels[s] = layer_at(view, h + s).fields
    scored = [{"sequence": p, "works": {s: allowed(f, p) for s, f in levels.items()}} for p in plans]
    for s in scored:
        s["margin"] = margin(s["works"])
    row["score_s"] = time.process_time() - began
    row["margins"] = [[len(s["sequence"]), s["margin"], sum(s["works"].values())] for s in scored]
    use = {"first": 0, "wide": pick(scored), "wider": pick(scored, 1)}
    row["chosen"], row["tried"] = use, {}
    solve = lambda at, p: plan.solve(view, at, TRY_S, 0, "M1", ceiling_relaxed=True, max_moves=MOVES, first_only=True, record={"sequence": p})
    for k in sorted(set(use.values())) if len(set(use.values())) > 1 else ():        # the same plan three times: no difference
        began, own = time.process_time(), solve(h, plans[k])
        result = {"relocations": len(plans[k]), "at_h": own["solved"], "sequence": {}}
        for e in TRIED:
            other = solve(h + e, plans[k])
            result["sequence"][e] = {"works": other["solved"], "s": other["first_solution_cpu_s"], "stage": (other["failure"] or {}).get("stage")}
        result["cpu_s"] = time.process_time() - began
        row["tried"][k] = result
    return row


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("level", choices=("trajectory", "sequence"))
    for name in ("roots", "rows", "out"):
        ap.add_argument("--" + name, type=Path, required=True)
    ap.add_argument("--pairs", type=int, default=40)
    ap.add_argument("--skip", type=int, default=0, help="development: pairs after the first SKIP")
    ap.add_argument("--part", default="0/1")
    ap.add_argument("--mount", default="floor_cabinet")
    a = ap.parse_args(argv)
    from ..hp import mounts
    from ..hp.motion import warm
    from ..hv.bank import query_view
    mounts.select(a.mount)
    warm()
    k, n = map(int, a.part.split("/"))
    rows = [r for r in map(json.loads, a.rows.open()) if "solved" in r]
    own = {(r["root_id"], r["h"]): r for r in rows if r["method"] == "M7S"}
    for i, (root, h) in enumerate(chosen(rows, a.skip + a.pairs)[a.skip:]):
        if i % n != k:
            continue
        view = query_view(json.loads((a.roots / f"{root}.json").read_text()))
        if a.level == "sequence":
            result = study(view, h)
        else:
            row = own[root, h]
            result = trajectory(view, h, row, json.loads(gzip.decompress((a.rows.parent / "traces" / row["trace_file"]).read_bytes())))
        with a.out.open("a") as handle:
            handle.write(json.dumps({"pair": i, "scene": root, "h": h, "objects": own[root, h]["n_objects"], **result}) + "\n")


if __name__ == "__main__":
    main()
