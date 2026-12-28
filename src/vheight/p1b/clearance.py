"""Errors in the shelf height: is a check at the ends of the tolerance better than simply keeping more distance? (`p1b-clearance-v1`)

    python -m vheight.p1b.clearance run --scenes DIR --roots DIR --out FILE [--pairs N] [--part K/N]      private output
    python -m vheight.p1b.clearance table --rows FILE ... --out DIR

Three planners with the same search (M7X) and the same total CPU per pair:

    ordinary    the first verified plan. The arm keeps the usual 3 mm to the shelf
    clearance   the same, but the arm and the hand keep 3 mm + ``CHECK`` to the shelf in every motion. This margin is changed on purpose
    checked     the ordinary plan, then other motions for the same sequence until the trajectory also runs with the shelf at
                h - CHECK and h + CHECK (``margin.checked``), within what is left of the budget

Every joint trajectory is then run unchanged with the shelf at h + e, inside and outside the tolerance.
"""

import argparse
from contextlib import contextmanager
import json
from pathlib import Path

from . import margin

BUDGET = 93.72
CHECK = margin.CHECK                                  # m
INSIDE = (-.008, -.006, -.004, -.002, .002, .004, .006, .008)
OUTSIDE = (-.016, -.012, .012, .016)
ARMS = ("ordinary", "clearance", "checked")


@contextmanager
def distance(extra):
    """The arm keeps ``extra`` metres more to the parts of the shelf. Contacts between arm parts and with objects as before."""
    from ..hp.motion import Motion
    from ..scene_adapter import S
    before, build = S.STATIC_MARGIN, Motion.__init__

    def wider(self, *args, **options):
        build(self, *args, **options)
        check = self.env.static_ck
        moving = check.base_role == 1
        check.m.geom_margin[moving] = [max(float(v), before + extra + 0.002) for v in check.m.geom_margin[moving]]      # so that MuJoCo reports them

    S.STATIC_MARGIN, Motion.__init__ = before + extra, wider
    try:
        yield
    finally:
        S.STATIC_MARGIN, Motion.__init__ = before, build


def solve(view, h):
    from ..hp import plan
    return plan.solve(view, h, BUDGET, 0, "M7X", ceiling_relaxed=True, max_moves=5, first_only=True)


def study(view, h):
    tests = lambda t: {e: margin.shifted(view, h + e, t)["works"] for e in (*INSIDE, *OUTSIDE)}
    out, first = {}, solve(view, h)
    note = lambda r: {"solved": r["solved"], "cpu_s": r["first_solution_cpu_s"], "relocations": r["relocations"], "robot_s": r["duration_s"], "sequence": r["sequence"]}
    out["ordinary"] = note(first)
    if first["solved"]:
        out["ordinary"]["works"] = tests(first["trace"])
    with distance(CHECK):
        wide = solve(view, h)
    out["clearance"] = note(wide)
    if wide["solved"]:
        out["clearance"]["at_h"], out["clearance"]["works"] = margin.shifted(view, h, wide["trace"])["works"], tests(wide["trace"])
    out["checked"] = {"solved": False, "cpu_s": None}
    if first["solved"]:
        margin.CHECK_S = max(BUDGET - first["first_solution_cpu_s"], 1.0)
        trace, report = margin.checked(view, h, first["sequence"], first["trace"])
        out["checked"] = {**out["ordinary"], "solved": trace is not None, "cpu_s": first["first_solution_cpu_s"] + report["cpu_s"], "ended": report["ended"], "rounds": report["rounds"]}
        out["checked"].pop("works", None)
        if trace is not None:
            out["checked"]["works"] = tests(trace)
            out["checked"]["robot_s"] = None if trace is not first["trace"] else first["duration_s"]
    return out


def table(rows, draws=10000):
    import numpy as np
    rng, out = np.random.default_rng(20261228), []
    names = np.unique([r["scene"] for r in rows], return_inverse=True)[1]
    n = names.max() + 1
    weight = np.stack([np.bincount(rng.integers(0, n, n), minlength=n) for _ in range(draws)])[:, names]
    share = lambda r, arm, errors: np.mean([bool(r[arm].get("works", {}).get(str(e), False)) for e in errors])
    every = lambda r, arm, errors: float(all(r[arm].get("works", {}).get(str(e), False) for e in errors))
    values = {arm: {"solved": np.array([float(r[arm]["solved"]) for r in rows]), "inside": np.array([share(r, arm, INSIDE) for r in rows]), "outside": np.array([share(r, arm, OUTSIDE) for r in rows]),
                    "all_inside": np.array([every(r, arm, INSIDE) for r in rows]),
                    "time": np.array([min(r[arm]["cpu_s"], BUDGET) if r[arm]["solved"] else BUDGET for r in rows])} for arm in ARMS}
    both = [all(r[a]["solved"] for a in ARMS) for r in rows]
    for arm in ARMS:
        v = values[arm]
        row = {"planner": arm, "pairs": len(rows), "solved": int(v["solved"].sum())}
        for key in ("inside", "all_inside", "outside"):
            row[key + "_pct"] = round(100 * float(v[key].mean()), 1)
            d = 100 * (weight @ (v[key] - values["clearance"][key])) / weight.sum(1)
            row[key + "_minus_clearance"] = f"{100 * float((v[key] - values['clearance'][key]).mean()):+.1f} [{np.percentile(d, 2.5):.1f}, {np.percentile(d, 97.5):.1f}]"
        row["inside_pct_of_solved"] = round(100 * float(v["inside"][v["solved"] > 0].mean()), 1)
        row["mean_cpu_s"] = round(float(v["time"].mean()), 1)
        row["relocations_where_all_solve"] = round(float(np.mean([r[arm]["relocations"] for r, b in zip(rows, both) if b])), 2)
        out.append(row)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("run", "table"))
    ap.add_argument("--rows", type=Path, nargs="+")
    ap.add_argument("--scenes", type=Path)
    ap.add_argument("--roots", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--pairs", type=int, default=60)
    ap.add_argument("--part", default="0/1")
    a = ap.parse_args(argv)
    if a.cmd == "table":
        from .table import write
        result = table([json.loads(line) for f in a.rows for line in f.open()])
        write(a.out / "clearance.csv", result)
        for r in result:
            print(r)
        return
    from ..hp import mounts
    from ..hp.motion import warm
    from ..hv.bank import query_view
    mounts.select("floor_cabinet")
    warm()
    k, n = map(int, a.part.split("/"))
    pairs = [(s["root_id"], s["heights"][0]) for s in map(json.loads, (a.scenes / "scenes.jsonl").open())][:a.pairs]
    done = {r["scene"] for r in map(json.loads, a.out.open())} if a.out.exists() else set()
    for i, (root, h) in enumerate(pairs):
        if i % n == k and root not in done:
            view = query_view(json.loads((a.roots / f"{root}.json").read_text()))
            with a.out.open("a") as handle:
                handle.write(json.dumps({"pair": i, "scene": root, "h": h, **study(view, h)}) + "\n")


if __name__ == "__main__":
    main()
