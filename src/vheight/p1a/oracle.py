"""What could a perfect learned choice inside M7X save? (protocol `p1a-oracle-v1`) No learned part.

    python -m vheight.p1a.oracle plans --rows ROWS ... --out PLANS.json                      private output
    python -m vheight.p1a.oracle run run --methods M7X OS OO OD OA ... (options of vheight.hp.runner; PLANS in ORACLE_PLANS)
    python -m vheight.p1a.oracle table --rows ROWS --plans PLANS.json --out DIR

The oracle knows one verified plan of the pair, found by *other* runs with other seeds. It only changes the order in which M7X
looks at its choices. Nothing is removed, so M7X can still find every plan that it finds alone.

    OS   which objects: their set is tried before all other sets
    OO   in which order: orders of any set that agree with the plan come first
    OD   where to: for an object of the plan its cell comes first
    OA   all three: the plan itself is the first candidate, then OS, OO and OD together

A pair without a known plan gets no advice: its row says so, and the analysis puts the row of M7X in its place.
"""

import argparse
import csv
import json
import os
from pathlib import Path
import sys

import numpy as np

ARMS = {"OS": ("set",), "OO": ("order",), "OD": ("cells",), "OA": ("set", "order", "cells")}
NO_PLAN = "NO_KNOWN_PLAN"


def disagreement(order, known):
    """Pairs of objects that ``order`` has the other way round than ``known``."""
    at = {n: k for k, n in enumerate(known)}
    seen = [at[n] for n in order if n in at]
    return sum(a > b for i, a in enumerate(seen) for b in seen[i + 1:])


def advised(base, sequence, tells):
    """``base`` (the search of M7X) with the choices of ``sequence`` first."""
    known, cell_of = tuple(n for n, _ in sequence), {n: tuple(c) for n, c in sequence}

    class Advised(base):
        def _sweep(self, number):
            if number == 0:
                if len(tells) == 3:
                    yield from self._plan_itself()
                if "set" in tells and known and len(known) <= self.limit:
                    self.counters["subsets_kept"] += 1
                    yield from self._with_repairs(tuple(sorted(known)), number)
            yield from super()._sweep(number)

        def _plan_itself(self):
            """The plan with the motions that the fields know for it, at most twice, as the search does with its own."""
            from ..hp.streams import TARGET
            f, where, steps = self.fields, dict(self.fields.start), []
            for name, cell in [*((n, cell_of[n]) for n in known), (TARGET, f.goal)]:
                moves = f.act(name, cell, {o: c for o, c in where.items() if o != name})
                steps.append([m.hint for m in moves])
                where[name] = self.number_of.get(tuple(cell), -1)
            for _ in range(2):
                self.report, self._next = None, steps if all(steps) else None
                yield [[n, [int(v) for v in cell_of[n]]] for n in known]
                if self.report is None or self.report["solved"] or self.report["needs"] != "path":
                    return

        def orders(self, subset):
            found = super().orders(subset)
            return sorted(found, key=lambda o: disagreement(o, known)) if "order" in tells else found

        def _cell_key(self, name, cell, share, home):
            first = "cells" in tells and cell_of.get(name) == tuple(cell)
            return (not first, *super()._cell_key(name, cell, share, home))

    return Advised


def work(item, ctx):
    from ..hp import plan, runner
    if item["what"] not in ARMS:
        return runner.work(item, ctx)
    known = json.loads(Path(os.environ["ORACLE_PLANS"]).read_text()).get(f"{item['root_id']}|{item['h']}")
    if known is None:
        return {"solved": False, "class": None, "stop_reason": NO_PLAN, "method": item["what"], "outcome": "UNKNOWN"}, None
    use = plan.parts()
    use.Search = advised(use.Search, known["sequence"], ARMS[item["what"]])
    row, trace = runner.work(item, ctx, "M7X", use=use)
    row["method"] = item["what"]
    return row, trace


# ------------------------------------------------------------------------------------------ pure


def plans(rows):
    """{"scene|h": the verified plan with the fewest relocations, then the shortest motion}."""
    best = {}
    for r in rows:
        if r.get("solved"):
            key, value = f"{r['root_id']}|{r['h']}", (r["relocations"], r["duration_s"])
            if key not in best or value < best[key][0]:
                best[key] = value, {"sequence": r["sequence"], "method": r["method"], "seed": r["seed"], "found_s": r["first_solution_cpu_s"]}
    return {k: v for k, (_, v) in best.items()}


def table(rows, known, draws=10000, budget=93.72):
    """[row per arm] over all pairs, those without a known plan included, and the same by group."""
    from ..hp.metrics import FULL, solved
    from ..hp.metrics2 import capped
    runs = {}
    for r in rows:
        runs.setdefault((r["root_id"], r["h"]), {})[r["method"]] = r
    pairs = {k: v for k, v in runs.items() if len(v) == 1 + len(ARMS)}
    out, rng = [], np.random.default_rng(20261228)
    key = lambda k: f"{k[0]}|{k[1]}"
    alone = lambda v: solved(v["M7X"], FULL)
    groups = {"all": list(pairs), "a plan is known": [k for k in pairs if key(k) in known], "no plan is known": [k for k in pairs if key(k) not in known],
              "known, M7X solves": [k for k, v in pairs.items() if key(k) in known and alone(v)], "known, M7X fails": [k for k, v in pairs.items() if key(k) in known and not alone(v)],
              "known plan moves nothing": [k for k in pairs if key(k) in known and not known[key(k)]["sequence"]],
              "known plan moves something": [k for k in pairs if key(k) in known and known[key(k)]["sequence"]]}
    for group, keys in groups.items():
        if not keys:
            continue
        scenes = np.unique([k[0] for k in keys], return_inverse=True)[1]
        weight = np.stack([np.bincount(rng.integers(0, scenes.max() + 1, scenes.max() + 1), minlength=scenes.max() + 1) for _ in range(draws)])[:, scenes]
        base_t = np.array([capped(pairs[k]["M7X"]) for k in keys])
        base_s = np.array([alone(pairs[k]) for k in keys], float)
        for m in ("M7X", *ARMS):
            use = [pairs[k][m] if pairs[k][m].get("stop_reason") != NO_PLAN else pairs[k]["M7X"] for k in keys]
            t, s = np.array([capped(r) for r in use]), np.array([solved(r, FULL) for r in use], float)
            ratio, gain = (weight @ t) / (weight @ base_t), 100 * (weight @ (s - base_s)) / weight.sum(1)
            first = [r["candidates"][0] for r in use if r.get("candidates")]
            out.append({"group": group, "pairs": len(keys), "scenes": int(scenes.max() + 1), "arm": m, "solved": int(s.sum()), "won": int(((s > base_s)).sum()), "lost": int((s < base_s).sum()),
                        "points": round(100 * float((s - base_s).mean()), 1), "points_low": round(float(np.percentile(gain, 2.5)), 1), "points_high": round(float(np.percentile(gain, 97.5)), 1),
                        "mean_s": round(float(t.mean()), 2), "time_ratio": round(float(t.mean() / base_t.mean()), 3), "ratio_low": round(float(np.percentile(ratio, 2.5)), 3), "ratio_high": round(float(np.percentile(ratio, 97.5)), 3),
                        "first_works": sum(bool(c.get("solved")) for c in first),
                        "relocations_both": round(float(np.mean([r["relocations"] for r, b, x, y in zip(use, [pairs[k]["M7X"] for k in keys], s, base_s) if x and y])), 2) if (s * base_s).any() else None})
    return out


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "run":
        from ..hp import runner
        return runner.main(argv[1:], function=work, methods=("M7X", *ARMS))
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("plans", "table"))
    ap.add_argument("--rows", type=Path, nargs="+", required=True)
    ap.add_argument("--plans", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    rows = [r for f in a.rows for r in map(json.loads, f.open()) if "solved" in r]
    if a.cmd == "plans":
        found = plans(rows)
        a.out.write_text(json.dumps(found, sort_keys=True))
        print(len(found), "plans for", len({(r["root_id"], r["h"]) for r in rows}), "pairs")
        return
    result = table(rows, json.loads(a.plans.read_text()))
    a.out.mkdir(parents=True, exist_ok=True)
    with (a.out / "oracle.csv").open("w", newline="") as handle:
        w = csv.DictWriter(handle, list(result[0]))
        w.writeheader()
        w.writerows(result)
    for r in result:
        print(r)


if __name__ == "__main__":
    sys.exit(main())
