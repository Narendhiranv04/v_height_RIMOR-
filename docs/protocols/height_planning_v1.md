# Protocol `rimor-hp-v1`: plan a rearrangement at a supplied shelf height

Status: **DRAFT 1 (2026-12-24), before the method challenge.** Nothing here is frozen until section 11 records a freeze.
It extends the finished study `rimor-height-v1` on a new branch. That study's files, tables and results are not changed.

## 1. Question

Input: a scene in shelf coordinates, the target `t0`, its goal cell, a shelf-floor elevation `h` in metres, a CPU budget and a seed.
Output: the best executable rearrangement found at exactly that `h`, or a failure stage with its evidence class.

"Best" is lexicographic: (1) contact-free continuous execution from the real initial state, (2) fewest non-target relocations, (3) shortest execution time at the source speed limits.

## 2. Height and what stays fixed

- `h` is the elevation of the shelf floor above the world floor, in metres. Nominal is 0.550. Internally the shelf and its contents are translated by `(u, z) = (0, h − 0.55)` metres.
- Fixed: robot base, reference joints `q_ref`, lateral placement, stand-off, shelf headroom, scene in shelf coordinates, 32 side grasps, goal cell, all margins, no-overpass columns, planner ceiling rule (`arm_ceiling`).
- `h` is any real number in the documented operating region. No result is interpolated or carried over from a nearby height.

## 3. Actions

Grammar G3, identical for every method: the V3 rules in `vheight.hv.bank.legal`. At most 3 relocations, each non-target object at most once, distinct destination cells, never an initially occupied cell or the goal cell. Depth is a parameter (`max_moves`), 3 in all matched comparisons.

## 4. What counts as solved (rule version `hp-witness-1`)

One environment is built at `h` and settled once. In it, in order: every relocation, then the target transfer to the goal, through release and retreat.

- Every motion is planned from the arm and object state actually reached. No reset, no teleport, no object correction.
- Moves chain directly, as in the source teacher. If a move cannot be planned from where the arm is, the planner may insert a free move to `q_ref`. That move is executed and checked like the others (source tracking and displacement checks).
- Each step passes the source checks: grasp held, end cell correct, height error ≤ 10 mm, no other object leaves its cell.
- The contact audit of `p2/contact.py` over the whole execution, inserted free moves included, reports no robot–shelf, robot–other-object or handled-object contact outside the allowed pairs. This is `VERIFIED_CONTACT_FREE`. `VERIFIED_WITH_CONTACT` is recorded separately and does not count as solved.
- The plan is then replayed from scratch in a new environment from the stored joint paths, and must give the same class.

A plan gives an upper bound on relocations. A failure is `UNKNOWN` with a stage. It is never infeasibility.

## 5. Common motion layer (all methods)

Profiling on development scenes: IK takes about 7.7 of the 8–10 CPU s of one 32-grasp query, almost all on poses without a solution. Chains and collision checks cost milliseconds. So every method gets the same motion layer:

- batched damped-least-squares IK over all grasps and starts of one object at once, then the source's own pose-error and structure checks on every kept solution;
- IK solutions cached per (object, start pose, grasp) within one query. They depend only on pose and structure, and G3 picks every object from its initial pose;
- approach, lift, carry, lower, retreat and free moves from the source functions with source margins;
- all kept IK branches are tried. The source's early stop after an "out of reach" error at `q_ref` saves effort and is not a validity rule.

The speed-up is engineering, not a contribution. Because it is shared, it cannot create a difference between methods.

## 6. Proposed planner

For object `o` at its initial cell, a *primitive* is (grasp, IK branch, destination) with its joint path planned in the shelf **without other objects** at height `h`. For each primitive record

- `hits`: which object, at its present cell, comes within the margin, and at which stage (approach, lift, carry, lower, retreat);
- `forbidden`: the cells in which a parked object would block it, per stage.

Search, target first:

1. List target primitives, ordered by the number of blocking objects, then by path length.
2. For a target primitive, its blockers must be moved earlier. For each blocker choose a primitive whose destination is outside the forbidden cells of every later motion. If that primitive has blockers of its own, they are moved earlier still. Depth ≤ 3.
3. Candidates are tried by number of moves, then by total remaining conflicts. Obstruction counts only rank; they exclude nothing.
4. A candidate is executed step by step in simulation. The first try of a step uses its predicted grasp and branch, then other grasps and branches for the same move (continuous repair). If the step still fails, the search returns to the discrete level with the recorded object and stage.
5. A fixed share of the budget goes to unguided legal sequences, so that a wrong ranking cannot exclude a solution.
6. Executed prefixes are cached under (object poses, arm state, height) and restored bit for bit.

This is close to known work: reverse search over swept volumes for movable obstacles, minimum constraint removal, and conflict-driven task and motion planning. No novelty is claimed before the prior-work check.

## 7. Methods

| ID | Method | Task-level knowledge |
|---|---|---|
| M1 | Original RIMOR V3.4 sequence, retried with new motion seeds until the deadline | frozen decision |
| M2 | Existing six-plan bank, switching and retrying (order frozen on development data) | frozen decision and proposals |
| M3 | Planner of section 6 with primitives and conflicts computed at **0.55 m** | scene only, height-blind |
| M4 | Planner of section 6 with primitives and conflicts computed at **h** | scene and height |
| M5 | Unguided search over the same actions, shortest sequences first (development; included in the evaluation if it is the strongest baseline) | scene only |

All use the motion layer of section 5, the rule of section 4, true geometry at `h` in every motion check, one thread, and the same budget and stopping rule. M3's nominal table is not charged to its budget, which favours the baseline. At h = 0.55 m, M3 and M4 must produce identical searches; this is a built-in check.

## 8. Benchmark

- **Operating region.** Measured before any method runs: structure and reference-pose validity, then isolated target pick, carry and place over the grid, from 0.55 m outwards in 25 mm steps, 5 mm near changes.
- **Development scenes.** Scenes of the earlier study.
- **Evaluation scenes.** New scenes from the unchanged upstream generator with new seeds. Reject any whose cell layout occurs in the existing 3,489 scenes. RIMOR decisions come from the frozen bundle.
- **Heights.** Per scene three real-valued draws: one in the lower, middle and upper third of the operating region. A nominal copy is not needed for the primary question.
- **All-comers set.** Every valid evaluation pair.
- **Witnessed set (primary).** Pairs for which an offline source, independent of M1–M5's ranking, found a plan that passes section 4. Sources: the generator's own construction plan (parking cells and order), then unguided random legal sequences with a much larger budget. Witnesses are stored privately and never read by a method.
- **Audit.** For a random sample of unwitnessed pairs a second source is run (guided search with a large budget and other seeds). Pairs that only a method solves are reported, not added to the primary set.

## 9. Outcomes

Primary: paired difference in the contact-free continuous solve rate at the full budget on the witnessed set, M4 against the strongest baseline chosen on development data. Mechanism ablation: M4 against M3. Checkpoints 23.43, 46.86 and 93.72 CPU s.

Secondary: all-comers coverage, share solved with ≤ 0, 1, 2, 3 relocations, time to first solution, execution time, failure stage, rescues and losses, relocation cost on jointly solved pairs. Intervals: bootstrap over scene families with all heights of a scene together.

5 percentage points is a practical target, not a condition for reporting.

## 10. Sensitivity track

Same inputs without the planner's `arm_ceiling` rule (`ceiling_relaxed`), with separately generated witnesses. The physical ceiling and all other rules stay. Never mixed with the primary track.

## 11. Limits and freeze

At most four single-thread workers, 8 GB free RAM, 20 GB free disk, 24 CPU-hours in total and eight hours elapsed for pilot and evaluation. Freeze record: to be added.
