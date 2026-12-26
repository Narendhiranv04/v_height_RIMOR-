# HP-v3 method: search over clearance fields (M7)

Status: 2026-12-26, code `79927a3`. Numbers here come from old scenes and are not a test. The test is in the v3 report.

## 1. Formulation

**Given.** Fixed robot, scene (objects `o` with footprint radius `r_o` at start cells `s_o`), target `t` with goal cell `g`, shelf height `h` (any real number in the usable region).

**Action.** `a = (o, c)`: move object `o` from its start to cell `c`. A plan is a sequence of at most three such actions for different objects, then `(t, g)`.

**Realisation.** `x = (grasp direction and level, IK branch, carry route)`: one continuous arm motion for an action (approach, lift, carry, lower, retreat). `X_h(a)` is the set of realisations that respect joint limits, the shelf and the arm itself at height `h`. Height enters here.

**Clearance field.** In this benchmark an object is a column: the arm may not pass over it. So only the projection of the motion on the shelf plane matters. For a cell `c`,

    M_x(c) = min over the motion of  min( dist(arm shadow, c) − 5 mm,  dist(hand and carried object, c) − 6 mm ).

An object `o` standing at `c` stops `x` exactly when `M_x(c) < r_o` (5 and 6 mm are the source margins).

**Obstruction set.** `O_h(x) = {(o, c) : M_x(c) < r_o}`. An action `a` is possible in a placement `P` iff some `x ∈ X_h(a)` has `O_h(x) ∩ P = ∅`. The family `F_h(a)`, the inclusion-minimal sets among `{O_h(x) ∩ P₀}` for the start placement `P₀`, says which objects must leave.

**What height does.**
- *Along one arm posture* (a grasp with an IK solution followed continuously in `h`) `M_x(c; h)` changes continuously. An object becomes or stops being a blocker where `M_x(c; h) = r_o`.
- *Postures* begin and cease to work where the arm meets the shelf board, itself, the cabinet or a joint limit.
- The hand part of `M_x` has no `h` in it. The height can act on blocking only through the arm behind the hand and through which postures exist.

**Which of the two matters: the second.** I first expected smooth margins with critical heights and planned to store `M_x(c; h)` over `h`. The measurement (24 old scenes, one height per cm, 0.15 to 0.68 m, straight transfer of the target) says otherwise:

- Along one posture, the margin of an object changes by a median of 0.004 mm per cm of height (90%: below 0.41 mm, 99%: below 3.0 mm).
- Of 20 changes of the smallest set size, 19 come from a posture that begins or ceases to work. One comes from a margin that crosses a radius.
- 15 of the 18 increases (going up) are due to the shelf board. In 22 of 24 scenes the smallest size never falls as the shelf goes up.

So a better model is a **switch**, not a smooth field:

    F_h(a) = minimal sets of { O(y) : y a posture of a, h ∈ H(y) },     O(y) almost independent of h,

where `H(y)` is the set of heights at which posture `y` works (median length 19 cm). The smallest set can only change at an end of some `H(y)`, apart from the rare crossings. This is an empirical statement about found postures of this robot and shelf, not a theorem.

**Lower bound for all heights.** Keep only the hand part, over all 16 directions. It is a relaxation of every `X_h(a)`. The fewest objects whose removal leaves the target a hand route (`planar.fewest`) is therefore a lower bound on the relocations of every plan of this grammar, at every height. "Blocked" is tested with 0.5 mm for the settled start and 2.8 mm for the grid. The source samples a route every 3 to 4.5 mm, and the bound covers this as long as the objects stand within 0.3 mm of their cell centres. **Conditions of the proof:** this grammar (the target moves once), a level hand in 16 directions, objects as columns.

**Evidence levels.** *Proved*: only the lower bound. *Not found*: everything else that fails (sampled IK, finite routes, limited search). *Verified*: executed without contact and replayed.

## 2. Three directions

| | A. Search over clearance fields | B. Motion atlas over height | C. Conflict learning on motion queries |
|---|---|---|---|
| Formulation | Compute `M_x` lazily. Choose objects, order and cells as a constraint problem on these numbers | Precompute `X_h` for all cells and directions on a height grid. Continue branches to the query height | Keep M6. Turn each failed query into a nogood over (object, cell) pairs and solve again |
| Physical meaning | "What does this motion leave free?" | "Which arm postures exist at this height?" | "Which objects caused this failure?" |
| Cost | one field ≈ 100 poses ≈ 10 ms, answers all 36 cells and all objects | cells × directions × levels × branches × cells of departure; a new library per object height | one motion query per (object, cell) candidate, as today |
| Storage | per query only | large, per height step | per query only |
| Expected gain | most of the guidance time (3.8 of 7.9 s in M6), and an exhaustive cell choice | IK time only (≈0.3 s per object) | fewer repeated failures; M6 rarely fails twice |
| Closest work | REAP (stored motions with colliding cells), CIRS/LRS, dynamic roadmaps, minimum constraint removal | REAP libraries, RM4D, OpenRAVE | IDTMP, Srivastava et al., logic-based Benders |
| Simplest rival | M6 with the same fast primitives | a larger IK cache | M6 repair |
| Cheapest test that kills it | search on fields not better than M6 on the same primitives | IK is a small share of the time | count failures that a nogood would have avoided |

**Challenge.** B addresses a small share of the time and needs a new library whenever object heights change. C alone attacks failures that M6 rarely has: most lost time is spent asking, not failing. A is exposed to the objection "this is only faster collision checking". The answer must be an experiment: **M6F**, which is M6 on exactly the primitives of A (clearance maps, chains in batches, grid routes, the same free moves and IK starts). *Corrected after the review: not exactly the same, see section 4.*

**Selected: A**, with the useful core of C inside it (section 3, step 4).

## 3. Method

**One idea: a free lower bound for each motion, so that few motions are computed.** The hand part of the shadow needs no IK and has no height in it. For a realisation `x` it gives a set `B(x) ⊆ O_h(x)`. Therefore `|B(x)| ≤ |O_h(x)|`.

1. *Sets of objects, best first.* For `k = 0, 1, 2, …`: IK and the arm chain are computed only for realisations with `|B(x)| ≤ k`. First the approach, then the whole motion, each time only while the bound stays at most `k`. When size `k` is done, every sampled straight carry with `|O_h(x)| ≤ k` has been found. Sets of `k` objects that contain some `O_h(x)` are then tried, in the order of how many realisations they free. Slow IK branches (near a joint limit) are asked before going to `k + 1`.
2. *Orders.* An order in which an object would be picked before its last blocker is gone is dropped.
3. *Cells.* A cell is scored by the share of target realisations, and of picks of the objects still to move, that survive an object there. One margin array of 36 numbers per motion answers all cells.
4. *Lessons.* If an object has no move left after the cells chosen for earlier ones, look at all its moves without those objects. If there is none, the order is given up: no choice of cells can help. Otherwise the earlier cells are chosen again so that one of these moves survives.
5. *Way in.* A realisation is preferred if a simple free move leads to it.
6. *Execution.* The proposed grasps and postures go to the unchanged executor. It checks every segment with the source functions, executes and replays. Failures return to the search as in M6.
7. *Stopping.* If the relocation count equals the lower bound for all heights, the plan is proved to have the fewest relocations. If the bound exceeds the grammar, the scene is proved to have no plan in it, at any height.

**What stays.** On new scenes ranking (in 3), lessons (4) and the way in (5) did not help; the way in cost about 7%. The recommended method is **M7X**: steps 1, 2, 3 (with ranking, which is free), 6 and 7. That is the method to describe in a paper.

**Known weakness.** Before a larger set is tried, slow postures near a joint limit are asked for the target only, not for the objects in its way. In three of four regressions that I traced, a move of an object existed only with such a posture. This is the first thing to repair. It was left as it is, because the new scenes were open by then.

**Cost.** `n` objects, `G = 32` grasps, up to `b` IK solutions per grasp, one motion of about 100 poses, about 10 ms.
- *Sets:* M6 asks one question per subset, up to `Σ_{i≤k} C(n, i)` questions. M7 computes at most `G·b` straight motions for the target whatever `n` and `k` are, and then only compares sets. This is why the advantage should grow with the number of moves. Subsets that only a detour can free are still asked one by one.
- *Cells:* M6 asks one query per (object, cell, occupancy). M7 computes a motion once per (object, posture, cell) and reuses it for every occupancy.
- *It does not mean less IK.* M7X does more IK than the baseline (table `work_counts`) and saves object checks and repeated questions.
- *Preprocessing and storage:* none. A field is 36 numbers and lives for one solve.

## 4. Fairness

**M6G** is the fair opponent of M7X: M6F without free moves in the guidance, the same omission that turns M7 into M7E. It was added after the main tracks were open, when work counts showed that M6F was not the strongest baseline.

M6F and M6G share: clearance maps, batched chains for approach and lift, grid routes, the pull-out free move, IK starts (20 random per grasp at first).

**Not shared**, found by the [review](HP3_R_review.md):
- Carry, lower and retreat run in batches in M7 and one by one in M6F and M6G. In the reviewer's sample, one-by-one chains were 27% of M6G's guidance time, at most about 40% of the gap in guidance. **So a part of the gain is software.**
- M7 postpones slow chains. Given to M6G, this made it slower (7 pairs: 236 against 156 s).
- M7 hands its grasp and posture to the executor.
- M6's limits of 12 cells and 60 questions were set for three moves and not tuned again for five.

M7 adds: steps 1 to 5. Step 7 is in M7 only and affects when the search stops, not the time to the first plan. All methods share: executor, margins, physics, replay, clock, grammar.

## 5. Limits

- The column rule makes the shadow exact here. For objects that an arm may pass over, a field needs a height axis.
- The fields are sampled every 5 mm along a motion, like the source's own check.
- Moved objects are assumed within 3 mm of the cell centre in the search. The executor sees where they really are.
