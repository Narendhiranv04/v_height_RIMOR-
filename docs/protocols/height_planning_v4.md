# Protocol `rimor-hp-v4`: the search with matched kernels, and a test of the height mechanism

Status: **FROZEN** 2026-12-27, before any method ran on a new scene.
It extends `height_planning_v3.md`. Geometry, height input, executor, margins, replay rule, time accounting and evidence levels are those of v3. All results of v1 to v3 are development evidence now.

**Change of scope before the freeze (2026-12-27).** The owner of the project clarified that its aim is an extension of RIMOR itself to variable shelf height, not a stand-alone geometric planner. No method had run on a new scene. The comparisons below that inform the extension stay. Dropped: the run of M7X on `hard`, the motion-table track (M7T), the ranking ablation (M7O), and the second height per scene on `low`. The compute goes to the RIMOR study, which gets its own protocol. Reductions were chosen without any result.

## 1. Questions

1. **Search.** Is the search over obstruction sets faster than the older question-by-question search *when both compute carries, lowering and retreats in the same way*? In v3 they did not.
2. **Height.** Does contact prediction at the true height save time on low shelves, over reach prediction at the true height? And is this saving concentrated where the obstruction sets change with the height, as the hypothesis says?
3. **Relocations.** What do a fourth and a fifth relocation add on the same scenes and heights?

## 2. Methods

| ID | What | Role |
|---|---|---|
| **M6G** | v2 search on fast geometry, no free-move questions. Carry, lowering and retreat one by one | **baseline**, the strongest of v3 |
| **M7S** | search over obstruction sets (M7X of v3) with carry, lowering and retreat one by one, by the same source function | **proposed, matched kernel** |
| M7X | the same decisions with batched carries, as in v3 | development only here; geometric baseline of the RIMOR study |
| M6V | M6G tuned after v3: IK only for grasps with room for the hand, and wider candidate limits | tuned baseline |
| M3H, M4H, M3X, M4X | A, B, C, D of the 2 × 2 study: reach only or also contact, at 0.55 m or at the true height | height study |

**What is shared by M6G and M7S**: arm model, grasps, 20 IK starts and their seed, IK batches, order of grasps and branches, clearance maps, margins, column rule, straight carries with grid detours, executor with its free moves and path searches, replay, clock. **What still differs**, because it belongs to the search: which questions are asked and in which order, that a computed motion is kept as a set of blocking objects and used for every arrangement, that the executor starts with the grasp and branch the search found, and that motions at a joint limit are postponed. Section 4 measures the hint to the executor and the wider limits on the old search.

**No run against REAP** (arXiv 2610.23973), which stores every shelf motion with the cells it hits, for one fixed shelf, and searches with a learned heuristic. On one dense opened scene a complete motion table for the given height took 109 s to build with my own geometry, and the search on it 3.3 s instead of 3.8 s. For a height that changes with the query such a table does not pay.

## 3. New scenes

Known layouts are refused, including all of v1 to v3. Every accepted layout enters.

- `dense`: 130 random layouts with 9 to 12 other objects.
- `upstream`: 80 scenes of the unchanged generator with new seeds, requested classes 0/1/2/none = 12/16/16/36. All were delivered.
- `random`: 160 random layouts with 3 to 8 other objects.

| Track | Scenes | Heights | Grammar | Methods |
|---|---|---|---|---|
| `hard` | dense, upstream "none" | one in each half of 0.15 to 0.68 m | up to 5 | M6G, M6V, M7S |
| `hard`, K = 3 | the first 80 pairs in launch order | same | up to 3 | M6G, M7S |
| `wide` | random, upstream 0/1/2 | one in 0.15 to 0.68 m | up to 5, and up to 3 | M6G, M7S |
| `low` | as `wide` | one in 0.15 to 0.47 m | up to 3 | M3H, M4H, M3X, M4X |

Heights come from a salted hash of the scene content. A pair is one scene at one height. Scenes, not pairs, are the independent units: every interval resamples scenes, and the two heights of a scene stay together.

## 4. Development evidence

Opened v3 `deep` scenes, K ≤ 5, methods of a pair back to back. Mean capped CPU seconds to the first verified plan. Not a test.

| | first draw, 25 pairs | second draw, 36 pairs | solved (second draw) |
|---|---|---|---|
| M6G, one by one | 23.9 | 38.2 | 28 |
| M6B, M6G with batched carries, same candidate order on every pair | 24.6 | – | – |
| M6H, M6B that also tells the executor grasp and branch | 25.9 | – | – |
| M6W, M6H with wider limits | 24.9 | – | – |
| M6L, M6G with IK only where the hand has room, same candidate order on every pair | – | 39.2 | 26 |
| **M6V**, M6L with wider limits | – | **35.4** | 28 |
| M6U, M6V that also tells the executor | – | 36.5 | 28 |
| **M7S**, one by one | **19.4** | **25.0** | 31 |
| M7X, batched carries | 19.2 | 24.8 | 31 |
| M7P, M7X that asks slow postures of blocking objects early | – | 25.6 | 31 |

- **Common kernel: one by one.** The rule was the smallest sum over both searches. Batches slow the old search on all 22 pairs that it solves and win the new one about 1%. The first question of the old search is usually settled by its first branch, so a batch computes motions that nobody asks for.
- **M6V** is the tuned baseline. Hints to the executor do not help the old search: 1 to 3 of them fail per solve.
- M7P does not help and is dropped.
- *Hypothesis given up before this study*: intervals of validity of postures as a representation. On 24 tracked scenes, copying the obstruction sets from the nearest stored height predicts the smallest set better (98, 97 and 94% right with stored heights 5, 10 and 20 cm apart) than reasoning over the intervals (96, 92, 84%).
- *Observation that secondary analysis 6 tests*: on the same scenes, below 0.47 m, the smallest sets of 0.55 m still free the target in 92 to 98% of the cases and are larger than needed in 23 to 35%.

## 5. Tests

**One primary test.** Ratio of mean capped CPU time to the first verified plan, **M7S / M6G on `hard`**, K ≤ 5, 93.72 CPU s, all pairs with a valid start. A pair without a plan counts 93.72 s. Guidance, IK and the final replay are charged.

- 97.5% interval, as in v3, although only one test is formal now. 10,000 resamples of scenes.
- *Faster*: upper limit below 1 **and** lower limit of the difference in solve rate above −3 percentage points.
- *Useful*: in addition the estimate is at most 0.80.
- If few pairs differ in outcome, the bootstrap says nothing about coverage. The exact upper limit on the share of scenes with a loss is therefore reported next to it.

**Sample size.** In v3 the standard error of the log ratio was 0.091 with 48 scenes and three heights. With 166 scenes it should be near 0.05, so the interval is about ±12%. A true ratio of 0.75 is then separated from 1, not from 0.80.

**Secondary**, 95% intervals, no correction, named here so that they can be counted:

1. M7S / M6V on `hard`: does the gain survive a better tuned baseline?
2. M7S / M6G on `wide`, K ≤ 5 and K ≤ 3.
3. K = 3 against K = 5: solve rate and time of both methods. "Four are enough" needs a verified plan. "Three are not enough" needs the proof of the height-free bound.
4. On `low`: (a) the direct saving B − D in mean capped time, (b) the interaction (B − D) − (A − C), separately, (c) the difference in solve rate.
5. **Mechanism test on `low`.** For every pair, geometry alone gives the smallest obstruction sets at 0.55 m and at the true height. No solve is needed for this, and it is computed without looking at any row. *Prediction:* the extra time of guidance at 0.55 m, C − D, is larger on pairs where the smallest sets of 0.55 m are too large or no longer free the target than on pairs where they are right. *Refuted* if the interval of this difference includes zero.
6. Direction, from geometry alone: below 0.47 m the sets of 0.55 m are more often too large than wrong.

Everything else is descriptive: success curves, wins and losses by pair and by scene, first and best plan, relocations, motion time, replay time, counts of work.

## 6. Mechanism diagnostic (opened scenes only)

- *Before any solve*: single grasps and IK branches of the target are followed through the heights in steps of 1 cm. A **switch** is a height where the size of the smallest obstruction set changes. A window is 3 cm around it.
- Each switch gets a **matched still window** from another scene: same smallest size at the lower count, at most 8 cm away in height, closest number of objects, no change of any minimal set within the window and 1 cm around it. At most two still windows per scene.
- *Then* M7S solves both ends of each window (40 CPU s each), and each plan is tried at the other end as a fixed sequence (20 CPU s).
- *Predictions*: a plan found below an upward switch fails above it more often than in still windows. A plan from above works below. In still windows both directions work.
- A plan that fails within its budget is UNKNOWN at that height. A branch that was not found is a miss, not an absence.

## 7. Sensitivity to the mounting (opened scenes only)

Not measured on any rig. The shelf moved 5 cm nearer and 5 cm farther (C), the roof lowered from 0.60 to 0.50 and 0.40 m above the board (E). 36 pairs of v3 `main` each, M6G and M7S. The planner's arm ceiling is a rule and not part of the shelf. It stays off.

## 8. Expectations written down before the run

- `hard`: M7S / M6G about 0.72, equal or better coverage. M7S / M6V about 0.76.
- `wide`: about 0.9, because failures count the same for both and most plans are found in a few seconds.
- K = 5 instead of 3 adds 15 to 25 points of coverage on `hard` and a few on `wide`.
- `low`: B − D saves 3 to 8 s, interaction positive. The mechanism test (5) is the most doubtful prediction.

## 9. Launch, budgets, stopping

Seed 0. All methods of a pair run one after another on one pinned core, in a hash-rotated order. Six single-thread workers in total. The runner is blind: it shows counts of finished jobs and nothing else until a track is complete.

- **A track ends at its last pair or at its CPU cap, whichever comes first.** No pair starts unless its whole block fits. A stop at the cap leaves a balanced prefix of the launch order, which is then the sample. No track is extended after its rows are opened.
- A pair with a missing method leaves all comparisons of that track. Invalid starts are counted and leave too. Harness crashes are reported.
- Order: `hard`, `low`, `wide` K = 5, `wide` K = 3, `hard` K = 3.
- Caps in CPU-hours: `hard` 11, `low` 7.5, `wide` K = 5 2.5, `wide` K = 3 2.5, `hard` K = 3 2.5.

72 CPU-hours for the assignment. 8 GB of free RAM, 20 GB of free disk.

**Whatever the result, the stand-alone search is not developed further.** It serves as a component and a baseline of the RIMOR study.

## 10. Freeze and deviations

- Code: commit `1c91401`. Development code `62494c5` has the same planner. The later commit changes only tables, figures and the number of heights per scene.
- Scenes: 370 accepted, all in a track. `hard` 166 scenes and 332 pairs (130 dense, 36 "none"), `wide` 204 pairs (160 random, 44 upstream), `low` 204 pairs of the same scenes.
- Manifests (SHA-256, first 16 digits): `hard` 65977a90af139641, `wide` acc24d0b855aca1a, `low` fba7124456dcaebd.
- Checks before the launch: 24 of 24 v3 runs (12 pairs, M6G and M7X) give the same plan again, mean time 10.94 s against 10.91 s. 15 of 15 tests of this protocol pass on the server; one of them first failed on a wrong attribute name in the test itself, and was corrected.

**Deviations and events, logged 2026-12-27:**

- *Cores.* The runs shared the server with another project. `hard` used four cores, the later tracks two. All methods of a pair always ran back to back on one core.
- *Stop.* A temperature guard of the server stopped development jobs once, before the freeze. The set of scenes for section 6 has 56 scenes instead of 72 for this reason. The missing 16 were not chosen.
- *Section 6.* The diagnostic stopped at window 23 of 92, because a check rejected recorded plans with more than three moves. The check now uses the limit of the query. The run continued with the remaining windows and corrected code; the first 22 have no such plan. It touches no frozen track.
- *Section 1.* The change of scope, and the last sentence of section 9 ("not developed further"), are withdrawn. The project owner split the work on 2026-12-27 into two independent projects, see [projects](../projects/README.md). The frozen comparisons were not touched.
- *After the freeze, analysis only:* `intervals` (how posture intervals make up the map from height to blocking sets) and `trajectory` (two searches pair by pair). Both are descriptive and were not planned.
- *Code after the runs:* learned code is loaded only by learned methods. Repeated runs show that no planner decision changes ([check](../reports/HP4_R_review.md#repeated-runs-with-the-final-code)).
- *After the review:* the names of interval ends in `intervals` were made precise. Counts of changes and intervals are the same.
