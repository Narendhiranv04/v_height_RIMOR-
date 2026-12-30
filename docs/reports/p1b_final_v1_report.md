# Report `p1b-final-v1`: the planner for any usable shelf height

Project 1B, 2026-12-30. Lead: Claude Opus 5.6. [Protocol](../protocols/p1b_final_v1.md), frozen before the scenes were planned on. [Method on one page](../p1b/METHOD.md), [theory](../p1b/THEORY.md), [prior work](../literature/p1b_contributions.md). All numbers come from the [tables](p1b_final_v1/tables). Simulation only.

## Answer

**Default planner: JD8.** It searches over arrangements with the arm's geometry at the actual height, returns its first plan after 21 CPU s (mean, open pairs counted with the full time), and uses the rest of the 93.72 s to look for plans with fewer relocations. On 240 new crowded pairs (scene and height) it finds a verified plan in 226, and moves at most three objects in 136.

- All four planned tests pass. **One of them, H3a, means less than it seems:** the rival did not use its time. Against a rival that does, the restart is not better.
- **No part is a new idea by itself.** Using the rest of the time at all gives more than the one part that we added, and that part at least partly repairs an error of our own bound.
- A search that assumes 0.55 m instead of the true height loses 9 points of solved pairs, and 18 points on low shelves [8, 30]. A second seed on the same scenes repeats this. **48 other scenes do not repeat it clearly**, so the size of the effect depends on the scenes.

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

**H3a was not a comparison at equal time.** The review found it. JX8 stops after 40 CPU s on average, JA8 after 88. If JA8 is stopped when JX8 has stopped, better − worse is −4.6 [−11.2, 2.1] (98.75%). So two rivals that use *all* of the time were added after the review, with their reading written down first ([addition 2](../protocols/p1b_final_v1.md), exploratory, 95%):

| 240 pairs, 93.72 s for both | Solved | Better − worse (points) | |
|---|---|---|---|
| JA8 − JXA8 (JV8 until its first plan, then XL8 until the end) | 222 / 222 | −2.9 [−6.7, 0.4] | the restart is **not** better than a second planner |
| **JD8 − JXA8** | 226 / 222 | **+5.4 [2.1, 9.2]** | JD8 stays the default |
| JD8 − XA8 (XL8 that goes on until the end) | 226 / 199 | +15.8 [10.4, 21.7] | |

What counts is to go on at all. The two simple ways to do so are not told apart. Only with cut steps asked again is the present search ahead of the best simple rival, by a small margin: shorter in 10 pairs, longer in 1, 5 more solved and 1 lost.

**Second seed, 120 pairs:** H1 +11.7 [4.9, 19.5], H2 +7.5 [1.6, 14.5]. **60 pairs, 95%:** JA8 − JV8 +23.3 [13.3, 33.9], JD8 − JA8 +8.3 [1.7, 15.9].

**What H1 does not say.** It compares two programs at 93.72 s. In all 26 pairs that only JV8 solves, XL8 ran out of time. XL8 also asks for slow postures of the target earlier, and hands the executor 28 plans per pair, of which 27 are refused. JV8's *first* plans are not shorter: where both solve, 17 are shorter and 27 longer than those of XL8, and with at most three relocations it solves 108 pairs against 120. It is ahead on full shelves (11–12 others: +18.3 points) and not measurably with 9–10 (+1.7 [−2.5, 5.8]).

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
- **JD8 is not "JV8 and then more".** It asks cut steps again from its second pass on, also before it has a plan. So its first plan differs from that of JV8 in 6 of 240 pairs: 5 that JV8 leaves open, and one that JD8 loses. In three of the five JA8 had given up early, after six empty passes. Without these five pairs JD8 is still shorter than JA8 in 16 and longer in 1.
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

**What the height changes in the problem itself.** For 60 scenes at their two heights, without planning, *for the sampled motions*: the smallest set of objects that has to leave has another **size** in 26 of 60 scenes, and there is no **common** smallest set in 30 of 60. Over all comparisons the sizes differ by 0.65 objects. Sets above six objects count as one class, because ways around were looked for with up to six. Another IK seed at the same height changes nothing in 120 of 120. The sampling is saturated here, so this shows that the difference is no noise, not 120 separate confirmations.

## Transfer

![Transfer](p1b_final_v1/figures/transfer.png)

| Condition | Pairs | JD8 | JV8 | XL8 | JV8 − XL8 solved (95%) | JD8 − JV8 better − worse (95%) |
|---|---|---|---|---|---|---|
| same shelf, new scenes | 48 | 44 | 44 | 40 | +8.3 [2.1, 16.7] | +18.8 [8.3, 31.3] |
| inner height 0.35 instead of 0.60 m | 48 | 42 | 42 | 38 | +8.3 [2.1, 16.7] | +25.0 [12.5, 37.5] |
| Panda arm with the gripper of the xArm7 | 48 | 44 | 44 | 37 | +14.6 [6.3, 25.0] | +16.7 [6.3, 27.1] |
| held-out family of the upstream generator, 4 to 7 others | 96 | 96 | 96 | 96 | 0, **time 1.18 [1.07, 1.29]** | +13.5 [7.3, 19.8] |
| 3 to 8 other objects | 48 | 48 | 48 | 47 | +2.1 [0.0, 6.3] | +6.3 [0.0, 14.6] |

- In solved pairs and time, the order of the methods stays with another inner height and another arm. For the *length* of the plans it does not show: JV8 − XL8, better minus worse, is 0.0 [−12.5, 12.5] with the low roof and +10.4 [−6.3, 25.0] with the Panda. The first three rows use the same 48 scenes, so they are not three independent confirmations.
- **On the held-out family the older search is faster**, and its first plans are shorter in 8 pairs and never longer. These shelves hold only 4 to 7 other objects and everybody solves them. JD8 ends with shorter plans than XL8 in 5 pairs, longer in none, but needs the whole time for it.
- **The effect of the height is less stable than the main study suggests** ([addition 1](../protocols/p1b_final_v1.md), exploratory, its reading was written before the runs). The search at the true height (JVT8) against the search at 0.55 m (JVN8), on the same 48 scenes:

  | | Solved | Ratio of capped time (95%) | Better − worse (95%) | Direction repeated? |
  |---|---|---|---|---|
  | same shelf | 43 / 43 | 0.94 [0.76, 1.15] | +12.5 [0.0, 27.1] | **no** |
  | inner height 0.35 m | 40 / 38 | 0.92 [0.77, 1.11] | +4.2 [−10.4, 18.8] | **no** |
  | Panda arm | 43 / 37 | 0.74 [0.56, 0.96] | +27.1 [10.4, 43.8] | yes |

  All ratios are below 1, but in the same shelf the effect is clearly smaller than on the 240 pairs (0.68). I have no explanation other than the scenes. All 288 pairs of this shelf together give +7.6 points [4.1, 11.5] and 0.72 of the time [0.65, 0.78]; this pools a planned with a later sample.
- The Panda is a second arm model. It keeps our gripper, because the grasps are defined for it. **It is not a second complete robot.**

**A planner from outside.** [PDDLStream](https://github.com/caelan/pddlstream) as released, focused algorithm, on our motion routines: 15 of 60 crowded pairs against 56, 44 of 48 easy pairs against 48. Where both solve, its plans are never shorter. It gets the same motions, and the ways of the target around every smallest set of objects, but not our bound κ. In 41 of the 45 open pairs it ends before it proposes a plan. So what is measured is *our formulation* of the problem in PDDLStream, with one setting chosen on seven pairs, at this budget. It is no judgement of that system or of general planners.

## Costs and failures

| 240 crowded pairs, mean per pair | JD8 | JA8 | JV8 | XL8 |
|---|---|---|---|---|
| first plan, capped (CPU s) | 20.6 | 21.2 | 21.2 | 30.1 |
| whole run (CPU s, wall time is the same) | 88.9 | 88.2 | 19.7 | 30.2 |
| of this: search / verification | 73.7 / 4.0 | 74.4 / 3.7 | 8.2 / 3.1 | 16.4 / 2.4 |
| motion checks | 2,526 | 2,574 | 327 | 502 |
| proposals / refused by the executor | 1.8 / 0.6 | 1.7 / 0.6 | 1.3 / 0.4 | 28 / 27 |
| robot time of solved pairs (s) | 75 | 76 | 81 | 70 |
| largest memory (MB) | 646 | 621 | 511 | 644 |

*Robot time is not comparable between columns with different solved pairs.* Where both solve, JD8's motions are 6.4 s shorter than JV8's.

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
| Searching over arrangements solves more crowded pairs, sooner, than fixing sets, orders and places | **confirmed** for 11–12 others; not on easier shelves | H1, second seed, two transfer conditions |
| It gives shorter first plans | **refuted** | 27 longer, 17 shorter |
| The search gains from the true height | **confirmed** by the planned test, mostly on low shelves; its size varies between samples of scenes | H2, second seed; not clear on 48 other scenes, clear with the Panda |
| The smallest set of objects that has to leave, for the sampled motions, depends on the height | exploratory | another size in 26 of 60 scenes, no common set in 30 |
| Going on after the first plan gives shorter plans | **confirmed** | JA8 − JV8, H3a |
| The restart is the best simple use of the time | **refuted** as stated: a second planner with the same time is as good or better. Better than other seeds and than splitting (exploratory) | JA8 − JXA8, tables `equal_time`, `repeat`, `parts` |
| JD8 is better than the best simple rival at equal time | exploratory, reading fixed before the run | JD8 − JXA8 |
| Asking cut steps again gives shorter plans | **confirmed** on crowded pairs; little on the held-out family (2 of 96) | H3b, second seed |
| … because the plane says *which* sets matter | **unresolved**, no credit | JD8 − JDr8 |
| The gain in solved pairs carries over to another inner height, and to the Panda arm with our gripper | supported, 48 pairs each | transfer |
| It is always the best choice | **refuted** | held-out family: XL8 faster |
| Plans are optimal, or an open pair has none | **not claimed** | proposition 14 and its limits |

## Is it a methods paper?

**As it stands: no, not on novelty.** Search over arrangements, relaxed plans as a bound, restarts with a tighter bound and optimistic re-evaluation are all known. What is solid is (1) a controlled measurement of what a wrong shelf height costs the search, with evidence that the height changes *what has to be moved*, not only whether the arm reaches, (2) a planner that uses this and was measured against the older search, other uses of the same time and one external system on fresh scenes, (3) negative results that save others time. That is a **benchmark and systems contribution**. A methods paper would need a second real robot or shelf type with measured geometry, a stronger lower bound that says how far the plans are from optimal, and tests against released specialised planners once they exist.

## Deviations and limits

- The block with the second seed was ended from outside at 21:08 on 2026-12-29 (signal 15, cause unknown, it also hit jobs of another project). The runner continued with the 89 missing runs later. No finished run was lost or repeated.
- Before the freeze some short tests shared a core with a paused diagnosis.
- RV8 uses at most six runs. In 29 of 60 pairs these fill the time.
- One shelf, columns, side grasps from the front, 6 × 6 cells, each object moves once, simulation only. The checker's margin of 10 mm is not a statement about hardware.
- The rows name the shipped copy of the code, not a commit. The link is the hash of the package, `337289e8158c7a68…`, which is that of the frozen commit `7e7588a`.
- One group wrote methods, protocol and analysis. The [independent review](P1B_FR_review.md) recalculated the main numbers from the raw rows: they agree. It found that H3a was read too strongly, that proposition 13 is false for JD8, and eleven smaller faults. All are corrected here.

**Cost.** @COST@

**Run it.** See [the method page](../p1b/METHOD.md). Tables: `python -m vheight.p1b.final_result`, figures: `python -m vheight.p1b.final_figures`. Raw rows and scenes are private.
