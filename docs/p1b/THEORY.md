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

## Searching over arrangements (method J, 2026-12-28)

**Setting.** As above, with a wider grammar. A *state* is an arrangement *W* and the set of objects that have moved. A *step* carries one object from its cell to an empty cell. The grammar has three switches, which are kept apart in every experiment:

| Switch | Meaning | M7 |
|---|---|---|
| *K* | most relocations, over all objects | 5 |
| vacated | may an object go to a cell that was occupied at the start and is empty now? | no |
| repeats | how many relocations may go to objects that have moved before | 0 |

*M* is the set of motions that have been computed so far, for picks and for the target. All statements below are about *M* and the cells of the grid, never about the continuous problem.

**Moved objects stand on the cell centre here, in the simulation they do not quite.** The search allows 3 mm around the centre. In 224 plans of JD8 in the final study ([account of all placements](../reports/p1b_audit_v1_report.md)) the target always ends too far along the approach of the hand, by 6.3 mm in the median (3.0 to 11.9). The 746 other objects are 4.6 mm off in the median, 69% of them more than 3 mm, mostly too far, 23% not far enough, once by 27 mm. Across the hand the error is below 1.4 mm (shift found by the review P1B-FR2). So propositions 8, 12 and 14 are statements about the *modelled* places. Objects that have not moved stand where the model says, and the lower bound of proposition 2 only uses those. Returned plans are not affected: the executor plans and checks from the real places.

**One state per arrangement is an abstraction, and it can be wrong.** The search keeps one node for an arrangement, however it was reached. *Counterexample from a run of JD8* ([pilot](../reports/p1b_history_v1_report.md)): the same objects on the same cells, put down from other hand directions. The gap beside the target is 33.5 or 37.1 mm, and the last step works in 0 of 10 or in 10 of 10 attempts. After the first refusal the program closes the step for the round, for both. So merging can cost plans. It never makes a returned plan wrong. How often it matters is known for hand directions (one scene of 32 hard ones), not for orders.

**Proposition 8 (closed sets bound the relocations that are left).** For arrangement *W* call *U* closed if some target motion in *M* is stopped only by objects of *U*, and *U* has an order in which every object has a pick in *M* that is stopped only by objects of *U* before it. Let κ(*W*) be the size of the smallest closed set. Every plan from *W* that uses motions of *M* has at least κ(*W*) relocations, whatever cells it uses and however often it moves an object.

*Proof.* Let *U* be the objects that the plan moves at least once. At the first pick of an object *o* of *U*, everything that has not moved yet stands where it stands in *W*. The pick is free, so what stops it in *W* has moved before, and is in *U*. Ordering *U* by first picks gives the order. The last motion of the target is free, so what stops it in *W* has moved. So *U* is closed, and the plan has at least |*U*| relocations. ∎

- *It holds with vacated cells and with repeats.* Where moved objects stand now is ignored, which can only make the bound smaller.
- *Bound in use.* A step is dropped when done + κ(after the step) exceeds *K*. A pick that was not computed is taken with the hand alone. That is stopped by no more than the pick itself, so κ stays a bound.
- *Not a bound for the continuous problem.* A motion outside *M* can have a smaller blocking set. With another round of IK starts κ can go down.
- *Difference to proposition 3.* That one used the hand alone, holds at every height, and hardly improved on ρ. Here the arm is included, so κ depends on the height.

**Proposition 9 (what is not a bound).** The number of objects in the way of a *straight* carry is no lower bound (proposition 1). The number of objects that touch *every* motion of the target is one, but can be 0 when κ is 5: five motions, each stopped by another set.

**Proposition 10 (six actions).** If κ(start) = 5 and one object moves twice, the plan has at least 6 relocations. So with *K* = 5, allowing repeats can only help where κ ≤ 4.

*Proof.* At least 5 different objects move, one of them once more. ∎

**Proposition 11 (vacated cells cost no action).** Let *P* be a plan in which no object goes to a vacated cell. Allowing vacated cells keeps *P*. A plan that needs a vacated cell may have no counterpart with the same number of relocations: two objects have to leave, the only cell outside the way of the target that both can reach is the start of the first one. ∎ (By construction.)

**Proposition 12 (what an ended search means).** With a *fixed* set of motions *M* and a fixed *K* the search ends. If it ends without a plan and without a step refused by the executor, no sequence of at most *K* relocations in the grammar exists **whose motions are all in *M***. *Reasons:* finitely many arrangements; a step is dropped only by the bound, which is valid for *M* (proposition 8), by a flood fill of the hand in the plane (exact up to its grid of 5 mm), or because every motion of this step in *M* is stopped here. An arrangement is left out only if it was reached before with no more relocations, no other objects used up, and no more repeats.

**The program does more than that, and so the statement does not carry over to it** (corrected after the [independent review](../reports/P1B_R_review.md), which found a counterexample; an earlier version claimed completeness). *M* grows while the search runs. When an arrangement is reached, the target is also asked for the shortest way around what stands *there*. That way is not in *M* when the bound is taken. If a relocated object closes all ways known so far, the step is dropped although such a way would exist. So:

- κ is a bound for the known ways, and a *heuristic* cut with respect to ways that would only be found later.
- "Ended" means that this search found nothing. It never means that no sequence exists, not even among the samples.
- The error can only cost the search plans. With real code and a stub arm it does so in 8 of 1,061 random scenes. In the new scenes one pair is known in which JW8 finds a plan with five relocations and JV8 one with six.

- *Counted as DOMAIN_EXHAUSTED, never as infeasible.*
- *It is not complete for plans that the executor refuses for a reason of its own* (a random path search that ends early). Such a step is closed in this arrangement for the rest of the pass, and open again in the next pass.

**Counterexample: best first by the bound alone does not find the best plan.** κ after a step does not see that a cell which leaves everything open now takes the last place of a later object. Two objects *a*, *b*; *b* only fits on cell 1, *a* on 1 and 2. Putting *a* on 1 has the same κ as on 2. So the order has no guarantee, only the end of the search says something (proposition 12).

**What the bound is in planning terms.** κ(*W*) is the length of an *optimal delete-relaxed plan* (h⁺): facts of the form "this place is free" are only ever added, "this place is taken" is never added. Relaxed plans with geometric reachability in the preconditions are known: FFRob ([Garrett, Lozano-Pérez, Kaelbling](https://arxiv.org/abs/1608.01335)) extracts one greedily as a heuristic, describes the relaxation as removing an object from the world when it is first picked up, and notes that the shortest one is NP-hard to find. So **neither the relaxation nor its use to order a search is new.** What is different here: the shortest one is computed exactly, which is cheap for at most 12 objects and 8 relocations, it is used as a bound to *prune*, it is read from the full arm's clearance at the actual shelf height, and it can be looked up for an object on any cell without another collision check.

## After the first plan, and steps that were cut off too early (2026-12-29)

**Setting.** As for method J, no repeats. A plan with *K* relocations is known. Two ways to go on are compared: *tightening* (JA8), which searches again for at most *K* − 1 with more IK starts, and *rerouting* (JD8), which also brings back steps that JV8 dropped only because every *known* way of the target was shut by a relocated object.

**Proposition 13 (a verified plan is never lost).** (i) In every run of JA8 or JD8 each plan has strictly fewer relocations than the one before. (ii) With the same samples the first plan of **JA8** is that of JV8, found after the same work. So at any time at which JV8 has ended, JA8 is not longer. ∎ (Only sequences below the bound are proposed, only verified ones are kept, and JA8 is the same program until its first plan.)

*This makes "JA8 against JV8" one-sided by construction.* It can only show how much is gained, never that the idea is better than another use of the same time.

*(ii) does not hold for JD8* (corrected after the [review P1B-FR](../reports/P1B_FR_review.md); an earlier version claimed it). JD8 asks cut steps again from its second round on, **also while it has no plan yet**. If JV8 finds its first plan in the first round, JD8 has the same one. Otherwise JD8 may find another one earlier, a longer one, or run out of time.
  - *In the study:* the first plans differ in 6 of 240 pairs. In five of them only JD8 has a plan, in one only JV8.
  - *Counterexample without any time limit* (stub arm, now a test): a way of the target that is found only by slow postures. JV8 finds nothing in two rounds and then a plan with 0 relocations. JD8 has a plan with 3 in its second round.

**Proposition 14 (when a dropped step may stay out).** Take an arrangement *W* with moved objects *D*, which do not move again. Let *P* be a finite set of picks, for the target and for the others. Every carry keeps one hand direction. Call a set *U* of objects outside *D* *sufficient* if

1. for some target pick of *P* everything that stops it is in *U*, and *in the plane* the hand with the target gets from start to goal in the direction of this pick past everything but *U*,
2. *U* can be ordered so that each object has a pick in *P* that is stopped only by objects before it.

If no sufficient set has at most *r* objects, then no continuation from *W* with at most *r* relocations exists that uses picks of *P*, **whatever routes the arm could follow**, in the plane as it is modelled: with its gap of 6 mm, on its grid of 5 mm, and with moved objects within 3 mm of their cell centre.

*Proof.* Let *U* be the objects that a continuation still moves. By proposition 8 they can be ordered as in 2. The last carry of the target passes everything that did not move, so its hand route in the plane is free of all objects but *U*: 1 holds. Where *U* stands afterwards can only add obstacles. So *U* is sufficient, and |*U*| ≤ *r*. ∎

- *Compared with the bound of proposition 8:* that one is about target **motions** computed so far, this one about all routes in the plane. The sampled part is only the picks. This is the error of proposition 12, repaired for routes and not for picks.
- *Still not infeasibility.* Another IK start can give a pick with a smaller blocking set. The plane is a grid of 5 mm. So "ruled out" lasts until new picks are drawn.
- *The other direction gives no plan.* A sufficient set only says which objects to take away before the arm is asked for a way. The program asks for at most four sets per arrangement and remembers a failure for the round, so a way may be missed.
- *Not every step that is dropped is covered.* Only steps that were put off because of their *place* are asked again. The program also drops all steps of an object if the bound over the known ways is too large before a place is chosen, if the sampled motions fail, or if the executor refuses. These are heuristic cuts.

**Counterexample that led to it** (from the review of `p1b-joint-v1`, kept as a permanent test). Two objects have to leave, and the only cell that both reach closes the straight ways of the target but not a way around. JV8 drops the step and finds a longer plan or none. Rerouting asks for the way around and finds the plan.

**Exhaustive check.** With a stub arm and all picks given, 146 small scenes can be searched completely. JV8 misses the best known length in 3, tightening alone repairs 0 of them, rerouting 3.

**Cost.** One arrangement needs at most one minimum constraint removal in the plane per hand direction, on the regions of a 5 mm grid, exponential in *r* in the worst case (*r* ≤ 7, at most 12 objects), and at most four routes with their arm motions. Results are kept per arrangement and *r*.

## Searching with a wrong picture, checking with the right one (2026-12-31)

**Setting.** Written down before the runs of [`p1b-resolution-v1`](../protocols/p1b_resolution_v1.md). A *sequence* σ says which object goes to which cell, in which order. |σ| is its number of relocations. Let *S*(*g*) be the sequences that geometry *g* allows. The search believes in geometry *a*, the executor checks at the real *h*. An idealised planner proposes the sequences of *S*(*a*) one by one, shorter ones first, and ends with the first one in *S*(*h*). A refused sequence is not proposed again. This holds for any geometric parameter, the shelf height is one of them.

- *Omissions*: *S*(*h*) \ *S*(*a*). Possible, but the search does not believe it. The picture is too careful there.
- *Commissions*: *S*(*a*) \ *S*(*h*). Believed, but refused. The picture is too bold there.

One wrong picture can have both.

**Proposition 15 (what each error costs).**

1. With unlimited time the plan has min{|σ| : σ ∈ *S*(*a*) ∩ *S*(*h*)} relocations. If this intersection is empty there is no plan, although *h* may allow one. So, *S*(*h*) given, the *loss of quality* depends on omissions only. It is zero exactly if *S*(*a*) contains one shortest sequence of *S*(*h*).
2. The *number of refused proposals* is the number of commissions that come before the accepted plan in the order. Without commissions nothing is refused. With them, **omissions can raise the number**: they can remove the early plan, and then more commissions come first.
3. Only omissions (*S*(*a*) ⊆ *S*(*h*)): nothing is ever refused. Nothing that happens in the run shows that a shorter plan exists, and more time does not find it.
4. Only commissions (*S*(*h*) ⊆ *S*(*a*)): no loss with unlimited time. Every error is seen, and is paid for in time.

*Proof.* The first accepted proposal is the shortest element of *S*(*a*) ∩ *S*(*h*). Taking commissions away from *S*(*a*) does not change this set, and *S*(*h*) is given, so only omissions matter. Refused proposals are elements of *S*(*a*) outside *S*(*h*). For the last part of 2 let *S*(*h*) hold σ₁ of length 1 and σ₃ of length 3, and let *c* of length 2 be a commission. With σ₁ in *S*(*a*) nothing is refused. Without it *c* is refused first. 3 and 4 are special cases. ∎

**Proposition 16 (a loss that is forced).** Take a fixed set of motions at *a*, and let κ_a be the size of the smallest closed set at the start (proposition 8) for these motions. Every plan that uses only them has at least κ_a relocations. If a plan with *K* < κ_a exists at *h*, at least κ_a − *K* relocations are lost, whatever the time. ∎

*In practice* κ_a comes from a separate look with IK starts of its own. The search samples more motions while it runs, so its own κ_a can be smaller. Tables therefore say "forced *according to the look*", and count the runs that did better than their κ_a.

**None of this is new mathematics.** It is the known difference between optimistic and pessimistic descriptions ([angelic semantics](https://aima.eecs.berkeley.edu/~russell/papers/icaps07-hla.pdf), [admissible abstractions for task and motion planning](https://arxiv.org/abs/1806.00805)), and the reason why lazy planners assume that an unchecked motion works. And 15.3 and 16 say that a part of the asymmetry between the two errors is **there by construction** as soon as a planner searches in a model and checks its proposals in the real geometry. What has to be measured is

- how often a height error of a given size makes an omission that matters. Proposition 15.1 asks for *one* surviving shortest sequence, so most errors may be harmless,
- what commissions cost when the time is limited. Proposition 15.4 promises nothing then,
- whether real runs behave like this at all.

**Where the real program differs.** Time is limited. *S*(*a*) is known from samples, so the search at the true height has omissions too. The order is not strictly "shorter first" after the first plan. A refusal is not proof that *h* does not allow the sequence, and it closes a step only for a round.

**Counterexamples to simple readings.**

- *"Too bold is free."* Sequence σ₁ of length 1 is believed for 25 cells and refused for each. The true plan has length 2. If one refusal costs 4 s, the plan comes 100 s late: after the deadline.
- *"A larger smallest set means only omissions."* At *h* object 1 blocks. At *a* objects 2 and 3 block and object 1 does not. The set at *a* is larger, and the sequence that moves only 2 and 3 is a commission. Sizes are a summary, not the inclusion of the propositions.
- *"Equal sizes are harmless."* At *h* object 1 blocks, at *a* object 2. Sizes are equal, *S*(*a*) lacks the only shortest sequence.
- *"A smaller error in the height is a smaller error in the decision."* By proposition 5 the sets are piecewise constant in *h*. An error of 1 mm across a switch can change them, an error of 10 cm inside a piece cannot. So there is no tolerance in centimetres that holds for every scene. Only an average over scenes can be measured.

**What the runs said** (added 2027-01-02, [report](../reports/p1b_resolution_v1_report.md)). 15.3 and 16 hold in the program: with too careful pictures 43 of 47 losses are forced, and no run of the matched cases had fewer relocations than the set it believed in. 15.4 does not help within 93.72 s: too bold loses 17 of 56 runs. And the sets are only a part: 20 of 32 losses with five levels happen with a common smallest set. The propositions speak of whole sequences, a smallest set is only a bound for them.
