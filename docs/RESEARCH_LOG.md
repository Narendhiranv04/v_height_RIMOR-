# Living research log: planning at a given shelf height

Current study: `rimor-hp-v3`, from 2026-12-26 12:13 IST. Budget 48 CPU-hours, 6 single-thread workers, 16 hours elapsed. Local branch `hp-v3-obstruction`, no push.

## Question

Given a robot, a scene, a target, a goal and *any* supplied shelf height: how do we quickly find an executable plan with the fewest moved objects? Height is an input. It is never chosen.

## Established

- M6 reaches a first verified plan in 78% of M4's mean capped time; most of that is less repeated computation ([v2 report](reports/height_planning_v2_report.md)).
- On low shelves, contact predicted at the true height solves pairs that a 0.55 m guide with a reach check misses. The controls that explain this were post hoc.

## New in v3, development evidence (old v2 scenes, not a test)

- **Most of M6's failures cannot be fixed by a better three-move planner.** Of the 38 pairs that nobody solved, the smallest set of objects that frees the target has 4 or 5 objects in 30, and 2 or 3 in 8. The target alone is reachable in all 38. (Capped search with three IK seeds: evidence, not proof.) The reachable ceiling at three moves is therefore about 316 of 346.
- **The smallest set grows with height in the same scene**, e.g. 3, 4 and 5 objects.
- **The source treats every object as a full-height column.** So "object j blocks this arm motion" is a statement about the planar shadow of the motion.

## Hypotheses

1. The shadow of a motion, computed once, answers every object at every cell, and turns the choice of objects, order and cells into a table search.
2. The hand and carried object are tested in the plane by the source. What fails there fails at every height: a proof, and a lower bound on moves.
3. IK depends on the absolute height of the fingers only, so one atlas serves all shelf heights and object heights.

## What a skeptical reviewer would attack first

- That the gain is software speed, not a method.
- That column objects ("no overpass") make the planar shadow exact, which is a property of this benchmark.
