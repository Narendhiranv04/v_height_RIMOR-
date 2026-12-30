"""Tables of ``p1b-history-v1``. Prints and writes counts without names of scenes.

    python -m vheight.p1b.history_result --pairs PAIRS.jsonl --runs DIR --bench DIR [--rows STUDY.jsonl ...] [--whole DIR] --out DIR
"""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

import numpy as np

from ..hp.streams import TARGET
from .audit import chosen, read
from .history import KINDS, load, offered

BANDS = (("low", .15, .30), ("reference", .30, .47), ("nominal", .47, .63), ("high", .63, .6801))


def band(h):
    return next(n for n, lo, hi in BANDS if lo <= h < hi)


def cause(number, log):
    """What stopped refused proposal ``number``: (step object, stage, objects that did not move, objects that had moved)."""
    attempts = [n for n, x in enumerate(log) if x["what"] == "attempt"]
    x, begin = log[attempts[number]], attempts[number - 1] + 1 if number else 0
    done = {o for o, _ in x["sequence"][:x["depth"]]}
    name = x["sequence"][x["depth"]][0] if x["depth"] < len(x["sequence"]) else TARGET
    touched = set(x["objects"])
    if x["stage"] in ("contact", "execute"):                       # names from the audit of the executions of this step
        for y in log[begin:attempts[number]]:
            if y["what"] == "do" and y["object"] == name and not (y["ok"] and y["contact_free"]):
                touched |= {part for pairs in y["contacts"].values() for p in pairs for part in p if part.startswith("o") or part == TARGET}
    touched.discard(name)
    return name, x["stage"], frozenset(touched - done), frozenset(touched & done)


def refusals(log):
    n = sum(x["what"] == "attempt" for x in log)
    bad = [k for k, x in enumerate([x for x in log if x["what"] == "attempt"]) if not x["solved"]]
    causes = [cause(k, log) for k in bad]
    same = Counter((name, stage, o) for name, stage, still, gone in causes if len(still | gone) <= 3 for o in still)     # a longer list names candidates, not the obstacle
    most = max(same.values(), default=0)
    return {"proposals": n, "refused": len(bad), "target_step": sum(c[0] == TARGET for c in causes), "stages": Counter(c[1] for c in causes), "only_unmoved": sum(bool(c[2]) and not c[3] for c in causes),
            "with_moved": sum(bool(c[3]) for c in causes), "nobody_named": sum(not c[2] and not c[3] for c in causes), "most_by_one_unmoved": most, "repeats_one": len(bad) >= 3 and most >= len(bad) / 2}


def by_chance(foci, draws=1000, seed=0):
    """Mean number of foci that would screen as different if histories were exchangeable: repeats are shuffled over the histories of a focus."""
    rng, total = np.random.default_rng(seed), 0
    for x in foci:
        done = np.array([[r["done"] for r in h["tries"][:5]] for h in x["histories"][:x["reached"]]])
        if done.any() and not done.all():
            for _ in range(draws):
                mixed = rng.permuted(done, axis=0)
                share = mixed.mean(1)
                total += share.max() >= .8 and share.min() <= .2
    return total / draws


def disagreement(foci):
    """How often do two attempts at the same next step end differently: other history with the same samples, and other samples from the
    same history? Means over the foci, so that no focus counts more for having more histories."""
    history, samples = [], []
    for x in foci:
        done = np.array([[r["done"] for r in h["tries"][:5]] for h in x["histories"][:x["reached"]]], float)
        n, m = done.shape
        history.append(np.mean([(done[a] != done[b]).mean() for a in range(n) for b in range(a)]))
        samples.append(np.mean([(done[:, a] != done[:, b]).mean() for a in range(m) for b in range(a)]))
    both = [np.mean([d[a, r] != d[b, q] for a in range(len(d)) for b in range(a) for r in range(d.shape[1]) for q in range(d.shape[1]) if r != q]) for d in
            (np.array([[r["done"] for r in h["tries"][:5]] for h in x["histories"][:x["reached"]]], float) for x in foci)]
    return tuple(round(100 * float(np.mean(v)), 1) for v in (history, samples, both))


def with_corrections(foci, draws=1000, seed=0):
    """The screening once more with the states of S2 and S2m, which are the same arrangement too. Scenes that pass, and how many would by
    chance: (mean, 95th percentile). Added after the review; the protocol screens reached histories only."""
    rng, blocks = np.random.default_rng(seed), [(x["root_id"], np.array([[r["done"] for r in h["tries"][:5]] for h in x["histories"]])) for x in foci]
    ok = lambda d: d.mean(1).max() >= .8 and d.mean(1).min() <= .2
    chance = [len({s for s, d in blocks if ok(rng.permuted(d, axis=0))}) for _ in range(draws)]
    return len({s for s, d in blocks if ok(d)}), round(float(np.mean(chance)), 1), int(np.percentile(chance, 95))


def judged(x):
    """One line for a focus: who is better than the recorded history, who is worse, and what simple corrections do."""
    natural = x["histories"][:x["reached"]]
    rate = lambda h: (sum(r["done"] for r in h["tries"]), len(h["tries"]))
    pairs = x.get("differ", [])
    fixed = {h["kind"]: rate(h) for h in x["histories"][x["reached"]:]}
    last = [h for h in natural if h["kind"] == "other direction" and h["order"] == natural[0]["order"]]
    return {"group": x["group"], "band": band(x["h"]), "from": x["from"], "moves_before": len(x["path"]), "next": "target" if x["next"][0] == TARGET else "object", "tried": x.get("tried", 0), "reached": x.get("reached", 0),
            "recorded": rate(natural[0]) if natural else None, "best": max(map(rate, natural), key=lambda r: r[0] / max(r[1], 1), default=None), "worst": min(map(rate, natural), key=lambda r: r[0] / max(r[1], 1), default=None),
            "screened": bool(x.get("screened")), "differs": bool(pairs), "better_than_recorded": any(b == 0 for _, b in pairs), "worse_than_recorded": any(a == 0 for a, _ in pairs),
            "other_direction_best": max((rate(h) for h in last), default=None), "S2": fixed.get("S2"), "S2m": fixed.get("S2m"),
            "model_differs": sum(h["model_centre"] != h["model_real"] for h in natural), "mixed": sum(0 < rate(h)[0] < rate(h)[1] for h in natural), "twin": sum(r["done"] for r in natural[0].get("twin", ())) if natural else None}


def spread(x):
    """Largest distance in mm between the places of one object in two histories of a focus."""
    at = [h["at"] for h in x["histories"][:x["reached"]]]
    return max((float(np.hypot(*np.subtract(a[o], b[o]))) for a in at for b in at for o in a), default=0.)


def recovered(x, bar, log):
    """[(kind, relocations, was the order offered)] of histories that turn a refused proposal into a better plan."""
    out = []
    if x["from"] != "refused":
        return out
    for good, bad in x.get("differ", []):
        h = x["histories"][good]
        c = h.get("complete", {})
        if bad == 0 and c.get("valid") and c["relocations"] < bar:
            number = {n: k for k, n in enumerate(sorted(o for o in h["at"] if o != TARGET))}
            from ..hp.shadow import NUMBER
            out.append((h["kind"], c["relocations"], offered(log, [(number[o], NUMBER[tuple(c)]) for o, c in h["order"]])))
    return out


def whole_runs(pairs, runs, whole):
    """Part 3: every variant against the logged run of JD8 with the same seed, and JD8 with seed 1 as noise. No plan in time is the worst plan."""
    number = lambda f: (lambda good: 99 if good is None else good[1]["relocations"])(chosen(load(f)[0]))
    out = []
    for kind in (*KINDS[1:], "S0-1"):
        folder, got = runs if kind == "S0-1" else whole, []
        for p in pairs:
            f, base = folder / f"{p['root_id']}_{p['h']}_{kind}.json.gz", runs / f"{p['root_id']}_{p['h']}_S0.json.gz"
            if f.exists():
                got.append((p["group"], number(f), number(base)))
        for group in ("missed", "refused"):
            v = [(a, b) for g, a, b in got if g == group]
            out.append({"variant": "JD8, seed 1" if kind == "S0-1" else kind, "group": group, "pairs": len(v), "solved": sum(a < 99 for a, _ in v), "solved_jd8": sum(b < 99 for _, b in v),
                        "better": sum(a < b for a, b in v), "same": sum(a == b for a, b in v), "worse": sum(a > b for a, b in v), "gained_plans": sum(b == 99 > a for a, b in v), "lost_plans": sum(a == 99 > b for a, b in v)})
    return out


def main(argv=None):
    from .table import write
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for name in ("pairs", "runs", "bench", "out"):
        ap.add_argument("--" + name, type=Path, required=name != "bench")
    ap.add_argument("--rows", nargs="*", default=[], help="JD8 rows of the study and of other seeds: a recovered plan must be shorter than all of them")
    ap.add_argument("--whole", type=Path, help="folder with the runs of part 3")
    ap.add_argument("--private", type=Path, help="names of scenes with a recovery, for the next runs")
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    pairs = [json.loads(line) for line in a.pairs.open()]
    logs, bars, part1 = {}, defaultdict(lambda: 99), []
    for r in read(a.rows):
        good = chosen(r)
        if r["method"] == "JD8" and good:
            bars[r["root_id"], r["h"]] = min(bars[r["root_id"], r["h"]], good[1]["relocations"])
    for p in pairs:
        row, _, log = load(a.runs / f"{p['root_id']}_{p['h']}_S0.json.gz")
        good, k = chosen(row), (p["root_id"], p["h"])
        logs[k] = log
        bars[k] = min(bars[k], good[1]["relocations"] if good else 99)
        for other in a.runs.glob(f"{p['root_id']}_{p['h']}_S0-*.json.gz"):
            again = chosen(load(other)[0])
            bars[k] = min(bars[k], again[1]["relocations"] if again else 99)
        part1.append({"group": p["group"], "band": band(p["h"]), "solved": good is not None, **refusals(log)})
    table = []
    for g in ("missed", "refused", "matched", "ordinary"):
        some = [r for r in part1 if r["group"] == g]
        table.append({"group": g, "pairs": len(some), "solved": sum(r["solved"] for r in some), **{k: sum(r[k] for r in some) for k in ("proposals", "refused", "target_step", "only_unmoved", "with_moved", "nobody_named", "repeats_one")},
                      "stages": " ".join(f"{s}:{n}" for s, n in sum((r["stages"] for r in some), Counter()).most_common())})
    write(a.out / "refusals.csv", table)
    for r in table:
        print(r)
    if a.whole:
        lines = whole_runs(pairs, a.runs, a.whole)
        write(a.out / "whole_runs.csv", lines)
        for r in lines:
            print(r)
    if not a.bench:
        return
    foci, lines, wins = [], [], []
    for p in pairs:
        f = a.bench / f"{p['root_id']}_{p['h']}.json.gz"
        found = load(f) if f.exists() else []
        if isinstance(found, dict):
            print("error in a pair:", found)
            continue
        for x in found:
            line = judged(x)
            got = recovered(x, bars[p["root_id"], p["h"]], logs[p["root_id"], p["h"]])
            line |= {"places_differ_mm": round(spread(x), 1), "recovers": bool([g for g in got if g[2] == "merged" or g[0] == "other direction"]), "how": "; ".join(f"{k} K={n} {w}" for k, n, w in got)}
            foci.append(x), lines.append({"pair": len(wins), **line})
        wins.append(p)
    write(a.out / "foci.csv", lines)
    use = [(x, r) for x, r in zip(foci, lines) if r["reached"] >= 2]
    scenes = lambda key: len({x["root_id"] for x, r in use if r[key]})
    print("foci", len(foci), "with two histories", len(use), "with three", sum(r["reached"] >= 3 for r in lines), "| tried", sum(r["tried"] for r in lines), "reached", sum(r["reached"] for r in lines))
    print("screened", sum(r["screened"] for _, r in use), "by chance", round(by_chance([x for x, _ in use]), 3), "| differ", sum(r["differs"] for _, r in use), "scenes", scenes("differs"),
          "| better than recorded", scenes("better_than_recorded"), "worse", scenes("worse_than_recorded"), "| recoveries in scenes", scenes("recovers"))
    print("two attempts end differently, pct: (other history, other samples, both)", disagreement([x for x, _ in use]))
    print("scenes that pass the screening with the corrected states too, by chance (mean, 95th percentile)", with_corrections([x for x, _ in use]))
    kinds = Counter(h["kind"] for x in foci for h in x["histories"][1:x["reached"]])
    print("reached", dict(kinds), "not reached", dict(Counter(e["kind"] for x in foci for e in x["excluded"] if not e["kind"].startswith("S"))), "| situations with two moves or more and no other order", sum(len(x["path"]) > 1 and all(h["kind"] != "other order" for h in x["histories"]) for x in foci), "of", sum(len(x["path"]) > 1 for x in foci))
    print("mixed histories", sum(r["mixed"] for _, r in use), "of", sum(r["reached"] for _, r in use), "| model differs", sum(r["model_differs"] for _, r in use))
    print("excluded", Counter((e["kind"], e.get("stage") or "same state") for x in foci for e in x["excluded"]).most_common())
    for _, r in use:
        if r["screened"] or r["differs"]:
            print(r)
    if a.private:
        a.private.write_text("".join(json.dumps(p) + "\n" for p in pairs if any(x["root_id"] == p["root_id"] and x["h"] == p["h"] and r["recovers"] for x, r in use)))


if __name__ == "__main__":
    main()
