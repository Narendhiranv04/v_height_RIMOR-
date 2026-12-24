"""Hypothetical questions at a guidance height: "would this move plan if the objects stood like this?"

A second ``Motion`` that never executes anything. Objects stand at their settled start, at a cell
centre, or are removed (moved ``AWAY``, where no source check sees them; the arm ceiling keeps the
height of the full scene). Answers come from the same motion layer as the executor, with smaller
iteration caps, and are memoised. A "no" is a miss of this finite search, nothing more.
"""

from contextlib import contextmanager
import time

import numpy as np

from .motion import Failure, Motion, carry_overlaps, classify_chain

AWAY = 50.0             # m behind the shelf
REMOVED = "removed"
CARRY_ITERS, FREE_ITERS = 100, 40        # caps for hypothetical path searches (docs/reports/HP_B_planner.md)
CARRY_SMOOTHING = 40
KEPT_PLANS = 6          # plans per (object, destination) tried first in another placement
PICK_STAGES = ("ik", "approach", "lift")


def placement(names, moved=None, removed=()):
    """Canonical placement: ((object, None | (row, col) | "removed"), ...). None = where it started."""
    moved = {name: tuple(cell) for name, cell in (moved or {}).items()}
    if not {*moved, *removed} <= set(names) or set(moved) & set(removed):
        raise ValueError("Unknown object, or an object both moved and removed")
    return tuple((name, REMOVED if name in removed else moved.get(name)) for name in sorted(names))


def more_solutions(layer, name, seed):
    """Add the IK solutions that new random starts find. Known branches keep their index.
    Returns how many are new."""
    at, known = layer._solved[name] if name in layer._solved else (None, {})
    if at is None:
        layer.solutions(name)
        at, known = layer._solved[name]
    before, layer.ik_seed = layer.ik_seed, int(seed)
    try:
        found = layer._solve(layer.grasps(name), known)
    finally:
        layer.ik_seed = before
    # a known solution that re-solves to a duplicate of another one is kept as it was
    merged = {g: [q if q is not None else known[g][k] for k, q in enumerate(kept[:len(known[g])])]
              + kept[len(known[g]):] for g, kept in found.items()}
    for key in [k for k in layer._solved if isinstance(k, tuple) and k[0] == name]:
        del layer._solved[key]
    layer._solved[name] = at, merged
    return sum(map(len, merged.values())) - sum(map(len, known.values()))


class Answer:
    """``ok``; ``sure``; the arm pose the move would end in; failure stages and the objects they name.

    A branch for which only the capped free-move search found no path still counts as ``ok``,
    but not ``sure``: free moves only rank (protocol section 6), the executor searches them longer.
    """

    def __init__(self, plan, failures=()):
        self.sure = plan is not None
        self.ok = self.sure or any(f["stage"] == "free_move" and f["capped"] for f in failures)
        self.arm = np.asarray(plan["segments"][-1]["q"][-1], float) if self.sure else None
        self.stages = {} if self.sure else count_stages(failures)
        self.objects = [] if self.sure else sorted({o for f in failures for o in f["objects"]})
        # every branch fails before the object has left its place: no destination can help here
        self.unpickable = not self.ok and all(
            f["stage"] in PICK_STAGES or f["reason"].endswith("at the start") for f in failures)


def count_stages(failures):
    stages = {}
    for f in failures:
        stages[f["stage"]] = stages.get(f["stage"], 0) + 1
    return stages


@contextmanager
def short_smoothing(scene, carry):
    """The source smooths every searched path in 300 rounds, which costs more than the search. A question
    needs no short path: free moves stay as found, carry routes get ``CARRY_SMOOTHING`` rounds. The paths
    pass the same checks."""
    before, there = scene.shortcut, carry["shortcut"]
    scene.shortcut = lambda path, *_, **__: path
    carry["shortcut"] = lambda path, edge_free, seed=None: there(path, edge_free, iters=CARRY_SMOOTHING, seed=seed)
    try:
        yield
    finally:
        scene.shortcut, carry["shortcut"] = before, there


class Guide(Motion):
    """A motion layer whose objects can be put anywhere. Same answers as ``Motion``, less work.

    An arm chain is computed once without objects; whether an object stops it is asked per object and
    place, with the source check. So the many placements of one search share these results.
    """

    free_move_ends = True

    def __init__(self, *args, **options):
        super().__init__(*args, **options)
        env = self.env
        self.names = sorted(env.obj_index)
        self.bodies = {n: env.model.body(n).id for n in self.names}
        self.adr = {n: env.obj_qadr[env.obj_id(n)] for n in self.names}
        self.begin = {n: (env.data.qpos[self.adr[n]:self.adr[n] + 7].copy(), env.data.xpos[self.bodies[n]].copy())
                      for n in self.names}
        self.where, self._bare, self._touch = placement(self.names), {}, {}

    def put(self, where):
        """Write a placement. Objects at their start get their settled pose back bit for bit."""
        env, self.where = self.env, where
        for k, (name, at) in enumerate(where):
            pose, position = (v.copy() for v in self.begin[name])
            if at == REMOVED:
                position[:] = AWAY + k, 0.0, position[2]
            elif at is not None:
                position[:2] = env.cell_xy(at)
            if at is not None:
                pose[:3], pose[3:] = position, (1, 0, 0, 0)
            env.data.qpos[self.adr[name]:self.adr[name] + 7] = pose
            env.data.xpos[self.bodies[name]] = position

    def _chain(self, stage, q, origin, points, grasp):
        env = self.env
        key = tuple(np.asarray(v, float).tobytes() for v in (q, [origin, *points], grasp["R"]))
        if key not in self._bare:
            env.object_check = False
            try:
                self._bare[key] = env.chain(q, origin, points, grasp["R"])
            except RuntimeError as error:
                self._bare[key] = classify_chain(str(error)), str(error)
            finally:
                env.object_check = True
        path = self._bare[key]
        if isinstance(path, tuple):
            raise Failure(stage, *path[0], path[1])
        focus, width = env.objects[env._focus_i]["name"], env._check_width
        present = [(name, at) for name, at in self.where if name != focus and at != REMOVED]
        keys = [(key, focus, width, *item) for item in present]
        known = [k[3] for k in keys if self._touch.get(k)]
        if not known:
            for k in keys:
                if k not in self._touch and self._touches(path, k):
                    known = [k[3]]
                    break
        if known:
            raise Failure(stage, "object", known, "in the way")
        return path

    def _touches(self, path, key):
        *_, name, at = key
        where = self.where
        self.put(tuple((n, at if n == name else REMOVED) for n, _ in where))
        try:
            hit = self._touch[key] = any(self.env._object_hits(q) for q in path[1:])
        finally:
            self.put(where)
        return hit

    def holds(self, plan, q0, seed):
        """Is a plan found in another placement valid in this one, from arm pose ``q0``?"""
        env, name, grasp = self.env, plan["name"], plan["grasp"]
        paths = {s["phase"]: s["q"] for s in plan["segments"] if s["kind"] == "cart"}
        env._focus(name)
        env._check_width = grasp["open_width"]
        try:
            for item in self.where:
                if item[0] != name and item[1] != REMOVED:
                    key = plan["serial"], name, None, *item
                    if self._touch.get(key) or key not in self._touch and self._touches(
                            [None, *(q for path in paths.values() for q in path)], key):
                        return False
            route = plan["carry_xy"]
            for a, b in zip(route, route[1:]):
                n = max(2, int(np.linalg.norm(b - a) / 0.01))
                if any(carry_overlaps(env, name, grasp, a + (b - a) * k / n) for k in range(n + 1)):
                    return False
            with self._quick():
                self._free(q0, paths["approach"][0], seed)
            return True
        except Failure:
            return False
        finally:
            env._check_width = None

    def plan(self, *args, **options):
        with self._quick():
            return super().plan(*args, **options)

    def _quick(self):
        from ..scene_adapter import S
        return short_smoothing(S, type(self.env).plan_carry_xy.__globals__)


class Hypothetical:
    def __init__(self, view, h, clock=None, ik_seed=7, ceiling_relaxed=False,
                 carry_iters=CARRY_ITERS, free_iters=FREE_ITERS):
        began = time.process_time()
        self.layer = Guide(view, h, clock, ik_seed, ceiling_relaxed, carry_iters=carry_iters, free_iters=free_iters)
        self.env, self.names, self.goal = self.layer.env, self.layer.names, tuple(view["goal"])
        self.arm = self.env.q_now()
        self.plans, self.unpickable = {}, set()
        self.answers, self.asked, self.picked, self.ik_seed = {}, set(), set(), int(ik_seed)
        self.counters = {"questions": 0, "answered_from_memory": 0, "yes": 0, "plans_reused": 0, "cpu_s": 0.0}
        self.counters["cpu_s"] += time.process_time() - began

    def put(self, where, arm=None):
        """Placement and arm pose for the next question. No physics step."""
        self.layer.put(where)
        self.env.data.qpos[self.env.qadr] = self.arm if arm is None else arm

    def ask(self, where, name, cell, arm=None, seed=0):
        """Does ``name`` -> ``cell`` plan with the others placed as ``where``, the arm at ``arm`` or q_ref?"""
        if dict(where)[name] is not None:
            raise ValueError(f"{name} must be at its start: every object moves at most once")
        cell = tuple(cell)
        question = where, name, cell, None if arm is None else np.asarray(arm, float).tobytes()
        for key in ((*question, "yes"), (*question, seed)):          # a yes holds for every seed
            if key in self.answers:
                self.counters["answered_from_memory"] += 1
                return self.answers[key]
        began = time.process_time()
        try:
            self.put(where, arm)
            answer = self._answer(name, cell, seed)
        finally:
            self.counters["cpu_s"] += time.process_time() - began
        self.answers[(*question, "yes" if answer.ok else seed)] = answer
        self.picked.update([name] if not answer.unpickable else [])
        self.asked.add(name)
        if answer.unpickable:
            self.unpickable.add((where, name))
        self.counters["questions"] += 1
        self.counters["yes"] += answer.ok
        return answer

    def _answer(self, name, cell, seed):
        """Plans that answered this question in other placements first, then the motion layer."""
        kept, q0 = self.plans.setdefault((name, cell), []), self.env.q_now()
        for plan in kept:
            if self.layer.holds(plan, q0, seed):
                self.counters["plans_reused"] += 1
                return Answer(plan)
        plan, failures = self.layer.plan(name, cell, seed=seed)
        if plan is not None:
            grasp = self.layer.grasps(name)[plan["grasp_id"]]
            kept.insert(0, {**plan, "grasp": grasp, "serial": self.counters["questions"]})
            del kept[KEPT_PLANS:]
        return Answer(plan, failures)

    def target(self, moved=None, removed=(), seed=0):
        return self.ask(placement(self.names, moved, removed), "t0", self.goal, seed=seed)

    def relocation(self, name, cell, moved=None, arm=None, seed=0):
        """From the predicted arm pose; if the free move is the obstacle, from q_ref, as the executor can."""
        where = placement(self.names, moved)
        answer = self.ask(where, name, cell, arm, seed)
        if not answer.sure and "free_move" in answer.stages and arm is not None:
            again = self.ask(where, name, cell, None, seed)
            return again if again.ok else answer
        return answer

    def stuck(self, name, moved=None):
        """Known from an earlier question: ``name`` cannot be picked in this placement."""
        return (placement(self.names, moved), name) in self.unpickable

    def new_pass(self, number):
        """New IK starts for the target and for every object that no question could pick so far."""
        began = time.process_time()
        self.unpickable.clear()
        for name in sorted({"t0"} | (self.asked - self.picked)):
            more_solutions(self.layer, name, self.ik_seed + 1000 * number)
        self.counters["cpu_s"] += time.process_time() - began

    # -- ranking only

    def target_conflicts(self):
        """[(objects that stop this target motion at a hard stage), ...], one per (grasp, branch) whose
        straight motion is valid without other objects. Hard: approach, lift, lower, retreat, and the
        footprint at both carry ends. The carry route and the free move are left out: they can go around.
        """
        from ..scene_adapter import S
        began, layer, env = time.process_time(), self.layer, self.env
        alone = placement(self.names, removed=[n for n in self.names if n != "t0"])
        result = []
        try:
            for gid, kept in layer.solutions("t0").items():
                self.put(alone)
                env._focus("t0")
                grasp = layer.grasps("t0")[gid]
                env._check_width = grasp["open_width"]
                at, up = grasp["position"], grasp["position"] + np.array([0, 0, S.CARRY_LIFT])
                goal = env.cell_xy(self.goal)
                over, put = np.array([*goal, up[2]]), np.array([*goal, at[2]])
                paths = []
                for q in kept:
                    try:
                        back = layer._chain("approach", q, at, [at - grasp["approach"] * S.PRE_DIST], grasp)
                        lift = layer._chain("lift", q, at, [up], grasp)
                        carry = layer._chain("carry", lift[-1], up, [over], grasp)
                        lower = layer._chain("lower", carry[-1], over, [put], grasp)
                        retreat = layer._chain("retreat", lower[-1], put, [put - grasp["approach"] * .05], grasp)
                    except Failure:
                        continue
                    paths.append([*back, *lift, *lower, *retreat])
                if paths:
                    self.put(placement(self.names))
                    ends = {*carry_overlaps(env, "t0", grasp, at[:2]), *carry_overlaps(env, "t0", grasp, goal)}
                    result += [frozenset(ends.union(*(env._object_hits(q) for q in path))) for path in paths]
        finally:
            env._check_width = None
            self.counters["cpu_s"] += time.process_time() - began
        return result

    def blocked_grasps(self, mover, cell, name):
        """How many grasps of ``name`` lose their hand pose, or its straight way in or out, if ``mover``
        stands at ``cell``. Footprint rule of the level hand only; the arm behind it is ignored."""
        began, env, layer = time.process_time(), self.env, self.layer
        self.put(placement(self.names, {mover: cell}, [n for n in self.names if n not in (mover, name)]))
        ends = [self.layer.begin[name][1][:2]] + ([env.cell_xy(self.goal)] if name == "t0" else [])
        table, blocked = layer.grasps(name), 0
        for gid, kept in layer.solutions(name).items():
            if any(q is not None for q in kept):
                back = np.asarray(table[gid]["approach"][:2], float)
                blocked += any(carry_overlaps(env, name, table[gid], xy - back * d) for xy in ends for d in (0, .13))
        self.counters["cpu_s"] += time.process_time() - began
        return blocked
