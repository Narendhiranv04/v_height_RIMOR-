# Module contract for `src/vheight/hp/` (`rimor-hp-v1`)

Written by the lead. Changes go through the lead. `src/vheight/hv`, `p2`, `p3`, `ik.py`, `scene_adapter.py` are imported and never edited.

## Data

- `view`: `hv.bank.query_view(root)`. Nothing else of a root may reach a method.
- `h`: shelf-floor elevation in metres (float). `heights.pose(h) -> (0.0, h - 0.55)` is the pose given to `scene_adapter.build_at`. It rejects non-finite values and values outside the documented region (`allow_untested=True` for calibration).
- `sequence`: `[[object_id, [row, col]], ...]`, relocations only.
- Grasps keep the source ids 0–31 and source geometry.

## `clock.py`

`Clock(budget_s)`: `process_time` based. `spent()`, `left()`, `check()` raises `Deadline`. The clock starts before the environment is built; module import and the cached nominal `q_ref` are outside it. Long loops call `check()` at least every 0.5 s where the source functions allow it. The runner has its own wall watchdog.

## `motion.py`

```python
layer = Motion(view, h, clock, ik_seed=7, ceiling_relaxed=False)
layer.env                      # settled environment, arm at q_ref
layer.solutions(name)          # {grasp_id: [q, ...]} for the object at its INITIAL pose; batched, cached
layer.plan(name, cell, grasps=None, seed=0, first=True)
    # plans from the environment's current state with all other objects where they are now.
    # grasps: ordered [(grasp_id, branch or None), ...]; None = source order, all branches.
    # -> (plan or None, failures); plan is a dict that source run_plan accepts, plus "branch"
    # failure: {"grasp": int, "branch": int|None, "stage": str, "kind": str, "objects": [str]}
layer.free_to_ready(seed)      # joint path or None
```

Stages: `ik, approach, free_move, lift, carry_route, carry, lower, retreat`. `kind`: `no_solution, reach, structure, object, jump, route`.
Every path must come from, or be checked by, the pinned source functions (`chain`, `plan_free_move`, `plan_carry_xy`, `_static_hits`, `_object_hits`) with source margins and the pre-shaped fingers (`_check_width`).

## `execute.py`

```python
run = Execution(layer)
run.do(plan) -> record         # source run_plan under the contact audit + source step checks; appends to the trace
run.ready(path) -> record      # executed free move to q_ref, audited, displacement and arm-error checks as in rimor_xy.connector
run.state_key()                # hashable: object poses, arm, fingers, h
run.save() / run.load(token)   # bit-exact (hv.geometry.Snapshot), trace included
run.summary()                  # {"class": VERIFIED_CONTACT_FREE | VERIFIED_WITH_CONTACT | None, "relocations", "duration_s", "failed", ...}
run.trace()                    # everything needed to replay: joint paths, grips, order, h, rule version
replay(view, h, trace)         # new environment, no planning, no reset; -> summary, final state, max deviation
```

`replay` recomputes the class from its own audit and never trusts the stored one.

## Result of one query (`solve(view, h, budget_s, seed, method) -> dict`)

`solved`, `class`, `sequence`, `relocations`, `duration_s`, `first_solution_cpu_s`, `best_cpu_s`, `incumbents` (every improvement with its CPU time), `cpu_s`, `stop_reason`, `failure` (stage, objects, evidence class `UNKNOWN`), `counters`, `candidates` (compact search trace), `trace` (private, separate file).
