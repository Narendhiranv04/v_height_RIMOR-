"""Three small checks that the independent review of 2026-12-27 asked for. Simulation host only, private output.

    python -m vheight.p1b.checks overlap --roots DIR --rows ROWS --margins FILE ... --out FILE
    python -m vheight.p1b.checks oracle --roots DIR --rows LONG_ROWS --out FILE

**overlap**: for plans that touch the shelf when it is off by up to 8 mm: how deep do arm and shelf overlap *geometrically* along
the commanded joint path? The joints are set, nothing is simulated. In the simulation contact stops the arm, so its recorded
depth says little.

**oracle**: pairs that were only solved after the normal budget. The search is told the set of objects of the plan found, then also
their order, then also their cells. What a perfect learned choice could give.
"""

import argparse
import gzip
import json
from pathlib import Path

import numpy as np

STEP = .004                  # rad, largest joint step between two looks


def dense(path, step=STEP):
    path = np.asarray(path, float)
    out = [path[:1]]
    for a, b in zip(path[:-1], path[1:]):
        n = max(int(np.ceil(np.abs(b - a).max() / step)), 1)
        out.append(a + (b - a) * np.arange(1, n + 1)[:, None] / n)
    return np.concatenate(out)


def overlap(view, h, trace):
    """[deepest overlap of robot and shelf in mm, geoms] per step of ``trace``."""
    import mujoco
    from ..hp.motion import Motion
    from ..p2.contact import SHELF
    env = Motion(view, h, ceiling_relaxed=trace["ceiling_relaxed"]).env
    model, data = env.model, env.data
    name = lambda i: model.geom(i).name or f"geom:{i}"
    shelf = {i for i in range(model.ngeom) if name(i) in SHELF}
    robot = set(map(int, env._robot_geoms))
    out = []
    for step in trace["steps"]:
        paths = [step["q"]] if step["op"] == "ready" else [s["q"] for s in step["segments"] if s["kind"] != "grip"]
        worst = [0.0, None]
        for q in np.concatenate([dense(p) for p in paths]):
            data.qpos[env.qadr] = q
            mujoco.mj_fwdPosition(model, data)
            for c in data.contact[:data.ncon] if data.ncon else ():
                a, b = int(c.geom1), int(c.geom2)
                if (a in robot and b in shelf or b in robot and a in shelf) and -1000 * c.dist > worst[0]:
                    worst = [-1000 * float(c.dist), sorted((name(a), name(b)))]
        out.append(worst)
    return out


def told(view, h, sequence, level, budget, seed, moves):
    """Method M7X that knows the set, the order or the whole plan."""
    from ..hp import plan
    from ..hp.obstruct import Search
    if level == "cells":
        return plan.solve(view, h, budget, seed, "M1", record={"sequence": sequence}, ceiling_relaxed=True, max_moves=moves, first_only=True)
    order = tuple(n for n, _ in sequence)

    class Told(Search):
        def _as_found(self, size, number):
            if size == len(order):
                yield tuple(sorted(order))

        def orders(self, subset):
            return [order] if level == "order" else super().orders(subset)

    use = plan.parts()
    use.Search = Told
    return plan.solve(view, h, budget, seed, "M7X", ceiling_relaxed=True, max_moves=moves, first_only=True, use=use)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("overlap", "oracle"))
    for name in ("roots", "rows", "out"):
        ap.add_argument("--" + name, type=Path, required=True)
    ap.add_argument("--margins", type=Path, nargs="+")
    ap.add_argument("--part", default="0/1")
    ap.add_argument("--mount", default="floor_cabinet")
    a = ap.parse_args(argv)
    from ..hp import mounts
    from ..hp.motion import warm
    from ..hv.bank import query_view
    mounts.select(a.mount)
    warm()
    k, n = map(int, a.part.split("/"))
    see = lambda root: query_view(json.loads((a.roots / f"{root}.json").read_text()))
    rows = [r for r in map(json.loads, a.rows.open()) if r.get("solved")]
    if a.what == "oracle":
        jobs = [(r["root_id"], r["h"], level, r) for r in rows for level in ("set", "order", "cells")]
        for i, (root, h, level, r) in enumerate(jobs):
            if i % n == k:
                got = told(see(root), h, r["sequence"], level, 93.72, r["seed"], r["max_moves"])
                with a.out.open("a") as f:
                    f.write(json.dumps({"scene": root, "h": h, "told": level, "without_s": r["first_solution_cpu_s"], "solved": got["solved"], "s": got["first_solution_cpu_s"],
                                        "cpu_s": got["cpu_s"], "relocations": got["relocations"], "sets": got["counters"].get("guidance", {}).get("subsets_kept")}) + "\n")
        return
    own = {(r["root_id"], r["h"]): r for r in rows if r["method"] == "M7S"}
    for i, m in enumerate(r for f in a.margins for r in map(json.loads, f.open())):
        fails = [float(e) for e, t in m["ordinary"].items() if not t["works"] and abs(float(e)) < .009]
        if i % n == k and fails:
            trace = json.loads(gzip.decompress((a.rows.parent / "traces" / own[m["scene"], m["h"]]["trace_file"]).read_bytes()))
            with a.out.open("a") as f:
                f.write(json.dumps({"scene": m["scene"], "h": m["h"], "assumed": overlap(see(m["scene"]), m["h"], trace),
                                    "at": {e: overlap(see(m["scene"]), m["h"] + e, trace) for e in fails}, "why": {e: m["ordinary"][str(e)]["why"] for e in fails},
                                    "steps_done": {e: m["ordinary"][str(e)]["steps"] for e in fails}}) + "\n")


if __name__ == "__main__":
    main()
