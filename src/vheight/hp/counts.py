"""Optional cost counters of one query: how often each kind of work is done and what it costs.

``with counted() as counts: solve(...)`` wraps the motion layer, the guidance and the executor from outside;
without it nothing here is touched. Decisions do not change: every wrapper passes arguments and results on.

CPU time is exclusive: a stack holds the running part, and time goes to the part on top. Parts are
``(role, kind)`` with role guidance, executor or replay. The most frequent calls (collision checks, one step of
sequential IK) are all counted, but only every ``EVERY``-th is timed; their seconds are part of the seconds of
the part that made them. ``report()`` also estimates what the counting itself cost.
"""

from contextlib import contextmanager
import time

EVERY = 17
LEAVES = ("static", "object", "ik")            # _static_hits, _object_hits, env.ik
FREE = "VERIFIED_CONTACT_FREE"


class Part:
    __slots__ = ("role", "kind", "cpu_s", "calls", "n", "leaf", "leaf_s")

    def __init__(self, role, kind):
        self.role, self.kind, self.cpu_s, self.calls, self.n = role, kind, 0.0, 0, {}
        self.leaf, self.leaf_s = dict.fromkeys(LEAVES, 0), dict.fromkeys(LEAVES, 0.0)

    def add(self, name, value=1):
        self.n[name] = self.n.get(name, 0) + value

    def record(self):
        found = {"cpu_s": self.cpu_s, "calls": self.calls, **self.n}
        for leaf in LEAVES:
            if self.leaf[leaf]:
                found[leaf], found[leaf + "_s"] = self.leaf[leaf], self.leaf_s[leaf]
        return found


class Counts:
    def __init__(self, now=time.process_time):
        self.now, self.parts, self.stack, self.switches = now, {}, [], 0
        self.first, self.guide, self.layer = None, None, None
        self.top = self.part("other", "other")
        self.mark = now()

    def part(self, role, kind):
        key = role, kind
        if key not in self.parts:
            self.parts[key] = Part(role, kind)
        return self.parts[key]

    def enter(self, role, kind):
        part, t = self.part(role or self.top.role, kind), self.now()
        self.top.cpu_s += t - self.mark
        self.stack.append(self.top)
        self.top, self.mark = part, t
        part.calls += 1
        self.switches += 1
        return part

    def leave(self):
        t = self.now()
        self.top.cpu_s += t - self.mark
        self.top, self.mark = self.stack.pop(), t

    def timed(self, call, kind, role=None, note=None):
        """``call`` with its time under ``kind``. ``role``: a name, a function of the first argument, or None
        for the role of the caller."""
        def wrapped(*args, **options):
            part = self.enter(role(args[0]) if callable(role) else role, kind)
            try:
                if note:
                    note(part, *args, **options)
                return call(*args, **options)
            finally:
                self.leave()
        return wrapped

    def leaf(self, call, name):
        def wrapped(*args, **options):
            top = self.top
            n = top.leaf[name] = top.leaf[name] + 1
            if n % EVERY:
                return call(*args, **options)
            t = self.now()
            try:
                return call(*args, **options)
            finally:
                top.leaf_s[name] += EVERY * (self.now() - t)
        return wrapped

    # -- results

    def snapshot(self):
        t = self.now()
        self.top.cpu_s += t - self.mark
        self.mark = t
        found = {"parts": {f"{role}.{kind}": p.record() for (role, kind), p in self.parts.items()},
                 "switches": self.switches}
        if self.guide is not None:
            found["guidance"] = dict(self.guide.counters)
        return found

    def report(self):
        """``first``: at the first confirmed plan (or None); ``end``; ``overhead_s``: estimate for the whole query."""
        end = self.snapshot()
        leaves = sum(p.leaf[k] for p in self.parts.values() for k in LEAVES)
        probe, idle = Counts(self.now), lambda q: None
        timed, leaf, rounds = probe.timed(idle, "x", "x"), probe.leaf(idle, "static"), 2000

        def cost(call):
            t = time.process_time()
            for _ in range(rounds):
                call(None)
            return (time.process_time() - t) / rounds
        base = cost(idle)
        overhead = self.switches * (cost(timed) - base) + leaves * (cost(leaf) - base)
        return {"first": self.first, "end": end, "overhead_s": max(overhead, 0.0)}


@contextmanager
def counted():
    """Install the counters for the queries inside the block."""
    from . import execute, hypo, motion, plan
    from ..scene_adapter import BaseEnv, S
    counts, undo = Counts(), []
    timed, leaf = counts.timed, counts.leaf

    def patch(owner, name, value):
        undo.append((owner, name, name in vars(owner), vars(owner).get(name)))
        setattr(owner, name, value)

    def role(layer):
        return "replay" if counts.top.role == "replay" else "guidance" if isinstance(layer, hypo.Guide) else "executor"

    # one environment: the wrappers sit on the instance, as the layer's own do
    build = timed(motion.Motion.__init__, "build", role)

    def init(layer, *args, **options):
        build(layer, *args, **options)
        env = layer.env
        env._static_hits, env._object_hits = leaf(env._static_hits, "static"), leaf(env._object_hits, "object")
        env.chain = timed(env.chain, "chain")
        env.plan_carry_xy = timed(env.plan_carry_xy, "carry_route")

    def rows(part, layer, grasps, known=None):
        old = sum(q is not None for gid in grasps for q in (known or {}).get(gid, []))
        part.add("rows", old + len(grasps) * (5 + layer.n_random))

    def tuned(source):
        def tune(env):
            source(env)
            env.ik = leaf(env.ik, "ik")
        return tune

    patch(motion.Motion, "__init__", init)
    patch(motion.Motion, "_solve", timed(motion.Motion._solve, "batched_ik", role, rows))
    patch(motion.Motion, "_no_room", timed(motion.Motion._no_room, "hand_room", role))
    patch(hypo.Guide, "_no_room", timed(hypo.Guide._no_room, "hand_room", role))
    patch(motion.Motion, "_in_the_way", timed(motion.Motion._in_the_way, "chain_objects", role))
    patch(hypo.Guide, "_touches", timed(hypo.Guide._touches, "chain_objects", role))
    patch(hypo, "quick_ik", tuned(hypo.quick_ik))
    patch(plan, "quick_ik", tuned(plan.quick_ik))

    # searches: the planner class is shared by carry routes and free moves; the part on top says which
    free, plan_path = timed(BaseEnv.plan_free_move, "free_move"), S.RRTConnect.plan

    def free_move(env, *args, **options):        # calls itself once with the columns it starts in excused
        return (source_free if getattr(env, "_in_free", False) else free)(env, *args, **options)

    def path(planner, *args):
        found, part = plan_path(planner, *args), counts.top
        part.add("straight" if planner.stats["direct"] else "straight_only" if not planner.max_iters else "searches")
        part.add("iterations", planner.stats["iters"])
        return found

    source_free = BaseEnv.plan_free_move
    patch(BaseEnv, "plan_free_move", free_move)
    patch(S.RRTConnect, "plan", path)
    patch(S, "shortcut", timed(S.shortcut, "smoothing", note=lambda part, path, edge_free, iters=300, seed=None:
                               part.add("rounds", iters)))

    # guidance, executor, replay
    ready = timed(hypo.Hypothetical.__init__, "lookups", "guidance")

    def asked(guide, *args, **options):
        ready(guide, *args, **options)
        counts.guide = guide

    patch(hypo.Hypothetical, "__init__", asked)
    patch(hypo.Hypothetical, "ask", timed(hypo.Hypothetical.ask, "lookups", "guidance"))
    patch(hypo.Hypothetical, "new_pass", timed(hypo.Hypothetical.new_pass, "lookups", "guidance"))
    patch(plan.Executor, "attempt", timed(plan.Executor.attempt, "lookups", "executor"))
    for name in ("do", "ready"):
        patch(execute.Execution, name, timed(getattr(execute.Execution, name), "execution"))
    source_step = BaseEnv.step

    def step(env, n=1):
        counts.top.add("physics_steps", n)
        return source_step(env, n)

    patch(BaseEnv, "step", step)
    again = timed(execute.replay, "lookups", "replay")

    def replay(*args, **options):
        found = again(*args, **options)
        if counts.first is None and found["valid"] and found["class"] == FREE:
            counts.first = counts.snapshot()
        return found

    patch(execute, "replay", replay)
    try:
        yield counts
    finally:
        for owner, name, own, value in reversed(undo):
            setattr(owner, name, value) if own else delattr(owner, name)
