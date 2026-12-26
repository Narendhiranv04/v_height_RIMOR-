# Living research log: planning at a given shelf height

State after `rimor-hp-v3`, 2026-12-26. Local branch `hp-v3-obstruction`, not pushed. Full results: [v3 report](reports/height_planning_v3_report.md).

## Scientific question

Given a robot, a scene, a target, a goal and *any* supplied shelf height: how do we quickly find an executable plan with the fewest moved objects, and what does the height change about that plan? Height is an input. It is never chosen.

## Established

Simulation, one robot, one shelf model.

- **Height matters through contact, not through reach** (below 0.47 m). Found after the fact in v2, confirmed on new scenes in v3 with a frozen protocol: interaction +6.2 points [1.1, 11.6] and −6.9 s [−11.3, −3.0].
- **Front step and cabinet do not matter in this model.** The planner's arm ceiling does, at 0.47 m and below.
- **Three moves are not enough for most of the remaining failures.** Four or five solve 30 of v2's 39 misses, and 14 of the 18 new misses that were tried.
- **The search over clearance fields beats the frozen baseline M6F**: 0.91 [0.83, 0.96] on ordinary scenes, 0.62 [0.48, 0.75] on difficult ones (97.5%).

## Supported, but found or tested after the scenes were open

- Against a stronger baseline (M6G) the bare search M7X needs 0.91 [0.84, 0.95] and 0.74 [0.59, 0.89] of the time.
- The gain grows with the number of moves.
- **Height is a switch between arm postures.** 19 of 20 changes in the number of blocking objects, 24 old scenes.

## Hypotheses

1. The switch heights are set by the front edge of the board and the elbow, so a measured mount moves them but keeps the effect.
2. Asking slow postures of obstructing objects earlier removes most of M7X's regressions.
3. In crowded shelves the bottleneck is storage space; moving an object twice would help.
4. The effect exists for other arms with an elbow above the shelf.

## Dropped

- Smooth change of clearance with "critical heights": the margins hardly move along one posture.
- An IK atlas over height: IK is not the main cost.
- Learning from failed moves, ranking cells, reasoning about free moves inside the search: no measurable gain.
- M6F as the strongest baseline.

## Proposed contribution

A controlled study of how shelf height changes rearrangement plans, with its mechanism (postures switch, sets of blocking objects follow), and a simple planner that uses it: bound each motion by its hand part, which no height can change, and compute only the motions that can still be optimal.

## Strongest existing alternative

REAP (arXiv 2610.23973): stored shelf motions with the cells they hit, and a learned search order. A complete table for one height costs 11 to 43 s here, more than a whole solve. It pays off only for many queries at the same height. **No direct comparison was run.** One of two possibly relevant patents (US 11787052) could not be opened.

## What a sceptical reviewer would attack first

1. That the gain comes from the search and not from the software. My first baseline was too weak.
2. That objects are full-height columns, which makes the planar shadow exact.
3. One robot, one shelf, no hardware, an assumed mount.

## Assessment

**B, an experimental study of geometry-conditioned planning, after more work (D).** Not a methods paper yet. Next step: measure the rig with the [checklist](reports/HP3_mounting.md) and repeat the 2 × 2 study on the measured geometry.
