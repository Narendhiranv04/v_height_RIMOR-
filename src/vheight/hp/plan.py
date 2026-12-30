"""One query: the shared executor loop and ``solve`` (protocol sections 4 to 7).

A method is only a stream of sequences. Everything below treats all streams alike: the same prefix
cache, inserted free moves to ``q_ref``, retries, incumbent rule, deadline and final replay.

Retry rule. A step keeps a record per (exact simulated state, object, destination). What the next
attempt from that state changes follows from why the last one failed:
``path``  a path search used up its iterations: new path seed and larger caps;
``ik``    every branch was stopped by a deterministic check: new IK starts for that object;
``exec``  planned, but the execution failed or touched something: other branches, then a new path seed.
"""

from collections import deque
from types import SimpleNamespace

from . import heights
from .clock import Clock, Deadline
from .hypo import more_solutions, quick_ik
from .streams import ABLATION, FIELDS, GUIDED, LAZY, LEARNED, MATCHED, MAX_MOVES, NEW, REPAIRS, TARGET, make

FREE = "VERIFIED_CONTACT_FREE"
IK_SEED = 7                                         # seed 0 keeps the IK starts of the source
CAPS = ((400, 300), (1000, 1000), (5000, 5000))       # (carry, free) search iterations by attempt
AT_NOMINAL = ("M3", "M3R", "M3H", "M3X", "M6N", "R4n")                     # guidance at 0.55 m whatever the height
APART = ("R4u", "R4n")                                              # R4 with its geometry in a layer of its own and no hints: at the true height, at 0.55 m
GRID = (*FIELDS, *LEARNED, "M6F", "M6G", *MATCHED)           # on the clearance maps, with grid routes in the executor
WIDE = {"cells": 36, "questions": 200}             # M6V, M6U, M6W: every cell; as many questions as M7's QUERIES
SMOOTHING = 40                                      # M6: rounds of free-move smoothing in the executor (docs/reports/HP2_method.md)
EXEC_TRIES = 4                                      # executions of one step per attempt
REDO_PREFIX = 3                                     # every third failure also gives up the step before
MAX_STATES = 60                                     # saved states kept at once
EMPTY_PASSES = 6                                    # consecutive empty passes before giving up
PASSES_AFTER = 3                                    # passes over the shorter sequences after an incumbent
# order in which the layer checks a move, then what can happen to a planned one
ORDER = ("ik", "approach", "lift", "carry_route", "carry", "lower", "retreat", "free_move", "execute", "contact")


def learned(name):
    """A function of ``rimor``, imported at its first call: the geometric methods never load the learned part. That module
    belongs to Project 1A and is not in the public repository."""
    def call(*args):
        try:
            from . import rimor
        except ImportError as error:
            raise ImportError("The methods R0 to R4 need the private module vheight.hp.rimor") from error
        return getattr(rimor, name)(*args)
    return call


def parts():
    """The simulation parts, imported late. Tests pass their own."""
    from .execute import Execution, replay
    from .hypo import HandClear, Hypothetical, NoWays, Reached, Shared
    from .motion import Motion, warm
    from .obstruct import Fast, FastAhead, FastLazy, FastNoWay, Fields, Hinting, Planned, Search
    from .planar import fewest
    return SimpleNamespace(Motion=Motion, Execution=Execution, Hypothetical=Hypothetical, HandClear=HandClear, NoWays=NoWays, Reached=Reached, Shared=Shared, Fast=Fast, FastNoWay=FastNoWay, FastAhead=FastAhead, FastLazy=FastLazy, Hinting=Hinting, fewest=fewest, rimor=learned("make"), weights=learned("load_weights"), Fields=Fields, Planned=Planned, Search=Search, replay=replay, warm=warm,
                           more=more_solutions, tune=quick_ik)


class Edge:
    """What is known about one step from one exact state."""

    def __init__(self):
        self.attempts, self.needs, self.ik_round, self.avoid, self.child = 0, None, 0, set(), None


class State:
    """A verified, contact-free prefix. ``edge`` and ``used`` say how it was reached."""

    def __init__(self, run, edge=None, used=None):
        self.key, self.token, self.edge, self.used = run.state_key(), run.save(), edge, used
        self.ready = None


class Executor:
    def __init__(self, view, layer, run, seed, more=more_solutions):
        self.layer, self.run, self.seed, self.more = layer, run, int(seed), more
        self.goal = list(view["goal"])
        self.root, self.edges, self.live, self.ik_rounds, self.hint = State(run), {}, deque(), {}, None
        self.counters = {"attempts": 0, "steps_planned": 0, "steps_from_cache": 0, "executions": 0,
                         "executions_failed": 0, "executions_with_contact": 0, "ready_moves": 0,
                         "ik_extensions": 0, "ik_added": 0, "prefixes_redone": 0}

    def attempt(self, sequence, hints=None):
        """Take ``sequence`` and then the target as far as possible. -> report; ``solved`` in it.

        ``hints`` (M7): per step, [(grasp, branch), ...] to try first. They get the same checks."""
        self.counters["attempts"] += 1
        state = self.root
        steps = [*sequence, [TARGET, self.goal]]
        for depth, (name, cell) in enumerate(steps):
            edge = self.edges.setdefault((state.key, name, tuple(cell)), Edge())
            if edge.child is None:
                self.hint = hints[depth] if hints else None
                failure = self._step(state, edge, name, tuple(cell))
                if failure:
                    if state.edge is not None and edge.attempts % REDO_PREFIX == 0:
                        self.counters["prefixes_redone"] += 1
                        state.edge.child = None
                        state.edge.avoid.add(state.used)
                    return {"solved": False, "depth": depth, "object": name, **failure}
            else:
                self.counters["steps_from_cache"] += 1
            state = edge.child
        self.run.load(state.token)
        self.last = state
        return {"solved": True, "depth": len(steps)}

    def reject_last(self):
        """The last solution did not replay: never use that final step again."""
        self.last.edge.child = None
        self.last.edge.avoid.add(self.last.used)

    def _step(self, state, edge, name, cell):
        layer, number = self.layer, edge.attempts
        if edge.needs == "ik" and self.ik_rounds.get(name, 0) == edge.ik_round:
            self.ik_rounds[name] = edge.ik_round + 1
            self.counters["ik_extensions"] += 1
            self.counters["ik_added"] += self.more(layer, name, layer.ik_seed + 1000 * self.ik_rounds[name])
        edge.attempts, edge.ik_round = number + 1, self.ik_rounds.get(name, 0)
        layer.carry_iters, layer.free_iters = CAPS[min(number, len(CAPS) - 1)]
        seed = 1000 * self.seed + number
        failures = self._try(state.token, edge, name, cell, seed)
        if failures and any(f["stage"] == "free_move" for f in failures):
            token = self._ready(state, seed)
            if token is not None:
                failures = self._try(token, edge, name, cell, seed)      # says more than the first one
        if not failures:
            return None
        planned = [f for f in failures if f["stage"] not in ("execute", "contact")]
        capped = any(f["capped"] for f in planned)
        edge.needs = "exec" if len(planned) < len(failures) else "path" if capped else "ik"
        if edge.needs == "exec" and planned and not capped:
            edge.avoid.clear()                     # all branches used up: start over with a new path seed
        stage = max((f["stage"] for f in failures), key=ORDER.index)
        kinds = sorted({f["kind"] for f in failures if f["stage"] == stage})
        return {"stage": stage, "kinds": kinds, "needs": edge.needs, "attempt": number,
                "objects": sorted({o for f in failures if f["stage"] == stage for o in f["objects"]}),
                "stages": {s: n for s in ORDER if (n := sum(f["stage"] == s for f in failures))}}

    def _try(self, token, edge, name, cell, seed):
        """Plan and execute one step from ``token``. Sets ``edge.child`` or returns the failures."""
        ran = []
        for _ in range(EXEC_TRIES):
            self.run.load(token)
            self.counters["steps_planned"] += 1
            plan, failures = self._hinted(name, cell, seed, edge) if self.hint else (None, [])
            if plan is None:
                plan, failures = self.layer.plan(name, cell, seed=seed, avoid=frozenset(edge.avoid))
            if plan is None:
                return ran + (failures or [{"stage": "ik", "kind": "no_solution", "objects": [], "capped": False}])
            record = self.run.do(plan)
            used = plan["grasp_id"], plan["branch"]
            self.counters["executions"] += 1
            if record["ok"] and record["contact_free"]:
                self.keep(edge, used)
                return None
            self.counters["executions_with_contact" if record["ok"] else "executions_failed"] += 1
            edge.avoid.add(used)
            ran.append({"stage": "contact" if record["ok"] else "execute", "capped": False,
                        "kind": "contact" if record["ok"] else record["status"].split(":")[0],
                        "objects": record.get("displaced", [])})
        return ran

    def keep(self, edge, used):
        """The present state becomes the result of ``edge``. Only the newest ``MAX_STATES`` are kept. A step can be in the queue twice, if
        its prefix was redone: an old entry must not drop the new state (it did until 2026-12-31, and ended one run with an error)."""
        edge.child = State(self.run, edge, used)
        self.live.append((edge, edge.child))
        if len(self.live) > MAX_STATES:
            old, child = self.live.popleft()
            if old.child is child:
                old.child = None

    def _hinted(self, name, cell, seed, edge):
        plan, failures = self.layer.plan(name, cell, self.hint, seed=seed, avoid=frozenset(edge.avoid))
        self.counters["hints_used" if plan else "hints_failed"] = self.counters.get("hints_used" if plan else "hints_failed", 0) + 1
        return plan, failures

    def _ready(self, state, seed):
        """The state after an inserted free move to ``q_ref``, or None. Nothing to gain at ``q_ref``."""
        if state is self.root or state.ready is not None:
            return state.ready
        self.run.load(state.token)
        path = self.layer.free_to_ready(seed)
        if path is None:
            return None
        record = self.run.ready(path)
        self.counters["ready_moves"] += 1
        if record["ok"] and record["contact_free"]:
            state.ready = self.run.save()
        return state.ready


def progress(report):
    """How far a failed attempt got: the target's own step, then the stage, then the steps done."""
    return report["object"] == TARGET, ORDER.index(report["stage"]), report["depth"]


def solve(view, h, budget_s=93.72, seed=0, method="M4", *, record=None, max_moves=MAX_MOVES, rank_subsets=False,
          rank_cells=False, ceiling_relaxed=False, polish=False, allow_untested=False, first_only=False, in_time=False, use=None):
    """Best plan found for ``view`` at shelf height ``h`` (metres) within ``budget_s`` CPU seconds.

    ``record`` is the frozen decision (M1) or bank (M2) and is refused for the other methods.
    The replay that confirms a plan is charged. A plan found before the deadline is confirmed even if
    that runs past it (``replay_cpu_s`` and ``cpu_s`` show by how much). ``first_only`` ends with the first
    confirmed plan instead of looking for a shorter one. ``in_time``: a plan whose replay ends after the budget is listed in
    ``incumbents`` and ``late`` but is not the result: solved, sequence, times and trace belong to the best plan verified in time.
    Without it (the frozen protocols) such a plan is the result.
    """
    use = use or parts()
    h = heights.check(h, allow_untested, ceiling_relaxed)
    use.warm()
    if method in LEARNED:
        use.weights(method)                                      # loading the weights is not part of a query
    clock = getattr(use, "Clock", Clock)(budget_s)                  # a project may count its time in another way
    best, incumbents, candidates, furthest = None, [], [], None
    executor = stream = hypo = layer = None
    replay_cpu, rejected, stop, late = 0.0, 0, None, None

    def guidance():
        return hypo.counters["cpu_s"] if hypo else 0.0

    def confirm(source):
        """Replay the present run from scratch; make it the incumbent if it gives the same class."""
        nonlocal best, replay_cpu, rejected, late
        summary, trace, found = run.summary(), run.trace(), clock.spent()
        check = use.replay(view, h, trace, max_moves=max_moves)
        took = clock.spent() - found
        replay_cpu += took
        if not (check["valid"] and check["class"] == summary["class"] == FREE):
            rejected += 1
            return False
        now = clock.spent()                            # read once: in time or late, not both
        if in_time and now > budget_s:
            late = summary["relocations"]
        else:
            best = {"summary": summary, "trace": trace}
        incumbents.append({"cpu_s": found, "confirmed_cpu_s": now, "guidance_cpu_s": guidance(),
                           "relocations": summary["relocations"], "duration_s": summary["duration_s"],
                           "sequence": summary["sequence"], "source": source, "replay_cpu_s": took,
                           "checks": getattr(getattr(layer, "fields", None), "counters", {}).get("moves", 0)})
        return True

    try:
        layer = (use.Planned if method in GRID else use.Motion)(view, h, clock, IK_SEED + int(seed), ceiling_relaxed, allow_untested=allow_untested)
        use.tune(layer.env)
        if method in (*NEW, *FIELDS, *ABLATION, *LEARNED):
            layer.smoothing, layer.footprint_first = SMOOTHING, method not in ("M4s", "M4r")
        if method in GRID:
            layer.fields = use.Fields(view, layer)
        run = use.Execution(layer)
        if run.failed:
            stop = "INVALID_START"
        else:
            executor = Executor(view, layer, run, seed, use.more)
            if method in GUIDED:
                kind = "Reached" if method == "M3R" else "Fast" if method == "M6F" else "FastNoWay" if method == "M6G" else "FastLazy" if method in LAZY else "FastAhead" if method in MATCHED else "Shared" if method in ("M6", "M6C", "M4c", "M4r") else \
                    "HandClear" if method in ("M4H", "M3H") else "NoWays" if method in ("M4X", "M3X") else "Hypothetical"
                hypo = getattr(use, kind)(view, heights.NOMINAL if method in AT_NOMINAL else h, clock,
                                          IK_SEED + int(seed), ceiling_relaxed, allow_untested=allow_untested,
                                          **({} if kind in ("Hypothetical", "HandClear", "NoWays") else {"layer": layer}))
                if method in ("M6N", "M4r"):
                    hypo.layer.footprint_first = method == "M6N"
            if method in FIELDS:
                stream = hypo = use.Search(view, layer.fields, seed, max_moves, rank=method != "M7R", lessons=method in ("M7", "M7R", "M7E"), entry=method in ("M7", "M7R", "M7L"), cheap=method == "M7O", patience=method == "M7P")
                layer.fields.scalar = method == "M7S"
                if method == "M7T":
                    stream.tabulate()
            elif method in LEARNED:
                own, name = layer, method
                if method in APART:
                    own, name = use.Planned(view, heights.NOMINAL if method in AT_NOMINAL else h, clock, IK_SEED + int(seed), ceiling_relaxed, allow_untested=allow_untested), method[:-1]
                    use.tune(own.env)
                    own.smoothing, own.footprint_first = layer.smoothing, layer.footprint_first
                    own.fields = use.Fields(view, own)
                stream = hypo = use.rimor(name, view, h, own, seed, max_moves)
            elif method in ("M6H", "M6W", "M6V", "M6U"):
                stream = use.Hinting(view, hypo, seed, max_moves, lazy=True, repairs=REPAIRS, tell_executor=method != "M6V",
                                      **({} if method == "M6H" else WIDE))
            else:
                stream = make(method, view, seed, hypo=hypo, record=record, max_moves=max_moves,
                              rank_subsets=rank_subsets, rank_cells=rank_cells)
        empty = after = 0
        while stop is None:
            clock.check()
            item = stream.next()
            if item is None:
                empty, after = empty + 1, after + bool(best)
                stop = ("shorter_passes_over" if after >= PASSES_AFTER else None) if best else \
                    "stream_empty" if empty >= getattr(use, "empty_passes", EMPTY_PASSES) else None
                if method in (*FIELDS, *LEARNED) and not best and not stop and stream.passes == 1 and use.fewest(view, max_moves) > max_moves:
                    stop = "proved_none"
                continue
            empty, (sequence, source) = 0, item
            entry = {"source": source, "sequence": sequence, "start_cpu_s": round(clock.spent(), 3)}
            candidates.append(entry)
            report = executor.attempt(sequence, None if method in APART else getattr(stream, "hints", None))
            entry.update(report, end_cpu_s=round(clock.spent(), 3))
            stream.tell(source, report)
            if not report["solved"]:
                if furthest is None or progress(report) > progress(furthest):
                    furthest = report
            elif not confirm(source):
                entry["replayed"] = False
                executor.reject_last()
            elif late is not None:
                stop = "budget"
            else:
                stream.limit, after = best["summary"]["relocations"] - 1, 0
                stop = "direct_solution" if stream.limit < 0 else "first_plan" if first_only else None
                if method in (*FIELDS, *LEARNED) and not stop and best["summary"]["relocations"] <= use.fewest(view, max_moves):
                    stop = "proved_fewest"             # nothing shorter exists at any height (planar.fewest)
        if polish and best and late is None:
            shorten(executor, best, confirm)
    except Deadline:
        stop = stop or "budget"
    summary = best["summary"] if best else {}
    counters = {**(executor.counters if executor else {}), "replay_rejected": rejected, "replay_cpu_s": replay_cpu,
                "guidance_cpu_s": guidance(), "layer": dict(layer.counters) if layer else {},
                "guidance": dict(hypo.counters) if hypo else {}, "stream": dict(getattr(stream, "counters", {})),
                "guidance_layer": dict(hypo.layer.counters) if hypo and hasattr(hypo, "layer") else {},
                "passes": stream.passes if stream else 0, "work": work([layer, getattr(hypo, "layer", None)])}
    kept = [i for i in incumbents if i["confirmed_cpu_s"] <= budget_s] if in_time else incumbents
    failure = None
    if not best:
        failure = {**{k: v for k, v in (furthest or {"stage": "start" if stop == "INVALID_START" else "none",
                                                     "objects": []}).items() if k != "solved"}, "evidence": "UNKNOWN"}
        if stop == "proved_none":
            failure["evidence"] = f"CERTIFIED_INFEASIBLE: no plan with at most {max_moves} relocations, each object once, " \
                "level hand in the source's directions, objects as columns, at any height (planar.fewest)"
    return {"method": method, "h": h, "seed": int(seed), "budget_s": float(budget_s), "max_moves": max_moves,
            "ranking": {"subsets": rank_subsets, "cells": rank_cells}, "ceiling_relaxed": ceiling_relaxed,
            "solved": best is not None, "class": summary.get("class"), "sequence": summary.get("sequence"),
            "relocations": summary.get("relocations"), "duration_s": summary.get("duration_s"),
            "first_solution_cpu_s": kept[0]["cpu_s"] if kept else None,
            "best_cpu_s": kept[-1]["cpu_s"] if kept else None, "incumbents": incumbents, **({"in_time": True, "late": late} if in_time else {}),
            "cpu_s": clock.spent(), "stop_reason": stop, "failure": failure, "counters": counters,
            "candidates": candidates, "trace": best["trace"] if best else None}


def work(layers):
    """Geometry computed once and kept, in the same words for every method. Read from the caches after the run:
    straight arm motions with a verdict, those that work, their waypoints, waypoints with a clearance map, IK rows."""
    layers = [x for x in layers if hasattr(x, "_arm_chains")]
    chains = {id(x._arm_chains): x._arm_chains for x in layers}.values()
    works = [path for kept in chains for path in kept.values() if isinstance(path, list)]
    fields = {id(f): f for x in layers if (f := getattr(x, "fields", None)) is not None}.values()
    return {"chains": sum(map(len, chains)), "chains_that_work": len(works), "chain_waypoints": sum(map(len, works)),
            "shadow_waypoints": sum(f.shadow.waypoints for f in fields), "ik_rows": sum(x.counters.get("ik_rows", 0) for x in layers),
            "transfers_tested": sum(f.counters["moves"] for f in fields)}


def shorten(executor, best, confirm):
    """``--polish``: the same sequence with the fastest branch of every step, new path seeds each
    round, until the deadline or ten rounds without a gain."""
    run, layer, idle, number = executor.run, executor.layer, 0, 0
    steps = [*best["summary"]["sequence"], [TARGET, executor.goal]]
    shortest = best["summary"]["duration_s"]
    layer.carry_iters, layer.free_iters = CAPS[0]
    while idle < 10:
        run.load(executor.root.token)
        ok = True
        for name, cell in steps:
            plan, _ = layer.plan(name, tuple(cell), seed=1000 * executor.seed + 500 + number, first=False)
            record = run.do(plan) if plan else {"ok": False}
            ok = record["ok"] and record["contact_free"]
            if not ok:
                break
        number, idle = number + 1, idle + 1
        if ok and run.summary()["duration_s"] < shortest - 1e-6 and confirm("polish"):
            shortest, idle = run.summary()["duration_s"], 0
