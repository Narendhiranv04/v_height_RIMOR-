"""One query from the command line.

    python -m vheight.hp.cli --scene scene.json --height 0.475 [--budget 93.72] [--seed 0] [--method M6]
        [--mount floor_cabinet] [--arm-ceiling] [--max-moves 3] [--polish] [--record frozen.json] [--trace out.json]
    python -m vheight.hp.cli --scene scene.json --height 0.475 --replay out.json

The scene is a query view or a full root; a root is reduced to its query view. ``--record`` is the
frozen decision {"sequence": ...} or bank {"plans": ...} that M1 and M2 need. The height is the
elevation of the shelf floor in metres.

``--mount``: ``floor_cabinet`` keeps the cabinet and its front step on the floor; ``translated`` is the shelf of
the first height study. ``--arm-ceiling`` adds that study's planning-only slab above the tallest object, which
belongs to no real part. A replay takes both from the trace. Prints a short text, then one JSON line.
Exit status: 0 solved or replayed, 1 not solved, 2 bad input.
"""

import argparse
import json
from pathlib import Path
import sys

from . import heights, mounts
from .motion import VIEW_KEYS, check_view
from .streams import MAX_MOVES, METHODS

BUDGET = 93.72
CHECK_ITERS = 1000


def read_view(path):
    """Query view of a scene file. Everything else in a root is dropped before any method runs."""
    from ..hv.bank import query_view
    scene = json.loads(Path(path).read_text())
    if not VIEW_KEYS <= set(scene):
        raise ValueError(f"Not a scene, missing: {sorted(VIEW_KEYS - set(scene))}")
    return check_view(query_view(scene))


def target_alone(view, h, budget_s=30.0, ceiling_relaxed=False):
    """Evidence for an unsolved query, outside the solve: does the target move plan at ``h`` with every
    other object removed? Either answer leaves the query UNKNOWN."""
    from .clock import Clock, Deadline
    from .hypo import Hypothetical
    clock = Clock(budget_s)
    try:
        hypo = Hypothetical(view, h, clock, ceiling_relaxed=ceiling_relaxed, carry_iters=CHECK_ITERS, free_iters=CHECK_ITERS)
        answer = hypo.target(removed=[n for n in hypo.names if n != "t0"])
    except Deadline:
        return {"plans": None, "stages": {}, "cpu_s": clock.spent(), "evidence": "UNKNOWN"}
    return {"plans": answer.ok, "stages": answer.stages, "cpu_s": clock.spent(), "evidence": "UNKNOWN"}


def describe(result):
    lines = [f"{result['method']} at shelf height {result['h']:g} m, seed {result['seed']}: "
             f"{result['cpu_s']:.1f} of {result['budget_s']:g} CPU s, stopped: {result['stop_reason']}"]
    if result["solved"]:
        lines.append(f"Plan with {result['relocations']} relocation(s), {result['duration_s']:.1f} s of motion, "
                     "contact-free and replayed:")
        lines += [f"  {k}. move {name} to cell {tuple(cell)}" for k, (name, cell) in enumerate(result["sequence"], 1)]
        lines.append(f"  {len(result['sequence']) + 1}. move the target to the goal")
        return "\n".join(lines)
    failure = result["failure"]
    where = f"{failure['stage']}" + (f" of {failure['object']}" if failure.get("object") else "")
    named = f", objects involved: {', '.join(failure['objects'])}" if failure["objects"] else ""
    lines.append(f"No plan found. Furthest attempt stopped at: {where}{named}. This is UNKNOWN, not infeasible.")
    alone = result.get("target_alone")
    if alone:
        text = {True: "plans", False: "was not planned either", None: "was not decided in time"}[alone["plans"]]
        lines.append(f"Check outside the solve: the target move without any other object {text} at this height.")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scene", required=True)
    ap.add_argument("--height", type=float, required=True, help="shelf-floor elevation in metres")
    ap.add_argument("--budget", type=float, default=BUDGET, help="CPU seconds")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--method", choices=METHODS, default="M6")
    ap.add_argument("--mount", choices=mounts.MOUNTS, default=mounts.FLOOR)
    ap.add_argument("--arm-ceiling", action="store_true", help="plan with the virtual slab above the objects")
    ap.add_argument("--max-moves", type=int, default=MAX_MOVES)
    ap.add_argument("--record", help="frozen decision or bank, M1 and M2 only")
    ap.add_argument("--polish", action="store_true", help="use the remaining time to shorten the motion")
    ap.add_argument("--trace", help="write the replayable trace of the plan here")
    ap.add_argument("--replay", help="replay a stored trace instead of planning")
    args = ap.parse_args(argv)
    try:
        stored = json.loads(Path(args.replay).read_text()) if args.replay else None
        mounts.select(stored.get("mount", mounts.LEGACY) if stored else args.mount)
        relaxed = stored["ceiling_relaxed"] if stored else not args.arm_ceiling
        heights.check(args.height, ceiling_relaxed=relaxed)
        view = read_view(args.scene)
        record = json.loads(Path(args.record).read_text()) if args.record else None
        if (record is not None) != (args.method in ("M1", "M2")) and not args.replay:
            raise ValueError("--record is needed for M1 and M2 and refused for the other methods")
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(f"Bad input: {error}", file=sys.stderr)
        return 2
    if args.replay:
        from .execute import replay
        check = replay(view, args.height, stored, max_moves=args.max_moves)
        print(f"Replay {'reproduces ' + check['class'] if check['valid'] else 'does not hold: ' + str(check['problems'])}")
        print(json.dumps({k: check[k] for k in ("valid", "class", "problems", "max_deviation")}))
        return 0 if check["valid"] else 1
    from .plan import solve
    result = solve(view, args.height, args.budget, args.seed, args.method, record=record,
                   max_moves=args.max_moves, polish=args.polish, ceiling_relaxed=relaxed)
    trace = result.pop("trace")
    if not result["solved"] and result["stop_reason"] != "INVALID_START":
        result["target_alone"] = target_alone(view, args.height, ceiling_relaxed=relaxed)
    if args.trace and trace:
        Path(args.trace).write_text(json.dumps(trace))
    print(describe(result))
    print(json.dumps(result))
    return 0 if result["solved"] else 1


if __name__ == "__main__":
    sys.exit(main())
