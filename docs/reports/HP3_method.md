# HP-v3 method: search over clearance fields (M7)

Status: development, 2026-12-26. Numbers here come from old scenes and are not a test.

## 1. Formulation

**Given.** Fixed robot, scene (objects `o` with footprint radius `r_o` at start cells `s_o`), target `t` with goal cell `g`, shelf height `h` (any real number in the usable region).

**Action.** `a = (o, c)`: move object `o` from its start to cell `c`. A plan is a sequence of at most three such actions for different objects, then `(t, g)`.

**Realisation.** `x = (grasp direction and level, IK branch, carry route)`: one continuous arm motion for an action (approach, lift, carry, lower, retreat). `X_h(a)` is the set of realisations that respect joint limits, the shelf and the arm itself at height `h`. Height enters here.

**Clearance field.** In this benchmark an object is a column: the arm may not pass over it. So only the projection of the motion on the shelf plane matters. For a cell `c`,

    M_x(c) = min over the motion of  min( dist(arm shadow, c) − 5 mm,  dist(hand and carried object, c) − 6 mm ).

An object `o` standing at `c` stops `x` exactly when `M_x(c) < r_o` (5 and 6 mm are the source margins).

**Obstruction set.** `O_h(x) = {(o, c) : M_x(c) < r_o}`. An action `a` is possible in a placement `P` iff some `x ∈ X_h(a)` has `O_h(x) ∩ P = ∅`. The family `F_h(a)`, the minimal sets among `{O_h(x) ∩ P₀}` for the start placement `P₀`, says which objects must leave.

**What height does.**
- *Along one IK branch* `M_x(c; h)` changes continuously. An object becomes or stops being a blocker of that branch where `M_x(c; h) = r_o`.
- *Branches* appear and disappear at joint limits and shelf contacts.
- The hand part of `M_x` has no `h` in it. **The height acts on blocking only through the arm behind the hand, and through which realisations exist.**

**Lower bound for all heights.** Keep only the hand part, over all 16 directions. It is a relaxation of every `X_h(a)`. The fewest objects whose removal leaves the target a hand route (`planar.fewest`) is therefore a lower bound on the relocations of every plan of this grammar, at every height. "Blocked" is tested with 0.5 mm for the settled start and 2.8 mm for the grid, so that it is a proof for the source's own 3 mm sampling.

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

**Challenge.** B addresses a small share of the time and needs a new library whenever object heights change. C alone attacks failures that M6 rarely has: most lost time is spent asking, not failing. A is exposed to the objection "this is only faster collision checking". The answer must be an experiment: **M6F**, which is M6 on exactly the primitives of A (clearance maps, chains in batches, grid routes, the same free moves and IK starts). What A gains over M6F is due to the search.

**Selected: A**, with the useful core of C inside it (section 3, step 4).

## 3. Method

1. *Hand first.* Grasp directions that would need more removed neighbours than the grammar allows are dropped by the planar test, before any IK.
2. *Sets of objects.* The fields of all target realisations give `F_h(t, g)` directly. Sets are tried by size, inside a size by the number of realisations they free. Orders in which an object would be picked before its last blocker is gone are dropped.
3. *Cells.* A cell is scored by the share of target realisations, and of picks of the objects still to move, that survive an object standing there (keep options open).
4. *Lessons.* If an object has no possible move left after the cells chosen for the earlier ones, look at all its moves without those objects in the shelf. If there is none, the order is given up: no choice of cells can help. Otherwise the earlier cells are chosen again so that one of these moves survives.
5. *Way in.* A realisation is preferred if a simple free move leads to it (straight in joint space, or out of the shelf, across, and in). On low shelves about three of four IK branches cannot be reached from the ready pose in this way, because the arm would cross the roof edge. Branches that can be reached serve as IK starts for the other directions.
6. *Execution.* The proposed grasps and branches go to the unchanged executor, which checks every segment with the source functions, executes and replays. Failures return to the search as in M6.
7. *Stopping.* If the relocation count equals the lower bound, the plan is proved to have the fewest relocations. If the bound exceeds three, the scene is proved to have no plan in the grammar, at any height.

## 4. Fairness

M6F shares: clearance maps, batched chains, grid routes, the pull-out free move, IK starts (20 random per grasp at first). M7 adds: steps 1 to 5 and 7. All methods share: executor, margins, physics, replay, clock, grammar.

## 5. Limits

- The column rule makes the shadow exact here. For objects that an arm may pass over, a field needs a height axis.
- The fields are sampled every 5 mm along a motion, like the source's own check.
- Moved objects are assumed within 3 mm of the cell centre in the search. The executor sees where they really are.
