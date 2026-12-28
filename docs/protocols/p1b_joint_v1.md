# Protocol `p1b-joint-v1`: searching over arrangements instead of sets, orders and cells one after another

Project 1B. Frozen on 2026-12-28, before any of the scenes below was opened. Lead: Claude Opus 5.6.

## Why

Relaxations on opened failed pairs (`relax`, exploratory) said what limits M7X on crowded scenes. Its own domain (five relocations, each object once, empty cells) usually holds no plan for the sampled motions. Vacated cells and moving one object twice add almost nothing within five relocations. **More relocations of further objects** add most. If objects vanished once they are put down, most pairs would be solved: what was put down gets in the way later. M7X cannot use a larger number of relocations, because it fixes the set of objects first and there are too many sets.

## Methods

All: same arm, grasps, motions, clearance fields, executor, replay, margins, one core, **93.72 CPU s** per pair, first verified plan ends the run, seed 0. No learned part.

| | Search | Relocations | Vacated cells |
|---|---|---|---|
| M6G5 | the planner before M7 | 5 | no |
| M7X5 | sets, then orders, then cells | 5 | no |
| XV8 | the same, larger domain: **simplest expanded baseline** | 8 | yes |
| RSC8 | backwards from the target's motion, after [Stilman et al. 2007](https://doi.org/10.1109/ROBOT.2007.363986), on our motions: **published search, adapted** | 8 | yes |
| JVN8 | JV8 that searches with the geometry of a shelf at 0.55 m. The executor uses the true height and finds grasps and postures itself | 8 | yes |
| JVS8 | JV8 at the true height, but it keeps its grasps and postures to itself, like JVN8. Differs from JVN8 only in the height | 8 | yes |
| **JV8** | **over arrangements, best first, pruned by the smallest closed set, number of relocations raised one by one** | 8 | yes |

RSC8 is my adaptation: motions, cells and executor are ours, a limit on relocations is added. It says something about the *search*, not about the published system.

## Development

On opened pairs of `rimor-hp-v4`: of the first 12 pairs that M7S had failed, JV8 solved 9 within the budget and none of M7X5, XV8, RSC8 solved any of the first 4. Of 14 pairs that M7S had solved, JV8 and M7X5 solved all, 6.3 against 8.0 s on average. **These pairs were chosen by a failure of M7S**, so the size of the gain is not to be expected on new scenes. *Expectation for all new pairs:* M7X5 about 82%, JV8 about 93%. J1 to J3 pass. J4: +3 to +10 points, uncertain.

## Pairs

New scenes, own salt `rimor-p1b-joint-v1`: 75 crowded scenes with 9 to 12 other objects, two heights each, one drawn in each half of 0.15 to 0.68 m. 150 pairs (scene list `a6fca85375b42d1e…`). Checked against the list of all earlier layouts. All methods of a pair run back to back on one core.

## Planned tests

Solved pairs (points) and capped CPU time (ratio of means), scenes resampled, 98.75% intervals. A test passes if **both** intervals favour the first method.

| | Contrast | Question |
|---|---|---|
| J1 | JV8 − M7X5 | is the whole method better than what we had? |
| J2 | JV8 − XV8 | is it the *search*, at the same domain? |
| J3 | JV8 − RSC8 | is it better than a published order of search? |
| J4 | JVS8 − JVN8 | does the search need the *actual height*? |

XV8 − M7X5 shows what the larger domain gives alone, and JV8 − JVN8 what the height gives with the postures included. Both reported with 95%. J2 and J3 are on one domain, so they compare order only. J1 mixes both and says so.

**Rules.** *JV8 replaces M7X* if J1 passes. *The gain is called a gain of the search* only if J2 passes. *Height is called material for this method* only if J4 passes. If J1 fails, the method is dropped.

Also reported: relocations and robot time where both solve; how many solved pairs need more than five relocations; time split into search, motions and execution, replay; pairs by height and number of objects; runs that exhausted their domain (never called infeasible).

**Second set, descriptive.** M7X5 and JV8 on the 70 new pairs with 3 to 8 other objects, to see what the method costs where M7X is good already.

## Known limits

More relocations mean a longer robot motion. That is a price, and it is reported. One robot, one shelf, full-height columns, side grasps, simulation only.

Cap: 15 CPU h.

**Addition 1, 2026-12-28, 22:13, after all planned results and after the independent review.** Two controls that the review asked for, on the same 150 pairs, seed and budget. Exploratory. The planned tests stay as they are.

- **XL8** is XV8 with its orders of objects drawn one at a time, best first, instead of listing all of them. Same choices, same order. *Reading:* if JV8 no longer beats XL8 by 5 points with a 95% interval above 0, J2 was about slow listing and not about searching over arrangements.
- **JVT8** is JVS8 with a geometry layer of its own at the true height, as JVN8 has one at 0.55 m. *Reading:* JVT8 − JVN8 replaces JVS8 − JVN8 as the effect of the height. If its interval includes 0, the claim about height is withdrawn.
