"""A second count of every number in the tables, from the raw rows only.

    python -m vheight.hp.recount --scenes DIR --rows METHOD_ROWS [WITNESS_ROWS AUDIT_ROWS ...] --tables tables.json

Shares no function with ``metrics``: plain loops, its own reading of the rows and its own statistics.
Only the definition of the resampling is common (generator, seed, order of the scenes), otherwise the
intervals could not be compared. Prints every number that differs; exit status 1 if there is one.
"""

import argparse
import json
import math
import os
import sys

import numpy as np

SEED, REPEATS = 20261224, 10000
TIMES = [23.43, 46.86, 93.72]
LAST = 93.72
WHICH = ["M1", "M2", "M3", "M4"]
AGAINST = ["M3", "M2", "M1"]
THIRD = {0: "lower", 1: "middle", 2: "upper"}
# columns that name a row of a table; every other column is a number to compare
NAMED = {"flow": ["group"], "rates": ["set", "group", "method", "checkpoint"],
         "contrasts": ["set", "group", "contrast", "checkpoint", "clock"],
         "net_rates": ["set", "method", "checkpoint"], "relocations": ["set", "method", "at_most"],
         "times": ["set", "method"], "joint": ["contrast"], "failures": ["method", "stage", "step"],
         "rescues": ["baseline", "class"], "sensitivity": ["set", "contrast"], "height_relation": ["set", "what"],
         "repeated_scenes": ["heights_in_W"], "height_bins": ["set", "bin", "method"],
         "cumulative": ["set", "method", "cpu_s"], "nominal_check": []}


def lines(path):
    with open(path) as handle:
        return [json.loads(text) for text in handle if text.strip()]


def flatten(tables):
    flat = {}
    for table in tables:
        for row in tables[table]:
            name = [table] + [str(row[c]) for c in NAMED[table]]
            for column in row:
                if column not in NAMED[table] and column != "note":
                    key = "|".join(name + [column])
                    if key in flat:
                        raise ValueError("Row named twice: " + key)
                    flat[key] = row[column]
    return flat


def digest_row(row):
    """What one method row says: list of (confirmed, net confirmed, moves, seconds, sequence)."""
    out = []
    if row.get("class") == "VERIFIED_CONTACT_FREE":
        for entry in row["incumbents"]:
            out.append((entry["confirmed_cpu_s"], entry["confirmed_cpu_s"] - entry["guidance_cpu_s"],
                        entry["relocations"], entry["duration_s"], entry["sequence"]))
    return out


def collect(scenes, rows):
    table = {}
    for scene in scenes:
        for k in range(len(scene["heights"])):
            table[scene["root_id"], float(scene["heights"][k])] = {
                "scene": scene["root_id"], "stratum": scene["stratum"], "third": THIRD[k],
                "h": float(scene["heights"][k]), "m": {}, "raw": {}, "constructive": False, "unguided": False,
                "bad_start": False, "audit": None, "crash": 0, "wall": 0}
    for row in rows:
        entry = table[row["root_id"], float(row["h"])]
        if row["stop_reason"] == "INVALID_START":
            entry["bad_start"] = True
        if row["stop_reason"] == "EXCEPTION" or row["stop_reason"] == "WORKER_EXIT":
            entry["crash"] += 1
        if row["stop_reason"] == "ADMIN_WALL":
            entry["wall"] += 1
        if row["role"] == "method":
            entry["m"][row["what"]] = digest_row(row)
            entry["raw"][row["what"]] = row
        elif row["role"] == "witness":
            entry[row["what"]] = bool(row["solved"]) and row.get("class") == "VERIFIED_CONTACT_FREE"
        elif row["role"] == "audit":
            entry["audit"] = len(digest_row(row)) > 0
    for entry in table.values():
        entry["ran"] = sum(1 for m in WHICH if m in entry["m"])
        entry["use"] = entry["ran"] == 4 and not entry["bad_start"]
        entry["sets"] = ["all"]
        if entry["constructive"] or entry["unguided"]:
            entry["sets"] += ["W", "W_off"]
        elif entry["m"].get("M1") or entry["m"].get("M2"):
            entry["sets"] += ["W"]
    return list(table.values())


def hit(entry, method, limit, net=0):
    for plan in entry["m"][method]:
        if plan[net] <= limit:
            return 1
    return 0


def pick(entry, method):
    """(moves, seconds, sequence) of the best plan in time."""
    chosen = None
    for plan in entry["m"][method]:
        if plan[0] <= LAST and (chosen is None or (plan[2], plan[3]) < chosen[:2]):
            chosen = (plan[2], plan[3], plan[4])
    return chosen


def quantile(ordered, q):
    where = (len(ordered) - 1) * q
    below = int(math.floor(where))
    above = min(below + 1, len(ordered) - 1)
    return ordered[below] + (ordered[above] - ordered[below]) * (where - below)


def half(values):
    if not values:
        return None
    ordered = sorted(values)
    n = len(ordered)
    return ordered[n // 2] if n % 2 else (ordered[n // 2 - 1] + ordered[n // 2]) / 2


def ratio(a, b):
    return a / b if b else None


class Resampler:
    """The resampled scene numbers as plain lists, once per number of scenes."""

    def __init__(self):
        self.kept = {}

    def __call__(self, n):
        if n not in self.kept:
            self.kept[n] = np.random.default_rng(SEED).integers(0, n, size=(REPEATS, n)).tolist()
        return self.kept[n]


def compare_two(entries, new, old, limit, net, resample):
    win = lose = 0
    by_scene = {}
    for e in entries:
        d = hit(e, new, limit, net) - hit(e, old, limit, net)
        win += d == 1
        lose += d == -1
        s = by_scene.setdefault(e["scene"], [0, 0])
        s[0] += d
        s[1] += 1
    order = [by_scene[name] for name in sorted(by_scene)]
    up = down = 0
    for s in order:
        up += s[0] > 0
        down += s[0] < 0
    low = high = None
    if len(order) > 1:
        means = []
        for draw in resample(len(order)):
            a = b = 0
            for k in draw:
                a += order[k][0]
                b += order[k][1]
            means.append(a / b)
        means.sort()
        low, high = quantile(means, .025), quantile(means, .975)
    tail, few = 0, min(up, down)
    for k in range(few + 1):
        tail += math.factorial(up + down) // (math.factorial(k) * math.factorial(up + down - k))
    return {"n": len(entries), "scenes": len(order), "wins": win, "losses": lose,
            "difference": ratio(win - lose, len(entries)), "low95": low, "high95": high, "scenes_plus": up,
            "scenes_minus": down, "sign_p": min(1.0, tail * 2 / 2 ** (up + down)) if up + down else 1.0}


def slope(entries, resample):
    """Least-squares slope of (M4 - M3) on |h - 0.55| in units of 0.1 m, with its interval."""
    per = {}
    for e in entries:
        x = round(abs(e["h"] - 0.55), 6) * 10
        y = hit(e, "M4", LAST) - hit(e, "M3", LAST)
        s = per.setdefault(e["scene"], [0, 0., 0., 0., 0.])
        for k, v in enumerate((1, x, y, x * x, x * y)):
            s[k] += v
    order = [per[name] for name in sorted(per)]

    def line(chosen):
        n = sx = sy = sxx = sxy = 0.
        for s in chosen:
            n, sx, sy, sxx, sxy = n + s[0], sx + s[1], sy + s[2], sxx + s[3], sxy + s[4]
        below = n * sxx - sx * sx
        return None if abs(below) <= 1e-9 else (n * sxy - sx * sy) / below

    low = high = None
    if len(order) > 1:
        found = [v for v in (line([order[k] for k in draw]) for draw in resample(len(order))) if v is not None]
        found.sort()
        low, high = quantile(found, .025), quantile(found, .975)
    return line(order), low, high


def count(scenes, rows, region=(0.305, 0.68)):
    """{"table|row name|column": number} for every number of the tables."""
    pairs, out, resample = collect(scenes, rows), {}, Resampler()

    def put(table, name, **numbers):
        for column, value in numbers.items():
            out["|".join([table, *map(str, name), column])] = value

    strata = sorted({s["stratum"] for s in scenes})
    good = [e for e in pairs if e["use"]]
    groups = {"all": good}
    for s in strata:
        groups["stratum:" + s] = [e for e in good if e["stratum"] == s]
    for t in THIRD.values():
        groups["third:" + t] = [e for e in good if e["third"] == t]

    # flow
    places = [("all", None, None)] + [("stratum:" + s, s, None) for s in strata]
    places += [("third:" + t, None, t) for t in THIRD.values()] + [(s + "/" + t, s, t) for s in strata
                                                                  for t in THIRD.values()]
    for label, s, t in places:
        c = dict.fromkeys(["drawn", "not_started", "incomplete", "invalid_start", "evaluated", "witnessed_constructive",
                           "witnessed_unguided", "witnessed_M1", "witnessed_M2", "W_off", "W", "only_M3_or_M4",
                           "unresolved", "audited", "audit_found_plan", "crashed_jobs", "wall_stops"], 0)
        seen = set()
        for e in pairs:
            if (s is not None and e["stratum"] != s) or (t is not None and e["third"] != t):
                continue
            seen.add(e["scene"])
            c["drawn"] += 1
            c["crashed_jobs"] += e["crash"]
            c["wall_stops"] += e["wall"]
            if e["bad_start"]:
                c["invalid_start"] += 1
            elif e["ran"] == 0:
                c["not_started"] += 1
            elif e["ran"] < 4:
                c["incomplete"] += 1
            else:
                c["evaluated"] += 1
                c["witnessed_constructive"] += e["constructive"]
                c["witnessed_unguided"] += e["unguided"]
                c["witnessed_M1"] += len(e["m"]["M1"]) > 0
                c["witnessed_M2"] += len(e["m"]["M2"]) > 0
                c["W_off"] += "W_off" in e["sets"]
                c["W"] += "W" in e["sets"]
                if "W" not in e["sets"]:
                    if e["m"]["M3"] or e["m"]["M4"]:
                        c["only_M3_or_M4"] += 1
                    else:
                        c["unresolved"] += 1
                if e["audit"] is not None:
                    c["audited"] += 1
                    c["audit_found_plan"] += e["audit"]
        put("flow", [label], scenes=len(seen), **c)

    for name in ("all", "W", "W_off"):
        chosen = {g: [e for e in members if name in e["sets"]] for g, members in groups.items()}
        whole = chosen["all"]
        n = len(whole)
        for g, members in chosen.items():
            for m in WHICH:
                for t in TIMES:
                    k = 0
                    for e in members:
                        k += hit(e, m, t)
                    put("rates", [name, g, m, t], k=k, n=len(members), rate=ratio(k, len(members)))
            for old in AGAINST:
                put("contrasts", [name, g, "M4-" + old, LAST, "charged"],
                    **compare_two(members, "M4", old, LAST, 0, resample))
        for old in AGAINST:
            for t in TIMES:
                for net, clock in ((0, "charged"), (1, "net")):
                    if t != LAST or net:
                        put("contrasts", [name, "all", "M4-" + old, t, clock],
                            **compare_two(whole, "M4", old, t, net, resample))
        for m in WHICH:
            for t in TIMES:
                put("net_rates", [name, m, t], n=n, k=sum([hit(e, m, t, 1) for e in whole]))
            for t in list(range(0, 94, 2)) + [LAST]:
                put("cumulative", [name, m, t], n=n, k=sum([hit(e, m, t) for e in whole]))
            histogram, first = [0, 0, 0, 0], []
            for e in whole:
                got = pick(e, m)
                if got is not None:
                    histogram[got[0]] += 1
                    first.append(min(p[0] for p in e["m"][m]))
            running = 0
            for k in range(4):
                running += histogram[k]
                put("relocations", [name, m, k], k=running, n=n, share=ratio(running, n))
            put("times", [name, m], n=n, solved=len(first), median_s=half(first), mean_s=ratio(sum(first), len(first)),
                restricted_mean_s=ratio(sum(first) + LAST * (n - len(first)), n))
        # bins of the operating region, in tenths of a millimetre
        low, high = round(region[0] * 10000), round(region[1] * 10000)
        for k in range(5):
            members = []
            for e in whole:
                x = 5 * (round(e["h"] * 10000) - low)
                if (k == 0 or x >= k * (high - low)) and (k == 4 or x < (k + 1) * (high - low)):
                    members.append(e)
            for m in WHICH:
                put("height_bins", [name, k, m], from_m=round((low + k * (high - low) / 5) / 10000, 5),
                    to_m=round((low + (k + 1) * (high - low) / 5) / 10000, 5), n=len(members),
                    k=sum([hit(e, m, LAST) for e in members]))
        # other weights
        for old in AGAINST:
            total, scene, third = 0, {}, {}
            for e in whole:
                d = hit(e, "M4", LAST) - hit(e, old, LAST)
                total += d
                scene.setdefault(e["scene"], []).append(d)
                third.setdefault(e["third"], []).append(d)
            put("sensitivity", [name, "M4-" + old], n=n, pair_equal=ratio(total, n),
                scene_equal=ratio(sum(sum(v) / len(v) for v in scene.values()), len(scene)),
                third_equal=ratio(sum(sum(v) / len(v) for v in third.values()), len(third)))
        if name != "W_off":
            for a, b in ((0, .05), (.05, .10), (.10, .15), (.15, 1.)):
                win = lose = size = 0
                for e in whole:
                    if a <= round(abs(e["h"] - 0.55), 6) < b:
                        size += 1
                        d = hit(e, "M4", LAST) - hit(e, "M3", LAST)
                        win += d > 0
                        lose += d < 0
                put("height_relation", [name, f"{a:.2f}-{b:.2f} m"], n=size, wins=win, losses=lose,
                    value=ratio(win - lose, size), low95=None, high95=None)
            s, lo, hi = slope(whole, resample) if whole else (None, None, None)
            put("height_relation", [name, "slope per 0.1 m"], n=n, value=s, low95=lo, high95=hi,
                wins=sum(1 for e in whole if hit(e, "M4", LAST) > hit(e, "M3", LAST)),
                losses=sum(1 for e in whole if hit(e, "M4", LAST) < hit(e, "M3", LAST)))

    # pairs solved by both
    for old in AGAINST:
        moves, motion, first = [], [], []
        for e in good:
            a, b = pick(e, "M4"), pick(e, old)
            if a and b:
                moves.append(a[0] - b[0])
                motion.append(a[1] - b[1])
                first.append(min(p[0] for p in e["m"]["M4"]) - min(p[0] for p in e["m"][old]))
        put("joint", ["M4-" + old], n=len(moves), of=len(good), fewer_relocations=len([v for v in moves if v < 0]),
            equal_relocations=moves.count(0), more_relocations=len([v for v in moves if v > 0]),
            mean_relocations=ratio(sum(moves), len(moves)), median_execution_s=half(motion),
            mean_execution_s=ratio(sum(motion), len(motion)), median_first_solution_s=half(first))

    # furthest stage of unsolved solves
    for m in WHICH:
        seen = {}
        for e in good:
            if not hit(e, m, LAST):
                why = e["raw"][m].get("failure")
                step = "none"
                if why and why.get("object"):
                    step = "target" if why["object"] == "t0" else "relocation"
                stage = "confirmed late" if e["m"][m] else why["stage"] if why else e["raw"][m]["stop_reason"]
                seen[stage, step] = seen.get((stage, step), 0) + 1
        for key, number in seen.items():
            put("failures", [m, *key], count=number, unsolved=sum(seen.values()))

    # what M4 changed on the pairs the baseline missed
    for old in ("M1", "M2"):
        names = ["same sequence", "other destination or order", "subset", "other or additional object"]
        tally, banked = [0] * 4, [0] * 4
        for e in good:
            if hit(e, "M4", LAST) and not hit(e, old, LAST):
                new, bank = pick(e, "M4")[2], e["raw"]["M4"]["bank_sequences"]
                was, now = sorted(o for o, _ in bank[0]), sorted(o for o, _ in new)
                k = 0 if new == bank[0] else 1 if now == was else 2 if all(o in was for o in now) else 3
                tally[k] += 1
                banked[k] += any(new == b for b in bank)
        for k in range(4):
            put("rescues", [old, names[k]], count=tally[k], in_bank=banked[k], rescued=sum(tally))

    # scenes with a plan at two or three heights
    heights = {}
    for e in good:
        if "W" in e["sets"]:
            heights.setdefault(e["scene"], []).append(e)
    for k in (2, 3):
        got, scenes_k, size = dict.fromkeys(WHICH, 0), 0, 0
        for members in heights.values():
            if len(members) == k:
                scenes_k, size = scenes_k + 1, size + k
                for e in members:
                    for m in WHICH:
                        got[m] += hit(e, m, LAST)
        put("repeated_scenes", [k], scenes=scenes_k, n=size, **{"solved_" + m: got[m] for m in WHICH},
            **{"M4-M3": ratio(got["M4"] - got["M3"], size)})

    # M3 and M4 at the nominal height
    checked = together = differ = 0
    for e in pairs:
        if e["h"] == 0.55 and "M3" in e["raw"] and "M4" in e["raw"]:
            checked += 1
            wrong = False
            for a, b in zip(e["raw"]["M3"].get("candidates", []), e["raw"]["M4"].get("candidates", [])):
                together += 1
                wrong = wrong or a["sequence"] != b["sequence"]
            differ += wrong
    put("nominal_check", [], pairs=checked, compared_sequences=together, pairs_that_differ=differ)
    return out


def compare(tables, recounted):
    """[(name, value in the tables, recounted value)] of everything that differs or is missing."""
    flat, wrong = flatten(tables), []
    for key in sorted(set(flat) | set(recounted)):
        a, b = flat.get(key, "missing"), recounted.get(key, "missing")
        numbers = all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (a, b))
        if not (abs(a - b) <= 1e-9 * max(1, abs(a), abs(b)) if numbers else a is None and b is None):
            wrong.append((key, a, b))
    return wrong


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scenes", required=True)
    ap.add_argument("--rows", nargs="+", required=True)
    ap.add_argument("--tables", required=True)
    args = ap.parse_args(argv)
    region, manifest = (0.305, 0.68), os.path.join(args.scenes, "MANIFEST.json")
    if os.path.exists(manifest):
        with open(manifest) as handle:
            region = json.load(handle).get("region_m", region)
    rows = []
    for path in args.rows:
        rows += lines(path)
    mine = count(lines(os.path.join(args.scenes, "scenes.jsonl")), rows, region)
    with open(args.tables) as handle:
        wrong = compare(json.load(handle), mine)
    for key, a, b in wrong:
        print(f"DIFFERS {key}: tables {a}, recount {b}")
    print(f"{len(mine)} numbers recounted, {len(wrong)} differ")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
