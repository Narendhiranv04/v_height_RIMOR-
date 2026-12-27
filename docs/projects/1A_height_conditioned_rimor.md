# Project 1A: height-conditioned RIMOR

How can RIMOR, a learned system for rearrangement on one shelf height, work at any height the arm can use? State: 2026-12-27. Evidence: [first study](../reports/rimor_height_v1_report.md), protocol [`rimor-hr-v1`](../protocols/rimor_height_v1.md).

RIMOR proposes relocations with learned networks and judges them by two estimates (X: the moves can be executed; Y: the target can then be moved). It was trained at 0.55 m. **It does not see the shelf height.** Its code and networks are private; this page keeps to what the results need.

## 1. What we understand

1. **Geometry at the true height makes RIMOR work at other heights without retraining.** 198 of 204 new pairs instead of 177; the first plan works in 88% instead of 51%.
2. **Geometry alone does as well.** M7X solves the same 198 pairs, among them all 21 gained, in about the same time and with fewer moved objects.
3. **On low shelves the right height is worth something by itself**: +13 points in first plans [8, 19] for R4 over the same geometry at 0.55 m. Not shown on RIMOR's own generator, and not for the networks.
4. **RIMOR has two gaps, and height is only one.** Its first plan works in 77% of scenes from its own generator and in 44% of random layouts, over all heights.
5. **Its weak part is X, not Y.** 72 of its 100 failed first plans fail while moving an obstacle.
6. **Learned guidance has little to save on ordinary scenes.** Choosing objects and cells takes geometry 0.7 of 4.5 s.

## 2. What exists

- RIMOR's networks inside the planner, checked against the original. Private, not in this repository.
- Three ways to bring in the height: geometry around the frozen networks (R1t, R2t), networks retrained with height or maps (R0s, R0h), and a hybrid (R4).
- Controls: retraining without height (R0b), geometry at the wrong height (R4n), geometry without RIMOR (M7X).
- Labels at random heights for RIMOR's training scenes, and code to compare two searches pair by pair (`trajectory`).

## 3. Results by part of the architecture

| Part | Does the height matter there? | What was tried | Result |
|---|---|---|---|
| Scene representation | yes, it is missing | the number; geometric maps | no better first plans |
| Proposals | not shown | retraining with height | no better first plans |
| Proposals, crowded scenes | not separated from the layout | geometry on RIMOR's proposed destinations | nothing usable in 85% of queries |
| Y, target feasibility | yes | geometric test instead of the network | first plan +23 points [17, 29] |
| X, executability | yes, and also wrong for random layouts | geometric check of every move, X ranks the rest | first plan +6 points more [2, 10] |
| Which objects, which order | through X and Y | blocking sets as a second stage | +6.9 points solved [3.4, 10.3] |
| Execution | no change needed | plan again after a failure | – |
| Retrained networks in the planner | – | R0h against R0b; R4h against R4 | no gain; 1.25 of the time [1.14, 1.43] |

The four steps R0, R1t, R2t, R4 were compared one after another. Their gains are not independent contributions.

## 4. Architectural recommendation

```
scene, target, goal, height h, shelf pose
   │
   ├─ geometry at h: grasps, postures, planar shadows  ──────────────┐
   │                                                                 │
   ▼                                                                 ▼
RIMOR's proposals (frozen): destinations     ──► keep those that leave the target a way (replaces learned Y)
                                                    │  nothing left: more destinations, then all cells
                                                    ▼
                              check each move at h ──► rank: fewest relocations, then RIMOR's X
                                                    │  no candidate left
                                                    ▼
                              search over blocking sets, RIMOR orders equal choices
                                                    ▼
                              execute, replay ── failure: remember the step, plan again
```

1. **Give the height to geometry, not to the networks.** A network has to learn from thousands of labels what an exact test gives in milliseconds to seconds.
2. **Replace Y. Keep X as a ranking.** Y asks a question that geometry answers well: on training scenes the executor confirmed 98% of the plans that geometry accepted. Part of that is built in, because both use the same model of the arm.
3. **Fewest relocations first, RIMOR's score second.** Not tested on new scenes. It should remove the +0.35 relocations of R4.
4. **Do not retrain the proposals for height.** Retrain them, if at all, for crowded and random layouts.
5. **If networks get the height, tune the decision "nothing has to move" again afterwards.** Wrong decisions of this kind doubled after retraining.
6. **Keep M7X beside it in every table.**

**Which of the three directions?** Geometry without retraining (1) gives most of the gain in first plans. The hybrid (3) is needed for coverage. Retraining with height (2) is not supported by this study, with the restriction in section 6.

## 5. Strongest objections

1. **"This is a geometric planner with RIMOR attached."** With today's results this is right. Nothing shows a benefit of the learned parts over M7X, and plans are longer.
2. **The comparison is on the home ground of geometry**: known shapes, full-height columns, 6 × 6 cells, exact states. Learning would have its chance where geometry is slow or incomplete.
3. R0 is RIMOR's decision rule in another executor. Its success rate in its own evaluation cannot be compared with 51%.
4. 78% of the scenes are random layouts that RIMOR was not trained for. The size of the gain depends on that share.
5. Retraining was one recipe.

## 6. Open hypotheses

| | Hypothesis | State |
|---|---|---|
| A1 | Networks can use the height if the decision whether anything has to move is tuned again | open. The failures moved from X to "nothing has to move" |
| A2 | Learned choice of objects and cells helps in crowded scenes, if trained there | open. Today RIMOR's proposals are absent there in 85% of queries |
| A3 | The proposals should be conditioned on blocking sets instead of the scene alone | open |
| A4 | Learning helps where geometry is uncertain: noisy poses, unknown shapes, hidden objects | open, outside the present simulation |
| A5 | Learned guidance of the *motion planning* saves more than guidance of the choice | open. Most time is spent there |

## 7. Closest work and novelty

| Work | Relation |
|---|---|
| RIMOR | the system that is extended |
| [REAP](https://arxiv.org/abs/2610.23973) (2026) | learned search order from motion-planner feedback, one shelf geometry |
| [PIGINet](https://arxiv.org/abs/2211.01576), [Xu et al.](https://arxiv.org/abs/2203.10568), [Driess et al.](https://argmin.lis.tu-berlin.de/papers/20-driess-ICRA.pdf) | learned feasibility orders the search of a task and motion planner |
| [Ansari et al.](https://arxiv.org/abs/2606.26700) (2026) | feasibility from point clouds in clutter, one table |
| [OMAR](https://arxiv.org/abs/2610.29761) (2026) | varies the clearance between shelf boards; about *where things belong*, not about access |

Searched on 2026-12-27; abstracts and parts of the papers. PIGINet, Xu and Driess only from search results. I found no learned rearrangement system that is studied over a continuous shelf height. "Not found" is weak evidence.

- **Possibly new**: a measured answer to *where* a changed workspace has to enter a trained rearrangement system, with the controls that separate height, geometry and learning.
- **Not new**: learned order with geometric checks. The search over blocking sets belongs to Project 1B.

## 8. Next decisive experiment

**Does learning help where geometry runs out of time?** Crowded scenes, 9 to 12 objects, up to 5 relocations: M7X spends its budget there and still fails on about one pair in seven.

1. *Labels*: M7X plans on 1,500 to 2,000 new crowded training scenes at random heights, with a longer budget. About 20 to 30 CPU-hours.
2. *Model*: RIMOR's networks trained on them, asked for **which objects and which cells**, as an order for the search of M7X. Fewest relocations first.
3. *Controls*: M7X; the same network with shuffled scores; the same network without height.
4. *Test* on about 170 new crowded scenes with two heights each: capped time and solve rate against M7X. About 10 CPU-hours.
5. *Size.* With 166 such scenes the 97.5% interval of a time ratio near 0.65 was ±13% in v4. Two searches with the same geometry should differ less from pair to pair, so a true ratio of 0.85 should be separable from 1. This is to be checked on opened scenes before the freeze.

- *Go on* if it beats both M7X and the shuffled order (upper limit of each ratio below 1), **and** the estimate against M7X is at most 0.90 or it solves at least 5 points more. Less is not worth a trained system.
- *Otherwise* the honest result of 1A is the study in section 7: geometry carries the height, and learning adds nothing measurable in this setting.

**First, almost free** (2 to 3 CPU-hours, opened scenes), two separate questions:

- R4 with fewest relocations first. Drop it if its plans are still longer than those of M7X by more than 0.1 relocations.
- R0h with a new threshold for "nothing has to move". Drop it if its first plans are not better than those of R0b treated in the same way.

Hours are estimates from the solve times of this study.

## 9. Could it be a paper of its own?

**Not as a success of learning, today.** As an honest study, "where must a changed workspace enter a learned rearrangement planner", it is close: planned tests, controls, a clear answer. For RA-L it needs a second factor besides height or real hardware, and the experiment of section 8, whichever way it ends.

## Log

- **2026-12-27**: direction set by the project owner. Protocol frozen, networks retrained, control for the height added before any new scene was opened. 2,808 runs on new scenes, no crash.
- **2026-12-27**: split from Project 1B.
- **2026-12-27**: independent [review](../reports/HP4_R_review.md). Claim "19 of 21 from the geometric search" replaced, kill criteria separated.
