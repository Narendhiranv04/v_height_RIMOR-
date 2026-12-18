"""P2-A1 robustness of the A4 noise floor and adjacent/extreme statistic (no MuJoCo).

python3 validation/p2a1/extra.py PILOT MANIFEST
"""

from itertools import combinations
import json
from pathlib import Path
from statistics import mean
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from vheight.p2.gate import gate_statistics, jaccard  # noqa: E402
from common import labels, lengths, load_pilot  # noqa: E402


def main(pilot, manifest):
    lab = labels(manifest)
    frozen = json.loads((Path(pilot) / "candidates.json").read_text())
    stats = gate_statistics(load_pilot(pilot), lengths(frozen))
    noise_all, noise_nonempty, per_root = [], [], {}
    for rid, r in stats["roots"].items():
        for by_seed in r["single_seed"].values():
            for x, y in combinations(by_seed.values(), 2):
                noise_all.append(jaccard(x, y))
                if x or y:
                    noise_nonempty.append(jaccard(x, y))
        adj, ext = r["distances"]["adjacent"], r["distances"]["extreme"]
        per_root[lab[rid]] = {"adjacent": round(mean(adj), 3), "extreme": round(mean(ext), 3),
                              "constant_V": len({frozenset(v) for v in r["v"].values()}) == 1}
    varying = [k for k, v in per_root.items() if not v["constant_V"]]
    adj_v = [x for rid, r in stats["roots"].items() if lab[rid] in varying for x in r["distances"]["adjacent"]]
    ext_v = [x for rid, r in stats["roots"].items() if lab[rid] in varying for x in r["distances"]["extreme"]]
    out = {"noise_all": [round(mean(noise_all), 4), len(noise_all)],
           "noise_excluding_both_empty": [round(mean(noise_nonempty), 4), len(noise_nonempty)],
           "per_root": per_root,
           "roots_adjacent_gt_extreme": sum(v["adjacent"] > v["extreme"] for v in per_root.values() if not v["constant_V"]),
           "roots_varying": len(varying),
           "adjacent_extreme_varying_roots": [round(mean(adj_v), 4), round(mean(ext_v), 4), len(adj_v), len(ext_v)]}
    # (c) roots under pair-type / pose-row restrictions (same frozen (c) pairs, filtered)
    def kind(p, q):
        return "diagonal" if p[0] != q[0] and p[1] != q[1] else "lateral" if p[0] != q[0] else "height"
    filters = {
        "lateral-only pairs": lambda p, q: kind(p, q) == "lateral",
        "height-only pairs": lambda p, q: kind(p, q) == "height",
        "no pose with h=-10": lambda p, q: p[1] > -0.05 and q[1] > -0.05,
        "no pose with h=-10, both V nonempty": None,
        "pairs touching nominal (0,0)": lambda p, q: (0., 0.) in (p, q),
    }
    restricted = {}
    for name, f in filters.items():
        roots = set()
        n = 0
        for rid, r in stats["roots"].items():
            for item in {frozenset(map(tuple, i["poses"])) for i in r["criteria"]["c"]}:
                p, q = sorted(item)
                ok = (p[1] > -0.05 and q[1] > -0.05 and r["v"][p] and r["v"][q]) if f is None else f(p, q)
                if ok:
                    roots.add(lab[rid])
                    n += 1
        restricted[name] = {"roots": len(roots), "pairs": n, "labels": sorted(roots)}
    out["c_restricted"] = restricted
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:])
