"""Which old pairs can Experiment A change? Those in which a proposal of RIMOR that moves something was tried by R4.

    python -m vheight.p1a.affected --scenes FROZEN --rows ROWS.jsonl --out DIR [--controls 10]

In all others R4f does the same as R4: RIMOR had nothing usable, or its first plan moved nothing and worked. ``controls``
of these are added to check that (stratum ``control``). Private output: a frozen input of the shared runner.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path

SALT = "p1a-cheap-v1"


def affected(row):
    return any(c["source"] == "rimor" and c["sequence"] for c in row["candidates"])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for name in ("scenes", "rows", "out"):
        ap.add_argument("--" + name, type=Path, required=True)
    ap.add_argument("--controls", type=int, default=10)
    a = ap.parse_args(argv)
    rows = [r for r in map(json.loads, a.rows.open()) if r["method"] == "R4"]
    rows.sort(key=lambda r: sha256(f"{SALT}|{r['root_id']}|{r['h']}".encode()).hexdigest())
    yes = {(r["root_id"], r["h"]) for r in rows if affected(r)}
    no = [(r["root_id"], r["h"]) for r in rows if not affected(r) and r["root_id"] not in {k for k, _ in yes}][:a.controls]
    scenes = {s["root_id"]: s for s in map(json.loads, (a.scenes / "scenes.jsonl").open())}
    bank = {b["root_id"]: b for b in map(json.loads, (a.scenes / "bank.jsonl").open())}
    a.out.mkdir(parents=True, mode=0o700)
    lines = lambda items: "".join(json.dumps(r, sort_keys=True) + "\n" for r in items)
    roots = lambda pairs: sorted({k for k, _ in pairs})
    put = lambda pairs, kind: [{**scenes[k], "heights": sorted(h for q, h in pairs if q == k), "stratum": kind, "kind": scenes[k]["stratum"]} for k in roots(pairs)]
    files = {"scenes.jsonl": lines(put(yes, "affected") + put(no, "control")), "bank.jsonl": lines(bank[k] for k in roots({*yes, *no}))}
    for name, text in files.items():
        (a.out / name).write_text(text)
    (a.out / "MANIFEST.json").write_text(json.dumps({"sha256": {n: sha256(t.encode()).hexdigest() for n, t in files.items()}}, indent=1))
    print(f"pairs {len(rows)}, affected {len(yes)}, controls {len(no)}")


if __name__ == "__main__":
    main()
