# Report `p1b-final-v1`: the planner for any usable shelf height

Project 1B, 2026-12-30. Lead: Claude Opus 5.6. [Protocol](../protocols/p1b_final_v1.md), frozen before the scenes were planned on. [Method on one page](../p1b/METHOD.md), [theory](../p1b/THEORY.md), [prior work](../literature/p1b_contributions.md). All numbers come from the [tables](p1b_final_v1/tables). Simulation only. *Corrected on 2026-12-30 after an [audit](p1b_audit_v1_report.md): robot times and the count of placements. Solved pairs, relocations and planning times did not change.* **Later study, 2026-12-31 ([report](p1b_guidance_v1_report.md)): on 168 new pairs the lead of JD8 over JXC8 did not repeat (+1.2 [−1.2, 3.6]), the effect of the true height did (+19.6 [12.5, 27.4]).**

## Answer

**Default planner: JD8.** It searches over arrangements with the arm's geometry at the actual height, returns its first plan after 21 CPU s (mean, open pairs counted with the full time), and uses the rest of the 93.72 s to look for plans with fewer relocations. On 240 new crowded pairs (scene and height) it finds a verified plan in 226, and moves at most three objects in 136.

- **All four planned tests pass, but two of them were easier than they looked.** Two independent reviews found that my rivals wasted time. I built the strongest versions that the same parts allow and ran them on the same pairs. The answers below are against those.
- **Searching over arrangements** solves 222 pairs, the older order "sets, orders, places" 203: +7.9 points [3.8, 12.5], in 0.74 of the time [0.67, 0.83]. The gain is on full shelves.
- **At equal time** JD8 is ahead of the best simple rival by a small margin: +4.6 points better − worse [1.7, 7.9]. The plain restart is not; it is *behind* a second planner.
- **The true height.** A search that assumes 0.55 m loses 9 points of solved pairs, and 18 points on low shelves [8, 30]. A second seed on the same scenes repeats this. **48 other scenes do not repeat it clearly**, so the size of the effect depends on the scenes.
- **No part is a new idea by itself**, and the one that we added at least partly repairs an error of our own bound.

![Coverage and quality against time](p1b_final_v1/figures/over_time.png)

## Planned tests

Scenes resampled, 98.75% intervals, time with verification.

| | Contrast, 240 pairs | Solved | Difference (points) | Ratio of capped time | Better − worse (points) | |
|---|---|---|---|---|---|---|
| **H1** | JV8 − XL8: is searching over arrangements better than sets, orders, places? | 222 / 198 | **+10.0 [4.8, 15.8]** | **0.71 [0.61, 0.81]** | +5.8 [−3.8, 15.8] | passes |
| **H2** | JVT8 − JVN8: does the search need the true height? | 222 / 200 | **+9.2 [4.2, 15.0]** | 0.68 [0.59, 0.77] | +15.0 [6.7, 23.3] | passes |
| **H3a** | JA8 − JX8: is a restart with one relocation less better than a second planner that ends at its first plan? | 222 / 222 | 0 | 1.00 | **+8.3 [1.7, 15.0]** | passes, see below |
| **H3b** | JD8 − JA8: does it help to ask cut steps again? | 226 / 222 | +1.7 [−0.8, 4.2] | 0.97 [0.91, 1.02] | **+8.3 [3.3, 13.8]** | passes |

*Better − worse* counts pairs with fewer against pairs with more relocations at 93.72 s; no plan is the worst. With the endpoint of the earlier studies (plan found before 93.72 s, verification not charged) H1 is +9.6 and 0.65, H2 +8.3 and 0.64.

### The same questions against stronger rivals

Added after the reviews, each time with the reading written down before the runs ([additions 2 and 3](../protocols/p1b_final_v1.md)). Exploratory, 95% intervals.

- *H1:* XL8 hands random sequences to the executor now and then, a rule of the older planner. None of 6,485 gave a plan. **XC8** is XL8 without them.
- *H3a:* JX8 ends after 40 CPU s on average, JA8 after 88. **JXC8** is JV8 until its first plan or until it gives up, then XC8 to the end, with one relocation less.

| 240 pairs | Solved | Difference (points) | Ratio of capped time | Better − worse (points) | Reading |
|---|---|---|---|---|---|
| **JV8 − XC8** | 222 / 203 | **+7.9 [3.8, 12.5]** | **0.74 [0.67, 0.83]** | +5.4 [−2.1, 12.9] | H1 stands, smaller |
| **JD8 − JXC8** | 226 / 222 | +1.7 [0.0, 3.8] | 0.98 [0.93, 1.02] | **+4.6 [1.7, 7.9]** | JD8 stays the default |
| JA8 − JXC8 | 222 / 222 | 0 | 1.01 | −3.8 [−7.5, −0.4] | the restart is worse than a second planner |

JD8 against JXC8: 8 plans shorter, 1 longer, 5 more pairs solved, 1 lost. So what counts most is to go on at all, and asking cut steps again puts the present search ahead by little. With the first, weaker pair of rivals (JXA8, XA8) the results are the same in direction, table `equal_time`.

**Second seed, 120 pairs:** H1 +11.7 [4.9, 19.5], H2 +7.5 [1.6, 14.5]. **60 pairs, 95%:** JA8 − JV8 +23.3 [13.3, 33.9], JD8 − JA8 +8.3 [1.7, 15.9].

**What H1 does not say.** It compares two programs at 93.72 s: XC8 has not ended in the 21 pairs that only JV8 solves. XC8 also asks for slow postures of the target earlier. JV8's *first* plans are not shorter: where both solve, 21 are shorter and 27 longer than those of XC8, and with at most three relocations it solves 108 pairs against 120. It is ahead on full shelves (11–12 others: +14.2 points [6.7, 22.5]) and not measurably with 9–10 (+1.7 [−1.7, 5.0]). The second seed was run against XL8 only.

## Where the gains come from

| Change | Pairs | Solved | Difference (95%) | Better − worse (95%) |
|---|---|---|---|---|
| up to 8 instead of 5 relocations (JV8 − JV5) | 120 | 111 / 91 | **+16.7 [9.6, 24.6]** | +10.8 [1.7, 20.0] |
| picks in the bound (JV8 − JW8) | 120 | 111 / 105 | +5.0 [1.7, 9.1] | 0.0 [−5.8, 5.7] |
| go on after the first plan (JA8 − JV8) | 240 | 222 / 222 | 0 | **+18.3 [13.3, 23.8]** |
| ask cut steps again (JD8 − JA8) | 240 | 226 / 222 | +1.7 [0.0, 3.8] | +8.3 [4.6, 12.5] |
| choose the sets by the plane, not at random (JD8 − JDr8) | 240 | 226 / 227 | −0.4 [−1.3, 0.0] | +1.7 [0.0, 3.8] |
| everything together (JD8 − M7X5, the planner of the fourth study) | 120 | 112 / 90 | +18.3 [10.5, 26.8] | +30.8 [21.9, 40.2] |

- **The credit rule fails.** JD8 is not better than the same method with random sets by the rule of the protocol (lower end must be above 0; it is 0.0). At an equal number of motion checks the difference is +2.5 [0.4, 5.0]. So the gain belongs to *asking cut steps again*, not to *which* sets are asked. The power for this test was low (about 0.3).
- **The control is not a perfect twin.** JDr8 draws sets of the *largest* allowed size and does not ask whether they can leave. It finds more new ways (18 against 13 per pair) and rules out fewer steps (185 against 855). The result means *unresolved*, not "random sets do as well".
- **The part repairs, at least partly, our own error.** JV8 cuts a step if the ways known so far are shut ([proposition 12](../p1b/THEORY.md)). In 7 of the 16 pairs in which JD8 is shorter than JA8, XL8, which has no such cut, had a plan as short.
- **JD8 is not "JV8 and then more".** It asks cut steps again from its second pass on, also before it has a plan. So its first plan differs from that of JV8 in 6 of 240 pairs: 5 that JV8 leaves open, and one that JD8 loses. In three of the five JA8 had given up early, after six empty passes. Where both solve, JD8 is shorter than JA8 in 16 pairs and longer in none.
- **Correction to `p1b-joint-v1`.** There the picks in the bound "hardly mattered". Here they give 5 points and a quarter of the time.
- **Other ways to use the time are weaker.** JV8 with up to six seeds improves 1 of 60 plans. Half of the time for five relocations and half for eight solves 108 of 120.

![Relocations](p1b_final_v1/figures/lengths.png)

**How good are the plans?** Hand and object alone, without the arm, give a lower bound that holds at every height (proposition 2). It proves 40 of the 226 plans to be shortest within the grammar. On average the plans are 2.2 relocations above it. No plan is below it. The bound is weak, so this is not the distance to the optimum.

## Height and density

![Height and density](p1b_final_v1/figures/height_and_density.png)

| Shelf | 9–10 others: true / 0.55 m, of 30 | Time ratio (95%) | 11–12 others: true / 0.55 m, of 30 | Time ratio (95%) |
|---|---|---|---|---|
| low, 0.15–0.30 m | 29 / 27 | 0.56 [0.40, 0.76] | 29 / 20 | 0.52 [0.40, 0.66] |
| reference, 0.30–0.47 m | 29 / 29 | 0.76 [0.49, 1.17] | 30 / 28 | 0.72 [0.55, 0.97] |
| nominal, 0.47–0.63 m | 29 / 28 | 0.83 [0.57, 1.03] | 29 / 26 | 0.74 [0.57, 0.95] |
| high, 0.63–0.68 m | 26 / 22 | 0.65 [0.45, 0.87] | 21 / 20 | 0.83 [0.69, 0.94] |

- The loss from the wrong height is largest on **low** shelves: 58 against 47 of 60, +18.3 points [8.3, 30.0]. Low *and* full it is 29 against 20 of 30, +30 [10, 50], a small group.
- High shelves are hard for both: 47 of 60 at the true height, against 58 or 59 in the other bands. 9 of the 14 pairs that JD8 leaves open are above 0.63 m.
- Near 0.55 m the two should agree, but the band reaches from 0.47 to 0.63 m. JVN8 is right only in its middle.

**What the height changes in the problem itself.** For 60 scenes at their two heights, without planning, *for the sampled motions*: the smallest set of objects that has to leave has another **size** in 26 of 60 scenes, and there is no **common** smallest set in 30 of 60. Over all comparisons the sizes differ by 0.65 objects. Sets above six objects count as one class, because ways around were looked for with up to six. Another IK seed at the same height changes no size and leaves a common smallest set in 120 of 120. The sampling is saturated here, so this shows that the difference is no noise, not 120 separate confirmations.

## Transfer

![Transfer](p1b_final_v1/figures/transfer.png)

| Condition | Pairs | JD8 | JV8 | XC8 | JV8 − XC8 solved (95%) | … ratio of capped time | JD8 − JV8 better − worse (95%) |
|---|---|---|---|---|---|---|---|
| same shelf, new scenes | 48 | 44 | 44 | 41 | +6.3 [0.0, 14.6] | 0.80 [0.67, 0.95] | +18.8 [8.3, 31.3] |
| inner height 0.35 instead of 0.60 m | 48 | 42 | 42 | 41 | +2.1 [0.0, 6.3] | 0.85 [0.73, 0.99] | +25.0 [12.5, 37.5] |
| Panda arm with the gripper of the xArm7 | 48 | 44 | 44 | 41 | +6.3 [0.0, 14.6] | 0.83 [0.69, 1.01] | +16.7 [6.3, 27.1] |
| held-out family of the upstream generator, 4 to 7 others | 96 | 96 | 96 | 96 | 0 | **1.19 [1.09, 1.30]** | +13.5 [7.3, 19.8] |

*3 to 8 other objects, 48 pairs: JD8 48, JV8 48, XL8 47.*

- **Against the stronger rival the gain in solved pairs is not established in any transfer condition**: always in the same direction, but every interval begins at 0. In time it is, in two of three. Against XL8 as planned it was +8.3, +8.3 and +14.6 points, so much of that was the handicap of XL8. The first three rows use the same 48 scenes, so they are not three independent confirmations.
- *Length of the plans:* JV8's first plans are longer than those of XC8 with the low roof (better − worse −14.6 [−27.1, −2.1]). JD8, which uses all of the time, is ahead of XC8's first plans in all three conditions.
- **On the held-out family the older search is faster**, and its first plans are shorter in 8 pairs and never longer. These shelves hold only 4 to 7 other objects and everybody solves them. JD8 ends with shorter plans than XC8 in 5 pairs, longer in none, but needs the whole time for it.
- **The effect of the height is less stable than the main study suggests** ([addition 1](../protocols/p1b_final_v1.md), exploratory, its reading was written before the runs). The search at the true height (JVT8) against the search at 0.55 m (JVN8), on the same 48 scenes:

  | | Solved | Ratio of capped time (95%) | Better − worse (95%) | Direction repeated? |
  |---|---|---|---|---|
  | same shelf | 43 / 43 | 0.94 [0.76, 1.15] | +12.5 [0.0, 27.1] | **no** |
  | inner height 0.35 m | 40 / 38 | 0.92 [0.77, 1.11] | +4.2 [−10.4, 18.8] | **no** |
  | Panda arm | 43 / 37 | 0.74 [0.56, 0.96] | +27.1 [10.4, 43.8] | yes |

  All ratios are below 1, but in the same shelf the effect on time and on solved pairs is clearly smaller than on the 240 pairs (the ratios differ by a factor of 1.37 [1.09, 1.72]). In *better − worse* it is not smaller (+12.5 against +15.0). I have no explanation other than the scenes. All 288 pairs of this shelf together give +7.6 points [4.1, 11.5] and 0.72 of the time [0.65, 0.78]; this pools a planned with a later sample.
- The Panda is a second arm model. It keeps our gripper, because the grasps are defined for it. **It is not a second complete robot.**

**A planner from outside.** [PDDLStream](https://github.com/caelan/pddlstream) as released, focused algorithm, on our motion routines: 15 of 60 crowded pairs against 56, 44 of 48 easy pairs against 48. Where both solve, its plans are never shorter. It gets the same motions, and the ways of the target around every smallest set of objects, but not our bound κ. In 41 of the 45 open pairs it ends before it proposes a plan. So what is measured is *our formulation* of the problem in PDDLStream, with one setting chosen on seven pairs, at this budget. It is no judgement of that system or of general planners.

## Costs and failures

| 240 crowded pairs, mean per pair | JD8 | JA8 | JXC8 | JV8 | XC8 |
|---|---|---|---|---|---|
| first plan, capped (CPU s) | 20.6 | 21.2 | 21.1 | 21.2 | 28.6 |
| whole run (CPU s, wall time is the same) | 88.9 | 88.2 | 89.7 | 19.7 | 28.6 |
| of this: search / verification | 73.7 / 4.0 | 74.4 / 3.7 | 75.4 / 3.8 | 8.2 / 3.1 | 18.4 / 2.5 |
| motion checks | 2,526 | 2,574 | 906 | 327 | 516 |
| proposals / refused by the executor | 1.8 / 0.6 | 1.7 / 0.6 | 1.7 / 0.5 | 1.3 / 0.4 | 1.2 / 0.4 |
| robot time of solved pairs (s) | 75 | 76 | 75 | 81 | 71 |
| largest memory (MB) | 646 | 621 | 589 | 511 | 434 |

*Robot time is not comparable between columns with different solved pairs.* Where both solve, JD8's motions are 6.3 s shorter than JV8's.

- **After 40 s most of the benefit is there.** Mean relocations with 9 for no plan: 4.67 at 20 s, 4.03 at 40 s, 3.83 at 60 s, 3.67 at 93.72 s.
- **A first plan alone costs 20 s.** `--first` ends there. This is JD8 up to its first plan, in 234 of 240 pairs the plan of JV8.
- **14 pairs stay open for JD8.** 11 are open for every method that was run on them. *Two examples of failure:* at 0.24 m with 11 others JV8 finds a plan with 7 relocations, JD8 spends the time on cut steps and finds none. At 0.42 m with 9 others the executor refuses 30 plans of JD8, every time for a contact in the last step of the target, and the time ends during the next one. A refusal closes only one arrangement, so the search does not learn from the repetition. The search with the wrong height happens to find a plan with 5.
- The method that decides *when* to stop is a user's choice, not a result of this study.

![A plan with three relocations](p1b_final_v1/figures/plan_view.png)

*A pair in which only asking again gave three relocations instead of five. The target passes beside an object that was put down before.*

## What was dropped

Slow postures of the target from the start; slow postures everywhere from the start; repeated seeds; splitting the time between five and eight relocations; the random sets (kept only as a control). From earlier studies: motion library, height intervals of sequences, height check, bound that uses the hand alone.

## Claims and evidence

| Claim | Status | Evidence |
|---|---|---|
| Searching over arrangements solves more crowded pairs, sooner, than fixing sets, orders and places | **confirmed** for 11–12 others; not on easier shelves | JV8 − XC8, H1, second seed (against XL8). In the transfer conditions the direction only |
| It gives shorter first plans | **refuted** | against XC8 27 longer, 21 shorter |
| The search gains from the true height | **confirmed** by the planned test, mostly on low shelves; its size varies between samples of scenes | H2, second seed; not clear on 48 other scenes, clear with the Panda |
| The smallest set of objects that has to leave, for the sampled motions, depends on the height | exploratory | another size in 26 of 60 scenes, no common set in 30 |
| Going on after the first plan gives shorter plans | **confirmed** | JA8 − JV8, H3a |
| The restart is the best simple use of the time | **refuted**: a second planner with the same time is better. The restart is better than other seeds and than splitting (exploratory) | JA8 − JXC8, tables `strong`, `repeat`, `parts` |
| JD8 is better than the best simple rival at equal time, by a small margin | exploratory, reading fixed before the runs | JD8 − JXC8, JD8 − JXA8 |
| Asking cut steps again gives shorter plans | **confirmed** on crowded pairs; little on the held-out family (2 of 96) | H3b, second seed |
| … because the plane says *which* sets matter | **unresolved**, no credit | JD8 − JDr8 |
| The gain in solved pairs carries over to another inner height, and to the Panda arm with our gripper | **not established** against XC8; same direction, less time in two of three conditions | transfer, 48 pairs each |
| It is always the best choice | **refuted** | held-out family: the older search is faster |
| Plans are optimal, or an open pair has none | **not claimed** | proposition 14 and its limits |

## Is it a methods paper?

**As it stands: no, not on novelty.** Search over arrangements, relaxed plans as a bound, restarts with a tighter bound and optimistic re-evaluation are all known. What is solid is (1) a controlled measurement of what a wrong shelf height costs the search, with evidence that the height changes *what has to be moved*, not only whether the arm reaches, (2) a planner that uses this and was measured against the older search, other uses of the same time and one external system on fresh scenes, (3) negative results that save others time. That is a **benchmark and systems contribution**. A methods paper would need a second real robot or shelf type with measured geometry, a stronger lower bound that says how far the plans are from optimal, and tests against released specialised planners once they exist.

## Deviations and limits

- The block with the second seed was ended from outside at 21:08 on 2026-12-29 (signal 15, cause unknown, it also hit jobs of another project). The runner continued with the 89 missing runs later. No finished run was lost or repeated.
- Before the freeze some short tests shared a core with a paused diagnosis.
- RV8 uses at most six runs. In 29 of 60 pairs these fill the time.
- **Objects are put down less exactly than the search assumes:** the target 6.3 mm off the cell centre in the median, always too far along the approach of the hand (an earlier version said backwards, that was wrong), the other objects 4.6 mm, 69% of them more than the 3 mm that it allows (970 placements). Plans are valid all the same, because the executor works with the real places. It may cause refused plans; this was not tested. Modelling the shift is the first improvement that I would try.
- One shelf, columns, side grasps from the front, 6 × 6 cells, each object moves once, simulation only. The checker's margin of 10 mm is not a statement about hardware.
- The rows name the shipped copy of the code, not a commit. The link is the hash of the package: `337289e8158c7a68…` for the planned blocks and addition 1 (commit `7e7588a`), `c85fac93992e37b6…` for XA8 and JXA8 (`c18df33`), `49357f4b55c729ba…` for XC8 and JXC8 (`d263055`). Later changes concern figures, tables and texts.
- One group wrote methods, protocol and analysis. The [independent review](P1B_FR_review.md) recalculated the main numbers from the raw rows: they agree. It found that H3a was read too strongly, that proposition 13 is false for JD8, and eleven smaller faults. A [second one](P1B_FR2_review.md) checked the runs added since, replayed 12 difficult plans in the simulator without contact, and found the random sequences in XL8 and the shift of placed objects. XC8 and JXC8 were run after it and were not reviewed.

**Cost.** 81.0 CPU h for this project and 0.4 h for Project 1A, together 81.4 of the 96 h allowed, failed and development runs, tests and replays on the server included. Host tests and the scripts of the reviewers ran on a laptop and were not metered, by estimate below 1 h. No GPU, at most three workers at a time on the server.

**Tests of the final code.** Simulator suites 191 + 47, host suite 562 (87 need the simulator and are skipped there), all passed. The command line gives the plans of the study on 8 of 8 pairs, and all 8 replays are contact-free.

**Run it.** See [the method page](../p1b/METHOD.md). Tables: `python -m vheight.p1b.final_result`, figures: `python -m vheight.p1b.final_figures`. Raw rows and scenes are private.
