# Audit of `p1b-final-v1`

Project 1B, 2026-12-30. Lead: Claude Opus 5.6. Recomputed from the private rows and traces with [`p1b.audit`](../../src/vheight/p1b/audit.py), which shares no code with the program that made the tables. **The audit script named in the assignment (`audit_jd8.py`) was not on the machine**, so its checks were written again.

## Answer

**No solved pair, relocation count or planning time of the study changes. Robot times change slightly, and 9 of the 979 placements were counted from the wrong plan.** The cause of both is the same: a plan that was verified after the deadline was the last one of the run, and its motion was taken instead of that of the plan that counted.

## The late plans

A run lists its verified plans. Those verified after 93.72 s were correctly ignored for "solved", for relocations and for the first-plan time. But robot time and the stored trace came from the *last* plan of the run. Example: plans at 20 s (5 relocations, 90 s of motion) and 95 s (3, 60 s) were reported as 5 relocations with 60 s of motion.

- **Now one plan counts:** verified in time, fewest relocations, then shortest motion. Its relocations, motion, sequence and trace belong together (`final_result.plan_at`).
- **The command line** used the late plan too, with exit status 0. Now a late plan is printed as "too late, not used", is not written, and does not give status 0. Frozen protocols keep their old behaviour so that they can be repeated.
- **Affected:** 9 runs of 5 methods have a timely plan and a late shorter one: their timely trace was not stored and cannot be recovered. 6 runs have only a late plan. They were already counted as open, except by the old endpoint, which is defined that way.
- **Composed policies** (JX8, SP8, RV8) showed memory, wall time and counters of only one of their runs. These cells are empty now. Their robot times were wrong by up to 3.6 s, because they came from the first run.

| Changed in the tables | Before | Now |
|---|---|---|
| robot time, JD8, mean of solved | 75.06 s | 75.14 s |
| robot time JD8 − JV8, both solve | −6.4 s | −6.3 s |
| robot time JA8 − JX8, both solve | −4.9 s | −1.4 s |
| robot time JD8 − JV8, low roof | −12.7 s | −11.9 s |
| solved, relocations, time to the first plan, all intervals | | unchanged |

**Four times that must not be mixed:** *first verified plan* (planning CPU until the first confirmed plan, capped), *return of the program* (can be a few seconds after the budget, because a verification that has begun is finished), *CPU of the whole run* (89 s for JD8, which uses its budget), *robot time* (how long the arm moves, 75 s).

## The five comparisons, computed again

240 pairs, 120 scenes, matched by scene and height, one row per method, all with 93.72 s. 3,840 rows checked: no duplicates, no wrong budget, times in order, every later plan shorter, no object moved twice. Intervals resample scenes with another random stream, so the last digit can differ from the report.

| | Solved | Only new / only old | Shorter / equal / longer | Solved, points | Better − worse, points | Ratio of capped time |
|---|---|---|---|---|---|---|
| JV8 − XC8 | 222 / 203 | 21 / 2 | 21 / 153 / 27 | +7.9 [3.8, 12.5] | +5.4 [−2.1, 12.9] | 0.74 [0.67, 0.83] |
| JD8 − JXC8 | 226 / 222 | 5 / 1 | 8 / 212 / 1 | +1.7 [0.0, 3.8] | +4.6 [1.7, 7.9] | 0.98 [0.93, 1.02] |
| JA8 − JXC8 | 222 / 222 | 0 / 0 | 4 / 205 / 13 | 0 | −3.8 [−7.5, 0.0] | 1.01 |
| JD8 − JDr8 | 226 / 227 | 0 / 1 | 5 / 221 / 0 | −0.4 [−1.3, 0.0] | +1.7 [0.0, 3.8] | 1.01 |
| JVT8 − JVN8 | 222 / 200 | 24 / 2 | 25 / 162 / 11 | +9.2 [5.0, 13.8] | +15.0 [8.3, 21.7] | 0.68 [0.61, 0.75] |

- **1.67 and 4.58 are two different numbers.** (5 − 1) / 240 = 1.67 points is coverage. Adding shorter against longer plans, (5 + 8 − 1 − 1) / 240 = 4.58 points, is the net result.
- **JA8 − JXC8 is a borderline result.** The report gives an upper end of −0.4. With another random stream it is 0.0. "The restart is worse than a second planner" is a tendency, no finding.
- **The rivals use their time.** XC8 never ends early without a plan. JXC8 uses 89.7 of 93.72 s, JD8 88.9 s; what is missing are the 11 pairs solved without any relocation. JD8 itself gives up early in 6 pairs, which is to its own disadvantage. JV8 and XC8 both stop at their first plan.

## The placements

| | Targets | Other objects | Together |
|---|---|---|---|
| wanted: plans that count, 226 pairs | 226 | 755 | 981 |
| stored trace is that plan (224 pairs) | 224 | 746 | 970 |
| timely trace lost (2 pairs) | 2 | 9 | 11 |
| counted instead, from the late plans of these pairs | 2 | 7 | 9 |
| published | | | **979** = 970 + 9 |

No trace is missing on disk, used twice, or fails its hash. Distribution over the 970, in millimetres from the cell centre ([table](p1b_audit_v1/placements.csv)), *along* = in the direction in which the hand approaches, positive = too deep:

| | n | Distance: median [5%, 95%], max | More than 3 mm | Along: mean, median [5%, 95%] | Across: largest |
|---|---|---|---|---|---|
| targets | 224 | 6.3 [3.6, 10.3], 11.9 | 100% | +6.6, +6.3 [3.6, 10.3] | 0.6 |
| other objects | 746 | 4.6 [0.4, 8.9], 27.0 | 69% | +2.4, +3.7 [−6.8, 8.1] | 1.3 |

- The error lies along the hand. For targets it has one sign: they end up too deep. For other objects 23% end not deep enough, so **one constant cannot correct both**.
- **Correction of a direction.** Report, theory and the second review said "backwards along the hand". It is the other way round: the stored azimuth says where the hand comes *from*. Objects end up further along the approach.
- After an object was put down, nothing later in the plan moves it by more than 0.05 mm.

## Project 1A

The learned arm of `p1a-scale-v1` had been run without its height table and was labelled as if it had one. The intended arm and a control were run on the same five scenes: 0 of 5 each, as before. The correction is on the branch of Project 1A, which stays closed as a method.
