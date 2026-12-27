# RIMOR at a changing shelf height: first study

**Protocol:** [`rimor-hr-v1`](../protocols/rimor_height_v1.md), methods and tests frozen before any new scene was opened. **Date:** 2026-12-27. **Lead:** Claude Opus 5.6, high effort requested. **Tables:** `rimor_wide`, `rimor_low`, `rimor_hard` in [height_planning_v4/tables](height_planning_v4/tables).
**Belongs to:** [Project 1A](../projects/1A_height_conditioned_rimor.md). RIMOR's code and networks are private. This version describes the system only as far as the results need it. **Independent review:** [HP4-R](HP4_R_review.md), accepted after fixes, all in this version.

Brackets are 95% intervals from resampling scenes, 98.33% for the three planned tests. "Time" is CPU time to the first verified plan with its final replay; a pair without a plan counts 93.72 s. A *pair* is one scene at one height. "Points" are percentage points. "First plan" means the first one that is tried, without a second chance.

## 1. Verdict

1. **RIMOR can be extended to other shelf heights without retraining, by adding geometry.** The extension R4 solves 198 of 204 new pairs, RIMOR as frozen 177 (+10.3 points [5.4, 15.7]). Its first plan works in 88% of pairs instead of 51%.
2. **Geometry alone reaches the same.** M7X, without any network, solves the same 198 pairs in about the same time, and its plans move fewer objects. No benefit of the learned parts is shown.
3. **On low shelves the extension works better when its geometry knows the right height.** R4 with geometry computed for 0.55 m finds a working first plan in 75% of pairs, at the true height in 88% (+13 points [8, 19]). Not shown on the scenes of RIMOR's own generator, and not tested above 0.47 m.
4. **Height as an input of the networks showed no benefit in planning.** The first plan of networks retrained with height and geometric maps does not work more often than that of networks retrained without (−2.0 points [−8.3, 4.4]).
5. **The type of layout matters at least as much as the height.** On scenes like those of its training, frozen RIMOR's first plan works in 77 to 89% of pairs, on random layouts in 44 to 45%.

Simulation only, one robot, one shelf, objects as columns of full height.

## 2. Methods

| ID | What | Uses geometry of the given height |
|---|---|---|
| **R0** | RIMOR as frozen. It never sees the height | no |
| R0b, R0s, R0h | R0 with networks retrained on scenes at many heights: without height input; with the height as a number; with height and three geometric maps | only R0h, as input |
| R1t | geometry checks RIMOR's candidates before they are tried | yes |
| R2t | geometry comes first; RIMOR's executability score ranks what is left | yes |
| **R4** | **the extension**: R2t on RIMOR's own destinations. If nothing is left, a search over blocking sets in which RIMOR orders the choices | yes |
| R4h | R4 with the networks of R0h | yes |
| R4u, R4n | control: R4 with geometry at the true height, at 0.55 m | yes, no |
| R3l | R4 without its first part | yes |
| **M7X** | the same search without RIMOR, from [Project 1B](../projects/1B_analytical_height_planning.md) | yes |

R4 is a hybrid. It is not evidence for learning unless it beats M7X.

## 3. Planned tests

204 new scenes, one height each in 0.15 to 0.68 m, up to three relocations. No invalid start, no crash.

| Question | Result [98.33%] | Answer by the rule set before |
|---|---|---|
| Does the extension solve more than frozen RIMOR? R4 − R0 | **+10.3 points [5.4, 15.7]** | **yes** |
| Do the learned parts save time over geometry? R4 / M7X | 1.07 [0.96, 1.18] | **undecided** |
| Do networks that see the height plan better? First plan, R0h − R0b | −2.0 points [−8.3, 4.4] | **not shown** |

| | Solved | First plan works | Time (s) | Relocations in the first plan |
|---|---|---|---|---|
| R0 | 177 | 51% [44, 58] | 19.5 | 1.57 |
| R0b | 183 | 54% | 16.6 | 1.61 |
| R0s | 180 | 53% | 17.4 | 1.62 |
| R0h | 182 | 52% | 17.8 | 1.61 |
| R1t | 175 | 74% | 19.3 | 1.48 |
| R2t | 184 | 80% | 14.8 | 1.34 |
| **R4** | **198** | **88%** [84, 93] | 7.6 | 1.35 |
| R4h | 197 | 87% | 9.5 | 1.49 |
| **M7X** | **198** | **89%** [85, 93] | **7.1** | **1.01** |

The last column covers the pairs that each method solves.

![First plan](height_planning_v4/figures/rimor_first_plan.png)

![Solved against time](height_planning_v4/figures/rimor_solved_against_cpu.png)

## 4. Is it the height, or only better geometry?

Both. The same scenes at a low shelf (0.15 to 0.47 m), 204 pairs:

| | First plan works | Solved | Time (s) |
|---|---|---|---|
| R0, frozen RIMOR | 54% | 174 | 22.2 |
| R4n, geometry of 0.55 m | 75% | 194 | 12.7 |
| **R4u, geometry of the true height** | **88%** | **201** | **9.5** |

- True against wrong height: +13 points in first plans [8, 19], 0.75 of the time [0.65, 0.86], 7 more pairs solved and none lost.
- R4 with geometry of the wrong height against RIMOR: +21 points [14, 27]. This step contains the whole second search of R4, so it is not the value of wrong geometry alone.
- **On the 44 scenes of RIMOR's own generator the effect of the height is not shown** (0.92 [0.82, 1.02]; first plan 100% against 95%). There R0 is as fast as R4u and solves everything.

These are the scenes of section 3 at another height. They are not a second sample of scenes.

## 5. Equal time of R4 and M7X: what is behind it?

An equal mean can hide that learning did nothing, did the same, or helped and hurt. All three occur.

| | Ordinary scenes (204) | Crowded scenes (120, up to 5 relocations) |
|---|---|---|
| Time, R4 / M7X | 1.07 [0.98, 1.16] | 1.00 [0.94, 1.07] |
| Solved, R4 / M7X | 198 / 198 | 103 / 102 |
| Queries in which RIMOR's own proposals gave the first candidate | 77% | **15%** |
| – and this candidate moves an object | 44% | 13% |
| First candidates of R4 and M7X that differ | 56% | 52% |
| First plan works only for R4 / only for M7X | 7 / 9 | 8 / 6 |
| Relocations, R4 − M7X | **+0.35 [0.26, 0.44]** | +0.10 [−0.01, 0.21] |
| Robot motion, R4 − M7X | +5.5 s [3.9, 7.3] | +1.8 s [−0.1, 3.7] |
| Time if the better of both could be chosen for each pair | 6.5 instead of 7.1 s | 22.7 instead of 24.6 s |

- **Ordinary scenes: learning takes part and changes the search, without a gain.** In 68 of the 157 queries that it opens, its proposal is to move nothing. *After the fact*: pairs with up to 5 other objects take longer with it (1.27 [1.11, 1.45]), those with 6 to 8 do not (0.99 [0.89, 1.08]).
- **Crowded scenes: learning hardly takes part.** In 85% of the queries, geometry leaves none of RIMOR's proposals: no scene built from the destinations that it proposes lets the target out. When one is left, it is good: 17 of 18 worked as the first plan.
- **Its plans are longer.** All 51 ordinary pairs in which R4 moves more objects were opened by a proposal of RIMOR. Ranking by number of relocations first might repair this. It was tried in development on 24 pairs without a visible difference, and not here.
- **Little is left to gain on ordinary scenes.** Where M7X solves such a pair, choosing objects and cells takes 0.7 of 4.5 s. The rest is motion planning, execution and replay. A perfect choice between R4 and M7X would save 9%.
- **This is not a proof that they are equal.** On ordinary scenes the planned interval reaches 1.18. A cost of that size is not excluded, and neither is a gain of 4%.

## 6. Where RIMOR's first plan fails

| First plan fails because | R0 | R0b | R0s | R0h | R4 | M7X |
|---|---|---|---|---|---|---|
| an obstacle cannot be moved as planned | **72** | 56 | 64 | 53 | 7 | 3 |
| nothing is moved, but the target is blocked | 14 | **31** | 27 | **35** | 12 | 14 |
| the target is still blocked after the moves | 14 | 7 | 5 | 10 | 5 | 5 |
| all, of 204 | 100 | 94 | 96 | 98 | 24 | 22 |

- **RIMOR fails mostly on the moves, not on the target.** In 53 of the 72 cases there is no free way to carry the obstacle to its place.
- **Retraining traded one error for another.** Fewer impossible moves, but twice as many cases in which nothing is moved although the target is blocked. "Not shown" in section 3 does not mean that networks cannot use the height. It means that this retraining, used in this way, did not help.
- Frozen RIMOR is best near its training height, but not only there: 57% at 0.47 to 0.63 m, 42% below 0.31 m, 41% above 0.63 m (17 pairs).

![Example](height_planning_v4/figures/example_solved_by_r4.png)

*Shelf at 0.18 m. RIMOR's first plan has no free way for its first object, and none of its 164 tries succeeds. R4 needs two relocations and 4.2 s. This plan comes from the geometric part.*

## 7. Networks

Measurements of the networks themselves are kept with the private system. This study judges them only by the plans they lead to.

## 8. Recommendation

**Keep RIMOR's structure, and give it the height through exact geometry, not through a number.** The full recommendation with its open points is in the [document of Project 1A](../projects/1A_height_conditioned_rimor.md). In short:

| Part of RIMOR | Recommendation | Evidence |
|---|---|---|
| scene input | absolute height, free height, and shelf pose as data for the geometry | R4u − R4n: +13 points in first plans on low shelves |
| proposed destinations | keep, do not retrain for height. Widen or replace them when geometry leaves nothing | 15% usable in crowded scenes |
| Y, target feasibility | replace by the geometric test at the given height | R1t − R0: +23 points in first plans |
| X, executability | keep as a ranking among plans that geometry accepts. Put the number of relocations first | R4's longer plans |
| search | add the search over blocking sets as a second stage | R4 − R2t: +6.9 points solved |
| execution | unchanged; plan again after a failure | – |

## 9. Limits

- The low-shelf track used a slower type of core than the other tracks. Methods of one track can be compared in seconds, tracks cannot (correction of 2026-12-27).
- R0 is RIMOR's decision rule inside my executor, not RIMOR's own evaluation. RIMOR returns to a reference posture between groups and does not try a second plan. "First plan works" is the closest counterpart of its success rate, and is not equal to it.
- Networks: one training recipe, one of three training seeds in the planner, no new tuning of its decisions.
- *Where the gain comes from is not cleanly separated.* 19 of the 21 pairs that R4 gains over R0 end with a plan of its second stage. But RIMOR orders the choices there, and R2t, without that stage, solves 8 of the 21. The sound statement is that M7X solves all 21 without RIMOR.
- M7X and R4 share their geometry. An error in it would hide in both.
- All tracks use the same new scenes, and those of the [fourth planning study](height_planning_v4_report.md). They are one body of evidence.
- 160 of 204 ordinary scenes are random layouts, which RIMOR was never meant for. The share is my choice, and it drives the mean of R0.
- CPU time, one thread. RIMOR's networks take about 0.1 s per query here and are not the bottleneck.

## 10. Reproduce

The methods R0 to R4 need a private module and private networks. Tables and figures come from raw rows, which are not public either:

```bash
PYTHONPATH=src python3 -m vheight.hp.metrics4 search --scenes SCENES/wide --rows wide/rows.jsonl \
  --methods R0 R0b R0s R0h R1t R2t R4 R4h M7X --out TABLES/rimor_wide
PYTHONPATH=src python3 -m vheight.hp.trajectory --rows wide/rows.jsonl --against R4 M7X --against R4 R0 --out TABLES/rimor_wide/trajectory
PYTHONPATH=src python3 -m vheight.hp.figures4 --tables TABLES --out FIGURES
```
