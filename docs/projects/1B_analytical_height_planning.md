# Project 1B: analytical planning at a given shelf height

Rearrangement with one fixed-base arm, side grasps and a shelf at a given height, without any learned part. State: 2027-01-02, after the study of how exact the height has to be. **Start with the [method on one page](../p1b/METHOD.md), [how exact the height has to be](../reports/p1b_resolution_v1_report.md) and the [final report](../reports/p1b_final_v1_report.md).** Before that: [what the height does](../reports/p1b_guidance_v1_report.md). Older evidence: [search over arrangements](../reports/p1b_joint_v1_report.md), [clearance or check](../reports/p1b_clearance_v1_report.md), [motion table](../reports/p1b_table_v1_report.md), [height error](../reports/p1b_margin_v1_report.md), [theory](../p1b/THEORY.md), [report v4](../reports/height_planning_v4_report.md), [v3](../reports/height_planning_v3_report.md), [v2](../reports/height_planning_v2_report.md), [v1](../reports/height_planning_v1_report.md).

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

- **JD8, the present method**: searches like JV8, asks cut steps again, and goes on after its first plan for plans with fewer relocations. Command: `python -m vheight.p1b.cli`.
- **JV8**, its core: searches over arrangements with a bound from the arm at the given height. Up to eight relocations, places that have become empty may be used.
- **M7S / M7X**, the previous one: computes for each motion which objects block it, and searches over these sets. Repairs a plan where it failed.
- A lower bound on relocations that holds at every height: only hand and carried object, no arm.
- Executor with free moves, contact checks and replay. Tools that follow postures through the heights (`tracks`, `intervals`, `mechanism`).

## 3. Evidence

| Claim | Evidence | Strength |
|---|---|---|
| **Final study, 240 new crowded pairs, all four planned tests passed** ([report](../reports/p1b_final_v1_report.md)): search over arrangements +10.0 points [4.8, 15.8] over the older order (against its strongest version, built after the reviews: **+7.9 [3.8, 12.5]**), true height +9.2 [4.2, 15.0], restart +8.3 better − worse [1.7, 15.0] over a second planner that stops early (**not** over one that uses all of the time: −3.8 [−7.5, −0.4]; the default JD8 is ahead of that one, +4.6 [1.7, 7.9]), cut steps asked again +8.3 [3.3, 13.8] | With a lower inner height, and with a Panda arm that carries the gripper of the xArm7, the direction is the same, but the gain in solved pairs over the strongest version is not established (48 pairs each). **The effect of the true height was not clear on 48 other scenes of the same shelf** (0.94 of the time [0.76, 1.15]) | strong, planned; my own generator and rivals, except PDDLStream in my formulation |
| **The search needs the height better than to the nearest of five levels** ([report](../reports/p1b_resolution_v1_report.md)) | 256 new scenes, 3.3 cm off on average: 32 worse, 5 better, +10.5 points [6.3, 15.4], 24 of the 32 repeat with another seed. Without high shelves +6.3 [1.6, 11.5]. Nine levels undecided | strong, planned; one arm, one shelf, depends on the mix of heights |
| A wrong height hurts in two ways: too many objects seem in the way → longer plans, too few → refused proposals and missing plans | 38 matched scenes, sign of the error swapped in 20; 64 high shelves rounded up and down | planned for the matched scenes, mostly built into the search; added later for the high shelves |
| **The search has to know the height** ([report](../reports/p1b_guidance_v1_report.md)) | 168 new pairs, all of the time used: +19.6 points better − worse [12.5, 27.4], 162 against 149 solved, 0.68 of the time. Low shelves +38 | strong, planned, one primary test; one arm, one generator, rival is the fixed height 0.55 m |
| … most where other objects have to leave | +33 points [14, 52] inside band × density, two studies. 21 of 36 gains come from a quarter of the pairs, the others not | statistic fixed before, exploratory; these pairs are also harder |
| JD8 is better than the second planner JXC8 | +4.6 [1.7, 7.9], then +1.2 [−1.2, 3.6] on new pairs | **not repeated** |
| It matters how an arrangement was reached | one sure example, stop by the frozen rule ([report](../reports/p1b_history_v1_report.md)) | negative for hand directions, open for orders |
| On shelves with 4 to 7 other objects (held-out family) the older search is faster | time 1.19 [1.09, 1.30], everybody solves all 96 | planned track |
| **Searching over arrangements with the closed-set bound solves more crowded scenes, in less time** | 143 against 123 of 150 new pairs, +13.3 points [5.3, 22.7], none lost, 0.55 of the time [0.42, 0.72] | strong, planned; scenes of my own generator |
| About half of it is the search over arrangements | +6.0 points [2.0, 10.7] and 0.67 of the time against M7X with eight relocations and lazily drawn orders. That repaired M7X gains 7.3 [2.7, 12.7] itself. With five relocations the new search gives +2.0 [−1.3, 6.0] | exploratory controls, after the review |
| … also against a published idea, in my adaptation | +16.7 points [7.3, 27.7] | planned |
| **On low shelves the search is better with the geometry of the actual height** | +9.3 points [3.3, 16.7]; +8.7 [4.0, 14.0] with separate layers. Below 0.30 m +19 [10, 31], above not established | planned |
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
4. Baselines are my own, except PDDLStream, and there the formulation is mine. REAP and other specialised planners were not run.
5. The mechanism was studied with one arm in one shelf. The search was also tested with a lower inner height and a second arm model. Columns of full height, unmeasured mounting, no hardware.
6. "Piecewise constant with few pieces" is almost trivial as a theorem. The number of pieces is an observation, not a law.

## 5. Hypotheses

| | Hypothesis | State |
|---|---|---|
| H1 | Motions of the arm alone, stored once with their height intervals, serve every scene and height | **not pursued**: nothing would be gained (H2) |
| H2 | Such a library solves crowded pairs that now fail | **stopped by the frozen rule** for a table of first-pass motions. With *all* motions free in all passes 0 of 5 hard pairs were solved, so a denser table looks no better |
| H3a | The same *trajectory* can be made to survive millimetres of height error, at no extra relocation | true, but a larger distance to the shelf did the same at no cost on 60 easy scenes (exploratory): **treated as a setting, not a contribution** |
| H3b | Another *sequence* should be chosen to survive centimetres | **dropped** |
| H4 | Intervals can be certified between sampled heights | open. A sufficient condition is written down ([theory](../p1b/THEORY.md)), the bound on the arm's motion that it needs was not computed. It also needs clearance, which this planner does not keep |
| H5 | The structure (postures switch, sets stay) holds for another arm with its elbow above the shelf | open. Only the *search* was tested with the Panda arm |
| H6 | In the failing pairs the bottleneck is where to put objects, not which ones to move | **holds for 37 of 52** by the criterion of the protocol: at most five objects have to leave, so places and routes are what is missing. 21 of them have no slack. 15 are out of reach with the motions found. *Answered since:* moving an object twice adds little, more relocations of other objects open most of them |

## 6. The method now

**[One page](../p1b/METHOD.md)**: search over arrangements at the actual height, bounded by the smallest set of objects that has to leave, first plan in about 20 CPU s, then plans with fewer relocations until the time is used up.

**What the ablations say.** More than five relocations bring most of the coverage. The picks in the bound give 5 points (an earlier, smaller ablation had missed this). Going on after the first plan gives most of the quality. The older search uses that time better than a plain restart does. Asking cut steps again adds a little. Whether it matters which sets are asked is unresolved.

**Dropped:** the motion library, sequences chosen for a range of heights, moving one object twice as a remedy, the check at the ends of the height tolerance, repeated seeds, slow postures from the start. For tolerance, plan with 5 to 9 mm more distance to the shelf (60 easy scenes, exploratory).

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

## 8. Next decisive experiment: hardware geometry

What is missing cannot be computed: **the measured mounting of the real robot, and about 20 paired plans on it**. The [protocol](../protocols/p1b_hardware_v1.md) is written. Also open: a second arm or shelf for the *resolution* result, and a stronger lower bound, because plans are 2.2 relocations above the present one on average and nobody knows how much of this is real.

## 9. Could it be a paper of its own?

**Not yet, and not as a methods paper.** [Assessment for IROS](../literature/p1b_iros_assessment.md): the strongest centre is the measured question how exact the workspace geometry has to be for the choice of rearrangements. It lacks a second geometry and the robot.

## Log

- **2026-12-24 to 26**, v1 to v3: contact at the true height helps on low shelves; M6, then M7X; posture switches found on 24 scenes.
- **2026-12-27**, v4: matched software, planned test passed. Mechanism test refuted by its frozen rule.
- **2026-12-27**, split from 1A. Finding on posture switches repeated on 32 recorded scenes, wording corrected from "IK" to "posture, mostly ended by contact with the shelf". Independent [review](../reports/HP4_R_review.md): omitted result with three relocations added, explanation of the failures withdrawn. The stop of stand-alone geometry written into the v4 protocol is lifted by the owner's decision.
- **2026-12-27**, first assignment on this branch: library stopped (`p1b-table-v1`), failures explained, trajectories that tolerate millimetres supported and sequences for centimetres dropped (`p1b-margin-v1`). Details: [log](../p1b/LOG.md).
- **2026-12-29 to 30**, final study [`p1b-final-v1`](../protocols/p1b_final_v1.md): default planner JD8, tests passed, held-out family shows where the older search is better. Two independent reviews ([first](../reports/P1B_FR_review.md), [second](../reports/P1B_FR2_review.md)): one test was not at equal time, the rivals wasted time, one proposition was false for JD8. Stronger rivals added: the results stand and are smaller. The height control on other scenes is weaker there.
- **2026-12-30 to 31**, [audit](../reports/p1b_audit_v1_report.md) (sign of the placement error, late plans), [history pilot](../reports/p1b_history_v1_report.md) stopped by its rule, [study of the height](../reports/p1b_guidance_v1_report.md) passed. JD8's lead over JXC8 not repeated. A fault of the executor found and repaired.
- **2026-12-31 to 2027-01-02**, [how exact the height has to be](../reports/p1b_resolution_v1_report.md): five levels too coarse, nine undecided, rounding saves nothing.
