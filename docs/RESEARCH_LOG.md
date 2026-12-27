# Research log up to the split into two projects

**Since 2026-12-27 there are two independent projects, each with its own document and log: [1A, height-conditioned RIMOR](projects/1A_height_conditioned_rimor.md) and [1B, analytical planning](projects/1B_analytical_height_planning.md). This file ends here.**

What the last common assignment changed in the picture below ([v4 report](reports/height_planning_v4_report.md), [RIMOR study](reports/rimor_height_v1_report.md)):

- *Confirmed:* the search is faster with matched motion code (0.65 of the time [0.57, 0.73] on crowded scenes with up to five relocations; no gain there with up to three). Contact at the true height also solves more pairs on low shelves (+4.9 points [2.0, 8.3]), which was open below.
- *Repeated on other scenes and corrected:* postures switch with the height (32 of 34 changes). When the number of blocking objects changes, the posture mostly ends by contact of the arm with the shelf, not for lack of an IK solution.
- *Refuted by the frozen rule:* that these switches explain the saved time. The estimate has the predicted sign.
- *Not shown:* that networks which see the height give better first plans, and that RIMOR's learned order saves time over geometry.

The rest is the state after `rimor-hp-v3`, 2026-12-26: [v3 report](reports/height_planning_v3_report.md).

## Scientific question

Given a robot, a scene, a target, a goal and *any* supplied shelf height: how do we quickly find an executable plan with the fewest moved objects, and what does the height change about that plan? Height is an input. It is never chosen.

## Established

Simulation, one robot, one shelf model.

- **Below 0.47 m, predicting arm-object contact at the true height gives plans sooner, beyond what reach gives.** Found after the fact in v2. In v3 a frozen test on new scenes gave an interaction of −6.9 s [−11.3, −3.0]; a cleaner test, run after the review, gave −5.9 s [−10.8, −1.8].
- **Front step and cabinet do not matter in this model.** The planner's arm ceiling does, at 0.47 m and below.
- **Three moves are not enough for most of the remaining failures.** Four or five solve 30 of v2's 39 misses, and 14 of the 18 new misses that were tried. The rest is unknown.
- **The search over clearance fields beats the frozen baseline M6F**: 0.91 [0.83, 0.96] on ordinary scenes, 0.62 [0.48, 0.75] on difficult ones (97.5%). That baseline was too weak.

## Supported, but found or tested after the scenes were open

- Against a stronger baseline (M6G) the bare search M7X needs 0.91 [0.84, 0.95] and 0.74 [0.59, 0.89] of the time. Part of this is software (batched carries). On the original generator's scenes no gain is shown.
- The gain is largest where many objects must move, though not in a steady line.
- **Height acts like a switch between arm postures.** 19 of 20 changes in the number of blocking objects, 24 old scenes, straight target transfers only. Consistent with the first finding, but no test links the two.

## Open

- Does contact at the true height finally solve *more* pairs than reach explains? Planned test +6.2 points [1.1, 11.6], but it also contained free-move checks. Clean test +3.2 [−1.7, 8.8].
- Which part of M7X gives its gain. The ablation only removed parts that do not help.

## Hypotheses

1. The switch heights are set by the front edge of the board and the elbow, so a measured mount moves them but keeps the effect.
2. Asking slow postures of obstructing objects earlier removes most of M7X's regressions.
3. In crowded shelves the bottleneck is storage space; moving an object twice would help. Not separated from order and access so far.
4. The effect exists for other arms with an elbow above the shelf.

## Dropped

- Smooth change of clearance with "critical heights": the margins hardly move along one posture.
- An IK atlas over height: IK is not the main cost.
- Learning from failed moves, ranking cells, reasoning about free moves inside the search: no measurable gain.
- M6F as the strongest baseline.

## Proposed contribution

A controlled study of how shelf height changes rearrangement plans, with a plausible mechanism (postures switch, sets of blocking objects follow), and a simple planner that uses it: bound each motion by its hand part, which no height can change, and compute only the motions that can still be optimal.

## Strongest existing alternative

REAP (arXiv 2610.23973): stored shelf motions with the cells they hit, and a learned search order. A complete table for one height costs 11 to 43 s here, more than a whole solve. It pays off only for many queries at the same height. **No direct comparison was run.** One of two possibly relevant patents (US 11787052) could not be opened.

## What a sceptical reviewer would attack first

1. That the gain comes from the search and not from the software. My first baseline was too weak, and the second still lacks some batching.
2. That objects are full-height columns, which makes the planar shadow exact.
3. One robot, one shelf, no hardware, an assumed mount.

## Assessment

**B, an experimental study of geometry-conditioned planning, after more work (D).** Not a methods paper yet. Next step: measure the rig with the [checklist](reports/HP3_mounting.md) and repeat the clean 2 × 2 study on the measured geometry, on new scenes, with enough pairs to settle final coverage. For each pair, record whether a posture switch changed the blocking objects.
