# Protocol `p1b-guidance-v1`: does the search have to know the height of the shelf?

Project 1B. **DRAFT until the scene hashes below are filled in.** Written on 2026-12-30 before any scene below was generated. Lead: Claude Opus 5.6. Reached because [`p1b-history-v1`](p1b_history_v1.md) did not meet its rule for a new method (or see the note at the end).

**Question.** The shelf stands at a given height *h*. A planner may decide *what to move, where to and in which order* with the geometry at *h*, or with the geometry at the usual 0.55 m, and correct itself only through executions at *h*. Does the true height in the decisions give better verified plans? As much for one planner as for another? Where?

**Known before.** On 240 other pairs the first-plan planner JV8 solved 9.2 points more with the true height (JVT8 against JVN8), 15.0 points better minus worse. Open: whether the final planner JD8, which uses all of its time and asks for ways around objects again, repairs a wrong picture by itself; and whether the strongest rival needs the height as much.

## Arms

All execute and verify at the true height, with the same executor, grasps, 10 mm margin, replay, one core, 93.72 CPU s, at most 8 relocations.

| | Search | Geometry in the search |
|---|---|---|
| **JDT8** | JD8 | at *h*, in a layer of its own |
| **JDN8** | JD8 | at 0.55 m, in a layer of its own |
| JXT8 | JXC8: JV8, then sets, orders, places | at *h*, own layer |
| JXN8 | JXC8 | at 0.55 m, own layer |

*Leaks, checked in the code and by a test.* The layer of the search has its own robot, IK starts, picks, routes and caches. No posture or grasp of the search is handed to the executor in any arm. Ways around objects (JD8) are asked in the layer of the search. The only thing that crosses is the report of the executor: step refused, stage, objects touched. This is the check at the true height that a robot would have as well, and it is the same in both arms. JDT8 computes some geometry twice, so it is a little slower than JD8 as it is used; that costs both arms the same.

## Scenes

New, salt `rimor-p1b-guidance-v1`, checked against all layouts of all earlier studies. 84 scenes: 42 with 9–10 and 42 with 11–12 other objects. Two heights each, from a hash of the scene and its rank: bands low 0.15–0.30, reference 0.30–0.47, nominal 0.47–0.63, high 0.63–0.68 m, all six pairs of bands equally often in both densities (7 each). 168 pairs. Then 12 easy scenes with 3–8 others, one height, bands in turn, as a control where little should change.

SHA-256 of the private lists: *to be filled in at the freeze*.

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
3. Solved, capped time of the first plan, solved at 10, 20, 40, 60, 93.72 s; discordant pairs and ties; relocations, and their difference where both solve; motion time; failed replays; CPU, memory.
4. Bands and densities: described, no tests. Within 0.47–0.63 m the nominal picture is nearly right, so a small effect there is expected.

## Mechanism, exploratory with statistics fixed before

*Looks* at the smallest closed sets of objects that have to leave (`atlas frozen`), at both heights and at 0.55 m, with IK starts that no planner used (seed +5).

- **M1.** Same layout at two heights: rank correlation between the change of the size of the smallest set and the change of the fewest relocations found by any arm. Before: 0.74 [0.57, 0.86] on 56 opened scenes. It *repeats* if the lower end is above 0.3. Two of the arms use such sets to prune, so this is no independent proof of a cause.
- **M2.** Pairs in which no smallest set at 0.55 m is still a smallest set at *h*, against pairs in which one is: is JDT8 better than JDN8 more often in the first? Difference in better minus worse, scenes resampled.

## Cost

168 pairs × 4 × 93.72 s = 17.5 CPU h, easy 1.2, looks 1.3. At least 3 h of the 32 stay for tests, replay and review.
