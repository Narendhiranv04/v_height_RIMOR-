# HP-1: challenge to the `rimor-hp-v1` draft

Date: 2026-12-24. Input: protocol DRAFT 1. Status words: **measured** (small probes on old development scenes, about 8 CPU min in total), **derived** (from the source rules or arithmetic), **guess**.

## Verdict

1. **Do not build the full primitive table of section 6 first.** A much simpler planner, *subset sweep* (section 3), should be built first. It may tie the proposal, because the scenes are small: 15 object subsets of size ≤ 3 in the median relocation scene, 130 in the largest.
2. **M4 against M3 does not measure "height-aware guidance".** Height changes which grasps survive, and M3 gets that information from the shared exact IK at `h`. Which objects block a surviving grasp hardly changes.
3. **Use the all-comers set as primary.** The witnessed set is biased toward plans that already worked at 0.55 m, and it is not needed for a paired difference.
4. **No method novelty.** At most an empirical result about height, in this planner and shelf.

## 1. Prior work

| Work (what I read) | What it already covers |
|---|---|
| Stilman et al. 2007 [1] (abstract) | Reverse-time search. Sampled future robot actions constrain where objects may be put earlier. This is the core of section 6, steps 1–2 |
| Hauser 2014 [2] (abstract) | Fewest constraints to remove so that a path exists. NP-hard. Uses include rearranging movable obstacles |
| Srivastava et al. 2014 [3] (relevant sections) | Plan with all movable objects removed, collect the collisions of that path, return them as "b2 obstructs" facts. This is our `hits`, stage by stage |
| Lagriffoul & Andres 2016 [4] (introduction, related work) | Culprit detection: geometric failures explain and prune the symbolic search |
| Krontiris & Bekris 2015 [5] (method section) | Backtracking search with minimum-constraint-removal paths. The first blocking object is cleared recursively off the path (`CLEAR`). Close to steps 2–4 |
| Wang et al. 2022a [6], 2022b [7] (abstract, parts of the method) | Shelf rearrangement, each object moved at most once, search pruned by robot–object constraints. [7] uses constraints at the grasps first and checks arm paths only for promising plans |
| Nam et al. 2020 [8] (parts); Cheong et al. 2020 [9] (abstract) | Target retrieval with a fixed base: which objects to move, replanning after motion failure [8]; where to put them inside the shelf [9] |
| Tuncer et al. 2025 [10], Thomas et al. 2026 [11] (abstract, parts) | Recent: relocate only critical obstacles with lazy evaluation; fast heuristics for minimum constraint removal, including a manipulation case |
| Leven & Hutchinson 2002 [12] (parts) | Roadmap built without obstacles, plus a map from workspace cells to blocked nodes and arcs. This is our `forbidden` table |
| Coleman et al. 2014 [13] (abstract); Chamzas et al. 2020 [14] (abstract, introduction) | Stored paths retrieved and repaired. [14] varies the base pose by ±10 cm and ±90° between problems. Close to reusing nominal plans at another pose |

**What could be new.** Not the search, the conflict table, the lazy checks or the reuse. Three targeted searches found no paper that varies shelf height and measures the effect on *verified* relocation plans. That is an empirical gap, and an absence in three searches is weak evidence.

**Strongest transferable baseline:** the recursive clearing search of [5], with the lazy checking order of [7]. The source teacher already does something similar: breadth-first search over relocated subsets with fixed parking cells. Section 3 is its simplest form here.

## 2. Counterexamples

### Planner: a "hit" on the empty-shelf path is not a blocker

Without other objects the carry route is a straight line. With them, the source plans a route around. Section 6, step 2 says that blockers "must be moved earlier", which is false for the carry and for the free move.

- **Measured.** Development scene D1 (6 objects, 3 relocations in the original plan) at 0.425 m. One object was tried with 26 legal cells. 25 were plannable, and 9 of those needed a detour because an object stood on the straight line. The table would report a blocker for each of the 9.
- **Measured.** In D2 at 0.55 m, three target primitives had one named object on the straight path. Lift, carry and lower could be planned with that object in place in all three.
- **Consequence (derived).** One false blocker in a scene that needs three moves makes four. The guided search then drops the candidate at depth 3, and only the unguided share can find it.
- **Fix.** Split hits into *hard* (grasp, approach, lift, lower, retreat, footprint at start and goal) and *soft* (carry, free move). Only hard hits create a "must move". Soft hits only rank. Even hard hits hold for one grasp and branch only.

Two further problems:
- **The table is too expensive for M4 (estimate).** The object above has 38 valid pick halves and 29 legal cells, so 1,102 place halves. At 13 ms per chain (measured) and up to three or four chains each, that is up to about 45 CPU s for one object. The budget is 93.72 s for all of them.
- **IK is not the only bottleneck.** With IK already cached, the source query order took 149 CPU s for those 26 cells, about 5.4 s per success. Running cheap checks first, with one cached free move per grasp and branch, took 35 s for all 29 cells. Of that, 23 s was the 2-D carry RRT. So section 5's "chains and collision checks cost milliseconds" is true but misses the path searches. If the shared layer keeps the source order, it will hide any difference between methods.

### Evaluation: M4 − M3 cannot mean what we want

**Measured** on nine development scenes (seven with one relocation, two with three), target primitives on the straight carry, over 32 grasps:

| | 0.425 m | 0.675 m |
|---|---|---|
| Grasps valid at 0.55 m | 100 | 100 |
| Grasps valid at `h` | 27 | 53 |
| Valid at both | 20 | 47 |
| Of these, same blocking set | 18 | 47 |

- Height acts mostly through grasp survival. M3 learns that from exact IK at `h` as soon as it touches an object. **The contrast is therefore mainly about saved IK calls**, and batched IK makes those cheap.
- **One real exception, in favour of M4.** In D3 (7 objects) at 0.425 m, two grasps that are not valid at 0.55 m need one object moved. The best nominal grasp needs three. If M3 only lists nominal grasps it misses them; if it lists all grasps, it is no longer height-blind. The draft does not say which.
- M3's stored IK branch has no defined counterpart at `h`.
- M3's table is free and M4's is charged. The draft calls this "favours the baseline". With a table that can use half the budget, a null result could not be interpreted.
- In two of the nine scenes no target grasp survived the straight carry at 0.425 m, *even without other objects*. No choice of relocations helps such a primitive. This is a sampler result (`UNKNOWN`), but it limits what any task-level method can gain.

**Witness bias (derived).** The generator checks its blockers and parking cells at nominal height. Pairs witnessed by that plan at `h` are the ones where nominal knowledge transfers, which pulls M4 − M3 toward zero. The second source, random legal sequences, rarely finds three-move plans: with 5 movable objects and 26 free cells there are 936,000 ordered three-move sequences. Hard low-shelf pairs would be missing. Conditioning is also unnecessary: a pair that no method solves adds zero to a paired difference.

**Precision (derived).** In the earlier study, comparing two policies on 96 scenes and three heights gave a half-width of about 3.4 pp. Scaled by the number of scenes, 60 scenes give about 4.3 pp and 20 give about 7.5 pp. Five methods at full budget cost up to 469 CPU s per pair, so 24 CPU h covers at most 184 pairs, about 61 scenes, with nothing left for witnesses, replay or development. A 5 pp effect is at the edge of what can be resolved.

## 3. Simplest baseline that may tie or win: subset sweep (B1)

Same grammar G3, motion layer, execution, audit, budget and seeds. Everything is computed at `h`. No table, no forbidden-cell map.

1. **Which objects.** For each subset `S` of non-target objects, by size 0 to 3, remove `S` from the *planning* scene and query the target from `q_ref`. Keep the subsets that clear it. Order within a size: object ID.
2. **Where and in what order.** For each kept subset, by size, go depth first over its orders. For each object take legal cells in a seeded random order. Accept the first cell where (a) the relocation plans from the predicted arm state and (b) the target query still succeeds with the objects moved so far at their new cells and the rest of `S` removed.
3. **Execute** the complete candidate under section 4. If a step fails, try its other grasps, then the next cell, then the next order or subset.
4. If an object of `S` cannot be picked, continue with the supersets of `S`. When all subsets are used up, restart with a new cell order until the deadline.
5. **Checking order in every query:** cached IK, straight chains, carry route, free move last.

Why it may be enough: in 30 of 96 relocation scenes of the earlier main tier the original plan moves *every* non-target object, and in 29 more all but one. "Which objects" is nearly given, so conflict ranking has little to rank. A target query in a hypothetical state took 10–20 ms with IK cached (**measured** in D1 at 0.425 m, where all such queries failed; a success also pays for the path searches). Executing one relocation took 0.5 CPU s without the contact audit.

Where the proposal should win (**guess**): scenes with many objects, or parking cells that block a later move. If so, the useful part is the `forbidden` check for parking, not blocker ranking.

## 4. Cheapest distinguishing test

**Inputs.** 12 old development scenes, four each with 1, 2 and 3 relocations, preferring scenes with at least two spare objects. Heights 0.425 and 0.675 m: 24 pairs. None of them enters the evaluation.

| Step | Measurement | Cost |
|---|---|---|
| A. Conflict tables, no execution | At 0.55 m and `h`: grasps valid at both, equal hard-hit sets, same best blocking set, smallest set size | about 6 CPU min (10 s per scene and height) |
| B. B1 and M5 at 46.86 s | Solved, relocations, first-solution CPU, and for each failure: no surviving target grasp, or an object conflict | at most 38 CPU min |
| C. M4 with lazy primitives, only if B passes | Same | at most 19 CPU min |

**Decision rule.**
- A: if the best blocking set, after dropping grasps lost at `h`, is the same in at least 90% of pairs, M4 − M3 is a diagnostic and not a main contrast. (Probe so far: 13 of the 16 pairs that have any valid grasp at `h`.)
- B: if at most 2 of 24 pairs fail B1 with an object conflict as the last cause, stop. B1 is the planner; there is no room for M4.
- C: keep M4 only if it solves at least 2 more pairs net than B1, or halves the median first-solution CPU on jointly solved pairs.

These are engineering decisions. 24 pairs cannot show or exclude a 5 pp effect.

## 5. Recommended changes, ranked

1. **Add B1 as a method, build it before M4, and make M4 beat it.** Reason: small scenes. M5 as drafted is a weak opponent, because it guesses objects and cells blindly.
2. **Make all-comers the primary set** and keep witnesses for description. Reason: removes the witness bias and saves CPU for more scenes. Report separately the pairs where the target alone has no plan at `h`.
3. **Replace the ablation.** Main contrast: the chosen planner against M1 and M2. Mechanism: the same planner with guidance on and off, both at `h`. If M3 stays, define its grasp list and branch matching, and report results with both tables charged and both free.
4. **Hard and soft hits** as in section 2. Reason: a measured false-blocker case.
5. **Fix the shared layer's checking order** and cache pick halves, free moves and carry routes by (arm state, object placements, grasp, branch). Reason: 149 s against 35 s on one object. State that this gain goes to M1 and M2 too.
6. **Compute primitives lazily.** Reason: the full table may not fit in the budget.
7. **Set the sample size before the freeze:** fewer methods, more scenes. Suggest M1, M2, B1 and at most one more. Oversample scenes with spare objects as a separate stratum, since they are the only ones where object choice matters.
8. **Weaken "best".** Relocation count is the best found within a budget. Say so in section 1, and fix one stopping rule: stop at a zero-move solution, otherwise use the full budget.

**On the lead's prior.** I agree that broad search with shared, faster motion should beat the original sequence at low shelves (guess, not tested). I also agree that guidance computed at `h` mainly affects time. I would go further: with two or three spare objects, guidance itself may not matter. D3 is the evidence against me, and step A tests it.

## Limits of this review

- The probes used the first scenes of the old panel, so seven of nine have two or three objects. Dense scenes are represented by two cases.
- D2 is a tenth scene, probed at 0.55 m only.
- Primitives used the straight carry only. A grasp counted as lost may work with a detour.
- The timing comparison is one object in one scene. The slower run stopped at its CPU cap after 26 of 29 cells.
- Neither B1 nor M4 was run. Which one wins is open.

## References

1. Stilman, Schamburek, Kuffner, Asfour. Manipulation Planning Among Movable Obstacles. ICRA 2007. [doi:10.1109/ROBOT.2007.363986](https://doi.org/10.1109/ROBOT.2007.363986); abstract read at [hdl:1853/36482](http://hdl.handle.net/1853/36482).
2. Hauser. The minimum constraint removal problem with three robotics applications. IJRR 33(1), 2014. [doi:10.1177/0278364913507795](https://doi.org/10.1177/0278364913507795); abstract read in the OpenAlex record.
3. Srivastava, Fang, Riano, Chitnis, Russell, Abbeel. Combined Task and Motion Planning Through an Extensible Planner-Independent Interface Layer. ICRA 2014. [PDF](https://aima.eecs.berkeley.edu/~russell/papers/icra14-planrob.pdf).
4. Lagriffoul, Andres. Combining task and motion planning: A culprit detection problem. IJRR 35(8), 2016. [doi:10.1177/0278364915619022](https://doi.org/10.1177/0278364915619022); [postprint](https://publishup.uni-potsdam.de/files/40512/pmnr422.online.pdf).
5. Krontiris, Bekris. Dealing with Difficult Instances of Object Rearrangement. RSS 2015. [PDF](http://www.roboticsproceedings.org/rss11/p45.pdf).
6. Wang, Miao, Bekris. Efficient and High-quality Prehensile Rearrangement in Cluttered and Confined Spaces. ICRA 2022. [arXiv:2110.02814](https://arxiv.org/abs/2110.02814).
7. Wang, Gao, Yu, Bekris. Lazy Rearrangement Planning in Confined Spaces. ICAPS 2022. [arXiv:2203.10379](https://arxiv.org/abs/2203.10379).
8. Nam, Lee, Cheong, Cho, Kim. Fast and resilient manipulation planning for target retrieval in clutter. 2020. [arXiv:2003.11420](https://arxiv.org/abs/2003.11420).
9. Cheong, Cho, Lee, Kim, Nam. Where to relocate? 2020. [arXiv:2003.10863](https://arxiv.org/abs/2003.10863).
10. Tuncer, Toussaint, Oguz. MO-SeGMan. 2025. [arXiv:2511.01476](https://arxiv.org/abs/2511.01476).
11. Thomas, Mastrogiovanni, Baglietto. Graph-Based Heuristics for Minimum Constraint Removal in Cluttered Robot Motion Planning. 2026. [arXiv:2610.12609](https://arxiv.org/abs/2610.12609).
12. Leven, Hutchinson. A Framework for Real-time Path Planning in Changing Environments. IJRR 21, 2002. [doi:10.1177/0278364902021012001](https://doi.org/10.1177/0278364902021012001); [PDF](https://faculty.cc.gatech.edu/~seth/ResPages/pdfs/LevHut02a.pdf).
13. Coleman, Sucan, Moll, Okada, Correll. Experience-Based Planning with Sparse Roadmap Spanners. 2014. [arXiv:1410.1950](https://arxiv.org/abs/1410.1950).
14. Chamzas, Kingston, Quintero-Peña, Shrivastava, Kavraki. Learning Sampling Distributions Using Local 3D Workspace Decompositions for Motion Planning in High Dimensions. 2020. [arXiv:2010.15335](https://arxiv.org/abs/2010.15335).
