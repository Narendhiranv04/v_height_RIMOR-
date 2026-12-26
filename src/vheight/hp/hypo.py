"""Hypothetical questions at a guidance height: "would this move plan if the objects stood like this?"

A second ``Motion`` that never executes anything. Objects stand at their settled start, at a cell
centre, or are removed (moved ``AWAY``, where no source check sees them; the arm ceiling keeps the
height of the full scene). Answers come from the same motion layer as the executor, with smaller
iteration caps, and are memoised. A "no" is a miss of this finite search, nothing more.
"""

from contextlib import contextmanager
import time

import numpy as np

from .motion import RETREATS, Failure, Motion, carry_overlaps

AWAY = 50.0             # m behind the shelf
REMOVED = "removed"
CARRY_ITERS, FREE_ITERS = 200, 40        # caps for hypothetical path searches (docs/reports/HP_B_planner.md)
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


def quick_ik(env):
    """Replace ``env.ik`` by the same arithmetic without its overhead (np.cross, repeated allocation).
    Bit-identical results, tested; the source function takes most of the time of every chain."""
    import math
    import mujoco
    model, d, dadr, qadr, site = env.model, env.ik_data, env.dadr, env.qadr, env.site_id
    lo, hi, damping, eye = env.jrange[:, 0], env.jrange[:, 1], 1e-4 * np.eye(6), np.eye(7)
    jp, jr, solve = np.zeros((3, model.nv)), np.zeros((3, model.nv)), np.linalg.solve

    def ik(p, R, q0, iters=100, tol=1e-4):
        q = np.clip(np.asarray(q0, float), lo, hi)
        rest = env.q_home.copy()
        rest[0] = math.atan2(p[1], p[0])
        d.qpos[:] = env.data.qpos
        (a, b, c), (e, f, g), (h, i, j) = np.asarray(R, float).tolist()
        for _ in range(iters):
            d.qpos[qadr] = q
            mujoco.mj_kinematics(model, d)
            mujoco.mj_comPos(model, d)
            e_p = p - d.site_xpos[site]
            A, B, C, E, F, G, H, I, J_ = d.site_xmat[site].tolist()
            e_r = 0.5 * np.array([(0 + (E * h - H * e)) + (F * i - I * f) + (G * j - J_ * g),
                                  (0 + (H * a - A * h)) + (I * b - B * i) + (J_ * c - C * j),
                                  (0 + (A * e - E * a)) + (B * f - F * b) + (C * g - G * c)])
            if math.sqrt(e_p.dot(e_p)) < tol and math.sqrt(e_r.dot(e_r)) < tol:
                break
            mujoco.mj_jacSite(model, d, jp, jr, site)
            J = np.concatenate([jp, jr])[:, dadr]
            JJt = J @ J.T + damping
            dq = J.T @ solve(JJt, np.concatenate([e_p, 0.5 * e_r]))
            null = (eye - J.T @ solve(JJt, J)) @ (0.1 * (rest - q))
            q = np.clip(q + dq + null, lo, hi)
        return q

    env.ik = ik


class Answer:
    """``ok``; ``sure``; the arm pose the move would end in; failure stages and the objects they name.

    ``ok`` but not ``sure``: everything holds except that the short free-move search found no path. Such
    misses rank and never exclude (protocol section 6); most are found by the executor's longer search.
    """

    def __init__(self, plan, failures=(), sure=True):
        self.ok = plan is not None
        self.sure = self.ok and sure
        self.arm = np.asarray(plan["segments"][-1]["q"][-1], float) if self.ok else None
        self.hint = (plan["grasp_id"], plan["branch"]) if self.ok else None
        self.stages = {} if self.ok else count_stages(failures)
        self.objects = [] if self.ok else sorted({o for f in failures for o in f["objects"]})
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

    Whether an object stops an arm chain is asked per object and place, with the source check. So the many placements of one search share these results.
    """

    def __init__(self, *args, **options):
        super().__init__(*args, **options)
        env = self.env
        self.names = sorted(env.obj_index)
        self.bodies = {n: env.model.body(n).id for n in self.names}
        self.adr = {n: env.obj_qadr[env.obj_id(n)] for n in self.names}
        self.begin = {n: (env.data.qpos[self.adr[n]:self.adr[n] + 7].copy(), env.data.xpos[self.bodies[n]].copy())
                      for n in self.names}
        self.where, self._touch, self.sure = placement(self.names), {}, True
        self._room, self._blocks = {}, {}          # M6: what stands in a hand's place, in a branch's pick
        quick_ik(env)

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

    def _in_the_way(self, key, path):
        """One object that stops the chain, asked per object and place, so that placements share answers."""
        env = self.env
        focus = env.objects[env._focus_i]["name"]
        keys = [(key, focus, env._check_width, *item) for item in self.where
                if item[0] != focus and item[1] != REMOVED]
        for k in keys:
            if self._touch.get(k):
                return [k[3]]
        for k in keys:
            if k not in self._touch and self._touches(path, k):
                return [k[3]]
        return []

    # M6 only: the same verdicts, remembered per object and place instead of asked per placement

    def _no_room(self, name, cell, grasp):
        """As the parent, one overlap test per (hand pose, object, place)."""
        room = self._room.setdefault((name, cell, grasp["id"]), {})
        others = [item for item in self.where if item[0] != name and item[1] != REMOVED]
        if any(item not in room for item in others):
            hit = {*carry_overlaps(self.env, name, grasp, grasp["position"][:2])}, \
                {*carry_overlaps(self.env, name, grasp, self.env.cell_xy(cell))}
            room.update({item: "start" if item[0] in hit[0] else "goal" if item[0] in hit[1] else None
                         for item in others})
        found = [(room[item], item[0]) for item in others if room[item]]
        if not found:
            return None
        where = "start" if any(w == "start" for w, _ in found) else "goal"
        return Failure("carry_route", "route", [n for w, n in found if w == where], f"no room for the hand at the {where}")

    def _known_block(self, name, q):
        for item, stage in self._blocks.get((name, q.tobytes()), {}).items():
            if item in self.where:
                return Failure(stage, "object", [item[0]], f"known: {item[0]} is in the way")
        return None

    def _branch(self, name, cell, grasp, branch, q_grasp, *rest):
        try:
            return super()._branch(name, cell, grasp, branch, q_grasp, *rest)
        except Failure as failure:
            if self.footprint_first and failure.kind == "object" and failure.stage in ("approach", "lift"):
                known = self._blocks.setdefault((name, q_grasp.tobytes()), {})
                known.update({item: failure.stage for item in self.where if item[0] in failure.objects})
            raise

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
            self.sure = True
            with self._quick():
                self._free(q0, paths["approach"][0], seed)
            return True
        except Failure:
            return False
        finally:
            env._check_width = None

    def _free(self, q0, q1, seed, iters=None):
        """A search that ends without a path leaves the question open (``sure``) instead of failing."""
        try:
            return super()._free(q0, q1, seed, iters)
        except Failure as failure:
            if not failure.capped or iters == 0:
                raise
            self.sure = False
            return [q0, q1]

    def plan(self, *args, **options):
        self.sure = True
        with self._quick():
            return super().plan(*args, **options)

    def _quick(self):
        from ..scene_adapter import S
        return short_smoothing(S, type(self.env).plan_carry_xy.__globals__)


class HandOnly(Guide):
    """Arm-only reach at the height plus the room of the hand and the carried object, which stays the same at
    every height because the source tests it in the plane. No arm pose is ever compared with an object."""

    def _in_the_way(self, key, path):
        return []

    def _touches(self, path, key):
        return False

    def _free(self, q0, q1, seed, iters=None):
        return [q0, q1]


class Hypothetical:
    Layer = Guide

    def __init__(self, view, h, clock=None, ik_seed=7, ceiling_relaxed=False,
                 carry_iters=CARRY_ITERS, free_iters=FREE_ITERS, allow_untested=False):
        began = time.process_time()
        self.layer = self.Layer(view, h, clock, ik_seed, ceiling_relaxed, carry_iters=carry_iters, free_iters=free_iters,
                           allow_untested=allow_untested)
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
                return Answer(plan, sure=self.layer.sure)
        plan, failures = self.layer.plan(name, cell, seed=seed)
        if plan is not None:
            grasp = self.layer.grasps(name)[plan["grasp_id"]]
            kept.insert(0, {**plan, "grasp": grasp, "serial": self.counters["questions"]})
            del kept[KEPT_PLANS:]
        return Answer(plan, failures, self.layer.sure)

    def target(self, moved=None, removed=(), seed=0):
        return self.ask(placement(self.names, moved, removed), "t0", self.goal, seed=seed)

    def relocation(self, name, cell, moved=None, arm=None, seed=0):
        """From the predicted arm pose; if the free move is the obstacle, from q_ref, as the executor can."""
        where = placement(self.names, moved)
        answer = self.ask(where, name, cell, arm, seed)
        if not answer.sure and (answer.ok or "free_move" in answer.stages) and arm is not None:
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


class HandClear(Hypothetical):
    """M4H and M3H: the guidance of M4 at ``h`` and of M3 at 0.55 m without any knowledge of arm-object contact."""
    Layer = HandOnly


class NoWay(Guide):
    def _free(self, q0, q1, seed, iters=None):
        return [q0, q1]


class NoWays(Hypothetical):
    """M4X and M3X: M4 and M3 without the free moves, so that they differ from M4H and M3H in arm-object contact only."""
    Layer = NoWay


PROBES = 6              # grasps of one nominal question that may be refused at the real height


class Reached(Hypothetical):
    """M3-R: nominal guidance that also asks whether the arm alone can make the move at the real height.

    Every "yes" at 0.55 m names a grasp and a carry route. ``layer``, the executor's own motion layer at
    ``h``, then checks that grasp for that move with the shelf, the joint limits and the source chain
    rules, and with no other object: kept IK solutions, approach, lift, carry along the same route, lower,
    retreat. If no IK branch passes, the grasp is refused for this (object, destination) and the nominal
    question is asked again without it. So reach at ``h`` steers subsets, orders, cells and grasps, while
    everything about the other objects still comes from 0.55 m.

    The chains are cached in ``layer`` and serve the executor later. A refusal is a miss of this finite
    search: it is forgotten at the next pass, which also adds IK starts, and the unguided share stays.
    """

    def __init__(self, view, h, clock, ik_seed, ceiling_relaxed=False, *, layer, probes=PROBES, **options):
        super().__init__(view, h, clock, ik_seed, ceiling_relaxed, **options)
        self.true, self.probes = layer, probes
        self.refused, self.picks, self.passed = {}, {}, {}
        self.counters.update(probes=0, probe_hits=0, probe_refusals=0, probe_cpu_s=0.0)

    def pick(self, name):
        """{grasp: [(branch, end of the lift), ...]} that approach and lift at ``h``, nothing else in the shelf."""
        from ..scene_adapter import S
        if name not in self.picks:
            layer, found = self.true, {}
            table, q0 = layer.grasps(name), layer.env.q_ready
            for gid, kept in layer.solutions(name).items():
                grasp = table[gid]
                at, axis = grasp["position"], grasp["approach"]
                for k in sorted((k for k, q in enumerate(kept) if q is not None),
                                key=lambda k: np.linalg.norm(kept[k] - q0)):
                    try:
                        layer.arm_chain("approach", kept[k], at, [at - axis * S.PRE_DIST], grasp)
                        _, lift = layer.arm_chain("lift", kept[k], at, [at + np.array([0, 0, S.CARRY_LIFT])], grasp)
                    except Failure:
                        continue
                    found.setdefault(gid, []).append((k, lift[-1]))
            self.picks[name] = found
        return self.picks[name]

    def reaches(self, name, gid, route):
        """A branch of this grasp whose arm motion along ``route`` works at ``h``, or None."""
        from ..scene_adapter import S
        key = name, gid, np.asarray(route, float).tobytes()
        if key in self.passed:
            self.counters["probe_hits"] += 1
            return self.passed[key]
        self.counters["probes"] += 1
        layer, grasp, result = self.true, self.true.grasps(name)[gid], None
        at, axis = grasp["position"], grasp["approach"]
        up = at + np.array([0, 0, S.CARRY_LIFT])
        points = [np.array([x, y, up[2]]) for x, y in route[1:]]
        put = np.array([*route[-1], at[2]])
        for branch, lifted in self.pick(name).get(gid, ()):
            try:
                _, carry = layer.arm_chain("carry", lifted, up, points, grasp)
                _, lower = layer.arm_chain("lower", carry[-1], points[-1], [put], grasp)
            except Failure:
                continue
            for distance in RETREATS:
                try:
                    layer.arm_chain("retreat", lower[-1], put, [put - axis * (distance or S.PRE_DIST)], grasp)
                    result = branch
                    break
                except Failure:
                    continue
            if result is not None:
                break
        self.passed[key] = result
        return result

    def _probe(self, call, *args):
        began, layer, env = time.process_time(), self.true, self.true.env
        focus, width = env._focus_i, env._check_width
        try:
            env._check_width = layer.grasps(args[0])[args[1]]["open_width"] if len(args) > 1 else None
            return call(*args)
        finally:
            env._focus_i, env._check_width = focus, width
            self.counters["probe_cpu_s"] += time.process_time() - began

    def _answer(self, name, cell, seed):
        if not self.probes:
            return super()._answer(name, cell, seed)
        can = self._probe(self.pick, name)
        refused = self.refused.setdefault((name, cell), set())
        if not can:
            return Answer(None, [{"stage": "approach", "reason": "no pick at the real height", "objects": []}])
        kept, q0 = self.plans.setdefault((name, cell), []), self.env.q_now()
        for plan in kept:
            if self.layer.holds(plan, q0, seed):
                self.counters["plans_reused"] += 1
                return Answer(plan, sure=self.layer.sure)
        missing = {"stage": "carry", "reason": "refused at the real height", "objects": []}
        for _ in range(self.probes):
            grasps = [(g, None) for g in sorted(can) if g not in refused]
            if not grasps:
                return Answer(None, [missing])
            plan, failures = self.layer.plan(name, cell, grasps, seed=seed)
            if plan is None:
                return Answer(None, failures + [missing] * bool(refused), self.layer.sure)
            sure = self.layer.sure
            if self._probe(self.reaches, name, plan["grasp_id"], plan["carry_xy"]) is not None:
                grasp = self.layer.grasps(name)[plan["grasp_id"]]
                kept.insert(0, {**plan, "grasp": grasp, "serial": self.counters["questions"]})
                del kept[KEPT_PLANS:]
                return Answer(plan, failures, sure)
            self.counters["probe_refusals"] += 1
            refused.add(plan["grasp_id"])
        return Answer(None, [missing])

    def new_pass(self, number):
        """As the parent; what was refused at ``h`` is open again, with new IK starts there too."""
        names = sorted({"t0"} | (self.asked - self.picked)) if self.probes else []
        super().new_pass(number)
        began = time.process_time()
        for name in names:
            more_solutions(self.true, name, self.ik_seed + 1000 * number)
        if self.probes:
            self.refused, self.picks, self.passed = {}, {}, {}
        self.counters["cpu_s"] += time.process_time() - began


class Shared(Hypothetical):
    """M6: guidance at the real height on top of the executor's own arithmetic.

    ``layer`` is the executor's motion layer, built from the same scene at the same height, so its IK
    solutions and arm-only chains are the same numbers. Both layers then fill one cache.
    """

    def __init__(self, view, h, clock, ik_seed, ceiling_relaxed=False, *, layer, **options):
        super().__init__(view, h, clock, ik_seed, ceiling_relaxed, **options)
        if layer.h != self.layer.h or layer.ik_seed != self.layer.ik_seed or any(
                not np.array_equal(layer.initial[n], self.layer.initial[n]) for n in self.names):
            raise RuntimeError("The two layers do not start from the same state")
        self.layer._solved, self.layer._arm_chains = layer._solved, layer._arm_chains
        self.layer.footprint_first = True
