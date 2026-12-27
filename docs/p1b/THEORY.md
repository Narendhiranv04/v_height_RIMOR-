# What blocking sets say about relocations, and about height

Project 1B, 2026-12-27. Short propositions with their assumptions, and counterexamples to claims that would be too strong. **Nothing here is presented as new mathematics.** Most of it follows in a line or two from the definitions. The value is to know which statements a planner may rely on.

## Setting

- Objects are full-height columns on cells of a shelf. The target *t* goes from its start to a goal cell. Every other object moves **at most once**, inside the shelf, and the target moves last. This is the grammar of all plans in this project.
- A *motion* of an object is a grasp, an arm posture branch and a route. At shelf height *h* the arm can do the motions *F(h)* in an empty shelf.
- *B(m)* is the set of objects that, **at their start**, touch the swept area of motion *m*. A motion of the target is free as soon as *B(m)* is gone and nothing else was put into its way.
- *K\*(h)* is the smallest number of relocations of any plan at height *h*. ρ(*F*) = min |*B(m)*| over the target motions *m* in *F*.

## Relocations

**Proposition 1 (lower bound).** If *F* contains every target motion that a plan could use at *h*, then *K\*(h)* ≥ ρ(*F*).

*Proof.* The plan ends with some target motion *m* in *F*. Whatever did not move still stands at its start, so *B(m)* is among the moved objects. ∎

**The same number over a restricted family is no bound, in either direction.** Take *F'* = straight carries only. Then ρ(*F'*) ≥ ρ(*F*), and

- *too high:* one object stands on the straight line, the target can go around it. ρ(*F'*) = 1, *K\** = 0. In the fourth study verified plans moved fewer objects than ρ(*F'*) in 69 of 201 solved pairs on low shelves.
- *too low:* one object blocks every route, but it stands behind another one and cannot be picked first. ρ = 1, *K\** = 2. The same happens if the only free cells for it lie on the route of the target.

So the smallest straight blocking set is a good *order of search* and never a certificate.

**Proposition 2 (relaxations that keep the bound).** Let *F* ⊆ *G*. Then ρ(*G*) ≤ ρ(*F*). Leaving out the arm, and keeping only the hand and the carried object in the plane, enlarges the family to a set that does not depend on *h*. So ρ(hand) ≤ ρ(all motions at *h*) ≤ *K\*(h)* **for every *h***. This is `planar.fewest`, used since the second study.

**Proposition 3 (objects that must leave have to be able to leave).** Call a set *U closed* if (i) some target motion *m* has *B(m)* ⊆ *U*, and (ii) *U* has an order in which each object has a pick and a route past everything outside *U* and everything in *U* that has not left yet. With hand-only motions, let κ be the size of the smallest closed set. Then ρ(hand) ≤ κ ≤ *K\*(h)* for every *h*.

*Proof.* Take the moved objects of any plan in their order. At each step the objects that have not moved stand at their start, so the pick and the route of the plan satisfy (ii). Where moved objects stand now can only add obstacles and is ignored. (i) is Proposition 1. ∎ Condition (ii) is monotone: who can leave can also leave after others have. A greedy order decides it.

*Measured* (`vheight.p1b.closure`, 370 opened scenes, 7 CPU s in all): **κ is larger than ρ(hand) in one scene of 370.** It is never above a verified plan.

| Scenes | Mean ρ(hand) | Mean κ | Mean of the shortest plan found | Bound equals plan |
|---|---|---|---|---|
| up to 8 other objects, 233 solved | 0.29 | 0.29 | 1.21 | 115 |
| 9 to 12 other objects, 124 solved | 1.06 | 1.07 | 2.53 | 37 |

Pick order in the plane does not explain why plans need more objects than the bound. What is left is the arm, the places where objects are put down, and plans that are longer than necessary. The three are not separated here. **As an improvement of the planner the closed-set bound is dropped.**

**Necessary objects.** An object in *B(m)* for *every* m of a complete family is moved by every plan. For a sampled family it is only a guess.

**Hardness.** Finding the fewest obstacles to remove for a path is NP-hard in general ([Hauser](https://motion.cs.illinois.edu/papers/ijrr2014-MCR-preprint.pdf), and for convex obstacles in the plane [Erickson and LaValle](https://ojs.aaai.org/index.php/AAAI/article/view/8545)). With at most 12 objects and 5 relocations plain enumeration is enough. No claim about large scenes is made.

## Which motions can be left out

**Proposition 4 (dominance, with a reference posture).** Let *m* and *m'* carry the same object between the same cells, both starting and ending in the same arm posture. If the swept area of *m* lies inside that of *m'*, any plan with *m'* stays valid with *m*. If *m* works at all heights at which *m'* works, **and its area lies inside that of *m'* at each of these heights**, *m'* can be dropped for all of them. The second condition is needed because the arm sweeps another area at another height: *m* can be the smaller one at *h*₁ and pass over one more object at *h*₂.

*Counterexample without the reference posture.* The arm ends *m* elbow left and *m'* elbow right. *m* sweeps less, but the free move from elbow left to the next grasp is blocked. Dropping *m'* loses the plan. The present planner does not return to a reference posture, so it may use this dominance to order motions, not to delete them.

## Height

**Proposition 5 (few pieces).** Let finitely many motions each work on a finite union of height intervals and sweep the same area over each of them. Then the family of minimal blocking sets, and ρ over these motions, is piecewise constant in *h*. It changes only at ends of the intervals.

This is almost trivial. That the number of pieces is *small* is an observation for one arm and one shelf (4.7 on 32 scenes), not a consequence.

**Three validity ranges of one plan, which must not be mixed up.** Here *I(m)* is the set of heights at which motion *m* works *in its place in the plan*: the arm can do it, and it touches none of the objects that stand there at this step. Free moves between the steps are left out, which is exact only with a reference posture between steps.

| Kept when the height changes | Range of heights | Relation |
|---|---|---|
| the joint trajectory | *V*₁ | |
| grasps and posture branches, joint angles recomputed | *V*₂ = ∩ over steps of *I(mᵢ)* | |
| the sequence of objects and cells, motions chosen again | *V*₃ = ∩ over steps of ∪ over motions *m* of step *i* of *I(m)* | contains *V*₂ |

*V*₃ can have gaps even if every *I(m)* is one interval. *V*₁ need not lie in the others: at another height a joint trajectory puts the hand at another level relative to the shelf.

**Proposition 6 (choosing motions for a height margin).** Assume that steps can be chosen independently (reference posture between them) and *h* is inside every interval. The choice that maximises the *symmetric* margin min(*h* − lower end, upper end − *h*) of a plan takes, in every step on its own, the motion with the largest margin.

*Proof.* The margin of the plan is the minimum over steps of the margins of the steps. ∎

*It is false for the total length of the interval.* Step 1 offers [*h*−1, *h*+5] or [*h*−5, *h*+1.5], step 2 only [*h*−1, *h*+5]. Step 1 alone prefers the second, of length 6.5. The plan is then valid on 2.5 instead of 6.

**Proposition 7 (price of a height margin).** Let *K*(δ) be the fewest relocations of one sequence that works at every height within δ of *h*. *K*(δ) does not decrease with δ, and *K*(δ) ≥ max of *K\** over these heights. The inequality can be strict: at *h*₁ only object *a* is in the way, at *h*₂ only *b*. Each height needs one relocation, both together need two.

**No certificate from samples.** A plan that works at any finite number of heights may fail between them: a posture interval can end and another begin in the gap. A certificate needs a bound on how fast the arm moves along a followed posture as *h* changes. Let every point of the arm move at most *L* metres **relative to the shelf** per metre of height (in the world frame the shelf itself adds up to 1). Then clearance to the shelf of *more than* *L*·Δ/2 at both ends of a step Δ is enough for that posture. Two parts of the arm can approach each other twice as fast, so self-contact needs more than *L*·Δ. *L* grows without limit near singular postures. No such bound is computed in this project, and **no result here is called certified over an interval**.
