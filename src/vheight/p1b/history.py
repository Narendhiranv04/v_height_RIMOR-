"""Does it matter how an arrangement was reached? Diagnostics of ``docs/protocols/p1b_history_v1.md``, on opened scenes only.

    python -m vheight.p1b.history pick   --rows ROWS.jsonl --out PAIRS.jsonl
    python -m vheight.p1b.history plan   --pairs PAIRS.jsonl --roots DIR --kinds S0 S1 ... --out DIR     whole runs, with a log
    python -m vheight.p1b.history foci   --pairs PAIRS.jsonl --runs DIR --rows ROWS.jsonl --traces DIR --out FOCI.jsonl
    python -m vheight.p1b.history bench  --foci FOCI.jsonl --roots DIR --out DIR                         same arrangement, other history

Kinds of whole runs: S0 JD8. S1 moved objects get 9 mm of room in the search instead of 3. S2 the executor aims less deep by a constant, so
that objects land near the centre. S2m it puts each object down twice in simulation, the second time corrected by the measured error. S3 the
search is told how far an object stands from the centre once the executor has put it there. S4 after a refusal the last put-down is repeated
with another hand direction, at most twice. H is S4, and only the refused *path* is closed: other orders to the same arrangement get their
turn. The motion margin of 10 mm is the same everywhere.
"""

import argparse
from collections import Counter
from heapq import heappop, heappush
import gzip
from hashlib import sha256
from itertools import permutations
import json
import multiprocessing
import os
from pathlib import Path
import random
import resource
import time

import numpy as np

from ..hp import plan
from ..hp.clock import Clock
from ..hp.motion import Failure
from ..hp.obstruct import PLACED, slack
from ..hp.shadow import CELLS, NUMBER
from ..hp.streams import TARGET
from .anytime import Rerouting
from .audit import chosen, read
from .joint import Grammar, PlacedMotion, State

BUDGET, MOVES, WIDER, DEEP = 93.72, 8, .009, .0037                          # DEEP: median along the approach in ``p1b.audit``, relocated objects
KINDS = ("S0", "S1", "S2", "S2m", "S3", "S4", "H")
ORDERS, REACHED, TRIED, SECONDS = 24, 6, 12, 150.
ALTERNATIVES = 3


# ---------------------------------------------------------------------------------------- variants of the planner


class Splitting(Rerouting):
    """A refusal closes the path that was refused and not the arrangement. Up to three other orders that lead there are tried."""

    def __init__(self, *args):
        super().__init__(*args)
        self._bad, self._last, self._again, self._reopen = set(), {}, Counter(), set()

    def more_starts(self, number):
        super().more_starts(number)
        self._bad, self._last, self._again = set(), {}, Counter()

    def broken(self, path):
        return super().broken(path) or any(path[:k] in self._bad for k in range(1, len(path) + 1))

    def close(self, s, k):
        if k < len(s.path):
            self._bad.add(s.path[:k + 1])
            steps = self.steps_of(s.path)
            self._reopen |= {steps[k][3], tuple(steps[k][2] if n == steps[k][0] else c for n, c in enumerate(steps[k][3]))}
        else:
            self._last.setdefault(s.where, set()).add(s.path)
            self._reopen.add(s.where)

    def finish(self, s):
        return [] if s.path in self._last.get(s.where, ()) else super().finish(s)

    def within(self, root, most, late=False):
        self.off, best, heap, parked, count, self._reopen = None, {}, [], {}, 0, set()

        def expand(s):
            nonlocal count
            self.counters["expanded"] += 1
            done, self.off = len(s.path), [] if late else None
            for put_off, size, share, o, c in [(False, *x) for x in self.successors(s, most - done - 1)] + [(True, *x) for x in self.off or ()]:
                count += 1
                heappush(heap, (put_off, done + 1 + size, size, share, count, s, o, c))

        def reopen():
            for where in self._reopen:
                for item in parked.pop(where, ()):
                    heappush(heap, item)
            self._reopen.clear()

        expand(root)
        while heap:
            self.fields.layer.clock.check()
            item = heappop(heap)
            put_off, _, _, _, _, s, o, c = item
            where, moved, length = tuple(c if k == o else d for k, d in enumerate(s.where)), s.moved | 1 << o, len(s.path) + 1
            if self.broken(s.path) or (*s.path, (o, c)) in self._bad:
                continue
            seen, again = best.setdefault(where, []), False
            if any(len(p) <= length and not m & ~moved and not self.broken(p) for m, p in seen):
                if where not in self._last or self._again[where] >= ALTERNATIVES:
                    self.counters["merged"] += 1
                    parked.setdefault(where, []).append(item)
                    continue
                again = True                                    # the target was refused there: this order may do better
            if put_off and not self.reroute(where, moved, most - length):
                continue
            moves = self.step(s, o, c)
            if not moves:
                self.counters["steps_refused"] += 1
                continue
            child = State(where, moved, (*s.path, (o, c)), (*s.told, self.hint(o, s.where[o], moves)))
            if again:
                self._again[where] += 1
                self.counters["other_orders"] += 1
            else:
                seen.append((moved, child.path))
            if length <= self.limit and (last := self.finish(child)):
                yield from self.propose(child, last)
                reopen()
            if not again and length < most and not self.broken(child.path):
                expand(child)


class Wider(Rerouting):
    def __init__(self, view, fields, *rest):
        fields.slack = slack(fields.start, WIDER)
        super().__init__(view, fields, *rest)


class Told(Rerouting):
    """Reads what the executor measured. A cell on which the object was never put keeps the 3 mm."""

    def next(self):
        f = self.fields
        for (name, cell), far in f.layer.measured.items():
            far = max(far, PLACED)
            if name != TARGET and f.slack[name][cell] != far and cell != f.start[name]:
                f.slack[name][cell] = self.slack[self.bit[name], cell] = far
                f._routes.clear()                                  # answers that rest on the old room
                self._reach.clear()
                self._routed = {}
                self.counters["told"] += 1
        return super().next()


class Aimed(PlacedMotion):
    """Ends the carry of a relocated object beside the centre: by the constant, or by ``aim`` {object: metres}. The target is not
    corrected, that would change the step that is tested. The new end gets the same footprint check."""

    aim = None

    def _route(self, name, cell, grasp, seed, iters):
        route = super()._route(name, cell, grasp, seed, iters)
        a = np.radians(grasp["azimuth_deg"])                      # where the hand comes from
        by = DEEP * np.array([np.cos(a), np.sin(a)]) if self.aim is None else self.aim.get(name, np.zeros(2))
        if name == TARGET or not by.any():
            return route
        end = np.asarray(route[-1], float)[:2] + by
        route = [*route[:-1], end]
        if not self._route_ok(name, grasp, route):
            raise Failure("carry_route", "route", self._route_objects(name, cell, grasp, ""), "no room for the corrected end")
        return route


def recording(base, log):
    class Recording(base):
        """Notes contacts of every execution, and for each object the largest distance from the centre of its cell."""

        def __init__(self, layer):
            super().__init__(layer)
            layer.measured = {}

        def do(self, made):
            record = super().do(made)
            log.append({"what": "do", "object": made["name"], "cell": list(made["goal"]), "ok": record["ok"], "contact_free": record["contact_free"], "status": record["status"],
                        "contacts": record["contacts"], "azimuth": made["azimuth"]})
            if record["ok"] and record["contact_free"]:
                key = made["name"], NUMBER[tuple(made["goal"])]
                far = float(np.linalg.norm(self.env.obj_pos(made["name"])[:2] - self.env.cell_xy(made["goal"])))
                self.layer.measured[key] = max(far, self.layer.measured.get(key, 0.))
            return record
    return Recording


class Measured(plan.Executor):
    """Puts a relocated object down, measures how far off it stands, and does the same once more with this error taken off."""

    def _step(self, state, edge, name, cell):
        layer = self.layer
        layer.aim = {}
        failure = super()._step(state, edge, name, cell)
        if failure or name == TARGET:
            return failure
        first, centre = edge.child, layer.env.cell_xy(cell)
        off = lambda: layer.env.obj_pos(name)[:2] - centre
        self.run.load(first.token)
        before = off()
        if np.linalg.norm(before) < .001:
            return None
        self.run.load(state.token if state.ready is None or first.token[1][len(state.token[1])]["op"] != "ready" else state.ready)
        layer.aim = {name: -before}
        made, _ = layer.plan(name, cell, [first.used], seed=1000 * self.seed + edge.attempts - 1)
        layer.aim = {}
        if made is not None:
            record = self.run.do(made)
            self.counters["executions"] += 1
            if record["ok"] and record["contact_free"] and np.linalg.norm(off()) < np.linalg.norm(before):
                edge.child = plan.State(self.run, edge, first.used)
                self.live.append(edge)
                self.counters["corrected"] = self.counters.get("corrected", 0) + 1
        return None


class Redoing(plan.Executor):
    """After a refusal the last put-down is repeated with another hand direction, at most twice, before the refusal is reported."""

    def _step(self, state, edge, name, cell):
        self.before = state
        return super()._step(state, edge, name, cell)

    def attempt(self, sequence, hints=None):
        report = super().attempt(sequence, hints)
        for _ in range(2):
            state = self.before
            if report["solved"] or report["depth"] == 0 or state.edge is None:
                break
            edge, name = state.edge, sequence[report["depth"] - 1][0]
            grasps, old = self.layer.grasps(name), (edge.child, set(edge.avoid), edge.attempts, edge.needs)
            edge.avoid |= {(i, k) for i, g in grasps.items() if g["azimuth_deg"] == grasps[state.used[0]]["azimuth_deg"] for k in range(200)}
            edge.child = None
            self.counters["put_down_again"] = self.counters.get("put_down_again", 0) + 1
            new = super().attempt(sequence, hints)
            if new["depth"] < report["depth"]:                     # no other direction: everything as before
                edge.child, edge.avoid, edge.attempts, edge.needs = old
                break
            report = new
        return report


def logging(log, base=plan.Executor):
    class Logging(base):
        """Keeps the exact motions of the prefix before every refused step."""

        def _step(self, state, edge, name, cell):
            self.at = state
            return super()._step(state, edge, name, cell)

        def attempt(self, sequence, hints=None):
            report = super().attempt(sequence, hints)
            log.append({"what": "attempt", "sequence": sequence, **report, **({} if report["solved"] else {"prefix": self.at.token[1]})})
            return report
    return Logging


def noting(log):
    class Noting(Rerouting):
        """JD8, and a note of every step that it offers. Tells later whether another order was there and was merged away."""

        def successors(self, s, limit):
            out = super().successors(s, limit)
            log.append({"what": "offered", "round": self.passes, "path": s.path, "where": s.where, "steps": [(o, c) for *_, o, c in out], "put_off": [(o, c) for *_, o, c in self.off or ()]})
            return out
    return Noting


def solve(kind, view, h, seed=0, budget=BUDGET):
    """-> (row, trace, log)."""
    from . import grammar
    log, use = [], grammar.parts("JD")
    use.Execution = recording(use.Execution, log)
    if kind in ("S2", "S2m"):
        use.Planned = Aimed
    search = {"S1": Wider, "S3": Told, "H": Splitting, "S0": noting(log)}.get(kind)
    if search:
        use.Search = lambda view, fields, seed, max_moves, **_: search(view, fields, seed, Grammar(max_moves, True, 0))
    before, plan.Executor = plan.Executor, logging(log, {"S2m": Measured, "S4": Redoing, "H": Redoing}.get(kind, plan.Executor))
    try:
        row = plan.solve(view, h, budget, seed, "M7X", ceiling_relaxed=True, max_moves=MOVES, in_time=True, use=use)
    finally:
        plan.Executor = before
    return {**row, "method": kind}, row.pop("trace"), log


# ------------------------------------------------------------------------------------- one arrangement, many histories


class Without(set):
    """Branches that must not be used. The executor may forget its own entries, not these."""

    def __init__(self, base=()):
        super().__init__(base)
        self.base = set(base)

    def clear(self):
        super().clear()
        self |= self.base


class Bench:
    """One pair. ``layers[0]`` executes the histories, ``layers[r]`` holds the IK starts of repeat r. All start from the same settled scene."""

    def __init__(self, view, h):
        from . import grammar
        self.view, self.h, self.use, self.kept = view, h, grammar.parts("JD"), {}

    def at(self, number):
        if number not in self.kept:
            aimed = isinstance(number, str)
            layer = (Aimed if aimed else self.use.Planned)(self.view, self.h, Clock(None), plan.IK_SEED + (0 if aimed else 1000 * number), True)
            self.use.tune(layer.env)
            layer.smoothing, layer.footprint_first = plan.SMOOTHING, True
            layer.fields = self.use.Fields(self.view, layer)
            run = self.use.Execution(layer)
            self.kept[number] = layer, run, run.save()
        return self.kept[number]

    def executor(self, number, seed=0, kind=plan.Executor):
        layer, run, root = self.at(number)
        run.load(root)
        return kind(self.view, layer, run, seed, more=lambda *_: 0)

    # -- histories

    def again(self, steps):
        """The recorded motions once more. -> (token, largest deviation) or None."""
        from ..hp.execute import deviation
        layer, run, root = self.at(0)
        run.load(root)
        worst = 0.
        for s in steps:
            record = run.ready(np.array(s["q"])) if s["op"] == "ready" else run.do({"name": s["object"], "goal": tuple(s["dest"]), "grasp_id": s["grasp"], "azimuth": s["azimuth"], "level": s["level"], "branch": s["branch"],
                                                                                    "segments": [{**x} for x in s["segments"]]})
            if not (record["ok"] and record["contact_free"]):
                return None
            worst = max(worst, deviation(run.steps[-1]["after"], s["after"]))
        return run.save(), worst

    def walk(self, moves, without={}, how=None):
        """Execute ``moves`` in this order. ``without`` {object: hand direction}, ``how`` "S2" or "S2m". -> (token or None, what failed)."""
        ex = self.executor("aimed" if how else 0, kind=Measured if how == "S2m" else plan.Executor)
        if how:
            ex.layer.aim = None
        state = ex.root
        for name, cell in moves:
            edge = plan.Edge()
            if name in without:
                edge.avoid = Without((i, k) for i, g in ex.layer.grasps(name).items() if g["azimuth_deg"] == without[name] for k in range(200))
            for _ in range(2):
                failure = ex._step(state, edge, name, tuple(cell))
                if not failure:
                    break
            if failure:
                return None, {"object": name, "stage": failure["stage"], "objects": failure["objects"]}
            state = edge.child
        ex.run.load(state.token)
        return ex.run.save(), None

    # -- the next step

    def attempt(self, token, name, cell, repeat):
        """One attempt with the samples of ``repeat``: up to four executions, larger search caps, by the ready posture if needed."""
        ex = self.executor(repeat, repeat)
        ex.run.load(token)
        began, state, edge = time.process_time(), plan.State(ex.run), plan.Edge()
        edge.attempts = 1
        n = dict(ex.counters)
        failure = ex._step(state, edge, name, tuple(cell))
        out = {"repeat": repeat, "done": not failure, "cpu_s": round(time.process_time() - began, 2), "executions": ex.counters["executions"] - n["executions"], "with_contact": ex.counters["executions_with_contact"] - n["executions_with_contact"],
               **({} if not failure else {"stage": failure["stage"], "objects": failure["objects"], "stages": failure["stages"]})}
        return out, None if failure else edge.child.token, ex.run

    def finish(self, repeat, token, rest):
        """After the step: what is left of the refused plan, then the replay of the whole. -> {"valid", "relocations", "trace"} or what failed."""
        ex = self.executor(repeat, repeat)
        ex.run.load(token)
        state = plan.State(ex.run)
        for name, cell in rest:
            edge = plan.Edge()
            for _ in range(2):
                failure = ex._step(state, edge, name, tuple(cell))
                if not failure:
                    break
            if failure:
                return {"valid": False, "object": name, "stage": failure["stage"], "objects": failure["objects"]}
            state = edge.child
        ex.run.load(state.token)
        trace, summary = ex.run.trace(), ex.run.summary()
        check = self.use.replay(self.view, self.h, json.loads(json.dumps(trace, default=native)), max_moves=MOVES)
        return {"valid": bool(check["valid"] and check["class"] == plan.FREE), "relocations": summary["relocations"], "robot_s": summary["duration_s"], "problems": check["problems"], "trace": trace}

    def ready(self, token):
        ex = self.executor(0)
        ex.run.load(token)
        return ex._ready(plan.State(ex.run), 0)

    def facts(self, token, name, cell):
        """Places, arm, gaps, and whether the planner's model has a motion for the next step: with the centres, and with the real distances."""
        layer, run, _ = self.at(0)
        run.load(token)
        env, f = layer.env, layer.fields
        at, stand = {n: env.obj_pos(n)[:2].copy() for n in f.start}, f.standing()
        gaps = [(float(np.linalg.norm(at[a] - at[b]) - f.radius[a] - f.radius[b]), a, b) for a in at for b in at if a < b]
        far = {n: float(np.linalg.norm(at[n] - env.cell_xy(CELLS[c]))) for n, c in stand.items()}
        model = []
        for real in (False, True):
            f.slack = slack(f.start)
            if real:
                for n, c in stand.items():
                    if c != f.start[n]:
                        f.slack[n][c] = far[n]
            f._routes.clear()
            model.append(bool(f.act(name, tuple(cell), {n: c for n, c in stand.items() if n != name})))
        f.slack = slack(f.start)
        f._routes.clear()
        return {"at": {n: [round(1000 * float(v), 3) for v in p] for n, p in at.items()}, "arm": env.q_now().round(5).tolist(), "gap_mm": round(1000 * min(gaps)[0], 2), "gap_of": min(gaps)[1:],
                "gap_next_mm": round(1000 * min(g for g in gaps if name in g[1:])[0], 2), "model_centre": model[0], "model_real": model[1]}


def differences(done, need=.8, most=.2):
    """Pairs (good, bad) of histories. ``done`` {history: [bool, ...]}. Screening: 4 of 5 against 1 of 5. In the end 9 of 10 against 1 of 10."""
    share = {h: sum(d) / len(d) for h, d in done.items() if d}
    return [(a, b) for a in share for b in share if share[a] >= need and share[b] <= most]


def variants(path, used, dice):
    """Orders and hand directions to try, in turn: one other order, one other direction. ``used`` {object: directions so far}."""
    path = tuple((o, tuple(c)) for o, c in path)
    orders = set(permutations(path)) if len(path) <= 4 else {tuple(dice.sample(path, len(path))) for _ in range(ORDERS)}
    orders = [("other order", p, {}) for p in sorted(sorted(orders - {path}), key=lambda _: dice.random())]
    grasps = [("other direction", path, {o: used[o]}) for o, _ in reversed(path) if o in used]
    out = []
    while orders or grasps:
        out += orders[:1] + grasps[:1]
        orders, grasps = orders[1:], grasps[1:]
    return out


def focus(bench, item, repeats=5):
    """All of part 2 for one focus. ``item``: path [[object, cell], ...], next [object, cell], rest: what follows, steps: recorded motions of the prefix."""
    began, (name, cell), path = time.process_time(), item["next"], item["path"]
    spent = lambda: time.process_time() - began
    out, tokens, tried = {**{k: v for k, v in item.items() if k != "steps"}, "histories": [], "excluded": []}, [], 0

    def keep(kind, order, token, **more):
        facts = bench.facts(token, name, cell)
        same = next((h["id"] for h in out["histories"] if h["at"] == facts["at"] and h["arm"] == facts["arm"]), None)
        if same is not None:
            out["excluded"].append({"kind": kind, "order": order, "same_state_as": same})
            return
        out["histories"].append({"id": len(tokens), "kind": kind, "order": order, **more, **facts, "tries": []})
        tokens.append(token)

    def walk(kind, order, without={}, how=None):
        token, failure = bench.walk(order, without, how)
        if token is None:
            out["excluded"].append({"kind": kind, "order": order, **failure})
        else:
            keep(kind, order, token, azimuths=[s["azimuth"] for s in token[1] if s["op"] == "move"])

    found = bench.again(item["steps"])
    if found is None or found[1] > 1e-6:
        out["excluded"].append({"kind": "recorded", "deviation": found and found[1]})
        return {**out, "cpu_s": round(spent(), 1), "why": "recorded prefix not reproduced"}
    used = {s["object"]: s["azimuth"] for s in item["steps"] if s["op"] == "move"}
    keep("recorded", path, found[0], azimuths=list(used.values()))
    for kind, order, without in variants(path, used, random.Random(json.dumps([item["root_id"], item["h"], path]))):
        if len(tokens) >= REACHED or tried >= TRIED or spent() > SECONDS:
            break
        tried += 1
        walk(kind, order, without)
    natural = len(tokens)
    walk("S2", path, how="S2")
    walk("S2m", path, how="S2m")
    out["tried"], out["reached"] = tried, natural

    def ask(h, numbers, posture="as it is", token=None, where="tries"):
        for r in numbers:
            result, last, run = bench.attempt(token or tokens[h], name, cell, r)
            out["histories"][h].setdefault(where, []).append({**result, "posture": posture})
            if last is not None and "complete" not in out["histories"][h] and where == "tries":
                out["histories"][h]["complete"] = bench.finish(r, last, item["rest"])

    done = lambda where="tries", only=None: {h["id"]: [r["done"] for r in h.get(where, ())] for h in out["histories"] if only is None or h["id"] in only}
    mine = range(natural)
    if natural > 1:
        for h in range(len(tokens)):
            ask(h, range(1, repeats + 1))
        ask(0, range(2 * repeats + 1, 3 * repeats + 1), where="twin")          # the same state with other samples: what chance alone does
        seen = differences(done(only=mine))
        for h in sorted({h for pair in seen for h in pair} | (set(range(natural, len(tokens))) if seen else set())):
            ask(h, range(repeats + 1, 2 * repeats + 1))
        out["screened"], out["differ"] = seen, [p for p in differences({h: d for h, d in done(only=mine).items() if len(d) == 2 * repeats}, .9, .1)]
        for h in sorted({h for pair in out["differ"] for h in pair}):           # places or arm posture?
            token = bench.ready(tokens[h])
            if token is not None:
                ask(h, range(1, repeats + 1), "ready", token, "from_ready")
    out["cpu_s"] = round(spent(), 1)
    return out


# ------------------------------------------------------------------------------------- which pairs, which foci


def rank(*parts):
    return sha256(json.dumps(["p1b-history-v1", *parts]).encode()).hexdigest()


def pick(rows, refused=12, ordinary=10):
    """[{"root_id", "h", "group"}] from the rows of JD8, seed 0, by the rules of the protocol. Enriched for difficulty."""
    rows = {(r["root_id"], r["h"]): r for r in rows if r["method"] == "JD8" and r["seed"] == 0}
    no = {k: sum(not c.get("solved") for c in r["candidates"]) for k, r in rows.items()}
    group = {k: "missed" for k, r in rows.items() if chosen(r) is None}
    group |= {k: "refused" for k in sorted((k for k in rows if k not in group and no[k] >= 2), key=lambda k: (-no[k], rank(*k)))[:refused]}
    group |= {k: "matched" for k in rows if k not in group and any(k[0] == q[0] and v != "matched" for q, v in group.items())}
    roots = {k[0] for k in group}
    for k in sorted((k for k, r in rows.items() if k[0] not in roots and not no[k] and chosen(r)[1]["relocations"] >= 2), key=lambda k: rank(*k)):
        if ordinary and k[0] not in roots:
            group[k], ordinary = "ordinary", ordinary - 1
            roots.add(k[0])
    return [{"root_id": k[0], "h": k[1], "group": g} for k, g in sorted(group.items(), key=lambda x: rank(*x[0]))]


def before_last(steps):
    """The recorded steps before the last move."""
    return steps[:max(n for n, s in enumerate(steps) if s["op"] == "move")]


def foci(row, trace, log, spare=None, most=3):
    """Foci of one pair from its logged run. ``spare``: trace of another method's plan, for a pair with nothing else."""
    out, seen = [], set()
    tried = [x for x in log if x["what"] == "attempt"]
    for x in sorted((x for x in tried if not x["solved"] and x["depth"] >= 1), key=lambda x: x["depth"] < 2):
        path, after = x["sequence"][:x["depth"]], x["sequence"][x["depth"]:]
        key = json.dumps([sorted(path), after[:1]])
        if key in seen:
            continue
        seen.add(key)
        out.append({"from": "refused", "path": path, "after": after, "steps": x["prefix"], "refusal": {k: x[k] for k in ("stage", "kinds", "objects", "stages")}})
    if not out:
        for name, t in (("plan", trace), ("plan of another method", spare)):
            if t and not out:
                moves = [[s["object"], s["dest"]] for s in t["steps"] if s["op"] == "move"]
                if len(moves) > 1:
                    out.append({"from": name, "path": moves[:-1], "after": [], "steps": before_last(t["steps"])})
    return out[:most]


def offered(log, path):
    """Did the logged search offer every step of this order, in arrangements that it reached by any order? -> "merged", or where it was not offered."""
    where, steps = None, {}
    for x in log:
        if x["what"] == "offered":
            steps.setdefault(tuple(x["where"]), set()).update(map(tuple, x["steps"] + x["put_off"]))
            where = where or tuple(x["where"])
    for n, (o, c) in enumerate(path):
        if (o, c) not in steps.get(where, ()):
            return {"not offered": n, "arrangement reached": where in steps}
        where = tuple(c if k == o else d for k, d in enumerate(where))
    return "merged"


# ---------------------------------------------------------------------------------------------------- running


def forked(call, args):
    """In a child of its own, so that its clock starts at zero and nothing is shared with the next job."""
    here, there = multiprocessing.Pipe(False)

    def child():
        try:
            there.send(call(*args))
        except Exception as error:
            there.send({"error": f"{type(error).__name__}: {error}"})
        there.close()
    p = multiprocessing.get_context("fork").Process(target=child)
    p.start()
    out = here.recv()
    p.join()
    return out


def load(path):
    return json.loads(gzip.decompress(Path(path).read_bytes()))


def all_foci(a):
    others = {}
    for r in read(a.rows):                                         # shortest timely plan of any method of the study, whose trace was kept
        good = chosen(r)
        if good and good[0] == len(r["incumbents"]) - 1 and r.get("trace_file"):
            key = r["root_id"], r["h"]
            others[key] = min(others.get(key, (99,)), (good[1]["relocations"], r["method"], r["trace_file"]))
    for p in map(json.loads, a.pairs.open()):
        row, trace, log = load(a.runs / f"{p['root_id']}_{p['h']}_S0.json.gz")
        spare = others.get((p["root_id"], p["h"]))
        file = next((d / spare[2] for d in a.traces if (d / spare[2]).exists()), None) if spare else None
        yield {**p, "foci": foci(row, trace, log, load(file) if file else None)}


def view_of(roots, root):
    from ..hp.cli import read_view
    return read_view(Path(roots) / f"{root}.json")


def native(v):
    return v.tolist() if hasattr(v, "tolist") else list(v)


def dump(path, value):
    Path(path).write_bytes(gzip.compress(json.dumps(value, default=native).encode(), 6))


def main(argv=None):
    from . import arms
    from ..hp import mounts
    from ..hp.motion import warm
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("pick", "plan", "foci", "bench"))
    ap.add_argument("--rows", nargs="*", default=[])
    ap.add_argument("--budget", type=float, default=BUDGET)
    ap.add_argument("--runs", type=Path)
    ap.add_argument("--traces", type=Path, nargs="*", default=[])
    ap.add_argument("--pairs", type=Path)
    ap.add_argument("--foci", type=Path)
    ap.add_argument("--roots", type=Path)
    ap.add_argument("--kinds", nargs="+", default=["S0"], choices=KINDS)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--repeats", type=int, default=5, help="bench: 10 for the second look at two pairs, after the review")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--cap-h", type=float, default=1., help="no new job after so many CPU hours of this process and its children")
    a = ap.parse_args(argv)
    if a.what in ("pick", "foci"):
        lines = pick(read(a.rows)) if a.what == "pick" else list(all_foci(a))
        a.out.write_text("".join(json.dumps(x, default=native) + "\n" for x in lines))
        print(dict(Counter(x["group"] for x in lines)), sum(len(x.get("foci", ())) for x in lines))
        return 0
    a.out.mkdir(parents=True, exist_ok=True)
    arms.select()
    mounts.select(mounts.FLOOR)
    plan.parts()
    warm()
    jobs = []
    if a.what == "plan":
        for n, p in enumerate(map(json.loads, a.pairs.open())):
            jobs += [(p, a.kinds[(n + k) % len(a.kinds)]) for k in range(len(a.kinds))]
    else:
        jobs = [(p, None) for p in map(json.loads, a.foci.open())]                  # one line per pair, with all its foci
    for number, (p, kind) in enumerate(jobs):
        base = a.out / (f"{p['root_id']}_{p['h']}" + (f"_{kind}" + (f"-{a.seed}" if a.seed else "") if kind else ""))
        try:
            os.close(os.open(str(base) + ".lock", os.O_CREAT | os.O_EXCL))          # several workers share one list
        except FileExistsError:
            continue
        used = sum(resource.getrusage(w).ru_utime + resource.getrusage(w).ru_stime for w in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)) / 3600
        if used > a.cap_h:
            os.remove(str(base) + ".lock")
            print("cap reached", flush=True)
            return 3
        view = view_of(a.roots, p["root_id"])
        if a.what == "plan":
            def call():
                row, trace, log = solve(kind, view, p["h"], a.seed, a.budget)
                return {**row, "root_id": p["root_id"], "n_objects": len(view["objects"]) - 1, "group": p.get("group")}, trace, log
            out = forked(call, ())
        else:
            def call():
                bench, goal = Bench(view, p["h"]), [TARGET, list(view["goal"])]
                todo = [{**f, "root_id": p["root_id"], "h": p["h"], "group": p.get("group"), "next": [*f["after"], goal][0], "rest": [*f["after"], goal][1:]} for f in p["foci"]]
                return [focus(bench, f, a.repeats) for f in todo]
            out = forked(call, ())
        dump(str(base) + ".json.gz", out)
        print(time.strftime("%H:%M:%S"), number, kind or "bench", out["error"] if isinstance(out, dict) else "ok", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
