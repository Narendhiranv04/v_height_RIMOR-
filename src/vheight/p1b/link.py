"""Do changed blocker sets go with a changed number of relocations? The same layout at two heights. Exploratory.

    python -m vheight.p1b.link --looks ATLAS.jsonl ... --rows ROWS.jsonl ... --method JD8 --out FILE.csv

``looks``: output of ``atlas frozen`` (smallest set of objects that has to leave, for the sampled motions, no planning). The number of
relocations is that of the best plan verified in time, an upper bound. A scene counts if both heights have a set and a plan.
"""

import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np

from .atlas import MOST
from .audit import chosen, read


def pairs(looks, rows, method):
    """[(change of the smallest set, change of the relocations, is there a common smallest set?)], second height minus first."""
    best = {(r["root_id"], r["h"]): chosen(r) for r in rows if r["method"] == method and r["seed"] == 0}
    out, left = [], Counter()
    for x in looks:
        a, b = (v[0] for v in x["looks"])
        k = [best.get((x["scene"], h)) for h in x["at"]]
        if (x["scene"], x["at"][0]) not in best:
            left["not run"] += 1
        elif a["needed"] is None or b["needed"] is None:
            left["no set"] += 1
        elif None in k:
            left["no plan"] += 1
        else:
            out.append((min(b["needed"], MOST + 1) - min(a["needed"], MOST + 1), k[1][1]["relocations"] - k[0][1]["relocations"], bool(set(a["sets"]) & set(b["sets"]))))
    return out, left


def ranks(v):
    v = np.asarray(v, float)
    return np.array([(v < x).sum() + ((v == x).sum() - 1) / 2 for x in v])


def summary(found, draws=10000, seed=0):
    d, k, common = (np.array(v) for v in zip(*found))
    r = lambda i: float(np.corrcoef(ranks(d[i]), ranks(k[i]))[0, 1]) if len(set(d[i])) > 1 and len(set(k[i])) > 1 else 0.
    rng = np.random.default_rng(seed)
    low, high = np.percentile([r(rng.integers(0, len(d), len(d))) for _ in range(draws)], [2.5, 97.5])
    change = d != 0
    return {"scenes": len(d), "set_size_changes": int(change.sum()), "relocations_change": int((k != 0).sum()), "both_change": int((change & (k != 0)).sum()), "same_direction": int((d * k > 0).sum()), "opposite": int((d * k < 0).sum()),
            "relocations_change_without_set_size": int((~change & (k != 0)).sum()), "no_common_set": int((~common).sum()), "no_common_set_and_relocations_change": int((~common & (k != 0)).sum()),
            "rank_correlation": round(r(np.arange(len(d))), 2), "low": round(float(low), 2), "high": round(float(high), 2)}


def main(argv=None):
    from .table import write
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--looks", nargs="+", required=True)
    ap.add_argument("--rows", nargs="+", required=True)
    ap.add_argument("--method", nargs="+", default=["JD8"])
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    looks, rows, out = [json.loads(line) for f in a.looks for line in open(f)], read(a.rows), []
    for m in a.method:
        found, left = pairs(looks, rows, m)
        out.append({"method": m, **summary(found), "left_out": " ".join(f"{k}:{n}" for k, n in left.items())})
        print(out[-1], sorted(Counter(f[:2] for f in found).items()))
    if a.out:
        write(a.out, out)


if __name__ == "__main__":
    main()
