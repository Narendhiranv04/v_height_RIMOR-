"""Fresh scenes from the unchanged upstream generator with new seeds. Private outputs.

    python -m vheight.hp.generate reproduce --known LEDGER --roots DIR --per-class 1 --out OUT
        rebuild known scenes from their recorded seeds and compare them exactly (also the timing run)
    python -m vheight.hp.generate make --plan 0:8,1:5,2:10,3:13,NONE:8 --name N --manifest M --out OUT
        --known LEDGER --budget-s S
    python -m vheight.hp.generate public --out OUT --code V34_CODE

Construction runs at the nominal height with the source planner. The teacher's labelling is skipped,
so a fresh scene carries no verified K. Repeated inverse-kinematics and structure queries are
memoised on their exact inputs (``memo``), which changes no result: ``reproduce`` checks this.
"""

import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
import json
from pathlib import Path
import signal
import time

import numpy as np

DENSE = "NONE"
DENSE_TRIES = 4           # run_shelf66_none.CERT_TRIES
WALL_S = 4200             # run_shelf66_full.TEACH_WALL_S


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


def attempt(kind, spec, seed, root_id):
    """(construction or None, trim, ledger fields). A rejection keeps its reason and cost."""
    F, _, A, _ = modules()
    began, stats, scene, trim = time.process_time(), Counter(), None, None
    signal.signal(signal.SIGALRM, F.R._alarm)
    signal.alarm(WALL_S)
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


def make(plan, name, manifest, known, out, budget_s, max_tries=8):
    """Build scenes class by class. Resumable: the ledger decides what is still missing."""
    from ..p3.inventory import cell_key, scene_hash
    F, D, A, _ = modules()
    out, G = Path(out), A.env()
    (out / "roots").mkdir(parents=True, exist_ok=True)
    began, log = time.process_time(), out / f"ledger_{name}.jsonl"
    for kind, wanted in plan:
        while True:
            ledgers = [e for path in out.glob("ledger_*.jsonl") for e in read_jsonl(path)]
            mine = [e for e in ledgers if e["name"] == name and e["kind"] == kind]
            done = sum(e["accepted"] for e in mine)
            if done >= wanted or len(mine) >= max_tries * wanted:
                break
            if time.process_time() - began > budget_s:
                print("budget reached", flush=True)
                return
            slot = len(mine)
            spec = specs_for(kind, known, mine, name, slot)
            wave = 9 if kind == DENSE else int(kind)      # seeds depend on (name, wave, slot)
            ids = F.bc.ids(D.DOMAIN, name, wave, slot, spec, G["config_hash"], A.TEACHER_VERSION, G["protocol"])
            scene, trim, entry = attempt(kind, spec, ids["construction_seed"], ids["root_id"])
            entry = {"name": name, "kind": kind, "slot": slot, "spec": spec, "root_id": ids["root_id"],
                     "construction_seed": ids["construction_seed"], **entry}
            if scene is not None:
                record = root_record(kind, spec, ids, scene, trim)
                taken = manifest | {e["cell_key"] for e in ledgers if e.get("cell_key")}
                entry.update(cell_key=cell_key(record), scene_hash=scene_hash(record),
                             n_objects=len(record["objects"]) - 1)
                reason = refusal(record, taken)
                if reason:
                    entry.update(accepted=False, reason=reason)
                else:
                    (out / "roots" / (ids["root_id"] + ".json")).write_text(json.dumps(record, sort_keys=True))
            with log.open("a") as handle:
                handle.write(json.dumps(entry, sort_keys=True) + "\n")
            print(kind, slot, entry["accepted"], entry["reason"], f"{entry['cpu_s']:.0f} s", flush=True)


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
    for path in sorted((Path(out) / "roots").glob("*.json")):
        root = json.loads(path.read_text())
        rows.append(public_row(contracts, root["ids"]["root_id"], root) + "\n")
    (Path(out) / "public.jsonl").write_text("".join(rows))
    return len(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("part", choices=("reproduce", "make", "public"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--known", nargs="+", help="upstream ledgers")
    ap.add_argument("--roots")
    ap.add_argument("--per-class", type=int, default=1)
    ap.add_argument("--plan", help="class:count,...")
    ap.add_argument("--name")
    ap.add_argument("--manifest")
    ap.add_argument("--budget-s", type=float, default=3600)
    ap.add_argument("--code")
    args = ap.parse_args(argv)
    known = [e for path in args.known or () for e in read_jsonl(path)]
    if args.part == "reproduce":
        reproduce(known, args.roots, args.per_class, args.out)
    elif args.part == "make":
        plan = [(k, int(n)) for k, n in (item.split(":") for item in args.plan.split(","))]
        manifest = {m["cell_key"] for m in read_jsonl(args.manifest)}
        if len(manifest) < 1000:
            raise SystemExit("The manifest of known layouts is missing or incomplete")
        make(plan, args.name, manifest, known, args.out, args.budget_s)
    else:
        print(write_public(args.out, args.code))


if __name__ == "__main__":
    main()
