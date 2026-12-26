# HP3-A: what makes M6 faster than M4?

Date: 2026-12-26. Implementation and runs: Claude Opus 5.6. **Old scenes, development evidence, not a test.**
Tables: [ladder](height_planning_v3/tables/ablation_ladder.csv), [comparisons](height_planning_v3/tables/ablation_comparisons.csv), [costs](height_planning_v3/tables/ablation_costs.csv).

## Verdict

- **Computational reuse explains 83% of the gain** (7.2 of 8.7 s). M4c, which is M4 with all of M6's reuse, needs 0.63 of M4's time [0.57, 0.69]. M6 needs 0.56 [0.51, 0.61].
- **M4c is not quite as good as M6.** M6 needs 0.88 of M4c's time [0.79, 0.98] and solves one pair more (90 against 89).
- **What is left is almost all repair, on few pairs.** On the 80 pairs where M4c's first proposal works, M6 needs 0.97 of its time. On the other 10 it needs 0.70 [0.47, 0.98], faster on 7 and slower on 3.
- **The baseline a new method must beat is M6.** M4c should run next to it: it shows how much of a gain is only faster software.

## Setup

- **Sample.** 90 pairs (71 scenes) drawn at random from the 308 of the v2 main track that some method solved, stratified by source, height (below or above 0.47 m) and M4's best number of moves. Pairs with three moves and pairs without an M4 plan share a stratum (7 of the 90).
- **Runs.** Seed 0, arm ceiling off, cabinet on the floor, 93.72 CPU s. The methods of a pair ran one after another on one core, in shuffled order. M4r was added while the ladder was running, to split one of its steps, and ran afterwards on the same pairs and cores.
- **Cold start only.** Every solve is a fresh process and nothing is kept between scenes or heights. None of these methods has a warm start.
- **Seconds are not comparable with v2.** These cores are about 1.5 times slower than those of the v2 runs, so 93.72 s buys less work here. The ratios agree: M6 against M4 is 0.56 here and was 0.55 on the same pairs in v2.

Intervals are 95%, from resampling scenes. Time is CPU time to the first verified plan with its replay, 93.72 s without a plan.

## The ladder

| Method | Adds | Mean (s) | Median (s) | Step ratio | Against M4 | Solved in 5 / 10 / 15 s | 23.43 / 46.86 / 93.72 s |
|---|---|---|---|---|---|---|---|
| M4 | – | 19.7 | 13.2 | – | 1 | 15 / 38 / 49 | 66 / 82 / 89 |
| M4s | 40 instead of 300 smoothing rounds | 17.3 | 12.0 | 0.88 [0.81, 0.92] | 0.88 | 17 / 41 / 56 | 68 / 84 / 89 |
| M4r | one cache for IK and arm chains | 14.5 | 9.6 | 0.84 [0.81, 0.86] | 0.73 | 26 / 47 / 64 | 71 / 86 / 89 |
| M4c | hand room first, remembered blockers | 12.5 | 7.9 | 0.86 [0.84, 0.89] | 0.63 | 32 / 49 / 65 | 76 / 87 / 89 |
| M6C | a subset is tried when found | 12.2 | 7.6 | 0.98 [0.97, 0.99] | 0.62 | 33 / 51 / 67 | 76 / 87 / 89 |
| M6 | repair | 11.0 | 7.6 | 0.90 [0.80, 1.00] | 0.56 | 33 / 51 / 68 | 79 / 89 / 90 |

- **Wins and losses at the full budget.** M6 solves one pair that no other method of the ladder solves. Every other pair is solved by all.
- **At 23.43 s.** M4c against M4: 10 won, 0 lost. M6 against M4c: 4 won, 1 lost.
- **Moves.** Wherever two methods both solve a pair, their best plans have the same number of moves.
- **Repair is uncertain on its own.** Its interval just reaches 1, and it changed the proposals on only 9 of 90 pairs. The gain comes from a handful of them (up to 50 s on one).

## What each step saves

Mean CPU seconds per pair until the first plan. A positive number is a saving.

| Work | M4 spends | M4s | M4r | M4c | M6C | M6 | M6 spends |
|---|---|---|---|---|---|---|---|
| Executor: IK and arm chains | 2.89 | 0.02 | **2.73** | −0.01 | 0.00 | 0.01 | 0.14 |
| Executor: smoothing | 2.16 | **1.73** | 0.00 | 0.00 | 0.00 | −0.05 | 0.47 |
| Executor: other planning | 2.09 | 0.04 | 0.05 | 0.11 | −0.01 | −0.12 | 2.01 |
| Guidance: batched IK | 0.88 | 0.02 | 0.01 | 0.00 | 0.00 | 0.06 | 0.79 |
| Guidance: arm chains | 2.92 | 0.11 | 0.03 | **1.26** | 0.05 | 0.23 | 1.25 |
| Guidance: objects against chains | 2.50 | 0.11 | 0.00 | **0.89** | 0.07 | 0.23 | 1.20 |
| Guidance: routes, free moves, rest | 2.51 | 0.31 | −0.04 | −0.24 | 0.13 | **0.78** | 1.57 |
| Execution, replay, building | 3.78 | 0.08 | 0.03 | 0.00 | 0.00 | 0.07 | 3.59 |
| **Total** | **19.72** | **2.43** | **2.80** | **2.01** | **0.24** | **1.20** | **11.04** |

Counts per pair until the first plan:

| Count | M4 | M4s | M4r | M4c | M6C | M6 |
|---|---|---|---|---|---|---|
| Batched IK rows | 10,208 | 10,038 | 5,202 | 5,177 | 5,177 | 4,836 |
| Steps of sequential chain IK | 9,769 | 9,458 | 5,865 | 3,609 | 3,498 | 2,921 |
| Static collision checks | 26,484 | 19,166 | 15,330 | 13,336 | 13,079 | 11,650 |
| Object collision checks | 63,345 | 48,530 | 45,269 | 35,623 | 34,613 | 29,881 |
| Carry-route iterations | 1,940 | 1,900 | 1,956 | 2,025 | 1,891 | 1,201 |
| Free-move iterations | 844 | 736 | 749 | 771 | 762 | 710 |
| Smoothing rounds | 820 | 104 | 104 | 103 | 103 | 96 |
| Physics steps, execution and replay | 40,616 | 39,258 | 39,259 | 38,991 | 38,991 | 38,077 |
| Guidance questions | 37.6 | 32.8 | 33.5 | 36.5 | 33.8 | 24.4 |
| Proposals | 1.32 | 1.26 | 1.26 | 1.26 | 1.26 | 1.18 |

- **The floor.** Building, execution and replay take 3.6 of M6's 11.0 s. No better search removes them.
- **Collision checks and chain IK are inside the seconds of the first table.** Object checks cost an estimated 6.7 s in M4 and 3.5 s in M6, static checks 0.7 and 0.3 s, chain IK 4.1 and 1.1 s.

## Do changes 1 to 4 leave the decisions alone? Nearly.

| Compared with the step before | Same first proposal | Same proposals to the first plan | Pairs with another number of questions |
|---|---|---|---|
| M4s | 90 | 87 | 4 |
| M4r | 90 | 90 | 1 |
| M4c | 89 | 88 | 10, always more |
| M6C | 90 | 90 | 38, always fewer |
| M6 | 90 | 81 | 9, always fewer |

Against M4 itself the first proposal is the same on 89 of 90 pairs for M4c, M6C and M6. The first solving sequence is the same on 86, 86 and 79 pairs (M4 has none on one).

- **Smoothing changes outcomes.** With 300 rounds 16 executions on 8 pairs touched something, with 40 rounds 4 on 4 pairs. On three pairs the proposals then went another way. About 1.0 of the 2.4 s saved in this step comes from them, 1.4 s from less smoothing work. Likely reason, not tested: longer smoothing cuts closer to the objects.
- **The step to M4c asks more questions on 10 pairs.** Refusing a hand without room at the goal hides that an object could not be picked at all, so the guidance no longer skips its other cells. This reading comes from the code and was not tested separately. It costs little, and a fix could make M4c and M6 slightly faster.
- **The shared cache** also passes on the IK solutions that the executor adds after a failure. That changed the questions on one pair, the one M4r does not solve.

## Against the v2 report

- **Confirmed:** most of M6's gain is less repeated computation, and repair matters little for most pairs.
- **Different number:** v2 gives repair 5% of the time over all 346 pairs. Without the 38 pairs nobody solved, the v2 rows give 10%, as here.
- **Corrected:** the v2 method note lists hand room first and remembered blockers as "identical". The answers are, but not always the number of questions, nor the proposals (2 of 90 pairs).
- **Repeatable:** the proposal lists equal those of v2 on 88 to 90 of 90 pairs, the final sequences on all.

## Limits

- One seed, old scenes, and only pairs that some method had solved, so ratios are lower than over all pairs.
- The order of the ladder matters for the size of each step. Sharing and hand room first both remove arm chains.
- **Counting cost.** Estimated from the cost of the wrappers it is under 0.1% of the time. A direct check on 10 pairs gave 1.5% more time with counters, but the replay, which has almost none, also took 1.2% more in those runs. So "under 1%" is likely, not shown. Sequences were identical.
- **CPU:** about 2.9 hours, at most two processes, of which the runs of the tables 2.6.
- Collision-check seconds are sampled (every 17th call).

## Commands

```
python -m vheight.hp.ablation draw --rows V2_ROWS --count 90 --to PAIRS.jsonl
python -m vheight.hp.ablation run --scenes DIR --roots DIR --witness DIR --pairs PAIRS.jsonl --cores A,B --cpu-cap-h H --out OUT
python -m vheight.hp.ablation tables --rows OUT/rows.jsonl [MORE_ROWS] --out DIR
```

Counters around any query: `with counted() as counts: solve(...)`, then `counts.report()` ([counts.py](../../src/vheight/hp/counts.py)).
