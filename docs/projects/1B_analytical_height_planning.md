# Project 1B: analytical planning at a given shelf height

Rearrangement with one fixed-base arm, side grasps and a shelf at a given height, without any learned part. State: 2026-12-27, after the first assignment on this branch. Evidence: [motion table](../reports/p1b_table_v1_report.md), [height error](../reports/p1b_margin_v1_report.md), [theory](../p1b/THEORY.md), [report v4](../reports/height_planning_v4_report.md), [v3](../reports/height_planning_v3_report.md), [v2](../reports/height_planning_v2_report.md), [v1](../reports/height_planning_v1_report.md).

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

| A free table of the first-pass motions solves the failed crowded pairs | +1 of 52 over a new seed, 13 were needed | **stopped by the frozen rule** |
| The guided search fails for lack of time | its first pass ends after 5 s (median); in the mean over pairs 52% of the sets have no complete order of picks and 36% no open cell with a route; 12 of 14 pairs stay unsolved with four times the budget | **not supported**, on opened pairs |
| A check at ±10 mm makes plans survive millimetres of height error | a tolerant trajectory was found for 52 of 60 pairs, same relocations; failures within ±8 mm 26 → 7, within ±12 mm 33 → 14 | clear, planned, on opened scenes. **A larger clearance in planning was not compared** |
| Choosing a sequence by its height range helps with centimetres | +1.4 points at equal length, +7.9 with one more relocation, 10 were needed | **dropped by the frozen rule** |

## 4. Strongest objections

1. **A trivial method may be enough.** Copying the smallest sets from the nearest of a few stored heights was 94 to 98% right, and better than an earlier reasoning over intervals (84 to 96%, 24 scenes), which missed postures between its samples. A map with so few pieces is easy to copy. Any interval method must beat this.
2. **Faster geometry has little left to give.** Where M7S solves a crowded pair, guidance takes 4.2 of 14.5 s. If it cost nothing and the same pairs were solved, the capped mean would fall only from 26.9 to 23.3 s. A gain must come from the 52 pairs that fail. *Tested since: it is one pair.*
3. **One query has one height.** Knowledge about other heights is worth nothing for it, unless it was computed beforehand or the height is uncertain.
4. Baselines are my own. REAP and other published planners were not run.
5. One arm, one shelf, columns of full height, unmeasured mounting, no hardware.
6. "Piecewise constant with few pieces" is almost trivial as a theorem. The number of pieces is an observation, not a law.

## 5. Hypotheses

| | Hypothesis | State |
|---|---|---|
| H1 | Motions of the arm alone, stored once with their height intervals, serve every scene and height | **not pursued**: nothing would be gained (H2) |
| H2 | Such a library solves crowded pairs that now fail | **stopped by the frozen rule** for a table of first-pass motions. With *all* motions free in all passes 0 of 5 hard pairs were solved, so a denser table looks no better |
| H3a | The same *trajectory* can be made to survive millimetres of height error, at no extra relocation | **supported**, exploratory |
| H3b | Another *sequence* should be chosen to survive centimetres | **dropped** |
| H4 | Intervals can be certified between sampled heights | open. A sufficient condition is written down ([theory](../p1b/THEORY.md)), the bound on the arm's motion that it needs was not computed. It also needs clearance, which this planner does not keep |
| H5 | The structure holds for another arm with its elbow above the shelf | open |
| H6 | In the failing pairs the bottleneck is where to put objects, not which ones to move | **holds for 37 of 52** by the criterion of the protocol: at most five objects have to leave, so places and routes are what is missing. 21 of them have no slack. 15 are out of reach with the motions found. *Next question:* does moving an object twice open them? |

## 6. Proposed method now: clearance as a quantity to choose

The motion library with height intervals, proposed here before, is **stopped**. What remains worth building is smaller:

- **Plan with a stated tolerance.** Input: how far off the shelf may be, in height, sideways, depth and tilt. Every free motion keeps that distance to the shelf where it can. Where it cannot, as in a grasp under a board, the planner says so and names the step.
- **Order of repair:** other arm posture, other grasp, other route, other cell, another object. The data say that the first two are enough in most cases.
- **Certificate per step:** clearance divided by the bound on the arm's motion per centimetre. This turns samples into an interval, once there is clearance to divide.

This is robust motion planning applied to rearrangement. It is useful engineering. **Its novelty is not established.**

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
- **Known in general**: planning grasps and motions that tolerate pose uncertainty, for example [Berenson et al. 2009](https://personalrobotics.cs.washington.edu/publications//berenson2009tsruncertainty.pdf) (found by search, not read in full).
- **Possibly new**: how minimal blocking sets change with a workspace parameter. CoAd and COVER make "certified regions" a crowded idea. The planner built on stored intervals, which I would have defended before, has no measured use.

## 8. Next decisive experiment: clearance in planning against a check afterwards

*Question.* Is the check at ±10 mm worth anything once the planner simply keeps more distance to the shelf?

- **Four planners**, same search for sequences, same clock: ordinary; check afterwards; clearance of 10 mm wherever a motion allows it; clearance and check.
- **New scenes**, frozen protocol, 100 pairs. Errors in height, sideways, depth and tilt, drawn from a distribution that is fixed beforehand. **Best source: 20 repeated measurements of the real shelf.** Without them the result is a statement about simulation only.
- *Main number:* share of drawn errors under which the unchanged plan works. *Costs:* CPU, relocations, robot time, pairs that are lost because no plan with clearance is found.
- **Go on with the check** only if it beats clearance by 5 points or more. **Stop H3a as a research question** if clearance alone reaches 95% without losing pairs. Then it is a setting, not a contribution.
- About 6 to 8 CPU-hours. It can reject the idea, which is why it comes first.

**Second, for the crowded scenes: a larger set of choices.** 37 of the 52 failed pairs need at most five objects to leave and still find no places. Let one object move twice, within the same limit of five moves. On these 37 opened pairs, about 2 CPU-hours. *Stop* if it solves fewer than 5 more than M7X does with the same time. This is also what would give Project 1A a choice that is worth learning.

After these, whatever the outcome: a second arm (H5), a published planner as baseline, and one real shelf.

## 9. Could it be a paper of its own?

**Not yet, and the way there has become narrower.** Two of the three routes named before are closed: the library, and the choice of sequences by height range. What stands is a tested, faster search against my own baselines, a clear description of what height does to blocking sets, a diagnosis of why crowded scenes fail, and a large sensitivity to millimetres with a simple repair. Together that is an experimental study of one arm and one shelf. For ICRA or RA-L it lacks a published baseline, a second robot or hardware, and one idea that is not obvious.

## Log

- **2026-12-24 to 26**, v1 to v3: contact at the true height helps on low shelves; M6, then M7X; posture switches found on 24 scenes.
- **2026-12-27**, v4: matched software, planned test passed. Mechanism test refuted by its frozen rule.
- **2026-12-27**, split from 1A. Finding on posture switches repeated on 32 recorded scenes, wording corrected from "IK" to "posture, mostly ended by contact with the shelf". Independent [review](../reports/HP4_R_review.md): omitted result with three relocations added, explanation of the failures withdrawn. The stop of stand-alone geometry written into the v4 protocol is lifted by the owner's decision.
- **2026-12-27**, first assignment on this branch: library stopped (`p1b-table-v1`), failures explained, trajectories that tolerate millimetres supported and sequences for centimetres dropped (`p1b-margin-v1`). Details: [log](../p1b/LOG.md).
