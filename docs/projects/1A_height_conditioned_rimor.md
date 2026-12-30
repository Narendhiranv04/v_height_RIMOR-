# Project 1A: height-conditioned RIMOR

How can RIMOR, a learned system for rearrangement on one shelf height, work at any height the arm can use? State: 2026-12-30, **closed as a method** ([last study](../reports/p1a_scale_v1_report.md)). **Start with the short [research document](../p1a/RESEARCH.md)**: it has the current architecture, formulation, decision and next experiment. This page keeps the longer history. Evidence: [RIMOR with a height table](../reports/p1a_table_v1_report.md), [oracle](../reports/p1a_oracle_v1_report.md), [two repairs and a diagnosis](../reports/p1a_cheap_v1_report.md), [design of the learning experiment](../p1a/LEARNING_EXPERIMENT.md), [first study](../reports/rimor_height_v1_report.md), protocol [`rimor-hr-v1`](../protocols/rimor_height_v1.md).

RIMOR proposes relocations with learned networks and judges them by two estimates (X: the moves can be executed; Y: the target can then be moved). It was trained at 0.55 m. **It does not see the shelf height.** Its code and networks are private; this page keeps to what the results need.

## 1. What we understand

1. **Geometry at the true height makes RIMOR work at other heights without retraining.** 198 of 204 new pairs instead of 177; the first plan works in 88% instead of 51%.
2. **Geometry alone does as well.** M7X solves the same 198 pairs, among them all 21 gained, in about the same time and with fewer moved objects.
3. **On low shelves the right height is worth something by itself**: +13 points in first plans [8, 19] for R4 over the same geometry at 0.55 m. Not shown on RIMOR's own generator, and not for the networks.
4. **RIMOR has two gaps, and height is only one.** Its first plan works in 77% of scenes from its own generator and in 44% of random layouts, over all heights.
5. **Its weak part is X, not Y.** 72 of its 100 failed first plans fail while moving an obstacle.
6. **Learned guidance has little to save.** A perfect order of candidates would save M7X 11% of its time on ordinary and 4% on crowded scenes.
7. **On crowded scenes RIMOR's destinations are rarely the first obstacle** (1 of 120 pairs, 10 if five objects could move). In 69 more than three objects stand in every *straight* carry of the target, in 32 the objects cannot be carried. At least 14 of the 69 can be solved with three relocations by going around.
8. **Retraining helps the networks alone by about 7 points, once the threshold for "nothing has to move" is set again.** The gain comes from the new labels. A gain from the height input is not shown (+2.5 [−1.6, 6.5]).

9. **A table of the arm at every height does not make RIMOR height-aware in a useful way.** It adds 6.2 points of first plans [−0.4, 13.1], and the same table at 0.55 m adds as much. Learned scores on top of the table: +1.8 [−2.7, 6.3]. After two repairs found by the review the answers are the same: 0.0 for the height, −1.7 [−7.5, 4.2] for learning.
10. **RIMOR's search is cheap, its wrong proposals are not.** 2 s against 4 s of search, but 20 s against 4.5 s of motion planning afterwards, in a budget of 40 s.
11. **A perfect choice inside M7X saves 15% of the time** and 1.9 points. That closes learning inside the geometric planner here.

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
| "Nothing has to move" | geometry answers it exactly | new thresholds for the retrained networks | +5 to +9 points for the networks alone, still far below geometry |
| Order of equally short plans | – | RIMOR's choice against geometry's (R4k) | other plans, same time and success |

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
3. ~~Fewest relocations first, RIMOR's score second.~~ **Tested and dropped**: 0.26 relocations more than M7X remain, because RIMOR's list often does not contain the short plan. Taking the number from M7X repairs the length, and then RIMOR's choice shows no gain in time or first plans.
4. **Do not retrain the proposals for height.** Retrain them, if at all, for crowded and random layouts.
5. **If networks get the height, tune the decision "nothing has to move" again afterwards.** Wrong decisions of this kind doubled after retraining, and a new threshold removes nearly all of them.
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
| A1 | Networks can use the height if the decision whether anything has to move is tuned again | **answered for this recipe**: the threshold helps, the height input does not measurably (+2.5 [−1.6, 6.5]; −0.7 with a perfect decision) |
| A2 | Learned choice of objects and cells helps in crowded scenes, if trained there | **closed inside M7X** by the oracle. Before that: unlikely. Only an order of executable alternatives is left as a candidate, under a condition that is tested without training |
| A3 | The proposals should be conditioned on blocking sets instead of the scene alone | not a goal of its own: geometry computes the sets anyway, and destinations are hardly ever the obstacle |
| A4 | Learning helps where geometry is uncertain: noisy poses, unknown shapes, hidden objects | open, outside the present simulation |
| A5 | Learned guidance of the *motion planning* saves more than guidance of the choice | open. Most time is spent there. Project 1B found that a free table of all first-pass motions solves only one more failed crowded pair than a new seed. With all motions free in all passes, none of five hard pairs was solved. So the gain would be time, not solutions |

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

## 8. The last experiment

Done: [more objects](../reports/p1a_scale_v1_report.md). Where the networks can be used, none of the plans tried is executable, with or without the height table (corrected after an audit: the first runs had left the table out), and better geometry removes the cost that they were meant to save. No training is recommended.

## 9. Could it be a paper of its own?

**Not as a success of learning, today.** As an honest study, "where must a changed workspace enter a learned rearrangement planner", it is close: planned tests, controls, a clear answer. For RA-L it needs a second factor besides height or real hardware, and the experiment of section 8, whichever way it ends. After this assignment the answer is clearer and more negative: height belongs in the geometry, and in this setting no gain of the learned parts on top of it has been measured.

## Log

- **2026-12-27**: direction set by the project owner. Protocol frozen, networks retrained, control for the height added before any new scene was opened. 2,808 runs on new scenes, no crash.
- **2026-12-27**: split from Project 1B.
- **2026-12-27**: independent [review](../reports/HP4_R_review.md). Claim "19 of 21 from the geometric search" replaced, kill criteria separated.
- **2026-12-27**, first assignment on this branch ([`p1a-cheap-v1`](../reports/p1a_cheap_v1_report.md)): fewest relocations first dropped, height input dropped for this recipe, opportunity for learning measured, large training not recommended.
- **2026-12-28**, second assignment: oracle missed its limit, RIMOR with a height table fails its three planned tests, height-conditioned RIMOR not warranted. [Research document](../p1a/RESEARCH.md) written. Independent [review](../reports/P1A_R_review.md): two choices of ours worked against the hypothesis. Repaired, tested again, same answer.
- **2026-12-30**, [`p1a-scale-v1`](../reports/p1a_scale_v1_report.md): 1A ends as a method. The same day an audit found the table missing in the learned arm; the intended arm was run and gives the same answer.
