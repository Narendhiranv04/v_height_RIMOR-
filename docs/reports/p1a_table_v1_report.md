# RIMOR with a table of its arm at every shelf height

**Project 1A.** Protocol [`p1a-table-v1`](../protocols/p1a_table_v1.md), 2026-12-28. Lead: Claude Opus 5.6. [Tables](p1a_table_v1/tables). RIMOR's networks and code are private. The scenes were opened by earlier studies, nothing here was fitted on them. A pair is one scene at one height. "First plan" means the first proposed sequence works, with a second try for its path searches.

## 1. Result

**A height-conditioned RIMOR is not warranted, by the rule set before the run.** All three conditions fail.

| Planned test, 224 pairs, 98.75% intervals | First plan works, points | Passes |
|---|---|---|
| T1 does the table repair RIMOR? TB − TA | +6.2 [−0.4, 13.1] | no, narrowly |
| **T2 is it the height?** TB − TN, 152 pairs outside 0.47 to 0.63 m | **0.0 [−4.0, 4.0]** | **no** |
| **T3 does learning add to the same geometry?** TB − TD | **+1.8 [−2.7, 6.3]** | **no** |
| T4 cost of giving up online geometry, TB − M7X | −38.8 [−47.3, −30.3] | |

![First plans](p1a_table_v1/figures/first_plans.png)

| 224 pairs, 40 CPU s | First plan | Solved | Networks | Table | Search | Motions, execution | Replay | Capped time |
|---|---|---|---|---|---|---|---|---|
| TA, RIMOR | 31.7% | 52.2% | 1.9 s | – | 0.1 s | 20.7 s | 0.7 s | 22.6 s |
| TB, + table | 37.9% | 54.0% | 1.9 | 0.25 | 0.1 | 19.5 | 0.8 | 21.6 |
| TN, + table at 0.55 m | 37.5% | 54.0% | 1.9 | 0.25 | 0.1 | 19.6 | 0.8 | 21.8 |
| TD, table scores only | 36.2% | 51.8% | – | 0.24 | 0.1 | 21.7 | 0.7 | 22.0 |
| TG, no network | 38.8% | 55.4% | – | 0.43 | 0.1 | 20.3 | 0.8 | 20.8 |
| TM, table's destinations, both scores | 42.9% | 57.1% | 1.8 | 0.44 | 0.1 | 18.5 | 0.9 | 20.9 |
| **M7X, geometry online** | **76.8%** | **91.1%** | – | – | **4.2** | **4.5** | 1.6 | **8.7** |

The table took about 10 CPU minutes to build, once.

## 2. Reading it

**The search was never the expensive part. Wrong proposals are.** RIMOR judges its candidates in 2 s, M7X spends 4 s on its search. But RIMOR's proposals then cost 20 s of motion planning and execution, most of it to find out that they do not work. M7X spends 4.5 s there. On ordinary scenes even the search is not cheaper: 0.8 s for RIMOR, 0.8 s for M7X.

**The height does not show in a table of this kind.** The table was compared with itself at 0.55 m. At 0.15 m the arm blocks 9.3 cells per cell and direction, at 0.55 m 10.4, and they differ in 1.4. No cell is lost: from some direction every cell can be reached at every height. Best of 16 directions, what is left of the height is small. This agrees with Project 1B's finding that a posture which works sweeps nearly the same area at every height. *What does depend on the height is whether one posture can be followed without a break from pick to place.* A table over single cells does not hold that, and M7X computes it.

**Where learning helps, it knows its own layouts** (not planned, small groups). Given the same destinations and the table, RIMOR's scores add 12.5 points [4, 23] on its own generator (48 pairs), 3 [−3, 10] on random layouts and 0 [−5, 5] on crowded ones.

**The largest gain of a method without online motions is TM − TA, +11.2 points** [5.5, 16.9] (not planned, 95%). It needs both the table's destinations and scores. It closes a quarter of the distance to M7X.

## 3. Did the limit of three relocations hide something?

The earlier hybrids let RIMOR propose at most three relocations. Here it composed sequences of four and five in its own way.

- On crowded pairs the first proposal is longer than three in 96% (TA) and 82% (TB) of the cases. So long sequences are not missing, they are preferred.
- They rarely work. Of 104 pairs with up to 12 objects, TA solves none with more than three relocations, TB 1, TM 7, **M7X 40**.
- Control with at most three relocations: running, added after the other results were read.

So the limit was not what held RIMOR back. The reason was not tested.

## 4. Limits

- Opened scenes, one arm, one shelf, one set of trained networks, seed 0, simulation.
- 224 of 240 pairs, cut in launch order by the CPU limit (amendment 1). The interval of T1 ends at −0.4: a real gain of the table of 6 points is likely, but it is not a gain from the height.
- The calibration comes from RIMOR's own training generator with up to three relocations. Longer and denser cases are extrapolated.
- The carry is a straight line. Ways around count as blocked, which is pessimistic.
- The networks run on one CPU core here. On a GPU their 2 s would shrink. The 20 s of failed proposals would not.
- The pairs from RIMOR's generator are of two kinds: 26 ordinary ones, where RIMOR's first plan works in 81%, and 22 chosen as hard, where it works in none.

**Expectation against result.** T1 was expected at +10 to +25, it is +6. T2 at +3 to +10, it is 0. Both were too optimistic.

## Reproduce

Scenes, networks and the arms with RIMOR are private. Public: the table (`python -m vheight.p1a.heightmap build|join`), the analysis (`python -m vheight.p1a.table_result --rows ROWS... --out DIR`) and the figure (`python -m vheight.p1a.table_figures --tables DIR --out DIR`).
