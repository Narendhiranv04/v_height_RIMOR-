"""How much could a perfect order of candidates save, and were good ones there but late? Pure, from recorded rows.

    python -m vheight.p1a.value --rows wide/rows.jsonl hard/rows.jsonl --methods M7X R4 R0 --out FILE.csv

Time to the first verified plan is split into: setting up and choosing (everything between tries), candidates that failed,
the candidate that worked, its replay. *Perfect order*: without the failed candidates. *Perfect and free*: without the time
between tries as well. Pairs without a plan count the full budget in every column: what an order could do for them is unknown.
"""

import argparse
import csv
import json
from pathlib import Path
from statistics import mean

from ..hp.metrics import FULL, solved


def split(r):
    """Seconds of one solved run: (between tries, failed, worked, replay)."""
    c = r["candidates"]
    k = next(i for i, x in enumerate(c) if x.get("solved") and x.get("replayed", True))
    failed = sum(x["end_cpu_s"] - x["start_cpu_s"] for x in c[:k])
    worked = c[k]["end_cpu_s"] - c[k]["start_cpu_s"]
    total = r["incumbents"][0]["confirmed_cpu_s"]
    replay = r["incumbents"][0]["replay_cpu_s"]
    return total - failed - worked - replay, failed, worked, replay


def table(rows, method, budget=FULL):
    some = [r for r in rows if r["method"] == method and "solved" in r]
    done = [r for r in some if solved(r, FULL)]
    parts = [split(r) for r in done]
    first = sum(len(r["candidates"]) == 1 for r in done)
    lost = len(some) - len(done)
    with_all = lambda values: (sum(min(v, budget) for v in values) + lost * budget) / len(some)
    names = ("between_tries_s", "failed_s", "worked_s", "replay_s")
    later = sorted(len(r["candidates"]) for r in done if len(r["candidates"]) > 1)
    return {"method": method, "pairs": len(some), "solved": len(done), "first_works": first, "a_later_one_works": len(done) - first,
            "median_position_if_later": later[len(later) // 2] if later else None, "none_works": lost,
            **{n: round(mean(p[i] for p in parts), 2) for i, n in enumerate(names)}, "capped_mean_s": round(with_all([sum(p) for p in parts]), 2),
            "capped_mean_perfect_order_s": round(with_all([sum(p) - p[1] for p in parts]), 2),
            "capped_mean_perfect_and_free_s": round(with_all([p[2] + p[3] for p in parts]), 2)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rows", type=Path, nargs="+", required=True)
    ap.add_argument("--methods", nargs="+", required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    out = []
    for f in a.rows:
        rows = [json.loads(line) for line in f.open()]
        for m in a.methods:
            if any(r["method"] == m for r in rows):
                out.append({"track": f.parent.name, **table(rows, m)})
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open("w", newline="") as handle:
        w = csv.DictWriter(handle, list(out[0]))
        w.writeheader()
        w.writerows(out)
    for r in out:
        print(r)


if __name__ == "__main__":
    main()
