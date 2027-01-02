# The method on one page

Project 1B. Status of each part and the numbers: [final study](../reports/p1b_final_v1_report.md), [what the height does](../reports/p1b_guidance_v1_report.md), [how exact it has to be](../reports/p1b_resolution_v1_report.md), [histories](../reports/p1b_history_v1_report.md). Proofs and counterexamples: [theory](THEORY.md). Prior work: [contributions](../literature/p1b_contributions.md).

**Problem.** Fixed robot base, one shelf at a real height *h* above the floor, objects on 6 × 6 cells, one target and its goal cell inside the shelf. Find a motion that brings the target there. Order of value: a verified plan within the time, few relocations of other objects, short robot time. The height is an input. It is never chosen.

**Assumptions.** Known geometry of arm, shelf and objects; full-height columns; side grasps; one hand direction per carry; every other object moves at most once, inside the shelf; at most 8 relocations; 10 mm margin in every check. Without a plan the answer is *unknown*.

```
PLAN(scene, h, budget)
  best ← none;  most ← 8
  repeat until the budget is used up (or six rounds bring nothing and there is no plan):
     draw IK starts for the arm at height h                                     # nothing is reused from another height
     straight ways of the target; ways around every smallest set of objects that opens the plane, up to `most` objects
     for limit = 1 .. most:                                                     # after the first plan only `limit = most`
        best-first over arrangements, key = moves made + κ(arrangement):
           pop a step (object o to cell c); compute its arm motion now          # lazy
           refused → closed in this arrangement for this round
           drop successors with moves + κ > limit                               # κ from clearance look-ups, no motion
           but if only the place c makes κ too large (o shuts known ways there) → put off     [rerouting]
           target free → EXECUTE the whole sequence with one start per grasp and a motion for every step
              verified by a second run of the checker → best ← plan;  most ← its relocations − 1   [tightening]
        when nothing else is left: for a step that was put off, which sets of ≤ limit − moves objects
           still have to go in the plane?  none → stays out this round (proposition 14)
           else ask the arm for a way around for at most 4 of them; found → step comes back,
                                                                   not found → stays out this round [rerouting]
  return best
```

![The search](figures/search.png)

**κ(arrangement)** is the size of the smallest set of objects that contains everything in the way of one known target motion *and* can be picked empty one after another. For known motions it never exceeds the relocations that are left (proposition 8). It is computed from the distance of the whole arm to every cell, stored once per motion, so another arrangement costs a comparison and no collision check.

**What always holds.** (1) Every returned plan was executed and checked twice at the exact *h*. (2) Later plans have strictly fewer relocations, a plan is never lost (proposition 13). (3) A step that was put off is called *ruled out* only if the plane, as modelled, rules it out for the sampled picks (proposition 14). **What does not hold:** completeness, optimality, infeasibility. Steps are also dropped for the round by the bound over the known ways, by failed samples and by the executor. The search takes moved objects to stand within 3 mm of the cell centre. Really it is 5 mm in the median, so κ and the plane are statements about the model. The executor uses the real places. And one arrangement is one state here, although a few millimetres from the way it was reached can decide ([one example in the wild](../reports/p1b_history_v1_report.md)). The number of relocations is an upper bound.

**When it ends.** At the budget, or as soon as the plane alone shows that no plan has fewer relocations at any height (proposition 2). In the study this early end was switched off, so that all methods used the same time.

**Cost.** Per round: IK and one clearance field per sampled motion. Per arrangement: comparisons of (motions × objects), a best-first search over closed sets, exponential in the number of relocations in the worst case. Per hand direction one minimum constraint removal on the plane, NP-hard in general, small here (≤ 12 objects, ≤ 8 relocations).

| Part that was kept | Closest prior work | Why it is needed | Evidence |
|---|---|---|---|
| Search over arrangements: object and place decided together, lazy motions | arrangement-space search (Krontiris and Bekris; Wang, Miao, Bekris), LazySP | fixing sets, orders and places first fails on full shelves | +7.9 points solved [3.8, 12.5], 0.74 of the time, against the strongest version of that order (XC8); planned test against XL8 +10.0 (H1) |
| κ as bound and order, with picks | relaxed plans with geometry (FFRob), minimum constraint removal (Hauser) | without the picks: −5 points, a third more time | JW8; proposition 8 |
| Up to 8 relocations | none, a setting | 20 of 120 pairs are solved with the limit 8 and not with 5, in the same time | JV5: −16.7 points [9.6, 24.6] |
| Geometry of the whole arm at the exact *h*, in the search | every planner with a model | at 0.55 m instead 36 of 168 plans are worse or missing and 3 better, +19.6 points [12.5, 27.4]; also when all of the time is used. Most below 0.30 m, +38. **Also the nearest of five heights is too coarse**, 32 worse and 5 better of 256, +10.5 [6.3, 15.4] ([study](../reports/p1b_resolution_v1_report.md)). Rounding saves no time | JDN8 ([own study](../reports/p1b_guidance_v1_report.md)), JVN8 (H2), addition 1 |
| Restart with one relocation less and new samples | Richter, Thayer, Ruml 2010 | a first plan is often too long | 44 of 222 plans shorter than the first; better than other seeds, *worse* than a second planner with the same time (JXC8: −3.8 [−7.5, −0.4]). It is kept because the next part needs it; proposition 13 |
| Cut steps are asked again | PDDLStream, LazySP keep an optimistic estimate | the bound knows only the ways found so far | 16 of 221 shorter, 5 more solved, 1 lost (H3b). With it the whole was ahead of JXC8, +4.6 [1.7, 7.9]; **on 168 new pairs this did not repeat**, +1.2 [−1.2, 3.6]. JD8 stays the default because it is never clearly worse, not because it is shown to be better. **Which** sets are asked has no proven effect (JDr8); proposition 14 |

**Command.**

```
python -m vheight.p1b.cli --scene SCENE.json --height 0.43 --budget 93.72 --trace plan.json
python -m vheight.p1b.cli --scene SCENE.json --height 0.43 --replay plan.json
```
