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
| **JD8** | JA8, and steps that were cut only because the *known* ways of the target were shut are asked again | **the one addition under test** |
| JDr8 | JD8 that asks for the same number of ways around *random* sets | is it the dependency, or more effort? |
| RV8 | JV8 started again with seeds 1, 2, ... until the time is up, composed from single runs | another way to use the time |
| SP8 | JV5 for half of the time, then JV8 | another way to use the time |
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

SHA-256 of the private lists: @HASHES@

## Runs

| Block | Pairs | Methods | Seeds |
|---|---|---|---|
| A | crowded, 240 | JV8, XL8, JA8, JD8, JVT8, JVN8 | 0 |
| B | first 120 of the frozen order | M7X5, JV5, JW8, JDr8 | 0 |
| C | the same 120 | JV8 (first plan) with seeds 1 to 5; XL8, JVT8, JVN8 with seed 1 | |
| D | first 60 | JA8, JD8 with seed 1 | |
| E | easy | JV8, JD8, XL8, M7X5 | 0 |
| F | first 48 crowded | PS8 | 0 |
| G | transfer, unchanged shelf / inner height 0.35 instead of 0.60 m / Panda arm | JV8, XL8, JA8, JD8 (Panda and low roof: JV8, XL8, JD8) | 0 |
| H | held-out family | JV8, XL8, JA8, JD8 | 0 |

The frozen order is a hash order, so "the first 120" are not chosen by anything. The methods of a pair run back to back on the same core, in an order that rotates with the pair. Cores of one class.

**Panda.** The Panda arm keeps the gripper of the xArm7, because the grasps are defined for it. It has other link lengths, joint limits and reach. It stands at the same base. It is a second arm model, not a second complete robot.

## Endpoints

- *Time* is **all-in**: CPU seconds from the query to the end of the verification of a plan. The endpoint of the earlier studies (plan found before 93.72 s, verification not charged) is reported next to it.
- *Solved:* a verified plan by 93.72 s. *Capped time:* time of the first plan, 93.72 s without one.
- *Better / worse:* fewer / more relocations at 93.72 s, "no plan" is worse than any plan. All pairs count.
- Also: solved and within 3, 5, 8 relocations at 5, 10, 20, 40, 93.72 s; shorter / equal / longer where both solve; robot time; CPU, wall time, memory, proposals, motion checks, failures by stage.
- A run without a plan is UNKNOWN or, if the search ran dry, DOMAIN_EXHAUSTED for its samples. Never infeasible.

## Planned tests

Scenes are resampled (10,000 draws), 98.75% intervals because there are four tests. Each has one rule, written down now.

| | Contrast | Passes if |
|---|---|---|
| **H1, primary** | JV8 against XL8, 240 pairs | lower end of the difference in solved pairs above −2.5 points, **and** ratio of mean capped time at most 0.80 with upper end below 1 |
| H2 | JVT8 against JVN8, 240 pairs | at least 5 points more solved, lower end above 0 |
| H3a | JA8 against @RIVAL@ | better minus worse at least 5 points, lower end above 0, and lower end for solved pairs above −2.5 |
| H3b | JD8 against JA8, 240 pairs | the same three conditions |

**Default planner.** JD8 if H3a and H3b pass. JA8 if only H3a passes. Otherwise JV8. A loss of coverage beyond the margin rules a method out whatever its plans look like. If H1 fails, the claim "searching over arrangements is better than sets, orders, places" is withdrawn.

**Credit.** JD8's gain is credited to the *dependency* only if JD8 against JDr8 (120 pairs, better minus worse) has a lower end above 0 at 95%. Otherwise it is a gain of extra effort, and the report says so.

*JA8 and JD8 cannot be longer than JV8* on the same samples ([proposition 13](../p1b/THEORY.md)). So these two comparisons are reported as sizes, not as tests.

**Height × density.** For every band and both densities: solved and capped time of JVT8 and JVN8. For what the height changes in the problem itself: smallest blocking value at both heights of a scene, on pairs where both are finite, **separately** from pairs where one height has no motion at all, and the same with another IK seed as noise.

**Equal effort.** JD8 against JA8 and against JDr8 also at an equal number of motion checks instead of equal time.

## What was known before

@KNOWN@

## Power and cost

@POWER@

**Limits known now.** One shelf type, full-height columns, side grasps from the front, simulation only. Each object moves at most once. The checker works with a 10 mm margin that is not a statement about a real robot.

Changes after this commit are added below with date and reason. Nothing above is edited.
