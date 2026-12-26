"""Fresh scenes from the unchanged upstream generator with new seeds. Private outputs.

    python -m vheight.hp.generate reproduce --known LEDGER --roots DIR --per-class 1 --out OUT
        rebuild known scenes from their recorded seeds and compare them exactly (also the timing run)
    python -m vheight.hp.generate make --plan 0:8,1:6,2:8,NONE:6 --name N --manifest M --out OUT
        --known LEDGER --budget-s S
        stratum ``upstream``: requests in a pre-drawn random order
    python -m vheight.hp.generate random --count 24 --name N --manifest M --out OUT
        stratum ``random``: layouts drawn without any look at feasibility
    python -m vheight.hp.generate heldout --count 8 --scenes S --panel P --roots DIR --manifest M --out OUT
        stratum ``heldout_k3``: existing scenes that the earlier panel did not use
    python -m vheight.hp.generate public --out OUT --code V34_CODE
        input of the frozen decision model
    python -m vheight.hp.generate freeze --out OUT --pred P --stored-decisions D --stored-pred P --frozen DIR
        decisions, six-plan banks, three heights per scene and the manifest

Upstream construction runs at the nominal height with the source planner. The teacher's labelling is
skipped, so a fresh scene carries no verified K. Repeated inverse-kinematics and structure queries are
memoised on their exact inputs (``memo``), which changes no result: ``reproduce`` checks this.
Nothing here plans, solves or previews a scene at an evaluation height.
"""

import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import random
import signal
import time

import numpy as np

DENSE = "NONE"
DENSE_TRIES = 4           # run_shelf66_none.CERT_TRIES
WALL_S = 4200             # run_shelf66_full.TEACH_WALL_S
SALT = "rimor-hp-v1"
# Fields of an evaluation root. Labels, verified K and audits stay behind.
KEPT = ("ids", "domain", "spec", "objects", "initial_cells", "target_src", "goal", "geometry", "source_files",
        "roles", "parking", "alt_parking", "intended_blockers", "greedy_blockers", "requested_class", "stratum")


def read_jsonl(path):
    path = Path(path)
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []


# -------------------------------------------------------------------------------- exact memoisation


@contextmanager
def memo():
    """Cache ``ik``, ``_static_hits`` and ``_finger_q`` of the source environment by their exact inputs.

    ``ik`` depends on the arm model, the pose and the start only; ``_static_hits`` on the arm, the
    shelf with its arm ceiling, and the configuration (its fingers stay at the compiled default).
    Misses of ``ik`` use ``hv.geometry.ik_variant``, which is bit-identical to the source.
    """
    from ..hv.geometry import check_pinned, ik_variant
    from ..scene_adapter import S
    check_pinned(("ik", "_static_hits", "_build_static_ck"))
    env = S.XArm7TableEnv
    source_ik, source_hits, source_fingers = env.ik, env._static_hits, env._finger_q
    solved, hits, stats = {}, {}, Counter()

    def ik(self, p, R, q0, iters=100, tol=1e-4):
        key = (np.asarray(p, float).tobytes(), np.asarray(R, float).tobytes(),
               np.asarray(q0, float).tobytes(), iters, tol)
        stats["ik"] += 1
        if key not in solved:
            stats["ik_solved"] += 1
            solved[key] = ik_variant(self, p, R, q0, iters, tol)
        return solved[key].copy()

    def static_hits(self, q):
        checker = self.static_ck
        if not hasattr(checker, "memo_key"):
            m = checker.m
            checker.memo_key = m.geom_pos.tobytes() + m.geom_size.tobytes()
        key = hash(checker.memo_key), np.asarray(q, float).tobytes()
        stats["static"] += 1
        if key not in hits:
            stats["static_solved"] += 1
            hits[key] = source_hits(self, q)
        return list(hits[key])

    def finger_q(self, width):                 # calibrated per environment, so cached per environment
        cache = vars(self).setdefault("_finger_memo", {})
        key = id(self._grip_cal[0]), float(width)
        if key not in cache:
            cache[key] = source_fingers(self, width)
        return cache[key].copy()

    env.ik, env._static_hits, env._finger_q = ik, static_hits, finger_q
    try:
        yield stats
    finally:
        env.ik, env._static_hits, env._finger_q = source_ik, source_hits, source_fingers


# ------------------------------------------------------------------------------------ construction


def modules():
    from ..source import teacher
    teacher()
    import run_shelf66_full as F
    return F, *F._modules()


def construct(kind, spec, seed, root_id):
    """(construction, trim record or None) by the upstream route of this class."""
    F, _, A, P = modules()
    if kind != DENSE:
        return P.construct(spec, seed, root_id), None
    import run_shelf66_none as N
    import trim_none66_v3 as T
    A.POOL_CAP = P.POOL_CAP
    dense = N.construct(spec, seed, root_id, A, P)
    # What trimmed_scene reads of a stored dense root; the certificate is the construction's own.
    record = {"ids": {"root_id": root_id, "construction_seed": seed}, "objects": dense["objs"],
              "initial_cells": dense["cells"], "target_src": dense["src"], "goal": dense["goal"],
              "roles": dense["roles"], "parking": dense["parking"], "alt_parking": dense["alt_parking"],
              "intended_blockers": dense["intended"], "mechanism_pools": dense["pools"],
              "empty_table_T_solve": dense["empty_solve"], "greedy_blockers": dense["greedy"],
              "construction": dense["construction"],
              "none_audit": {"certificate": dense["construction"]["certificate"]}}
    return T.trimmed_scene(json.loads(json.dumps(record)))


def attempt(kind, spec, seed, root_id, limit_s=WALL_S):
    """(construction or None, trim, ledger fields). A rejection keeps its reason and cost."""
    F, _, A, _ = modules()
    began, stats, scene, trim = time.process_time(), Counter(), None, None
    signal.signal(signal.SIGALRM, F.R._alarm)
    signal.alarm(max(1, int(min(limit_s, WALL_S))))
    try:
        with memo() as stats:
            scene, trim = construct(kind, spec, seed, root_id)
        entry = {"accepted": True, "reason": None}
    except (A.Reject, F.R.WallCap) as error:
        entry = {"accepted": False, "reason": f"{type(error).__name__}:{str(error)[:300]}"}
    finally:
        signal.alarm(0)
    return scene, trim, {**entry, "cpu_s": time.process_time() - began, "memo": dict(stats)}


def specs_for(kind, known, made, name, slot):
    """The upstream choice of the other factors for one requested class (run_3dt_plus.plan)."""
    F, *_ = modules()
    bc = F.bc
    K = 0 if kind == DENSE else int(kind)
    allowed = [s for s in bc.SPECS if s["K"] == K and s["start_pose"] == "home"
               and (kind != DENSE or s["distractors"] == F.NONE_DISTRACTORS)
               and (K < 3 or s["displacement"] != "short")]
    if K >= 3:                                  # start area and length drawn by their yield so far
        rng = np.random.default_rng(int(bc.sha([name, kind, slot])[:8], 16))
        past = [e for e in known if e["spec"]["K"] == K and "retaught_from" not in e]
        combos = sorted({(s["source"], s["displacement"]) for s in allowed})
        tried = Counter((e["spec"]["source"], e["spec"]["displacement"]) for e in past)
        hits = Counter((e["spec"]["source"], e["spec"]["displacement"]) for e in past
                       if e.get("accepted") and e.get("observed") == str(K))
        weight = np.array([(hits[c] + 0.5) / (tried[c] + 2) for c in combos])
        chosen = combos[rng.choice(len(combos), p=weight / weight.sum())]
        allowed = [s for s in allowed if (s["source"], s["displacement"]) == chosen]
    ledger = [{"accepted": True, "spec": e["spec"], "verified_K": K} for e in made if e["kind"] == kind]
    return bc.plan_wave(ledger, 1, slot, f"{name}-{kind}", allowed)[0]


def root_record(kind, spec, ids, scene, trim):
    """Upstream root JSON without labels: nothing was verified for this scene."""
    _, _, A, P = modules()
    untaught = {"verified_K": None, "labels": None, "teacher_calls": None, "teacher_wall_s": None}
    record = {**P.record(spec, ids, scene, untaught, None), "observed": None, "teacher": "skipped",
              "requested_class": kind}
    if trim:
        record["trim"] = trim
    return json.loads(json.dumps(record, default=A.bc._jd))


def refusal(record, taken):
    """Why a finished layout cannot be used, or None."""
    from ..p3.inventory import cell_key, compatibility
    if compatibility(record):
        return "INCOMPATIBLE:" + ",".join(compatibility(record))
    return "KNOWN_LAYOUT" if cell_key(record) in taken else None


def salted(*parts):
    return sha256("|".join([SALT, *map(str, parts)]).encode()).hexdigest()


def ledger_rows(out):
    return [e for path in sorted(Path(out).glob("ledger_*.jsonl")) for e in read_jsonl(path)]


def store(out, name, entry, record, manifest):
    """Accept or reject a finished layout, write its root and its ledger line."""
    from ..p3.inventory import cell_key, scene_hash
    out = Path(out)
    (out / "roots").mkdir(parents=True, exist_ok=True)
    if record is not None:
        taken = manifest | {e["cell_key"] for e in ledger_rows(out) if e["accepted"]}
        entry.update(cell_key=cell_key(record), scene_hash=scene_hash(record), n_objects=len(record["objects"]) - 1)
        reason = refusal(record, taken)
        if reason:
            entry.update(accepted=False, reason=reason)
        else:
            record = {k: record[k] for k in KEPT if k in record}
            (out / "roots" / (entry["root_id"] + ".json")).write_text(json.dumps(record, sort_keys=True))
    with (out / f"ledger_{name}.jsonl").open("a") as handle:
        handle.write(json.dumps(entry, sort_keys=True) + "\n")
    print(entry["kind"], entry["slot"], entry["accepted"], entry["reason"], f"{entry['cpu_s']:.0f} s", flush=True)


def request_order(plan, name):
    """All requested scenes in one random order, so that a budget stop does not favour cheap classes."""
    requests = [kind for kind, count in plan for _ in range(count)]
    random.Random(salted("requests", name)).shuffle(requests)
    return requests


def make(plan, name, manifest, known, out, budget_s, max_tries=6):
    """Stratum ``upstream``. One request after the other, each until it is accepted. Resumable."""
    F, D, A, _ = modules()
    G = A.env()
    for index, kind in enumerate(request_order(plan, name)):
        while True:
            mine = [e for e in ledger_rows(out) if e["name"] == name]
            tried = [e for e in mine if e["request"] == index]
            if any(e["accepted"] for e in tried) or len(tried) >= max_tries:
                break
            left = budget_s - sum(e["cpu_s"] for e in mine)
            if left < 5:
                print("budget reached at request", index, flush=True)
                return
            slot = 100 * index + len(tried)               # seeds depend on (name, wave, slot)
            spec = specs_for(kind, known, [e for e in mine if e["accepted"]], name, slot)
            ids = F.bc.ids(D.DOMAIN, name, index, slot, spec, G["config_hash"], A.TEACHER_VERSION, G["protocol"])
            scene, trim, entry = attempt(kind, spec, ids["construction_seed"], ids["root_id"], left)
            record = scene and {**root_record(kind, spec, ids, scene, trim), "stratum": "upstream"}
            store(out, name, {"name": name, "stratum": "upstream", "kind": kind, "request": index, "slot": slot,
                              "spec": spec, "root_id": ids["root_id"],
                              "construction_seed": ids["construction_seed"], **entry}, record, manifest)


def random_layout(seed, A, others=(3, 8)):
    """Objects, cells and goal without any look at feasibility. Ranges of the upstream generator.

    ``others``: smallest and largest number of objects besides the target, both included."""
    rng = np.random.default_rng(seed)
    rows, columns = A.GRID["R"], A.GRID["C"]
    source, length = (str(rng.choice(["near", "mid", "far"])), str(rng.choice(["short", "medium", "long"])))
    lo, hi = A.DISP[length]
    while True:
        start = (int(rng.choice(A.ROWS[source])), int(rng.integers(1, columns - 1)))
        goals = [(r, c) for r in range(1, rows) for c in range(columns) if lo <= A.cheb((r, c), start) <= hi]
        if goals:
            break
    goal = goals[int(rng.integers(len(goals)))]
    objects = [{"id": "t0", "shape": "cylinder", "size": float(rng.uniform(0.016, 0.020)),
                "height": float(rng.uniform(0.12, 0.16)), "color": "green"}]
    for j in range(int(rng.integers(others[0], others[1] + 1))):
        round_ = bool(rng.integers(2))
        objects.append({"id": f"o{j:02d}", "shape": "cylinder" if round_ else "box",
                        "size": float(rng.uniform(0.013, 0.018) if round_ else rng.uniform(0.012, 0.016)),
                        "height": float(rng.uniform(0.12, 0.18)), "color": A.COLORS[j % len(A.COLORS)]})
    free = [(r, c) for r in range(rows) for c in range(columns) if (r, c) not in (start, goal)]
    chosen = rng.choice(len(free), len(objects) - 1, replace=False)
    cells = {"t0": list(start), **{o["id"]: list(free[k]) for o, k in zip(objects[1:], chosen)}}
    return objects, cells, list(goal), {"source": source, "displacement": length}


def make_random(count, name, manifest, out, others=(3, 8), stratum="random"):
    """Stratum ``random``, or ``dense`` with more objects. Rejects only repeated layouts and invalid starts at
    the nominal height."""
    from ..hv.bank import query_view
    from .motion import Motion
    _, D, A, _ = modules()
    G = A.env()
    while True:
        mine = [e for e in ledger_rows(out) if e["name"] == name]
        if sum(e["accepted"] for e in mine) >= count:
            return
        began, slot = time.process_time(), len(mine)
        seed = int(salted("random", name, slot)[:8], 16)
        objects, cells, goal, spec = random_layout(seed, A, others)
        root_id = f"hp-{name}-s{slot:03d}"
        record = {"ids": {"root_id": root_id, "construction_seed": seed, "config_hash": G["config_hash"],
                          "robot_protocol": G["protocol"], "generator_version": SALT + "-random-1"},
                  "domain": D.DOMAIN, "spec": spec, "objects": objects, "initial_cells": cells,
                  "target_src": cells["t0"], "goal": goal, "geometry": G["geometry"],
                  "source_files": G["source_files"], "requested_class": None, "stratum": stratum}
        record = json.loads(json.dumps(record))
        start = Motion(query_view(record), 0.55).start
        valid = start["outcome"] == "VERIFIED"
        store(out, name, {"name": name, "stratum": stratum, "kind": stratum, "slot": slot, "spec": spec,
                          "root_id": root_id, "construction_seed": seed, "accepted": valid,
                          "reason": None if valid else "INVALID_START",
                          "cpu_s": time.process_time() - began}, record if valid else None, manifest)


def pick_heldout(scenes, panel, manifest_rows, count):
    """Existing K = 3 scenes of tier A1 outside the panel and the V3.4 training layouts, by salted hash."""
    flags = {m["scene_hash"]: m for m in manifest_rows}
    used = {p["scene_hash"] for p in panel}
    used_cells = {p["cell_key"] for p in panel}
    rows = [s for s in scenes if s["tier"].startswith("A1") and str(s["K"]) == "3" and s["scene_hash"] not in used
            and flags[s["scene_hash"]]["leak_cell_in_v34_train"] is False
            and flags[s["scene_hash"]]["cell_key"] not in used_cells]
    chosen, cells = [], set()
    for row in sorted(rows, key=lambda s: sha256(f"{SALT}|heldout_k3|{s['scene_hash']}".encode()).hexdigest()):
        key = flags[row["scene_hash"]]["cell_key"]
        if key not in cells and len(chosen) < count:
            cells.add(key)
            chosen.append(row)
    if len(chosen) < count:
        raise ValueError(f"Only {len(chosen)} held-out scenes qualify")
    return chosen, len(rows)


def copy_heldout(chosen, roots, out, name="heldout"):
    for slot, row in enumerate(chosen):
        path = Path(roots) / (row["root_id"] + ".json")
        text = path.read_bytes()
        if sha256(text).hexdigest() != row["root_sha256"]:
            raise ValueError("Root SHA-256 differs from the index")
        record = {**json.loads(text), "requested_class": "3", "stratum": "heldout_k3"}
        store(out, name, {"name": name, "stratum": "heldout_k3", "kind": "heldout_k3", "slot": slot, "accepted": True,
                          "reason": None, "root_id": row["root_id"], "cpu_s": 0.0}, record, set())


# ------------------------------------------------------------------------------------ freezing


def draw_heights(scene, region):
    """One uniform real height per third of the region, from the scene hash, to 0.1 mm."""
    rng, (lo, hi) = random.Random(salted("heights", scene)), region
    return [round(lo + (hi - lo) * (k + rng.random()) / 3, 4) for k in range(3)]


def plan_bank(root, sequence, proposals):
    """``hv.bank.build``; from the direct plan when the model proposes no relocation."""
    from ..hv import bank
    from ..hv.config import plan_hash
    if sequence:
        return bank.build(root, sequence, proposals)
    view = bank.query_view(root)
    root_id = view["ids"]["root_id"]
    found = {k: v for part in bank.neighbourhood(view, [], proposals).values() for k, v in part.items()}
    ranked = sorted(found.items(), key=lambda i: (i[1]["destination_source"] == "fallback", bank.choice_hash(root_id, i[0])))
    chosen = [("original", "[]", {"sequence": [], "destination_source": "original", "edit": None})]
    chosen += [("fill:longer", key, record) for key, record in ranked[:bank.MAX_PLANS - 1]]
    return {"root_id": root_id, "unavailable": [], "n_candidates": {"longer": len(found)}, "plans": [
        {"slot": slot, "category": category, "plan_hash": plan_hash(record["sequence"]),
         "n_moves": len(record["sequence"]), "choice_hash": bank.choice_hash(root_id, key), **record,
         "legality": bank.trace(view, record["sequence"])} for slot, (category, key, record) in enumerate(chosen)]}


def freeze(out, predictions, stored_decisions, stored_predictions, frozen):
    """Write decisions, banks, heights and the manifest. Refuses to overwrite a frozen set."""
    from ..hv import bank
    from ..p2.protocol import decode_rimor
    from .heights import REGION
    out, frozen = Path(out), Path(frozen)
    (frozen / "roots").mkdir(parents=True)                       # fails if it exists
    new = {p["root_id"]: p for p in predictions}
    old = {p["root_id"]: p for p in stored_predictions}
    stored = {d["root_id"]: d for d in stored_decisions}
    accepted = sorted((e for e in ledger_rows(out) if e["accepted"]), key=lambda e: (e["stratum"], e["root_id"]))
    if len({e["cell_key"] for e in accepted}) != len(accepted):
        raise ValueError("Two evaluation scenes share a layout")
    scenes, decisions, banks = [], [], []
    for e in accepted:
        text = (out / "roots" / (e["root_id"] + ".json")).read_text()
        root, held = json.loads(text), e["stratum"] == "heldout_k3"
        prediction = (old if held else new)[e["root_id"]]
        moves = [[m["object_index"], m["destination_cell"]] for m in prediction["moves"]]
        if held and (stored[e["root_id"]]["decision"], stored[e["root_id"]]["seq"]) != (prediction["decision"], moves):
            raise ValueError("Stored decision and stored prediction differ")
        sequence = decode_rimor(root, moves)
        (frozen / "roots" / (e["root_id"] + ".json")).write_text(text)
        decisions.append({"root_id": e["root_id"], "scene_hash": e["scene_hash"], "decision": prediction["decision"],
                          "sequence": sequence, "proposals": bank.decode_proposals(root, prediction),
                          "source": "stored" if held else "new"})
        banks.append({"scene_hash": e["scene_hash"], "decision": prediction["decision"],
                      "abstained": prediction["decision"] == "ABSTAIN",
                      **plan_bank(root, sequence, decisions[-1]["proposals"])})
        scenes.append({"root_id": e["root_id"], "scene_hash": e["scene_hash"], "cell_key": e["cell_key"],
                       "stratum": e["stratum"], "requested_class": root["requested_class"],
                       "n_objects": e["n_objects"], "root_sha256": sha256(text.encode()).hexdigest(),
                       "heights": draw_heights(e["scene_hash"], REGION)})
    files = {"scenes.jsonl": scenes, "decisions.jsonl": decisions, "bank.jsonl": banks}
    for name, rows in files.items():
        (frozen / name).write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
    manifest = {"protocol": SALT, "region_m": list(REGION), "scenes": len(scenes),
                "pairs": sum(len(s["heights"]) for s in scenes),
                "strata": dict(Counter(s["stratum"] for s in scenes)),
                "decisions": {f"{s['stratum']}:{d['decision']}": 0 for s, d in zip(scenes, decisions)},
                "sha256": {name: sha256((frozen / name).read_bytes()).hexdigest() for name in files}}
    for s, d in zip(scenes, decisions):
        manifest["decisions"][f"{s['stratum']}:{d['decision']}"] += 1
    (frozen / "MANIFEST.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    for path in frozen.rglob("*.json*"):
        path.chmod(0o440)
    return manifest


# ------------------------------------------------------------------------------------ known scenes


def same_scene(record, root):
    keys = ("objects", "initial_cells", "goal", "parking", "alt_parking", "intended_blockers")
    return [k for k in keys if record[k] != root[k]]


def reproduce(ledger, roots, per_class, out):
    """Rebuild known scenes of the current generator version that were not retaught or repacked."""
    F, *_ = modules()
    groups = defaultdict(list)
    for e in ledger:
        if e.get("accepted") and "retaught_from" not in e and e["gen"] == F.GEN and \
                e.get("gen_none") in (None, "DENSE_NONE_V2+CERT66_V4+TRIM_V3"):
            groups[DENSE if e.get("gen_none") else str(e["spec"]["K"])].append(e)
    for kind in sorted(groups):
        order = sorted(groups[kind], key=lambda e: F.bc.sha(["hp-reproduce", e["root_id"]]))
        for e in order[:per_class]:
            root = json.loads((Path(roots) / (e["root_id"] + ".json")).read_text())
            built_as = root["trim"]["from_root"] if kind == DENSE else e["root_id"]
            scene, trim, entry = attempt(kind, e["spec"], e["construction_seed"], built_as)
            record = scene and root_record(kind, e["spec"], root["ids"], scene, trim)
            row = {"kind": kind, "root_id": e["root_id"], **entry, "source_wall_s": e["wall_s"],
                   "differences": same_scene(record, root) if record else None}
            with Path(out).open("a") as handle:
                handle.write(json.dumps(row) + "\n")
            print(kind, "differences", row["differences"], row["reason"], f"{row['cpu_s']:.0f} s CPU,",
                  f"source {e['wall_s']:.0f} s with labelling", row["memo"], flush=True)


def write_public(out, code):
    """Input rows for the frozen decision model, exactly as in the earlier study."""
    from ..p3.decide import load_contracts, public_row
    contracts, rows = load_contracts(code), []
    for e in sorted((e for e in ledger_rows(out) if e["accepted"] and e["stratum"] != "heldout_k3"),
                    key=lambda e: e["root_id"]):
        root = json.loads((Path(out) / "roots" / (e["root_id"] + ".json")).read_text())
        rows.append(public_row(contracts, e["root_id"], root) + "\n")
    (Path(out) / "public.jsonl").write_text("".join(rows))
    return len(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("part", choices=("reproduce", "make", "random", "heldout", "public", "freeze"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--known", nargs="+", help="upstream ledgers")
    for name in ("roots", "plan", "name", "manifest", "code", "scenes", "panel", "pred", "stored-decisions",
                 "stored-pred", "frozen"):
        ap.add_argument("--" + name)
    ap.add_argument("--per-class", type=int, default=1)
    ap.add_argument("--count", type=int)
    ap.add_argument("--budget-s", type=float, default=3600)
    ap.add_argument("--others", type=int, nargs=2, default=(3, 8), help="random: fewest and most objects besides "
                    "the target; the stratum is called ``dense`` from 9 on")
    args = ap.parse_args(argv)
    known = [e for path in args.known or () for e in read_jsonl(path)]
    rows = read_jsonl(args.manifest) if args.manifest else []
    manifest = {m["cell_key"] for m in rows if m["cell_key"]}     # a few old records kept no layout
    if args.part in ("make", "random", "heldout") and len(rows) < 3000:
        raise SystemExit("The manifest of known layouts is missing or incomplete")
    if args.part == "reproduce":
        reproduce(known, args.roots, args.per_class, args.out)
    elif args.part == "make":
        plan = [(k, int(n)) for k, n in (item.split(":") for item in args.plan.split(","))]
        make(plan, args.name, manifest, known, args.out, args.budget_s)
    elif args.part == "random":
        make_random(args.count, args.name, manifest, args.out, args.others, "dense" if args.others[0] > 8 else "random")
    elif args.part == "heldout":
        chosen, eligible = pick_heldout(read_jsonl(args.scenes), read_jsonl(args.panel), rows, args.count)
        print("eligible", eligible)
        copy_heldout(chosen, args.roots, args.out)
    elif args.part == "public":
        print(write_public(args.out, args.code))
    else:
        print(json.dumps(freeze(args.out, read_jsonl(args.pred), read_jsonl(args.stored_decisions),
                                read_jsonl(args.stored_pred), args.frozen), indent=1))


if __name__ == "__main__":
    main()
