# RIMOR with a table of its arm at every shelf height

*Corrected after the [independent review](P1A_R_review.md). Two choices of ours that worked against the hypothesis were repaired and tested again in section 5.*

**Project 1A.** Protocol [`p1a-table-v1`](../protocols/p1a_table_v1.md), 2026-12-28. Lead: Claude Opus 5.6. [Tables](p1a_table_v1/tables). RIMOR's networks and code are private. The scenes were opened by earlier studies, nothing here was fitted on them. A pair is one scene at one height. "First plan" means the first proposed sequence works, with a second try for its path searches.

## 1. Result

**A height-conditioned RIMOR is not warranted, by the rule set before the run.** All three conditions fail, and again after two repairs of our own implementation (section 5).

| Planned test, 224 pairs, 98.75% intervals | First plan works, points | Passes |
|---|---|---|
| T1 does the table repair RIMOR? TB − TA | +6.2 [−0.4, 13.1] | no, narrowly |
| **T2 is it the height?** TB − TN, 152 pairs outside 0.47 to 0.63 m | **0.0 [−4.0, 4.0]** | **no** |
| **T3 does learning add to the same geometry?** TB − TD | **+1.8 [−2.7, 6.3]** | **no** |
| T4 cost of giving up online geometry, TB − M7X | −38.8 [−47.3, −30.3] | |
| *beside T3, with the table's destinations:* TM − TG, 95% | +4.0 [0.0, 8.0] | *not a condition* |

![First plans](p1a_table_v1/figures/first_plans.png)

| 224 pairs, 40 CPU s | First plan | Solved | Networks | Table | Search | Motions, execution | Replay | Capped time |
|---|---|---|---|---|---|---|---|---|
| TA, RIMOR (calibrated, up to 5 relocations) | 31.7% | 52.2% | 1.9 s | – | 0.1 s | 20.7 s | 0.7 s | 22.6 s |
| TB, + table | 37.9% | 54.0% | 1.9 | 0.25 | 0.1 | 19.5 | 0.8 | 21.6 |
| TN, + table at 0.55 m | 37.5% | 54.0% | 1.9 | 0.25 | 0.1 | 19.6 | 0.8 | 21.8 |
| TD, table scores only | 36.2% | 51.8% | – | 0.24 | 0.1 | 21.7 | 0.7 | 22.0 |
| TG, no network | 38.8% | 55.4% | – | 0.43 | 0.1 | 20.3 | 0.8 | 20.8 |
| TM, table's destinations, both scores | 42.9% | 57.1% | 1.8 | 0.44 | 0.1 | 18.5 | 0.9 | 20.9 |
| **M7X, geometry online** | **76.8%** | **91.1%** | – | – | **4.2** | **4.5** | 1.6 | **8.7** |

The table took about 10 CPU minutes to build, once.

## 2. Reading it

**The search was never the expensive part. Wrong proposals are.** RIMOR judges its candidates in 2 s, M7X spends 4 s on its search. But RIMOR's proposals then cost 20 s of motion planning and execution within this budget of 40 s, most of it to find out that they do not work. M7X spends 4.5 s there. With a larger budget the 20 s would grow. On ordinary scenes even the search is not cheaper: 0.8 s for RIMOR, 0.8 s for M7X.

**The height does not show in a table of this kind.** The interval still allows 4 points. The table was compared with itself at 0.55 m. At 0.15 m the arm blocks 9.3 cells per cell and direction, at 0.55 m 10.4, and they differ in 1.4 (objects of 2 cm radius, directions usable at both heights). 15% of the pairs of cell and direction are usable at only one of the two. No cell is lost: from some direction every cell can be reached at every height. Best of 16 directions, what is left of the height is small. This agrees with Project 1B's finding that a posture which works sweeps nearly the same area at every height. *A possible reason, not tested:* what depends on the height is whether one posture can be followed without a break from pick to place. A table over single cells does not hold that, and M7X computes it.

**The learned scores are not worthless.** With the table's destinations they add 4.0 points [0.0, 8.0]. In 9 of the 15 pairs won that way the table alone had proposed to move nothing and was wrong. So part of the gain is about the decision whether anything has to move at all.

**The largest gain of a method without online motions is TM − TA, +11.2 points** [5.5, 16.9] (not planned, 95%). It closes a quarter of the distance to M7X.

## 3. Did the limit of three relocations hide something?

The earlier hybrids let RIMOR propose at most three relocations. Here sequences of four and five are composed of shorter ones, following RIMOR's idea. *The composition is our implementation, and it looks at a small sample of all long sequences.*

- On crowded scenes (104 pairs with 9 to 12 others, 22 of them from RIMOR's generator) the first proposal is longer than three in 96% (TA) and 82% (TB) of the cases.
- They rarely work. TA solves none of the 104 with more than three relocations, TB 1, TM 7, **M7X 40**.
- **Control with at most three relocations**, the first 60 of these pairs, added after the result: TB solves 14 with either limit, first plans 7 instead of 5. TM solves 16 instead of 19.

So the old limit did not hide much *for this composition*. The review found one cause on our side: our scores favoured longer sequences over shorter ones with the same evidence, most of all for RIMOR alone. Section 5 repairs that.

## 4. Limits

- Opened scenes, one arm, one shelf, one set of trained networks, seed 0, simulation.
- 224 of 240 pairs, cut in launch order by the CPU limit (amendment 1). The interval of T1 begins at −0.4. Part of the 6 points may be the table correcting our own scoring of long sequences (section 5).
- The calibration comes from RIMOR's own training generator with up to three relocations. Longer and denser cases are extrapolated. These sequences were partly chosen because geometry accepted them, and were executed with geometric hints. All arms share these labels.
- The carry is a straight line. Ways around count as blocked, which is pessimistic.
- The networks run on one CPU core here. On a GPU their 2 s would shrink. The 20 s of failed proposals would not.
- The pairs from RIMOR's generator are of two kinds: 26 ordinary ones, where RIMOR's first plan works in 81%, and 22 chosen as hard, where it works in none.

**Expectation against result.** T1 was expected at +10 to +25, it is +6. T2 at +3 to +10, it is 0. Both were too optimistic.

## 5. The same test after two repairs

[Protocol](../protocols/p1a_table_v2.md), written after the review and before any result of the repaired arms. Exploratory. [Tables](p1a_table_v2/tables). Postures are kept apart, so all objects have to be passed by *one* posture. The whole sequence gets one length term.

**Without a planner.** On the 1,593 recorded outcomes the table at the true height predicts a little better than the table at 0.55 m: log loss 0.345 against 0.354, table alone, held out by scene. Keeping postures apart changes neither number (0.345 and 0.354 before).

**With the planner**, 120 pairs of `wide` (up to 8 others):

| | First plan works, 98.75% | Solved | Passes |
|---|---|---|---|
| T1 TB2 − TA2 | +7.5 [−2.5, 17.5] | −0.8 [−5.8, 4.2] | no |
| **T2 height:** TB2 − TN2, outside 0.47 to 0.63 m | **0.0 [−9.0, 9.0]** | −1.3 [−7.7, 3.8] | **no** |
| **T3 learning:** TB2 − TD2 | **−1.7 [−7.5, 4.2]** | +4.2 [0.8, 9.2] | **no** |

First plans: TA2 61%, TB2 68%, TN2 68%, **TD2, the table alone, 70%**, M7X 94%.

- **The verdict stands and no longer rests on our two choices.** The repairs help the table alone most (+10 points [4, 16]), and RIMOR alone a little (+3 [1, 7]).
- **For the first plan the learned scores now add nothing** beyond the table. Over a whole query they help a little on these scenes: 5 more of 120 pairs solved, with an interval above 0. That was a secondary measure. Over all 224 pairs of v1 it is +2.2 [−1.4, 6.2].
- Crowded scenes were not run again (CPU limit). The intervals here are wider than in section 1.

## Reproduce

Scenes, networks and the arms with RIMOR are private. Public: the table (`python -m vheight.p1a.heightmap build|join`), the analysis (`python -m vheight.p1a.table_result --rows ROWS... --out DIR`) and the figure (`python -m vheight.p1a.table_figures --tables DIR --out DIR`).
