"""Experiment D: five retry policies under one process-CPU budget (protocol §4D).

One query (scene, height, policy) runs in one process. The clock starts before the first environment
is built and is never paused: failed and truncated attempts, bookkeeping and any child process are
charged. Every policy starts with the original plan at the first seed pair, default budget, source
grasp order, and stops at the first VERIFIED_CONTACT_FREE witness, at the CPU limit, or when its
schedule has no attempt left that differs from an earlier one.

`BudgetExceeded` derives from BaseException, so the planner's `except (RuntimeError, ValueError)` and
rimor_xy's `except AdminWall` cannot swallow it. It is raised from SIGPROF (ITIMER_PROF counts process
CPU), so rimor_xy's own SIGALRM (ITIMER_REAL) is untouched.
"""

from contextlib import contextmanager
from itertools import cycle, islice
import resource
import signal
import time

from .bank import query_view
from .config import CF, VERIFIED, ik_params, tagged

POLICIES = ("R1_seeds", "R2_strong", "R3_strong_order", "S1_switch", "S2_switch_strong")
TRUNCATED = "TRUNCATED_BUDGET"
KEEP = ("outcome", "x_bit", "y_bit", "x_fail", "y_fail", "unknown_reason", "failure_class",
        "xy_status", "max_penetration_mm", "ik_actual", "grasp_order_used", "counters", "grasps",
        "ready")

# ---------------------------------------------------------------------------- CPU accounting


def cpu_seconds():
    """User + system CPU of this process and its finished children."""
    child = resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.process_time() + child.ru_utime + child.ru_stime


class BudgetExceeded(BaseException):
    pass


class CpuBudget:
    """CPU seconds since construction, and a timer that interrupts a block at ``limit_s``."""

    TICK, UNWIND = 0.05, 1.0  # seconds of CPU between checks, and after the first interruption

    def __init__(self, limit_s):
        self.limit, self.origin, self.wall = float(limit_s), cpu_seconds(), time.monotonic()
        self.active, self.previous = False, None

    def used(self):
        return cpu_seconds() - self.origin

    def elapsed(self):
        return time.monotonic() - self.wall

    def _tick(self, *_):
        if self.active and self.used() >= self.limit:
            # Raise once and leave time to unwind; fire again only if something swallowed it.
            signal.setitimer(signal.ITIMER_PROF, self.UNWIND, self.UNWIND)
            raise BudgetExceeded

    def disarm(self):
        """Idempotent, so a second call completes a cleanup the timer itself interrupted."""
        self.active = False
        signal.setitimer(signal.ITIMER_PROF, 0)
        if self.previous is not None:
            signal.signal(signal.SIGPROF, self.previous)
            self.previous = None

    @contextmanager
    def armed(self):
        self.previous = signal.signal(signal.SIGPROF, self._tick)
        self.active = True
        signal.setitimer(signal.ITIMER_PROF, max(self.limit - self.used(), 1e-3), self.TICK)
        try:
            yield
        finally:
            self.disarm()

# ---------------------------------------------------------------------------- schedules


def grasp_seed(root_id, attempt):
    """Deterministic per-attempt grasp-order seed; independent of height, so heights stay paired."""
    return int(tagged("policy-grasp", root_id, attempt)[:12], 16)


def schedule(policy, plans, cfg, root_id):
    """Attempts of one policy, in order. ``plans`` is the root's bank (slot 0 = original plan).

    Deterministic repeats are never issued: R1, R2, S1 and S2 end after the last configured seed
    pair. R3 cycles the pairs, because its grasp order is new at every attempt.
    """
    if policy not in POLICIES:
        raise ValueError(f"Unknown policy {policy}")
    pairs = [tuple(pair) for pair in cfg["experiment_D"]["seed_cycle"]]
    plans = sorted(plans, key=lambda p: p["slot"])

    def attempt(plan, pair, budget, order=None):
        return {"slot": plan["slot"], "plan_hash": plan["plan_hash"], "sequence": plan["sequence"],
                "budget": budget, "ik": ik_params(cfg, budget, pair[0]), "rrt_seed": pair[1],
                "grasp_order": order}

    yield attempt(plans[0], pairs[0], "default")
    later = "default" if policy in ("R1_seeds", "S1_switch") else "ikB4"
    if policy == "R3_strong_order":
        for number, pair in enumerate(islice(cycle(pairs), 1, None), 1):
            yield attempt(plans[0], pair, later, grasp_seed(root_id, number))
    elif policy in ("R1_seeds", "R2_strong"):
        for pair in pairs[1:]:
            yield attempt(plans[0], pair, later)
    else:
        for plan in plans[1:]:
            yield attempt(plan, pairs[0], later)
        for pair in pairs[1:]:
            for plan in plans:
                yield attempt(plan, pair, later)

# ---------------------------------------------------------------------------- execution


def run_schedule(attempts, evaluate, limit_s, base_s, multiples, guard, partial=dict):
    """Run attempts until the first CF witness, the CPU limit, or the end of the schedule."""
    budget = CpuBudget(limit_s)
    log, stop = [], "SCHEDULE_EXHAUSTED"
    for number, spec in enumerate(attempts):
        if budget.used() >= budget.limit:
            stop = "BUDGET"
            break
        entry = {"attempt": number, **spec, "cpu_start_s": budget.used(),
                 "wall_start_s": budget.elapsed()}
        try:
            with guard():
                with budget.armed():
                    entry.update(evaluate(spec))
        except BudgetExceeded:
            entry.update(outcome=TRUNCATED, counters=partial())
        except Exception as err:
            entry.update(outcome="UNKNOWN", failure_class="EXCEPTION",
                         unknown_reason=f"EXCEPTION:{type(err).__name__}:{str(err)[:200]}")
        budget.disarm()
        entry.update(cpu_end_s=budget.used(), wall_end_s=budget.elapsed())
        log.append(entry)
        if entry["outcome"] == TRUNCATED:
            stop = "BUDGET"
            break
        if entry["outcome"] == CF:
            stop = "CF_FOUND"
            break
        if entry["outcome"] == "INVALID_START":
            stop = "INVALID_START"
            break
    return {**summarize(log, base_s, multiples), "attempts": log, "stop": stop,
            "limit_cpu_s": budget.limit, "used_cpu_s": budget.used(), "used_wall_s": budget.elapsed()}


def summarize(log, base_s, multiples):
    """Time to the first witness and success per budget, from completed attempts only."""
    result, limit = {"n_attempts": len(log)}, max(multiples) * base_s
    for name, accepted in (("cf", (CF,)), ("verified", VERIFIED)):
        first = next((a for a in log if a["outcome"] in accepted), None)
        end = first["cpu_end_s"] if first else None
        result[f"first_{name}_cpu_s"] = end
        result[f"first_{name}_wall_s"] = first["wall_end_s"] if first else None
        result[f"first_{name}_attempt"] = first["attempt"] if first else None
        result[f"{name}_within"] = {str(m): end is not None and end <= m * base_s for m in multiples}
    result["outcome"] = next((label for label, name in ((CF, "cf"), (VERIFIED[1], "verified"))
                              if result[f"{name}_within"][str(max(multiples))]), "NO_WITNESS_IN_BUDGET")
    result["truncated_attempts"] = sum(a["outcome"] == TRUNCATED for a in log)
    result["late_success"] = bool(result["first_cf_cpu_s"] and result["first_cf_cpu_s"] > limit)
    return result


def run(job, root, ctx):
    from . import jobs, trial

    if job["schedule"] != jobs.schedule_hash(ctx["config"]):
        raise RuntimeError("Seed cycle or IK budgets differ from the manifest")
    view = query_view(root)
    base, multiples = float(job["base_cpu_s"]), job["multiples"]

    stats = {}  # counters of the current attempt; they survive an interruption

    def evaluate(spec):
        stats.clear()
        result = trial.run_trial(view, job["scene_hash"], spec["sequence"], job["h_cm"], spec["ik"],
                                 spec["rrt_seed"], spec["grasp_order"], ctx["store"], stats=stats)
        xy, kept = result["xy"], {k: result.get(k) for k in KEEP}
        if xy is not None:
            kept.update(xy_sha256=trial.record_hash(xy),
                        witnesses=xy["x"]["witnesses"] + xy["y"]["witnesses"])
        return kept

    trial.hook_points()  # imports are done by the parent; nothing below pays for them
    return run_schedule(schedule(job["policy"], job["plans"], ctx["config"], view["ids"]["root_id"]),
                        evaluate, max(multiples) * base, base, multiples, trial.guard,
                        lambda: {"total": dict(stats.get("total", {})), "queries": stats.get("queries", [])})
