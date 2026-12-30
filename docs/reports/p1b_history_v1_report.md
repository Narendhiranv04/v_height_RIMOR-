# `p1b-history-v1`: does it matter how an arrangement was reached?

Project 1B, 2026-12-30. Lead: Claude Opus 5.6. [Protocol](../protocols/p1b_history_v1.md), frozen before the outcomes. A pilot on opened scenes that were chosen because they are difficult. Its shares do not describe shelves in general.

**Answer.** Yes, it can. In one scene a few millimetres decide between 0 of 10 and 10 of 10. But this happens too rarely, and two simple things repair it as well. The rule asked for three such scenes and for two in which the planner misses a better plan by it; there is **one, and none**: with another random seed JD8 finds that plan itself. No planner that keeps physical histories apart is built.

![One arrangement, two histories](p1b_history_v1/figures/same_arrangement.png)

## The strongest example, against our own planner

Shelf at 0.58 m, 11 other objects, seven relocations, then the target. JD8 proposed this arrangement. The two objects beside the target had been put down by a hand that came from the side, and stood 3.7 mm too far towards the target. The gap was 33.5 mm. No way out for the hand: 0 of 10 attempts with other samples. JD8 then closed the arrangement for the target (M2), whatever the hand directions. It found another plan with **8** relocations.

The same order with other hand directions leaves 37.1 mm: 10 of 10 attempts, and a verified plan with **7**. Starting from the ready posture of the arm changes nothing, so it is the places and not the arm.

So "one state per arrangement" is wrong as a statement about this robot, and in this run JD8 lost a shorter plan by it. This is a counterexample to the abstraction, found in the wild. It is also the only one, and it is not worth much: **JD8 with seed 1 finds a plan with 7 as well.** By the rule that was fixed before, this is no recovery.

## Part 1: what is refused at all

| Pairs | | Solved | Proposals | Refused | in the step of the target | only objects that never moved | a moved object too | no object |
|---|---|---|---|---|---|---|---|---|
| missed | 14 | 0 | 31 | 31 | 30 | 1 | 0 | 30 |
| refused | 12 | 12 | 77 | 60 | 29 | 20 | 35 | 5 |
| matched | 20 | 20 | 37 | 9 | 7 | 2 | 4 | 3 |
| ordinary | 10 | 10 | 12 | 0 | | | | |

- **Misses are not refusals.** 12 of the 14 pairs without a plan have no refused proposal at all: the search finds nothing to propose. Nothing about histories can help there.
- **The case with 30 refusals** (0.42 m) is one local cause in 30 arrangements: while the target is carried, a finger pad touches the *roof of the shelf*, by 0.04 to 0.63 mm in all 38 executions. No object is involved, so splitting states would only repeat it.
- 9 of the 12 pairs with most refusals repeat one obstacle that never moved.
- In the whole study JD8 had 48 of 240 pairs with any refusal. 25 of them had more than one.

## Part 2: same arrangement, other history

63 situations in 45 pairs. 572 other histories were tried, 133 were reached; with the recorded ones 196. 59 situations have at least two, 41 at least three (15 were needed). Most other orders fail (280 of 572 for lack of a free way of the object that is carried): *an order can rarely be changed at all*. Where two histories exist, objects stand up to 7.8 mm apart in the median.

| | |
|---|---|
| Reproducible differences (≥ 9 of 10 against ≤ 1 of 10) | 3 situations, all in **one** scene, all better than what JD8 had |
| Passed the screening with 5 repeats | 8 situations in 4 scenes; 1.5 expected by shuffling |
| The other three scenes after 10 repeats | 2 to 5 of 10 against 9 or 10 of 10. Below the threshold |
| Two attempts end differently: other *samples*, same history | 18.4% |
| Two attempts end differently: other *history*, same samples | 12.5% |
| Better plan after the alternative was put back | 1 scene (8 → 7) against the runs with seed 0; **0** when JD8 with seed 1 counts too, as the protocol says |

- So there is a real effect in perhaps four of 32 scenes, mostly a matter of degree. New samples change more than a new history. JD8 already draws new samples in every round.
- *Height:* the four scenes stand at 0.30–0.63 m. Of the 27 situations with two histories on low and high shelves none passed the screening. Too few to call it an effect of the height.
- *The model:* in 34 of 192 histories the planner's model gives another answer for the real distances than for the cell centres. This is changed prediction, not changed outcome.

## Part 3: whole runs on the 26 hardest pairs

Same seed and time as JD8. *Better* and *worse* in relocations, no plan is worst.

| | missed (14): new plans | refused (12): better / worse | lost plans |
|---|---|---|---|
| S1, 9 mm of room in the search | **2** | 2 / 6 | **4** |
| S2, constant correction of the put-down | 0 | 2 / 0 | 0 |
| S2m, measured correction | 0 | 1 / 1 | 0 |
| S3, the search is told the real distance | 0 | 3 / 1 | 1 |
| S4, put the last object down again from another direction | 0 | 2 / 0 | 0 |
| H, S4 and orders kept apart | 0 | 2 / 0 | 0 |
| JD8 with seed 1, noise | not run | **6 / 0** | 0 |

- **H is S4.** Same number of relocations in all 26 pairs. Keeping orders apart adds nothing to repeating the put-down.
- **Another seed is worth more than any correction:** 6 of 12 better, none worse. The pairs were chosen by what went wrong with seed 0, so most of this is chance that evens out. The same holds for all gains in this table.
- In the example S2, S2m, S3, S4 and H all find the plan with 7.
- More room for everything (S1) is the only one that solves missed pairs, and it loses twice as many.

## Rule

| Needed | Found | |
|---|---|---|
| reproducible differences in 3 scenes, more than by shuffling | 1 | no |
| better plans in 2 scenes | 0 (1 without seed 1) | no |
| in one of them every simple correction misses it | all five find it | no |

**Stop.** There were enough comparisons, so this is a negative result and not an open one, for these scenes, this simulator and this arm. The corrections S2 and S4 are not put into JD8 either: at most 2 of 240 pairs would gain, and these pairs were seen.

## Limits

- One gripper, equal friction, no noise in the simulator. A real hand would place worse and not repeatably.
- "Reached" depends on our motion routines. Histories that they cannot find are missing.
- The median of the correction comes from the same study as these pairs. That favours S2.
- The seed of JD8 was not repeated on missed pairs, to save time.
- The budget of 10 CPU hours up to this decision was kept: 8.7, all of stage 1 and of this pilot included, with 0.3 for the preparation of the next study.

**Files.** [refusals](p1b_history_v1/refusals.csv), [situations](p1b_history_v1/foci.csv), [whole runs](p1b_history_v1/whole_runs.csv). Code: `src/vheight/p1b/history.py`, `history_result.py`, tests `test_p1b_history*.py`. Commands stand in the head of these files. Scenes and rows are private.
