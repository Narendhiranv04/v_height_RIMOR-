# Protocol `p1b-guidance-v1`: does the search have to know the height of the shelf?

Project 1B. Written on 2026-12-30. Scenes were generated after the design was written, nothing was planned on them before the freeze. Lead: Claude Opus 5.6. Reached because [`p1b-history-v1`](p1b_history_v1.md) did not meet its rule for a new method.

**Question.** The shelf stands at a given height *h*. A planner may decide *what to move, where to and in which order* with the geometry at *h*, or with the geometry at the usual 0.55 m, and correct itself only through executions at *h*. Does the true height in the decisions give better verified plans? When?

**Known before.** On 240 other pairs the first-plan planner JV8 solved 9.2 points more with the true height (JVT8 against JVN8), 15.0 points better minus worse. The effect on solved pairs was not seen on 48 other scenes of the same shelf. Open: whether the final planner JD8, which uses all of its time and asks for ways around objects again, repairs a wrong picture by itself; and when the height matters.

A critic (P1B-GC) read the draft. Thirteen objections, no run before they were handled. Marked with ° where they changed something.

## Arms

All execute and verify at the true height, with the same executor, grasps, 10 mm margin, replay, one core, 93.72 CPU s, at most 8 relocations.

| | Search | Geometry in the search |
|---|---|---|
| **JDT8** | JD8 | at *h*, in a layer of its own |
| **JDN8** | JD8 | at 0.55 m, in a layer of its own |
| JXT8 | JXC8: JV8, then sets, orders, places | at *h*, own layer |
| JXN8 | JXC8 | at 0.55 m, own layer |

- *Leaks, checked in the code and by a test.* The layer of the search has its own robot, picks, routes and caches. No posture or grasp of the search is handed to the executor in any arm. Ways around objects (JD8) are asked in the layer of the search.
- *What crosses* from the executor: step refused, stage, depth, objects touched, whether more samples may help, and the length of the last verified plan. This is the check at the true height that a robot would have as well, the same in both arms.
- *Other IK starts than the executor.*° The search draws with seed +500 in all four arms. With equal seeds the true-height search would find the very postures that the executor finds again, and agreement by equal samples would pass for an effect of the height. So these arms are not exactly JVT8 and JVN8 with more time.
- *No arm gives up early.*° JD8 normally ends after six empty rounds without a plan. A wrong picture may give empty rounds more often. Here all arms go on until the time is over.
- *Limit of the second planner.*° JXC8 starts with the same first-plan search as JD8. The two differ only after the first plan. So JXT8 against JXN8 is no independent repetition, and the difference of the differences says only how the *rest of the time* reacts to the height.
  *Correction of 2026-12-31, after the study:* "only after the first plan" is too strong. From its second round on JD8 asks cut steps again also while it has no plan, and after six empty rounds JXC8 hands over to its second search. So the two *can* differ before a first plan. They hardly did: the first plan (or none) is the same in 167 of 168 pairs with the true height and in 168 of 168 with 0.55 m. In the one other pair JD8 found a plan after 78 s and JXC8 none. No run or number changes.
- JDT8 computes some geometry twice, so it is a little slower than JD8 as it is used. That costs both arms the same.

## Scenes

New, salt `rimor-p1b-guidance-v1`, checked against all layouts of all earlier studies. 84 scenes: 42 with 9–10 and 42 with 11–12 other objects. Two heights each, from a hash of the scene and its rank: bands low 0.15–0.30, reference 0.30–0.47, nominal 0.47–0.63, high 0.63–0.68 m, all six pairs of bands equally often in both densities (7 each). 168 pairs. Then easy scenes with 3–8 others, one height, bands in turn, as a control where little should change: up to 12, as many as fit, in the frozen order.

SHA-256 of the private lists (first 16 digits): crowded `9df389c07a2bfe14…`, easy `7efc4b3b6a45000b…`.

## Runs

Seed 0. The four arms of a pair back to back on the same core, order rotates with the pair, pairs in a hash order. If the budget of the assignment ends the runs early, the pairs done so far in this order are analysed and the number is reported. A pair counts if all four arms are complete. Nothing else is excluded. A crash counts as no plan.

## One primary test

**JDT8 against JDN8, better minus worse at 93.72 s**: share of pairs with fewer relocations (or a plan against none) minus share with more. Scenes are resampled (10,000 draws, 95%).

- *Height matters for the decisions* if it is at least **5 points**, the lower end is above 0, **and** the lower end for solved pairs is above −2.5 points.
- *It does not, usefully,* if the upper end is below 5 points.
- Otherwise *undecided*.

No look at the comparison before all runs are done.

Power, resampled from the 120 old scenes (JVT8 against JVN8, 15.0 points): 0.98 with 84 scenes, 0.62 if the effect is only 9 points.

## Planned, not decisive

1. The same for JXT8 against JXN8.
2. **Difference of the differences**: (JDT8 − JDN8) − (JXT8 − JXN8), better minus worse against the common scale: score of a pair is the sign of the difference in relocations. The sample is too small for a small interaction: an interval that contains 0 is reported as open.
3. Solved, capped time of the first plan, solved at 10, 20, 40, 60, 93.72 s; discordant pairs and ties; relocations, and their difference where both solve; motion time; failed replays; CPU, memory. The counters of motion checks see only the layer of the executor in these arms and are not used.
4. Bands and densities: described, no tests. Within 0.47–0.63 m the nominal picture is nearly right, so a small effect there is expected.

*How often "undecided" is to be expected.*° If there is no effect at all and 10% of the pairs go each way, the rule says "not usefully" in about a third of such studies and "undecided" in two thirds. If the effect is exactly 5 points, it says "matters" in about 39%. "Undecided" is no evidence for "no effect".

## Mechanism, exploratory with statistics fixed before

*Looks* at the smallest closed sets of objects that have to leave (`atlas frozen --nominal --seeds 5`), at both heights and at 0.55 m, with IK starts that no planner used. On 60 opened scenes the sets of two IK seeds at the same height had one in common in 120 of 120 cases, so other sets are not noise of the samples.

- **M2, the main one.** *Other sets:* no smallest set at 0.55 m is a smallest set at *h*. *Common set:* at least one is. Is JDT8 better than JDN8 more often in the first group? The groups are made without any planner. But far from 0.55 m, and with many objects, both the sets and everything else differ more. So the difference is taken **inside each band × density**° and averaged with weights n₁n₀/(n₁+n₀). It *repeats* if the lower end of this value is above 0. Shown as well: the raw difference, pairs outside 0.47–0.63 m alone, and the same grouping for JDT8 against JXT8, which both know the height. A gap there would mean that these pairs are only harder.

| Before, 60 opened scenes, 120 pairs | other sets: better / worse of 46 | common set: better / worse of 74 | difference | inside band × density |
|---|---|---|---|---|
| JVT8 against JVN8 | 20 / 1 | 9 / 5 | 35.9 [18.2, 53.9] | 43.0 [23.2, 62.1] |
| the same outside 0.47–0.63 m | 19 / 1 of 42 | 5 / 5 of 52 | 42.9 [24.0, 62.2] | 47.9 [27.3, 67.3] |
| *control:* JD8 against JV8, both know the height | 15 / 1 | 16 / 0 | 8.8 [−9.0, 26.6] | 3.2 [−16.2, 22.2] |

- **M1, a check of consistency.** Same layout at two heights: rank correlation between the change of the size of the smallest set and the change of the fewest relocations found by any arm. Before: 0.74 [0.57, 0.86] on 56 opened scenes. For known motions the set is a lower bound of the relocations, so a correlation is expected° and proves no cause. The line of JDN8, whose search never saw the sets at *h*, is the one that says most (JVN8 before: 0.42 [0.10, 0.67]).

## Cost

Spent before: 8.7 CPU h. 168 pairs × 4 × 93.72 s = 17.5 and a little for start and end of each run, looks 1.3, easy at most 1.2. The runs stop where 29 h are reached, so 3 of the 32 stay for tests, replay and review. Order: crowded, looks, easy.
