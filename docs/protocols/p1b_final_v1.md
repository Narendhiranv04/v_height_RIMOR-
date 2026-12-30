# Protocol `p1b-final-v1`: one planner for any usable shelf height, tested on scenes nobody has opened

Project 1B. Frozen on 2026-12-29 before any scene below was planned on. Lead: Claude Opus 5.6. One author wrote the methods, this protocol and the analysis; an independent review follows the results.

**Question.** The base of the arm is fixed. The shelf stands at a given real height *h*. One target has to reach a given cell inside the shelf. Which method gives the best verified plan at exactly this *h* within a fixed time: first, a plan at all; then few relocations of other objects; then short robot time?

**Heights** are shelf boards above the floor, 0.15 to 0.68 m. The base plate of the arm is 0.12 m above the floor, so 0.55 m above the floor is 0.43 m above the base plate.

## Methods

All: same arm, grasps, motion routines, executor, replay, collision margin of 10 mm, one core, 93.72 CPU s per pair, at most 8 relocations (5 where the name ends in 5). No learned part.

| Name | What it is | Why it is here |
|---|---|---|
| M7X5 | sets of objects, then orders, then places | the planner before |
| XL8 | the same order of decisions with JV8's grammar, orders drawn lazily | **strongest simple rival for the search** |
| **JV8** | search over arrangements, pruned by the smallest set that must leave | current default |
| JV5 | JV8 with at most 5 relocations | what the larger limit gives |
| JW8 | JV8 whose bound only counts what stops the target | what the picks in the bound give |
| JVT8, JVN8 | JV8 with a geometry layer of its own for the search: at the true height, and at 0.55 m whatever the height is. The executor always has the true height | what the *true height in the search* gives |
| **JA8** | JV8, then the ordinary restart: new samples, one relocation less, until the time is up | textbook way to use the rest of the time |
| **JD8** | JA8, and steps that were cut only because the *place* of the moved object shuts the ways known so far are asked again | **the one addition under test** |
| JDr8 | JD8 that asks for the same number of ways around *random* sets | is it the dependency, or more effort? |
| **JX8** | JV8, then XL8 in the time that is left, composed from their runs; the better plan counts | **strongest simple rival for the rest of the time**, chosen on development pairs |
| RV8 | JV8 started again with seeds 1, 2, ... until the time is up or six runs are used, composed | another way to use the time |
| SP8 | JV5 for half of the time, then JV8, composed | another way to use the time |
| PS8 | [PDDLStream](https://github.com/caelan/pddlstream), focused algorithm, on our motion routines | released general planner from outside |

*What differs between JV8 and XL8, and what does not.* Same grammar (8 relocations, vacated cells, each object once), same motions, clearance fields, IK starts, cells, executor. XL8 fixes a set, then an order, then places. JV8 decides object and place together, and gets ways of the target around objects that were moved. So H1 compares two searches, not one line of code.

## Scenes

Own salt `rimor-p1b-final-v1`. Checked against all layouts of earlier studies. Heights come from a hash of the scene and its rank, never from a planner. Bands: low 0.15–0.30, reference 0.30–0.47, nominal 0.47–0.63, high 0.63–0.68 m.

| Track | Scenes | Heights | Pairs |
|---|---|---|---|
| crowded | 60 with 9–10 other objects, 60 with 11–12 | two bands each, all six pairs of bands equally often in both densities | 240 |
| easy | 48 with 3–8 | one | 48 |
| transfer | 24 with 9–10, 24 with 11–12 | one, bands in turn | 48 |
| held-out family | 48 of the upstream generator that were built to need four or five relocations at 0.55 m | 0.55 m and one other band | 96 |

SHA-256 of the private lists: crowded `e373f863425e4fe3…`, easy `2e5f9a7e767c150b…`, transfer `2bad3e2639e79c1f…`, held-out `700d0686570ac041…` (first 16 digits).

## Runs

| Block | Pairs | Methods | Seeds |
|---|---|---|---|
| A | crowded, 240 | JV8, XL8, JA8, JD8, JDr8, JVT8, JVN8 | 0 |
| B | first 120 of the frozen order | M7X5, JV5, JW8 | 0 |
| C | the same 120 | JV8, XL8, JVT8, JVN8 | 1 |
| D | first 60 | JA8, JD8 with seed 1; JV8 with seeds 2 to 5 | |
| E | easy | JV8, JD8, XL8, M7X5, PS8 | 0 |
| F | first 60 crowded | PS8 | 0 |
| K | first 60 crowded scenes | smallest blocking sets at both heights, two IK seeds, no planning | |
| G | transfer, unchanged shelf / inner height 0.35 instead of 0.60 m / Panda arm | JV8, XL8, JA8, JD8 (Panda and low roof: JV8, XL8, JD8) | 0 |
| H | held-out family | JV8, XL8, JA8, JD8 | 0 |

The frozen order is a hash order, so "the first 120" are not chosen by anything. The methods of a pair run back to back on the same core, in an order that rotates with the pair. Cores of one class.

**Panda.** The Panda arm keeps the gripper of the xArm7, because the grasps are defined for it. It has other link lengths, joint limits and reach. It stands at the same base. It is a second arm model, not a second complete robot.

## Endpoints

- *Time* is **all-in**: CPU seconds from the query to the end of the verification of a plan. The endpoint of the earlier studies (plan found before 93.72 s, verification not charged) is reported next to it.
- *Solved:* a verified plan by 93.72 s. *Capped time:* time of the first plan, 93.72 s without one.
- *Better / worse:* fewer / more relocations at 93.72 s, "no plan" is worse than any plan. All pairs count.
- H1 is repeated with seed 1, H2 as well.
- Also: solved and within 3, 5, 8 relocations at 5, 10, 20, 40, 93.72 s; shorter / equal / longer where both solve; robot time; CPU, wall time, memory, proposals, motion checks, failures by stage.
- A run without a plan is UNKNOWN or, if the search ran dry, DOMAIN_EXHAUSTED for its samples. Never infeasible.

## Planned tests

Scenes are resampled (10,000 draws), 98.75% intervals because there are four tests. Each has one rule, written down now.

| | Contrast | Passes if |
|---|---|---|
| **H1, primary** | JV8 against XL8, 240 pairs | lower end of the difference in solved pairs above −2.5 points, **and** ratio of mean capped time at most 0.80 with upper end below 1 |
| H2 | JVT8 against JVN8, 240 pairs | at least 5 points more solved, lower end above 0 |
| H3a | JA8 against JX8, 240 pairs | better minus worse at least 5 points, lower end above 0, and lower end for solved pairs above −2.5 |
| H3b | JD8 against JA8, 240 pairs | the same three conditions |

**Default planner.** JD8 if H3b passes. Otherwise JA8, unless JX8 is better than JA8 with an interval that excludes 0; then JX8. H3a decides whether the restart may be called *better* than running a second planner. A loss of coverage beyond the margin rules a method out whatever its plans look like. If H1 fails, the claim "searching over arrangements is better than sets, orders, places" is withdrawn. JV8 stays what it is: the same method, ended at its first plan.

**Credit.** JD8's gain is credited to the *dependency* only if JD8 against JDr8 (240 pairs, better minus worse) has a lower end above 0 at 95%. Otherwise it is a gain of extra effort, and the report says so.

*JA8 and JD8 cannot be longer than JV8* on the same samples ([proposition 13](../p1b/THEORY.md)). So these two comparisons are reported as sizes, not as tests.

**Height × density.** For every band and both densities: solved and capped time of JVT8 and JVN8. For what the height changes in the problem itself: smallest blocking value at both heights of a scene, on pairs where both are finite, **separately** from pairs where one height has no motion at all, and the same with another IK seed as noise.

**Equal effort.** JD8 against JA8 and against JDr8 also at an equal number of motion checks instead of equal time.

## What was known before

On 48 **opened** crowded pairs of [`p1b-joint-v1`](p1b_joint_v1.md), seed 0, all-in times:

| | Solved | At most 3 / 5 relocations | Mean relocations, 9 without a plan | against JV8: better / worse |
|---|---|---|---|---|
| JV8 | 46 | 23 / 38 | 3.71 | |
| XL8 | 43 | 26 / 35 | 3.83 | 8 / 9 |
| RV8 (six seeds) | 46 | 23 / 38 | 3.69 | 1 / 0 |
| JX8 | 46 | 26 / 38 | 3.50 | |
| JA8 | 46 | 27 / 40 | 3.42 | 12 / 0 |
| JDr8 | 46 | 27 / 40 | 3.38 | 13 / 0 |
| JD8 | 46 | 27 / 40 | 3.33 | 15 / 0 |

- JA8 against JX8: 5 better, 1 worse. JD8 against JA8: 4 better, 0 worse. JD8 against JDr8: 2 better, 0 worse.
- XL8 finds short plans early, JV8 solves more. So "JV8 and then XL8" is a strong and simple rival, stronger than other seeds.
- *Dropped in development:* slow postures of the target from the start (JTA8: same as JA8 on 32 pairs); slow postures everywhere from the start (longer times for the first plan).
- Opened pairs that JV8 does not solve (7 of 150) stay unsolved with 300 s, with ten relocations, and with another seed.
- H1 and H2 on all 150 opened pairs: +6.0 and +8.7 points, time ratios 0.72 and 0.66.
- PDDLStream on seven opened pairs: 4 solved (1, 1, 2, 5 relocations; 8 to 61 s), 3 not. Two of its planners give the same; `ff-astar2` is used.

## Power and cost

Resampled from opened pairs, 120 scenes with two heights, 98.75% intervals. H1 0.96, H2 0.98, H3a 0.66, H3b 0.90. The credit test JD8 against JDr8: about 0.3. So a missing difference there says little, and is then reported as open.

| Block | CPU h | Block | CPU h |
|---|---|---|---|
| A | 25 | F, K | 1.6 |
| B | 2.6 | G | 6.4 |
| C | 2.8 | H | 5.8 |
| D | 4.0 | tests, checks, review | 5 |
| E | 1.9 | **sum** | **55** |

Spent before: 7.6 h. Three processes at a time: about 18 hours. Hard cap for Project 1 as a whole: 96 CPU h. If time runs short, blocks are cut from the end of this list: H, G, D, C.

**Limits known now.** One shelf type, full-height columns, side grasps from the front, simulation only. Each object moves at most once. The checker works with a 10 mm margin that is not a statement about a real robot.

Changes after this commit are added below with date and reason. Nothing above is edited.

**Addition 1, 2026-12-30, 03:45, after all planned results were read.** Is the effect of the height (H2) a fact about this arm in this shelf? JVT8 and JVN8 on the 48 transfer pairs, with the same shelf, the lower inner height, and the Panda arm. Seed 0, everything else as above, about 2 CPU h. Exploratory. *Reading, written before the run:* the direction is repeated in a condition if the 95% interval of the time ratio is below 1. Solved pairs are reported, but 48 pairs cannot show a difference of 9 points reliably.

**Note on block C.** It was ended from outside after 391 of 480 runs (signal 15) and continued with the missing 89 runs after block K.

*Correction:* addition 1 was committed at 03:41, the time 03:45 in its heading is wrong.

**Correction of a sentence above, found by the review [P1B-FR](../reports/P1B_FR_review.md).** "JA8 and JD8 cannot be longer than JV8" is right for JA8 only. JD8 can have another first plan ([proposition 13](../p1b/THEORY.md)). No test used the sentence.

**Addition 2, 2026-12-30, 04:20, after the review and before its runs.** The review is right that JX8 did not use its time: it stopped after 40 CPU s on average, because both of its parts end at their first plan. So H3a compared "going on" with "stopping". Two rivals that *do* use the whole time, on the same 240 pairs, seed 0:

- **XA8:** XL8 that goes on after its first plan like JA8, with new samples and one relocation less, until the time is over.
- **JXA8:** JV8 until its first plan, then XA8 for a shorter one, in one run. What JV8 has computed is free for it.

*Reading, written before the run.* The restart JA8 is called better than a second planner **at equal time** only if JA8 − JXA8, better minus worse, has a 95% interval above 0. JD8 stays the default unless JXA8 or XA8 is better than JD8 with an interval that excludes 0. In that case the better one becomes the recommendation, and it is reported as found after the fact. Exploratory, about 12.5 CPU h. (Six opened development pairs were run first, only to see that both run correctly.)

*Result:* JA8 − JXA8 is −2.9 [−6.7, 0.4], so JA8 is not called better. JD8 − JXA8 is +5.4 [2.1, 9.2] and JD8 − XA8 +15.8 [10.4, 21.7], so JD8 stays the default. Addition 1: repeated with the Panda arm, not in the same shelf and not with the low inner height.

**Correction to the comparison of JV8 and XL8, found by the second review, P1B-FR2.** The list of differences near the top of this page is incomplete. XL8, and with it JX8, XA8 and the second half of JXA8, hands *random sequences made without geometry* to the executor, after every empty round and as every fifth proposal. This is a rule of the older planner. None of these sequences ever gave a plan. XL8 spent 4 CPU s per pair on them, 21 s in the pairs that only JV8 solves. JXA8 also gives up before the time is over in 12 of its 18 open pairs.

**Addition 3, 2026-12-30, 10:34, after the second review and before its runs.** The strongest version of the rivals that I can build from the same parts, seed 0, everything else as above:

- **XC8:** XL8 without random sequences. It never gives up before the time is over.
- **JXC8:** JV8 until its first plan, *or until it gives up*, then XC8 for the rest of the time, with one relocation less if there is a plan.

XC8 and JXC8 on the 240 crowded pairs, XC8 also on the 48 pairs of each transfer condition and the 96 held-out pairs. About 10 CPU h.

*Reading, written before the run.* (1) The result against XC8 is reported next to H1 and, where it is smaller, is the one that is quoted as the answer. "Searching over arrangements is better" stays only if the difference in solved pairs has a 95% interval above 0 **and** the time ratio one below 1. (2) "JD8 is better than the best simple rival at equal time" stays only if JD8 − JXC8, better minus worse, has a 95% interval above 0. If the interval contains 0, JD8 stays the default by the planned rule and the claim is withdrawn. If JXC8 is better with an interval that excludes 0, it becomes the default. (3) For each transfer condition the same as (1).

*Result:* (1) JV8 − XC8 is +7.9 points [3.8, 12.5] with a time ratio of 0.74 [0.67, 0.83], so the claim stays and this result is the one that is quoted. (2) JD8 − JXC8, better minus worse, is +4.6 [1.7, 7.9], so that claim stays. (3) In the same shelf, with the low inner height and with the Panda arm the differences are +6.3 [0.0, 14.6], +2.1 [0.0, 6.3] and +6.3 [0.0, 14.6]: not established in solved pairs. On the held-out pairs JV8 needs 1.19 of the time [1.09, 1.30].
