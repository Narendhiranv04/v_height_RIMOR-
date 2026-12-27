# Project 1B: analytical planning at a given shelf height

Rearrangement with one fixed-base arm, side grasps and a shelf at a given height, without any learned part. State: 2026-12-27. Evidence: [report v4](../reports/height_planning_v4_report.md), [v3](../reports/height_planning_v3_report.md), [v2](../reports/height_planning_v2_report.md), [v1](../reports/height_planning_v1_report.md).

## 1. What we understand

**Height acts mostly by switching arm postures on and off.** A posture that works sweeps nearly the same area over the shelf at every height at which it works. So its set of blocking objects stays the same, and the smallest *number* of objects in the way of a straight carry changes when a posture begins or stops to work.

This number is a property of the sampled straight carries, **not the number that must be moved**: verified plans go around and move fewer objects in 69 of 201 solved low pairs.

| | 32 scenes, new to the question (opened in v3) | 24 scenes, where it was found |
|---|---|---|
| Changes in the smallest number of blocking objects caused by a posture switch | 32 of 34 | 19 of 20 |
| Working postures with one height interval | 87% | 87% |
| Intervals with one blocking set throughout | 93% | 97% |
| Pieces of the map from height to minimal blocking sets, over 53 cm | 4.7 | 2.8 |
| Posture intervals that give the smallest number at every height | 2.3 | 2.1 |

Two corrections to the first reading of "19 of 20":

- **It is not mainly about inverse kinematics.** Where the switch changes the number of objects, the posture ends by contact of the arm with the shelf in 33 of 51 cases of both samples. In 9 the IK solution jumps along the path, in 6 the arm meets itself, and in 2 the posture at the grasp cannot be followed further.
- **Part of it is built in.** The hand moves with the shelf, so its share of the swept area cannot change with the height at all. What is empirical is that the arm above the elbow adds little.

## 2. What exists

- **M7S / M7X**: computes for each motion which objects block it, and searches over these sets. Repairs a plan where it failed.
- A lower bound on relocations that holds at every height: only hand and carried object, no arm.
- Executor with free moves, contact checks and replay. Tools that follow postures through the heights (`tracks`, `intervals`, `mechanism`).

## 3. Evidence

| Claim | Evidence | Strength |
|---|---|---|
| The search is faster on crowded scenes with up to five relocations | 0.65 of the time [0.57, 0.73], +11.7 points solved; planned test, 166 new scenes | strong, against my own baselines only |
| … and with up to three relocations | 0.98 [0.93, 1.04], 43 against 44 of 80 solved | **no gain** |
| Contact and the true height work together | interaction 4.0 s [1.8, 6.2], 204 new scenes. Height alone saves nothing measurable, contact alone 2.3 s [0.2, 4.5] | strong for random layouts, nothing shown on the original generator |
| Postures switch, sets stay | table above | repeated on other scenes with the same code and robot |
| Switches explain the time saved by guidance at the true height | 5.7 s [−0.2, 12.1] | **refuted by the frozen rule**; the estimate has the predicted sign |
| Switches decide which plans survive a change of 3 cm | plan from below works above the switch in 7 of 33 cases, in matched windows without a switch in 27 of 33 | clear, planned, on opened scenes, a third of them the scenes of the first finding |

## 4. Strongest objections

1. **A trivial method may be enough.** Copying the smallest sets from the nearest of a few stored heights was 94 to 98% right, and better than an earlier reasoning over intervals (84 to 96%, 24 scenes), which missed postures between its samples. A map with so few pieces is easy to copy. Any interval method must beat this.
2. **Faster geometry has little left to give.** Where M7S solves a crowded pair, guidance takes 4.2 of 14.5 s. If it cost nothing and the same pairs were solved, the capped mean would fall only from 26.9 to 23.3 s. A gain must come from the 52 pairs that fail.
3. **One query has one height.** Knowledge about other heights is worth nothing for it, unless it was computed beforehand or the height is uncertain.
4. Baselines are my own. REAP and other published planners were not run.
5. One arm, one shelf, columns of full height, unmeasured mounting, no hardware.
6. "Piecewise constant with few pieces" is almost trivial as a theorem. The number of pieces is an observation, not a law.

## 5. Open hypotheses

| | Hypothesis | Would be refuted by |
|---|---|---|
| H1 | Motions of the arm alone, stored once with their height intervals, serve every scene and height | a library that needs more than a few hours or misses over 5% of what direct computation finds |
| H2 | Such a library solves crowded pairs that now fail | no gain even if the table costs nothing (**cheap to test, see 8**) |
| H3 | Plans chosen for a wide height interval survive errors of a few centimetres in the measured height | no difference in survival against ordinary plans |
| H4 | Intervals can be certified between sampled heights | margins too small for a bound on the arm's motion per centimetre |
| H5 | The structure holds for another arm with its elbow above the shelf | a second robot model with many crossings |
| H6 | In the failing pairs the bottleneck is where to put objects, not which ones to move. The rows of v4 cannot tell: nearly all recorded failures there are random tries | most of them solved with free parking cells outside the shelf only by changing the sets |

## 6. Proposed method: motions with height intervals

This is a proposal. None of it has been built.

**Objects.** A realisation *r* is a grasp, a posture branch, a start cell, an end cell and a route. Without movable objects it works on a set of heights *I(r)*, mostly one interval. Its planar shadow *s(r)* says which cells must be empty. Both depend on robot, shelf and cells, **not on the scene**, up to the size of the carried object.

**Offline, once per robot and shelf.** Follow each realisation through the heights and find the ends of *I(r)* by bisection. Store *(I, s)*. Drop a realisation if another one of the same move covers its interval with a smaller shadow.

**Online, for a scene and a height.** Select the realisations with *h* in *I(r)*. Intersect shadows with the scene to get blocking sets. Search over sets, orders and cells as M7S does. The executor still verifies everything.

**What could be guaranteed**, for the stored realisations, straight carries and full-height columns only:

- The smallest number of blocking objects of the target is piecewise constant in *h*. It can change only at an interval end or where a shadow changes.
- The bound from hand and object holds at every height.
- *If H4 holds*: along a branch the arm moves by at most a computable distance per centimetre of height. Clearance larger than that at two neighbouring samples certifies the heights between them. Then every plan carries a **certified height interval**, the intersection over its steps.
- None of this proves that a scene is infeasible.

**What would be new for the user of a planner**: a plan that states for which heights it holds, and a choice among plans by that margin when the height is uncertain.

## 7. Closest work and novelty

Read for this question, in addition to the [earlier review](../reports/HP3_literature.md). "Not found" is weak evidence.

| Work | What it does | What is left |
|---|---|---|
| [REAP](https://arxiv.org/abs/2610.23973) (2026) | stores each shelf motion with the cells it hits, for one fixed shelf; learned search order | one library for all heights; no learning |
| [CoAd](https://arxiv.org/abs/2603.12488) (2026) | divides a continuous space of goals into regions, each certified for one adapted root path | it certifies *one motion*. It does not ask which movable objects must go |
| [COVER](https://arxiv.org/abs/2510.03875) (2026) | roadmaps verified over continuous placements of obstacles | same, and obstacles are avoided, not moved |
| [B-CTMP](https://arxiv.org/abs/2512.00939) (2026) | constant-time planning up to a grasp or insertion | same |
| [Minimum constraint removal](https://motion.cs.illinois.edu/papers/ijrr2014-MCR-preprint.pdf) | smallest set of obstacles to remove for a path | no dependence on a parameter |

- **Not new**: minimal blocking sets, stored motions with collision cells, regions of validity, continuation of IK solutions.
- **Possibly new**: how minimal blocking sets change with a workspace parameter, and planning with motions whose validity interval in that parameter is stored. CoAd and COVER make "certified regions" a crowded idea. The combination with *which objects to move* is the only part I would defend today.

## 8. Next decisive experiments

**Decisive: is there anything to gain? (kill test, about 3 to 5 CPU-hours, opened scenes.)** Give M7S the complete table of motions at the true height for free (`M7T` exists) on the 52 crowded pairs that it fails and 52 matched pairs that it solves. Two controls run beside it: **M7S with a new seed**, because pairs that were picked for failing will partly succeed on a second try, and the table without the slow motions that M7S postpones, so that a gain is not only a gain of extra motions.

- *Go on* with the library if the free table solves at least 13 of the 52 (a quarter) **more than the new seed does**, and loses at most 2 of the others.
- *Stop* the library as a planner otherwise. The structure stays a finding, and H3 (robust plans) becomes the main question.

Then, only if it passes:

1. Build the library for this shelf, all cells and heights. Report build time and size. Compare against direct computation (H1) and against **copying from the nearest of 4, 6 and 11 stored heights**. About 5 to 10 CPU-hours.
2. New scenes, frozen protocol: library against M7S and against the copied table, capped time and solve rate. About 20 CPU-hours.
3. H3: plans with the widest interval against ordinary plans, executed at heights with an error of 1 to 5 cm. About 5 CPU-hours.
4. A second arm (H5), and a published planner as baseline.

CPU-hours are estimates from the solve times of v4.

## 9. Could it be a paper of its own?

**Not yet.** Today there is a well-tested, faster search against my own baselines, and a clear description of what height does. That is a solid experimental study with one robot and one shelf. A methods paper needs the interval library to win against copying a stored height, or certified height margins that keep plans alive under height error. If the kill test fails and H3 shows nothing, 1B should be written up as an experimental study, or as the analysis part of another paper.

## Log

- **2026-12-24 to 26**, v1 to v3: contact at the true height helps on low shelves; M6, then M7X; posture switches found on 24 scenes.
- **2026-12-27**, v4: matched software, planned test passed. Mechanism test refuted by its frozen rule.
- **2026-12-27**, split from 1A. Finding on posture switches repeated on 32 recorded scenes, wording corrected from "IK" to "posture, mostly ended by contact with the shelf". Independent [review](../reports/HP4_R_review.md): omitted result with three relocations added, explanation of the failures withdrawn. The stop of stand-alone geometry written into the v4 protocol is lifted by the owner's decision.
