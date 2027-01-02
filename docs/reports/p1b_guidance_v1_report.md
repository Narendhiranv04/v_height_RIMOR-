# `p1b-guidance-v1`: does the search have to know the height of the shelf?

Project 1B, 2026-12-31. Lead: Claude Opus 5.6. [Protocol](../protocols/p1b_guidance_v1.md), frozen before anything was planned on these scenes. 84 new scenes at two heights each, 168 pairs of scene and height, simulation only. Corrected after an [independent review](P1B_GR_review.md).

**Answer: yes, roughly.** Measured against a search that takes 0.55 m for every shelf, the simplest wrong assumption. Where the shelf was less than 8 cm from 0.55 m nothing was lost (1 better, 1 worse of 42 pairs), so nothing here says that the height has to be known *exactly*. (*Added 2026-12-31:* nor is it a tolerance of 8 cm. With 1 and 1 of 42 pairs a loss of up to 8 points is not excluded, one-sided 95%. The question got a study of its own. *2027-01-02:* [its result](p1b_resolution_v1_report.md): with the nearest of five heights, wrong by 3.3 cm on average, 32 of 256 scenes end worse and 5 better. "Roughly" is not enough.) Every arm executes and checks at the true height, so every returned plan is valid. The only difference is what the *search* believes. If it believes in 0.55 m, it ends with a worse plan or none in 36 of 168 pairs and with a better one in 3.

| At 93.72 CPU s, true height against 0.55 m in the search | JD8 (**primary**) | JXC8 |
|---|---|---|
| **better minus worse** (36 better, 129 equal, 3 worse) | **+19.6 points [12.5, 27.4]** | +17.3 [11.3, 23.8] |
| solved, of 168 | **162 against 149** (14 won, 1 lost): +7.7 [3.6, 12.5] | 161 against 150 (12, 1): +6.5 [2.4, 10.7] |
| capped time to the first verified plan | × 0.68 [0.59, 0.79] | × 0.69 [0.60, 0.80] |
| where both solve: shorter / equal / longer | 22 / 124 / 2 of 148 | 20 / 127 / 2 of 149 |

Scenes resampled, 95%. The rule asked for at least 5 points with a lower end above 0 and no loss of solved pairs. It is met: *the height matters for the decisions.* The *decisions* are what to move, where and in which order. This settles what the [final study](p1b_final_v1_report.md) had left open, for this shelf and this arm. It does **not** say that planning at the true height is a new idea. Every sensible user does it. What we add is the size of the loss, and where it comes from.

![Over time](p1b_guidance_v1/figures/over_time.png)

## 93.72 s do not repair it

| Solved by, CPU s | 10 | 20 | 40 | 60 | 93.72 |
|---|---|---|---|---|---|
| JD8, true height | 77 | 131 | 158 | 160 | 162 |
| JD8, 0.55 m | 59 | 115 | 139 | 146 | 149 |
| better minus worse | +13.7 | +18.5 | +20.8 | +18.5 | +19.6 |

| Relocations of others | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | no plan |
|---|---|---|---|---|---|---|---|---|---|---|
| JD8, true height | 7 | 25 | 42 | 27 | 31 | 11 | 14 | 3 | 2 | 6 |
| JD8, 0.55 m | 5 | 25 | 36 | 26 | 31 | 11 | 9 | 4 | 2 | 19 |

The intervals of all five times are above 0 ([table](p1b_guidance_v1/tables/over_time.csv)). We had asked whether JD8, which asks for ways around objects again and uses all of its time, repairs a wrong picture by itself. Not within this time: better minus worse stays flat. A part of the missing *plans* does come later, the gap is 19 solved pairs at 40 s and 13 at the end. Both planners lose about the same: the difference of the two effects is +2.4 points [−0.6, 6.0], open. Until the first plan they do nearly the same (same first plan, or none, in 335 of 336 comparisons; the code lets them differ from the second round on, [corrected](../protocols/p1b_guidance_v1.md)), so they are not two confirmations.

## Where it matters

| Height of the shelf, 42 pairs each | Better / worse | Better minus worse | Solved | Capped time |
|---|---|---|---|---|
| low, 0.15–0.30 m | 18 / 2 | +38.1 [21.4, 54.8] | 41 / 35 | × 0.50 [0.36, 0.72] |
| reference, 0.30–0.47 m | 12 / 0 | +28.6 [16.7, 42.9] | 42 / 40 | × 0.72 [0.55, 0.93] |
| nominal, 0.47–0.63 m | 1 / 1 | 0 [−7.1, 7.1] | 42 / 42 | × 1.02 [0.94, 1.13] |
| high, 0.63–0.68 m | 5 / 0 | +11.9 [2.4, 21.4] | 37 / 32 | × 0.70 [0.52, 0.88] |

Described, not tested. By distance from 0.55 m: below 8 cm 1 better, 1 worse of 42; 8 to 13 cm 7 and 0 of 51; 13 to 20 cm 4 and 0 of 19; more than 20 cm 24 and 2 of 56. With 9–10 others +20.2, with 11–12 others +19.0. On **12 easy scenes** (3–8 others) every arm solves everything, 1 plan is shorter with the true height and 11 are equal: there the height costs mostly time.

## Where the loss comes from: often other objects have to leave

![Sets](p1b_guidance_v1/figures/by_sets.png)

For each pair the smallest sets of objects that have to leave were computed without any planner, at 0.55 m and at the true height. The statistic was fixed before.

| JD8, true height against 0.55 m | Pairs | Better | Worse |
|---|---|---|---|
| no smallest set in common | 42 | 21 | 1 |
| at least one in common | 126 | 15 | 2 |

- **M2 repeats.** Difference 37.3 points [18.2, 55.8], inside band × density 33.4 [13.5, 52.3]. **But these pairs are also harder:** all 6 pairs that the search at the true height fails are among the 42, its first plan takes 17 s there and 9 s elsewhere (medians, failures counted at the limit), and it moves 4.1 against 2.7 objects. The control that was planned, two planners that both know the height, shows no gap (4.5 [−1.9, 12.1]), but these two differ in only 4 pairs at all, so it could hardly show one. The reviewer's regression, with distance from 0.55 m, side of 0.55 m, number of objects and size of the set held fixed, leaves 34 points [14, 53]. So hardness alone does not explain it, and a cause is not proven.
- **It comes mostly from one direction** (seen afterwards, computed by the reviewer): against pairs with a common set, pairs where 0.55 m asks for *too many* objects gain 50 points more [18, 78], those where it asks for too few 13 [−5, 35], both inside band × density.
- **It is not the whole story.** 15 of the 36 gains happen although the same objects have to leave. Outside the nominal band these pairs also gain (14 better, 1 worse of 88). In the earlier data they had not (5 and 5 of 52). In 12 of the 15 the search at 0.55 m proposed steps that the executor refused at the real height (median 23 over the 15); among the equal pairs with a common set 39 of 109 have any refused step. A refusal is a failed attempt and no proof that the arm cannot do it.
- **M1.** Same layout at two heights: the change of the smallest set and the change of the fewest relocations go the same way, rank correlation 0.59 [0.35, 0.78] on 79 scenes. For known motions this is expected. The line that would say more is that of the search that never saw the height: 0.22 [−0.12, 0.52], open.

![One layout at two heights](p1b_guidance_v1/figures/same_layout.png)

**Seen only afterwards: where it costs something, a too careful picture gives longer plans and a too bold one no plan.** Not planned, so an observation and no test.

| The smallest set at 0.55 m is … than at the true height | This study: better / worse | Earlier scenes (JV8's search) |
|---|---|---|
| **larger** (too careful) | **16 / 1 of 21** | **13 / 1 of 22** |
| smaller (too bold) | 4 / 0 of 19 | 4 / 0 of 18 |

Of the 16 gains over a too careful picture 13 are shorter plans and 3 are plans against none. All 4 gains over a too bold one are plans against none. Counted by lost plans alone, neither is worse (3 of 21, 4 of 19). In the earlier scenes the split is less clear: 6 of the 13 gains over a too careful picture were plans against none. A reading that fits: a too bold search is told by the executor, and either finds another plan or runs out of time. A too careful one never proposes the short plan, and nothing tells it. *Against it:* 0.55 m is too careful on low shelves (20 of 21 below 0.47 m) and too bold mostly on high ones (12 of 19 above 0.63 m), so this may be the height and not the direction. Inside band × density the difference is 53 points [−13, 100] here and 39 [3, 73] before: undecided. (Sizes above 6 count as one class.)

## Counterexamples

- *The wrong picture wins.* Three pairs. At 0.19 m only the search at 0.55 m finds a plan, with 5 relocations. At 0.26 m it finds 2 instead of 3, at 0.50 m 4 instead of 6. A search with samples and a time limit has luck, and the true height guarantees nothing for a single scene.
- *Other sets, no loss.* In 20 of the 42 pairs without a common set the plans are equally good.
- *The method on top of it.* **JD8 is not clearly better than JXC8 here:** 162 against 161 solved, 2 plans shorter, 1 longer, +1.2 points [−1.2, 3.6]. In the final study it was +4.6 [1.7, 7.9]. The lead of our last addition did not repeat. These arms search with other IK starts, do not hand postures to the executor and never give up early, so it is not the identical comparison, but the claim should not be made any more.

## What went wrong, and what was changed

- **One run of JDN8 crashed.** As the protocol says it counts as no plan. The cause was a fault in the executor: an old entry of its queue threw away a state that had been made again. It is repaired, with a test. The same run with the repaired code solves the pair (4 relocations, 52 s). With that run in place of the crash: +19.0 [11.9, 26.2], 162 against 150, same verdict; M2 31.0 [10.9, 50.0] ([table](p1b_guidance_v1/tables/tests_with_rerun.csv)). The other 671 runs are from the code before the repair.
- No replay was rejected. Three runs have a plan that came 3 s after the limit and does not count. For one of them, JXT8, an earlier plan counts. For JDN8 and JXN8 in the same pair it was the only plan, so one of the 14 won pairs is a near miss.
- The arms JDN8 and JXN8 lose time by refused proposals (12 per pair against 1). That is a part of the effect, not an unfairness: both arms get the same checks. The fault above can have cost only three other runs some time, all of the search at 0.55 m and all solved (reviewer).
- The table by direction and the count of refused steps were added after the results were seen.

## Limits

- *Against a straw man?* 0.55 m for every shelf is the simplest wrong assumption. A search at the nearest of a few stored heights was not run. An earlier analysis suggests that it would lose little: smallest sets copied from a near height were right in 94 to 98% of cases.
- One generator of scenes, ours. One arm with its base mounted as in our model. Heights known exactly. No hardware.
- One seed per arm. Pairs of a scene are not independent, so scenes were resampled.
- The smallest sets are for sampled motions. They are no proof of what has to leave.
- No plan means *unknown*.

## Replays

Eight stored plans of the study, executed again in a new simulation with the final code. All reproduce their verdict with a deviation of 0.

| | Height | Search | Relocations |
|---|---|---|---|
| easy (2) | 0.35, 0.68 m | true height | 0, 3 |
| difficult (2) | 0.67, 0.65 m | true height | 8, 8 |
| rescued, no plan with 0.55 m (2) | 0.17, 0.29 m | true height | 2, 7 |
| lost, no plan with the true height (1) | 0.19 m | 0.55 m | 5 |
| 0.55 m has the shorter plan (1) | 0.50 m | 0.55 m | 4 |

*Negative controls:* the same joints at a shelf 3 cm higher or lower are refused in 8 of 8 (the grasp is wrong). Plans with one relocation left out are refused in 37 of 37, mostly because the next motion does not start where the arm is, so this second control says little about contacts.

*The command as a user runs it,* final code, three of these pairs: 8, 2 and 5 relocations, all replayed. The last one is the **lost pair**: JD8 as it is used solves it after 16 s. It was lost by JDT8's own random starts.

## Cost

168 pairs × 4 arms: 16.9 CPU h, sets 1.3, easy scenes 0.5. Whole assignment, final checks included: 28.2 of 32 CPU h. The rest was left unused.

**Reproduce.** `python -m vheight.p1b.guidance_result --rows … --easy … --looks … --out DIR`, figures `python -m vheight.p1b.guidance_figures --tables DIR --out DIR`. Runs: arms JDT8, JDN8, JXT8, JXN8 of `vheight.p1b`, seed 0, 93.72 s, at most 8 relocations; sets: `vheight.p1b.atlas frozen --nominal --seeds 5`. Code of the runs: SHA-256 of the package `69da9a9398c4bd0f…`. Scenes and raw rows are private; the hashes of the lists stand in the protocol. Tables: [folder](p1b_guidance_v1/tables).
