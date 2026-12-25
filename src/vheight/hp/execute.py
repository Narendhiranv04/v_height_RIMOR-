"""Continuous execution under the contact audit, bit-exact prefixes, and replay from scratch.

Rule version ``hp-witness-1`` (protocol section 4): one environment, settled once; every relocation,
then the target transfer; no reset, no teleport. Moves run through the source ``run_plan`` under
``p2.contact.observe_execution``; an inserted free move runs through ``p2.rimor_xy.connector``, so
both use the audit groups and checks of the earlier studies.
"""

from hashlib import sha256
import json
import time

import numpy as np

from . import mounts
from .motion import Motion, PHASES, VIEW_KEYS

RULE = "hp-witness-1"
FREE, CONTACT = "VERIFIED_CONTACT_FREE", "VERIFIED_WITH_CONTACT"
TARGET = "t0"
START_GAP = 1e-6          # rad: a path must begin where the arm is
SEGMENT_GAP = 1e-9        # rad: and be connected
GRASP_TOL = (2e-3, 2e-2)  # m, rad: source tolerance of a chain waypoint
REPLAY_TOL = 1e-6         # m or rad: replayed states against the recorded ones


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def view_hash(view):
    return sha256(canonical({k: view[k] for k in VIEW_KEYS - {"ids"}}).encode()).hexdigest()


def trace_hash(trace):
    return sha256(canonical({k: v for k, v in trace.items() if k != "sha256"}).encode()).hexdigest()


def contact_free(events):
    return all(not group["pairs"] for event in events for group in event["groups"].values())


def penetration(events):
    return max((g["max_penetration_mm"] for e in events for g in e["groups"].values()), default=0.0)


def path_problems(plan, q_now):
    """Structural faults of a plan: phases, start at the present arm pose, connected segments."""
    if tuple(s["phase"] for s in plan["segments"]) != PHASES:
        return ["phases"]
    paths, bad = [np.asarray(s["q"], float) for s in plan["segments"] if s["kind"] != "grip"], []
    if any(p.ndim != 2 or p.shape[1] != 7 or not np.isfinite(p).all() for p in paths):
        return ["path_shape"]
    if np.abs(paths[0][0] - q_now).max() > START_GAP:
        bad.append("start_gap")
    if any(np.abs(a[-1] - b[0]).max() > SEGMENT_GAP for a, b in zip(paths, paths[1:])):
        bad.append("segment_gap")
    return bad


class Execution:
    """Executes plans in ``layer.env`` and records everything a replay needs."""

    def __init__(self, layer):
        self.layer, self.env = layer, layer.env
        self.steps, self.events = [], []
        self.failed = None if layer.start["outcome"] == "VERIFIED" else {
            "step": None, "object": None, "status": "INVALID_START"}
        self.began = float(self.env.data.time)
        self._data = self.env.data

    # -- running

    def _guarded(self, call):
        """Run ``call`` with the clock checked in physics steps and any reset or teleport refused."""
        from ..hv.continuity import no_reset
        env, clock, step, count = self.env, self.layer.clock, type(self.env).step, 0

        def checked(n=1):
            nonlocal count
            count += 1
            if count % 200 == 0:
                clock.check()
            step(env, n)

        env.step = checked
        try:
            with no_reset(env):
                return call()
        finally:
            vars(env).pop("step", None)           # the audits already remove theirs, and this one with it
            if env.data is not self._data:
                raise RuntimeError("Execution left its environment")

    def do(self, plan):
        """Execute one planned move. A failed run accepts no further steps."""
        from ..p2.contact import observe_execution
        from ..scene_adapter import S
        self._ready_for_more()
        env, name, cell = self.env, plan["name"], tuple(plan["goal"])
        bad = path_problems(plan, env.q_now())
        if bad:
            raise ValueError(f"Not a plan for the present state: {bad}")
        before = {n: env.cell_of(n) for n in env.obj_index if n != name}
        cpu, clock_time, events = time.process_time(), float(env.data.time), []
        env._focus(name)
        status = "VERIFIED"
        plan = {**plan}

        def audited():                            # inside _guarded: the audit wraps the step it finds
            with observe_execution(env, S, events):
                env.run_plan(plan)

        try:
            self._guarded(audited)
        except S.GraspFailed as error:
            status = f"GRASP_FAILED:{str(error)[:60]}"
        height = env.objects[env.obj_id(name)]["height"]
        z = float(env.obj_pos(name)[2] - env.table_z - height / 2)
        end = env.cell_of(name)
        moved = sorted(n for n in before if env.cell_of(n) != before[n])
        if status == "VERIFIED" and (end != cell or not abs(z) <= 0.01 or moved):
            status = "EXECUTION_NOT_VERIFIED"
        return self._append({
            "op": "move", "object": name, "dest": list(cell), "grasp": plan["grasp_id"],
            "azimuth": plan["azimuth"], "level": plan["level"], "branch": plan["branch"],
            "segments": [{"phase": s["phase"], "kind": s["kind"], "grip": s["grip"]} if s["kind"] == "grip"
                         else {"phase": s["phase"], "kind": s["kind"], "q": np.asarray(s["q"], float).tolist()}
                         for s in plan["segments"]]},
            events, status, clock_time, cpu, end_cell=None if end is None else list(end), z_err=z,
            displaced=moved, pushed=plan.get("pushed", []))

    def ready(self, path):
        """Execute a free move to ``q_ref`` with the audit and checks of ``rimor_xy.connector``."""
        from ..p2.rimor_xy import connector
        from ..scene_adapter import S
        self._ready_for_more()
        env, path = self.env, np.asarray(path, float)
        if np.abs(path[0] - env.q_now()).max() > START_GAP or np.abs(path[-1] - env.q_ready).max() > SEGMENT_GAP:
            raise ValueError("Not a free move from the present arm pose to q_ref")
        cpu, clock_time, events = time.process_time(), float(env.data.time), []
        expected = {name: env.cell_of(name) for name in env.obj_index}
        env.plan_free_move = lambda *_, **__: [q for q in path]     # execute exactly this path
        try:
            check, _ = self._guarded(lambda: connector(env, S, expected, 0, events))
        finally:
            del env.plan_free_move
        return self._append({"op": "ready", "q": path.tolist()}, events,
                            "VERIFIED" if check["ok"] else check["failure"], clock_time, cpu,
                            check={k: v for k, v in check.items() if k != "direct"})

    def _ready_for_more(self):
        if self.failed:
            raise RuntimeError(f"The run already failed: {self.failed}")
        if self.done():
            raise RuntimeError("The target is already at its goal")

    def _append(self, action, events, status, clock_time, cpu, **result):
        ok = status == "VERIFIED"
        self.steps.append({**action, "after": self.state()})
        self.events += events
        if not ok:
            self.failed = {"step": len(self.steps) - 1, "object": action.get("object"), "status": status}
        return {**{k: v for k, v in action.items() if k not in ("segments", "q")}, **result, "ok": ok,
                "status": status, "contact_free": contact_free(events), "max_penetration_mm": penetration(events),
                "contacts": {g: v["pairs"] for e in events for g, v in e["groups"].items() if v["pairs"]},
                "duration_s": float(self.env.data.time) - clock_time, "cpu_s": time.process_time() - cpu}

    # -- state

    def state(self):
        env = self.env
        return {"objects": {o["name"]: env.data.qpos[a:a + 7].tolist() for o, a in zip(env.objects, env.obj_qadr)},
                "arm": env.q_now().tolist(), "fingers": env.data.qpos[env.grip_qadr].tolist()}

    def state_key(self):
        env = self.env
        objects = np.concatenate([env.data.qpos[a:a + 7] for a in env.obj_qadr])
        return tuple(np.asarray(v, "<f8").tobytes() for v in
                     (objects, env.q_now(), env.data.qpos[env.grip_qadr], self.layer.h))

    def save(self):
        from ..hv.geometry import Snapshot
        return Snapshot(self.env), list(self.steps), list(self.events), self.failed

    def load(self, token):
        snapshot, steps, events, failed = token
        snapshot.restore(self.env)
        self.steps, self.events, self.failed = list(steps), list(events), failed

    # -- result

    def moves(self):
        return [s for s in self.steps if s["op"] == "move"]

    def done(self):
        moves = self.moves()
        return bool(moves) and not self.failed and moves[-1]["object"] == TARGET and \
            moves[-1]["dest"] == list(self.layer.view["goal"])

    def sequence(self):
        return [[s["object"], list(s["dest"])] for s in self.moves() if s["object"] != TARGET]

    def summary(self):
        solved = self.done()
        return {"class": (FREE if contact_free(self.events) else CONTACT) if solved else None,
                "relocations": len(self.sequence()), "sequence": self.sequence(),
                "duration_s": float(self.env.data.time) - self.began, "failed": self.failed,
                "ready_moves": sum(s["op"] == "ready" for s in self.steps),
                "max_penetration_mm": penetration(self.events)}

    def trace(self):
        """JSON-ready record of the run. ``sha256`` covers everything else in it."""
        result = {"rule": RULE, "h": self.layer.h, "ceiling_relaxed": self.layer.ceiling_relaxed,
                  "view_sha256": view_hash(self.layer.view), "steps": list(self.steps),
                  "class": self.summary()["class"]}
        if self.layer.mount != mounts.LEGACY:              # traces of rimor-hp-v1 have no such field
            result["mount"] = self.layer.mount
        return {**result, "sha256": trace_hash(result)}


# ---------------------------------------------------------------------------------------- replay


def static_problems(view, h, trace, max_moves=3):
    """Everything about a trace that can be refused without a simulation."""
    from ..hv.bank import violations
    bad = []
    if trace.get("rule") != RULE:
        bad.append("rule_version")
    if trace.get("sha256") != trace_hash(trace):
        bad.append("trace_hash")
    if trace.get("h") != float(h):
        bad.append("height")
    if trace.get("mount", mounts.LEGACY) != mounts.current():
        bad.append("mount")
    if trace.get("view_sha256") != view_hash(view):
        bad.append("view")
    moves = [s for s in trace["steps"] if s["op"] == "move"]
    if not moves or moves[-1]["object"] != TARGET or list(moves[-1]["dest"]) != list(view["goal"]):
        bad.append("target_not_last")
    sequence = [[s["object"], s["dest"]] for s in moves[:-1]]
    bad += ["grammar:" + v for v in violations(view, sequence) if v != "length"]
    if len(sequence) > max_moves:
        bad.append("grammar:length")
    return bad


def grasp_problems(layer, step):
    """The recorded path must take one of the 32 source grasps of the object where it now stands."""
    env, name = layer.env, step["object"]
    grasp = next((g for g in layer.grasps(name, env.obj_pos(name)).values()
                  if (g["azimuth_deg"], g["grasp_level"]) == (step["azimuth"], step["level"])), None)
    if grasp is None:
        return ["unknown_grasp"]
    by_phase = {s["phase"]: s for s in step["segments"]}
    bad = [] if step["grasp"] == grasp["id"] else ["grasp_id"]
    ep, er = env.pose_error(np.asarray(by_phase["approach"]["q"][-1]), grasp["position"], grasp["R"])
    if ep > GRASP_TOL[0] or er > GRASP_TOL[1]:
        bad.append("grasp_pose")
    if by_phase["close"]["grip"] is not None or any(
            abs(by_phase[p]["grip"] - grasp["open_width"]) > 1e-9 for p in ("open", "release")):
        bad.append("grip_width")
    return bad


def deviation(a, b):
    """Largest absolute difference of two ``Execution.state`` records (m or rad)."""
    if set(a["objects"]) != set(b["objects"]):
        return float("inf")
    pairs = [(a["arm"], b["arm"]), (a["fingers"], b["fingers"])]
    pairs += [(a["objects"][k], b["objects"][k]) for k in a["objects"]]
    return max(float(np.abs(np.subtract(x, y)).max()) for x, y in pairs)


def replay(view, h, trace, *, max_moves=3, allow_untested=False):
    """Run a stored trace in a new environment: no planning, no reset.

    -> {"valid", "class", "problems", "summary", "final_state", "max_deviation"}. ``class`` comes from
    this run's own audit. ``valid`` needs no problem at all and the class the trace claims.
    """
    problems, reached = static_problems(view, h, trace, max_moves), None
    result = {"valid": False, "class": None, "problems": problems, "summary": None,
              "final_state": None, "max_deviation": None}
    if problems:
        return result
    layer = Motion(view, h, ceiling_relaxed=trace["ceiling_relaxed"], allow_untested=allow_untested)
    run, worst = Execution(layer), 0.0
    if run.failed:
        problems.append("invalid_start")
        return result
    for index, step in enumerate(trace["steps"]):
        try:
            if step["op"] == "ready":
                record = run.ready(step["q"])
            else:
                faults = grasp_problems(layer, step)
                if faults:
                    problems += [f"step{index}:{fault}" for fault in faults]
                    break
                record = run.do({"name": step["object"], "goal": tuple(step["dest"]), "grasp_id": step["grasp"],
                                 "azimuth": step["azimuth"], "level": step["level"], "branch": step["branch"],
                                 "segments": [{**s} for s in step["segments"]]})
        except ValueError as error:
            problems.append(f"step{index}:{error}")
            break
        worst = max(worst, deviation(run.steps[-1]["after"], step["after"]))
        if not record["ok"]:
            problems.append(f"step{index}:{record['status']}")
            break
    reached = run.summary()
    if worst > REPLAY_TOL:
        problems.append("state_deviation")
    if reached["class"] != trace["class"]:
        problems.append("class_changed")
    return {**result, "valid": not problems and reached["class"] is not None, "class": reached["class"],
            "summary": reached, "final_state": run.state(), "max_deviation": worst}
