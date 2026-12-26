"""Does a posture that appears or disappears with the shelf height change the plan? Diagnostic of `rimor-hp-v4`.

    python -m vheight.hp.mechanism match --tracks FILE ... --out PAIRS
        windows of 3 cm around every change of the smallest blocking set, and for each a matched window in which
        nothing changes. From ``tracks`` alone, before any solve.
    python -m vheight.hp.mechanism probe --pairs PAIRS --roots DIR ... --out FILE [--part K/N]
        solve both ends of each window with a fixed budget, then try each end's plan at the other end
    python -m vheight.hp.mechanism excess --scenes DIR --roots DIR --out FILE [--part K/N]
        per (scene, height): the smallest blocking sets at 0.55 m and at the true height. No solve.

    python -m vheight.hp.mechanism report --rows FILE ... --out DIR
        tables without names: what became of each plan at the other end, changes against matched windows

A window follows one grasp, one IK branch and one straight carry of the target. Up and down are kept apart, because
the sets mostly grow on the way up. A plan that fails in its budget is UNKNOWN at that height, not impossible there.
Outputs are private: they name scenes and objects.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

SPAN = 3                    # levels (cm) between the two ends of a window
AWAY = 1                    # levels beyond a stable window that must be unchanged as well
NEAR = 0.08                 # m, largest height difference between a change and its matched window
PER_SCENE = 2               # stable windows taken from one scene
SOLVE_S, TRY_S, MOVES = 40.0, 20.0, 5


def salted(*parts):
    return sha256("|".join(["rimor-hp-v4", *map(str, parts)]).encode()).hexdigest()


def winners(scene, k):
    """[index of a track that gives the smallest set at level ``k``]."""
    sets = {i: {o for o, m in t["margin"][str(k)].items() if m < scene["radius"][o]}
            for i, t in enumerate(scene["tracks"]) if str(k) in t["margin"]}
    best = min(map(len, sets.values()), default=None)
    return [i for i, s in sets.items() if len(s) == best]


def window(scene, low, kind):
    high, tracks = low + SPAN, scene["tracks"]
    one = winners(scene, low if scene["smallest"][low] <= scene["smallest"][high] else high)
    there = high if scene["smallest"][low] <= scene["smallest"][high] else low
    alive = [i for i in one if str(there) in tracks[i]["margin"]]
    return {"scene": scene["scene"], "objects": scene["objects"], "kind": kind, "h": [scene["levels"][low], scene["levels"][high]],
            "smallest": [scene["smallest"][low], scene["smallest"][high]], "minimal": [scene["minimal"][low], scene["minimal"][high]],
            "best_tracks": len(one), "best_tracks_alive": len(alive),
            "ends_because": sorted({"/".join(tracks[i]["reason"].get(str(there), ["grasp", "no IK solution"])) for i in one if i not in alive})}


def match(scenes):
    """[window, ...]: every usable change followed by its matched stable window."""
    changes, stable = [], []
    for s in scenes:
        last = len(s["levels"]) - 1
        for c in s["changes"]:
            k = min(range(last + 1), key=lambda i: abs(s["levels"][i] - c["h"]))
            low = k - 2
            if low < 0 or low + SPAN > last or None in (c["from"], c["to"]) or s["smallest"][low] != c["from"] or s["smallest"][low + SPAN] != c["to"]:
                continue
            changes.append(window(s, low, c["cause"]))
        for low in range(AWAY, last - SPAN - AWAY + 1):
            around = s["minimal"][low - AWAY:low + SPAN + AWAY + 1]
            if s["smallest"][low] is not None and all(m == around[0] for m in around):
                stable.append(window(s, low, "stable"))
    result, taken = [], {}
    for c in sorted(changes, key=lambda w: salted(w["scene"], w["h"])):
        free = [w for w in stable if w["scene"] != c["scene"] and taken.get(w["scene"], 0) < PER_SCENE and w["smallest"][0] == min(c["smallest"])
                and abs(w["h"][0] - c["h"][0]) <= NEAR and not any(w is x for x in result)]
        if not free:
            continue
        best = min(free, key=lambda w: (abs(w["objects"] - c["objects"]), abs(w["h"][0] - c["h"][0]), salted(w["scene"], w["h"])))
        taken[best["scene"]] = taken.get(best["scene"], 0) + 1
        number = len(result) // 2
        result += [{**c, "match": number}, {**best, "match": number}]
    return result, len(changes)


def view_of(folders, scene):
    from ..hv.bank import query_view
    path = next(p for p in (Path(f) / f"{scene}.json" for f in folders) if p.exists())
    return query_view(json.loads(path.read_text()))


def short(result):
    first = result["incumbents"][0] if result["incumbents"] else {}
    stream = result["counters"]["stream"]
    return {"solved": result["solved"], "sequence": result["sequence"], "relocations": result["relocations"], "stop": result["stop_reason"],
            "first_s": first.get("confirmed_cpu_s"), "first_moves": first.get("relocations"), "guidance_s": first.get("guidance_cpu_s"),
            "cpu_s": result["cpu_s"], "executions": result["counters"]["executions"], "actions": stream.get("actions"),
            "failure": {k: (result["failure"] or {}).get(k) for k in ("stage", "object", "depth", "kinds")}}


def probe(view, item):
    from . import plan
    low, high = item["h"]
    solve = lambda h, method, budget, **more: short(plan.solve(view, h, budget, 0, method, ceiling_relaxed=True, max_moves=MOVES, **more))
    own = {name: solve(h, "M7S", SOLVE_S) for name, h in (("low", low), ("high", high))}
    tried = {}
    for source in ("low", "high"):
        if own[source]["solved"]:
            for name, h in (("low", low), ("high", high)):
                tried[f"{source} plan at {name}"] = solve(h, "M1", TRY_S, record={"sequence": own[source]["sequence"]})
    return {**item, "own": own, "tried": tried}


def report(rows):
    """(transfer table, matched comparison). "Upward": the end with the larger smallest set is above."""
    from .metrics import sign_test
    done, transfer, matched = {}, [], []
    for r in rows:
        low, high = r["smallest"]
        r["group"] = "still" if r["kind"] == "stable" else "more objects above" if high is None or low is not None and high > low else "fewer objects above"
        done.setdefault(r["match"], {})["still" if r["kind"] == "stable" else "change"] = r
    def goes(r, source, end):
        """1, 0, or None if there is no plan to try."""
        t = r["tried"].get(f"{source} plan at {end}")
        return None if t is None else int(t["solved"])
    for group in ("more objects above", "fewer objects above", "still"):
        part = [r for r in rows if r["group"] == group]
        if not part:
            continue
        for source, end in (("low", "low"), ("low", "high"), ("high", "low"), ("high", "high")):
            got = [g for r in part if (g := goes(r, source, end)) is not None]
            stages = {}
            for r in part:
                t = r["tried"].get(f"{source} plan at {end}")
                if t and not t["solved"]:
                    name = str(t["failure"].get("stage"))
                    stages[name] = stages.get(name, 0) + 1
            transfer.append({"windows": group, "plan_from": source, "tried_at": end, "plans": len(got), "works": sum(got),
                             "fails_at": "; ".join(f"{k} {v}" for k, v in sorted(stages.items(), key=lambda x: -x[1]))})
        for end in ("low", "high"):
            own = [r["own"][end] for r in part]
            sizes = [(r["smallest"][end == "high"], o["first_moves"]) for r, o in zip(part, own) if o["solved"]]
            transfer.append({"windows": group, "plan_from": "own search", "tried_at": end, "plans": len(own), "works": sum(o["solved"] for o in own),
                             "first_s": float(np.mean([o["first_s"] if o["solved"] else SOLVE_S for o in own])),
                             "moves": float(np.mean([m for _, m in sizes])) if sizes else None,
                             "smallest_set": float(np.mean([s for s, _ in sizes if s is not None])) if sizes else None,
                             "moves_as_smallest_set": sum(s == m for s, m in sizes)})
    for group in ("more objects above", "fewer objects above"):
        for source, end in (("low", "high"), ("high", "low")):
            both = [(goes(d["change"], source, end), goes(d["still"], source, end)) for d in done.values() if len(d) == 2 and d["change"]["group"] == group]
            both = [b for b in both if None not in b]
            worse, better = sum(a < b for a, b in both), sum(a > b for a, b in both)
            matched.append({"windows": group, "plan_from": source, "tried_at": end, "matched": len(both), "works_across_change": sum(a for a, _ in both),
                            "works_in_still_window": sum(b for _, b in both), "only_change_fails": worse, "only_still_fails": better, "sign_p": sign_test(worse, better)})
    return transfer, matched


def smallest_sets(view, h):
    """(size, [set, ...]) over the found straight motions of the target, and the minimal sets."""
    from .critical import layer_at
    from .obstruct import Search
    from .planar import TARGET, cell_xy
    fields = layer_at(view, h).fields
    fields.chains.patient = True
    Search(view, fields, 0, MOVES, lessons=False, entry=False)              # drops the same grasp directions as the planner
    others = {o: c for o, c in fields.start.items() if o != TARGET}
    line = [fields._grasp_xy(TARGET), cell_xy(fields.goal)]
    sets = {fields.blockers(m.margin, others) for m in fields.moves([(p, line) for p in fields.picks(TARGET)], fields.goal) if m}
    least = {s for s in sets if not any(t < s for t in sets)}
    size = min(map(len, least), default=None)
    pickable = sorted(o for o in others if fields.picks(o, {n: c for n, c in fields.start.items() if n != o}))
    return {"size": size, "smallest": sorted(sorted(s) for s in least if len(s) == size), "minimal": sorted(map(sorted, least)), "pickable": pickable}


def excess(view, h):
    from .heights import NOMINAL
    a, b = smallest_sets(view, NOMINAL), smallest_sets(view, h)
    frees = [any(set(m) <= set(s) for m in b["minimal"]) for s in a["smallest"]]
    return {"h": h, "nominal": a, "true": b, "excess": None if None in (a["size"], b["size"]) else a["size"] - b["size"],
            "nominal_sets_that_free_the_target": sum(frees), "nominal_sets": len(frees), "same_family": a["minimal"] == b["minimal"]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("part_of", choices=("match", "probe", "report", "excess"), metavar="{match,probe,report,excess}")
    ap.add_argument("--tracks", nargs="+")
    ap.add_argument("--pairs")
    ap.add_argument("--rows", nargs="+")
    ap.add_argument("--scenes")
    ap.add_argument("--roots", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--part", default="0/1")
    args = ap.parse_args(argv)
    read = lambda path: [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]
    if args.part_of == "match":
        found, changes = match([s for f in args.tracks for s in read(f)])
        Path(args.out).write_text("".join(json.dumps(w) + "\n" for w in found))
        print(f"{changes} usable changes, {len(found) // 2} of them matched")
        return
    if args.part_of == "report":
        from .metrics2 import write
        Path(args.out).mkdir(parents=True, exist_ok=True)
        for name, rows in zip(("transfer", "matched"), report([r for f in args.rows for r in read(f)])):
            write(Path(args.out) / f"{name}.csv", rows)
        return
    from . import mounts
    from .motion import warm
    mounts.select(mounts.FLOOR)
    warm()
    k, n = map(int, args.part.split("/"))
    jobs = read(args.pairs) if args.part_of == "probe" else [
        {"scene": s["root_id"], "stratum": s["stratum"], "h": h} for s in read(Path(args.scenes) / "scenes.jsonl") for h in s["heights"]]
    path = Path(args.out)
    done = {(r["scene"], json.dumps(r["h"])) for r in read(path)} if path.exists() else set()
    with path.open("a") as out:
        for job in jobs[k::n]:
            if (job["scene"], json.dumps(job["h"])) in done:
                continue
            view = view_of(args.roots, job["scene"])
            row = probe(view, job) if args.part_of == "probe" else {**job, **excess(view, job["h"])}
            out.write(json.dumps(row, default=lambda v: np.asarray(v).tolist()) + "\n")
            out.flush()


if __name__ == "__main__":
    main()
