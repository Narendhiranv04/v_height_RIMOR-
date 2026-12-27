"""Where RIMOR's own proposals stop, from private rows of the diagnosis (`p1a-cheap-v1`, last section). Aggregated output.

    python -m vheight.p1a.opportunity --crowded FILE ... --ordinary FILE ... --out DIR

For each pair the first condition that fails, for the sampled straight carries of the target:
    many      each of them needs more objects gone than the three that RIMOR relocates at most
    places    RIMOR's destinations keep none of them open, other free cells would
    no places no assignment of free cells keeps one open
    carry     such destinations exist, but no order of moves was found that carries the objects there
    usable    RIMOR had a usable proposal

Carries that go around something can need fewer objects. So "many" is no statement about the scene: with the recorded runs
(``--runs``) the verified plans with at most three relocations among these pairs are counted. Written after the first rows
were seen; descriptive.
"""

import argparse
from collections import Counter
import json
from pathlib import Path

from .cheap import write

NOMINAL = .55
KINDS = ("usable", "many", "no places", "places", "carry")


def kind(r):
    if r["usable"] and r["given"]:
        return "usable"
    if r["fewest"] is None or r["fewest"] > 3:
        return "many"
    return "no places" if not r["enough_all"] else "places" if not r["enough_own"] else "carry"


def rows_of(files):
    out = []
    for f in files:
        for r in map(json.loads, Path(f).open()):
            for most, tail in ((3, ""), (5, "_5")):
                keys = sorted((k for k in r if k.startswith(f"enough_{most}_")), key=lambda k: int(k.split("_")[-1]))
                r["enough_own" + tail], r["enough_all" + tail] = r[keys[0]], r[keys[-1]]
            out.append(r)
    return out


def shortest(file):
    """{(height, objects): fewest relocations of a verified plan of any method}; None without one. The rows of the diagnosis have
    no scene id, and height and number of objects name a pair."""
    out, scene = {}, {}
    for r in map(json.loads, Path(file).open()):
        if "solved" in r:
            key = r["h"], r["n_objects"]
            assert scene.setdefault(key, r["root_id"]) == r["root_id"], "two scenes with the same key"
            out[key] = min((k for k in (out.get(key), r["relocations"] if r["solved"] else None) if k is not None), default=None)
    return out


def summary(name, rows, plans=None):
    c, many = Counter(map(kind, rows)), [r for r in rows if kind(r) == "many"]
    need = [r for r in rows if r["fewest"]]
    known = rows and all(r["given"] for r in rows)      # RIMOR's proposals were only tried at the height of the pair
    return {"scenes": name, "pairs": len(rows), **{k: c[k] if known or k not in ("usable", "carry") else None for k in KINDS}, "usable_or_carry": c["usable"] + c["carry"],
            "something_must_move": len(need), "usable_and_something_must_move": sum(kind(r) == "usable" for r in need) if known else None,
            "many_but_verified_plan_with_three": sum((plans.get((r["h"], r["objects"])) or 9) <= 3 for r in many) if plans and known else None,
            "many_and_places_closed_with_five": sum(r["enough_all_5"] and not r["enough_own_5"] for r in many)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--crowded", nargs="+", required=True)
    ap.add_argument("--ordinary", nargs="+", required=True)
    ap.add_argument("--runs", nargs=2, metavar=("ORDINARY", "CROWDED"), help="recorded rows of the first study")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    out = []
    for name, files in (("ordinary", a.ordinary), ("crowded", a.crowded)):
        rows, plans = rows_of(files), shortest(a.runs[name == "crowded"]) if a.runs else None
        out.append(summary(f"{name}, own height", [r for r in rows if r["given"]], plans))
        out.append(summary(f"{name}, training height", [r for r in rows if r["h"] == NOMINAL]))
        if name == "ordinary":
            for k in ("upstream", "random"):
                out.append(summary(f"ordinary, {'own generator' if k == 'upstream' else 'random layouts'}, own height", [r for r in rows if r["given"] and r["stratum"] == k], plans))
    write(a.out / "opportunity.csv", out)


if __name__ == "__main__":
    main()
