"""Does it pay to choose a plan for the range of heights at which it works? Diagnostic, simulation host only, private output.

    python -m vheight.p1b.margin --scenes FROZEN --roots DIR --rows ROWS --out FILE [--pairs N] [--part K/N]

For a scene and a height h: candidate sequences of the guided search at h, of the smallest size and one more. Each gets a
*margin*: the largest d in ``SCORED`` such that the sampled motions allow the sequence at h - d', h + d' for all d' <= d. Then

    first     the first candidate, what the planner would do
    wide      the largest margin among the candidates with as many relocations
    wider     the largest margin with up to one relocation more

are tried by the executor, with motions chosen again, at h and at heights h + e, e in ``TRIED``, that were not used for the
margin (the *sequence* level). The recorded joint trajectory of h is also run unchanged with the shelf a few millimetres
off (the *trajectory* level). A failure is a failure within the budget, not a proof. Nothing is certified between heights.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import time

SALT = "p1b-margin-v1"
SCORED = (.02, .04)                          # m
TRIED = (-.05, -.03, -.01, .01, .03, .05)    # m
SHIFTED = (-.010, -.005, -.002, .002, .005, .010)      # m, for the unchanged trajectory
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
        found = []
        for k, subset in enumerate(search._as_found(size, 0)):
            if k >= sets or len(found) >= per_size:
                break
            for number in range(per_size // sets):           # other random order of cells, larger limits
                sequence = search._place(subset, number)
                if sequence is not None and sequence not in found:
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
            return {"works": False, "steps": k, "why": "contact"}
    return {"works": True, "steps": len(trace["steps"]), "why": None}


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
    for k in sorted(set(use.values())):
        began, own = time.process_time(), solve(h, plans[k])
        result = {"relocations": len(plans[k]), "at_h": own["solved"], "sequence": {}, "trajectory": {}}
        for e in TRIED:
            other = solve(h + e, plans[k])
            result["sequence"][e] = {"works": other["solved"], "s": other["first_solution_cpu_s"], "stage": (other["failure"] or {}).get("stage")}
        if own["solved"]:
            for e in SHIFTED:
                result["trajectory"][e] = shifted(view, h + e, own["trace"])
        result["cpu_s"] = time.process_time() - began
        row["tried"][k] = result
    return row


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for name in ("scenes", "roots", "rows", "out"):
        ap.add_argument("--" + name, type=Path, required=True)
    ap.add_argument("--pairs", type=int, default=40)
    ap.add_argument("--part", default="0/1")
    ap.add_argument("--mount", default="floor_cabinet")
    a = ap.parse_args(argv)
    from ..hp import mounts
    from ..hp.motion import warm
    from ..hv.bank import query_view
    mounts.select(a.mount)
    warm()
    k, n = map(int, a.part.split("/"))
    for i, (root, h) in enumerate(chosen([r for r in map(json.loads, a.rows.open()) if "solved" in r], a.pairs)):
        if i % n != k:
            continue
        view = query_view(json.loads((a.roots / f"{root}.json").read_text()))
        with a.out.open("a") as handle:
            handle.write(json.dumps({"pair": i, "scene": root, "h": h, **study(view, h)}) + "\n")


if __name__ == "__main__":
    main()
