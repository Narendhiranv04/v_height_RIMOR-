"""The pairs of `p1b-table-v1`: crowded pairs that a method failed, and matched ones that it solved. Private output.

    python -m vheight.p1b.pairs --scenes FROZEN --rows ROWS.jsonl --out DIR [--method M7S]

Matched: another scene of the same kind (random, or the generator's), in no failed pair, used once; nearest in number of
objects, then in shelf height. Nothing about the time or the plan of the solved run is used. The new set is a frozen
input of the shared runner; its strata are ``failed`` and ``matched``, so that every prefix of the launch order holds both.
"""

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path

SALT = "p1b-table-v1"


def match(failed, solved):
    """[(failed pair, matched pair)]; pairs are {root_id, h, n_objects, stratum}. The hash of the failed pair gives the turn."""
    bad, used, out = {p["root_id"] for p in failed}, set(), []
    turn = lambda p: sha256(f"{SALT}|{p['root_id']}|{p['h']}".encode()).hexdigest()
    for p in sorted(failed, key=turn):
        free = [q for q in solved if q["root_id"] not in bad and q["root_id"] not in used and q["stratum"] == p["stratum"]]
        if free:
            q = min(free, key=lambda q: (abs(q["n_objects"] - p["n_objects"]), abs(q["h"] - p["h"]), turn(q)))
            used.add(q["root_id"])
            out.append((p, q))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for name in ("scenes", "rows", "out"):
        ap.add_argument("--" + name, type=Path, required=True)
    ap.add_argument("--method", default="M7S")
    a = ap.parse_args(argv)
    rows = [r for r in map(json.loads, a.rows.open()) if r["method"] == a.method]
    pick = lambda r: {k: r[k] for k in ("root_id", "h", "n_objects", "stratum")}
    pairs = match([pick(r) for r in rows if not r["incumbents"]], [pick(r) for r in rows if r["incumbents"]])
    wanted = defaultdict(list)
    for p, q in pairs:
        wanted[p["root_id"], "failed"].append(p["h"])
        wanted[q["root_id"], "matched"].append(q["h"])
    a.out.mkdir(parents=True, mode=0o700)
    scenes = {s["root_id"]: s for s in map(json.loads, (a.scenes / "scenes.jsonl").open())}
    bank = {b["root_id"]: b for b in map(json.loads, (a.scenes / "bank.jsonl").open())}
    lines = lambda rows: "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows)
    files = {"scenes.jsonl": lines({**scenes[root], "heights": sorted(h), "stratum": kind, "kind": scenes[root]["stratum"]}
                                   for (root, kind), h in sorted(wanted.items())),
             "bank.jsonl": lines(bank[root] for root, _ in sorted(wanted)), "pairs.jsonl": lines([{"failed": p, "matched": q} for p, q in pairs])}
    for name, text in files.items():
        (a.out / name).write_text(text)
    (a.out / "MANIFEST.json").write_text(json.dumps({"sha256": {n: sha256(t.encode()).hexdigest() for n, t in files.items()}}, indent=1))
    mean = lambda v: sum(v) / len(v)
    print(f"pairs {len(pairs)}, scenes {len(wanted)}")
    for side, k in (("failed", 0), ("matched", 1)):
        print(side, "objects %.2f, height %.3f m" % (mean([p[k]["n_objects"] for p in pairs]), mean([p[k]["h"] for p in pairs])))


if __name__ == "__main__":
    main()
