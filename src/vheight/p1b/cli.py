"""One query: the best verified rearrangement for a scene at a given shelf height.

    python -m vheight.p1b.cli --scene SCENE.json --height 0.43 [--budget 93.72] [--first] [--trace OUT.json] [--json OUT.json]
    python -m vheight.p1b.cli --scene SCENE.json --height 0.43 --replay OUT.json

``--height``  shelf board above the floor in metres. The base plate of the arm is 0.12 m above the floor.
``--budget``  CPU seconds. The first plan is kept, the rest of the time goes into plans with fewer relocations. ``--first`` ends with it.
``--trace``   the whole robot motion. ``--replay`` executes a stored one again from the start of the scene.

Ends before the budget if the plane alone shows that no plan has fewer relocations, at any height.
Prints every verified plan with its time. A plan counts, is written and gives exit status 0 only if its verification ended within the
budget. The program itself may return a little later, because a verification that has begun is not cut short. "No plan" is UNKNOWN, never infeasible. Needs the simulator and the source checkout.
"""

import argparse
import json
from pathlib import Path
import sys

from ..hp import heights, mounts
from ..hp.cli import describe, read_view

DEFAULT, MOVES, BUDGET = "JD", 8, 93.72


def main(argv=None):
    from . import arms, grammar
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scene", required=True)
    ap.add_argument("--height", type=float, required=True)
    ap.add_argument("--budget", type=float, default=BUDGET)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--max-moves", type=int, default=MOVES)
    ap.add_argument("--method", choices=[*grammar.VARIANTS], default=DEFAULT)
    for name in ("trace", "json", "replay"):
        ap.add_argument("--" + name)
    ap.add_argument("--first", action="store_true")
    a = ap.parse_args(argv)
    try:
        arms.select()
        mounts.select(mounts.FLOOR)
        heights.check(a.height, ceiling_relaxed=True)
        view, stored = read_view(a.scene), json.loads(Path(a.replay).read_text()) if a.replay else None
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(f"Bad input: {error}", file=sys.stderr)
        return 2
    if stored:
        check = grammar.parts(a.method).replay(view, a.height, stored, max_moves=a.max_moves)
        print("Replay", f"reproduces {check['class']}" if check["valid"] else f"does not hold: {check['problems']}")
        return 0 if check["valid"] else 1
    from ..hp.plan import solve
    result = solve(view, a.height, a.budget, a.seed, "M7X", ceiling_relaxed=True, max_moves=a.max_moves, first_only=a.first, in_time=True, use=grammar.parts(a.method, prove=True))
    trace, result["method"] = result.pop("trace"), a.method + str(a.max_moves)
    print(describe(result))
    for i in result["incumbents"]:
        print(f"  verified after {i['confirmed_cpu_s']:.1f} s: {i['relocations']} relocation(s), {i['duration_s']:.1f} s of motion" + (", too late, not used" if i["confirmed_cpu_s"] > a.budget else ""))
    print(f"  returned after {result['cpu_s']:.1f} CPU s")
    if a.trace and trace:
        Path(a.trace).write_text(json.dumps(trace))
    if a.json:
        Path(a.json).write_text(json.dumps(result))
    return 0 if result["solved"] else 1


if __name__ == "__main__":
    sys.exit(main())
