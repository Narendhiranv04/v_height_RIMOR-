# Protocol `rimor-hp-v1`: plan a rearrangement at a supplied shelf height

Status: **frozen 2026-12-24 at `f526702`** (section 11), before any method ran on an evaluation scene. Section 12 was added after the results were opened. Results: [report](../reports/height_planning_v1_report.md).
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

## 5. Common executor (all methods)

Every method is only a **stream of discrete sequences** (object, destination cell). One shared executor turns a sequence into motion at the true `h`. So a difference between methods is a difference in the sequences and their order, never in motion planning.

- Batched damped-least-squares IK over all grasps and starts of one object, cached per (object, start pose, grasp). The source's own pose-error and structure checks decide which solutions are kept.
- Cheap checks first: cached IK, approach and lift chains, carry route, carry, lower and retreat chains, free move last. All kept IK branches are tried. The source's early stop after an "out of reach" error at `q_ref` saves effort and is not a validity rule.
- Each step is planned from the simulated state actually reached. If a step fails in planning, one inserted free move to `q_ref` and a new attempt follow. If it fails in execution or makes contact, the state before the step is restored and other grasps or branches are tried, up to a fixed number.
- Executed prefixes are cached under (object poses, arm, fingers, height) and restored bit for bit. A failed step is not repeated from the same state with the same seeds.
- Every new round uses new IK and path seeds.

The speed-up is engineering, not a contribution, and M1 and M2 get it too.

## 6. Proposed planner: subset sweep at the supplied height

A second environment at the **guidance height** `h_g` is used for hypothetical questions. Objects can be placed at cell centres or removed in it. Nothing is executed there.

1. *Which objects.* For each subset of non-target objects, by size 0 to 3, ask whether the target transfer plans with that subset removed. Keep the subsets that clear it.
2. *Where and in what order.* For each kept subset, search depth first over orders and legal cells. Accept a cell if the relocation plans from the predicted arm state and the target transfer still plans with the moved objects at their new cells and the rest of the subset removed.
3. Each complete sequence goes to the executor. The next one follows if it fails.
4. Every fifth sequence comes from the unguided stream M5, so that a wrong hypothetical answer cannot exclude a solution.
5. When a pass over all kept subsets ends, a new pass starts with new cell orders and seeds.

Optional ranking, **kept only if it helps on development data**: subsets ordered by the number of target motions they free, and cells ordered by how few target and later relocation motions they block. Only conflicts at the grasp, approach, lift, lower, retreat and carry end points may count as "must move". Conflicts on the carry route and the free move only rank, because the route can go around (measured in HP-1).

Known work covers all the parts: reverse-time search among movable obstacles (Stilman et al. 2007), minimum constraint removal (Hauser 2014), recursive clearing (Krontiris and Bekris 2015) and lazy arm-path checks (Wang et al. 2022). **No method novelty is claimed.** The open question is empirical: does choosing the sequence at the actual height give more verified plans, and through which mechanism.

## 7. Methods

| ID | Sequence stream | Task-level knowledge |
|---|---|---|
| M1 | Original RIMOR V3.4 sequence, repeated with new seeds | frozen decision (direct plan if it abstained) |
| M2 | Six-plan bank of the earlier study, round robin, new seeds each round | frozen decision and proposals |
| M3 | Section 6 with `h_g = 0.55 m` | scene only, height-blind |
| M4 | Section 6 with `h_g = h` | scene and height |
| M5 | Random legal sequences, a fixed share per length | scene only, no geometry |

- M3 and M4 differ only in `h_g`. Only sequences pass from the hypothetical environment to the executor, never grasps, so M3 needs no grasp matching. Its CPU cost is charged and also logged separately; results are reported charged and with the guidance cost removed.
- At h = 0.55 m M3 and M4 must produce the same sequences. This is a built-in check.
- *Reading of M4 − M3.* It is the value of asking the discrete question at the right height, given exact motion checks. It includes grasps that appear or disappear with height, because that is how height acts.
- *Stopping.* All methods stop at a direct solution. After a solution with k moves, a method tries only shorter sequences, for up to three more passes over them (new seeds each) or until the budget is spent. Execution time breaks ties between plans found. The CLI can use the remaining time to shorten the motion (`--polish`); the evaluation does not.
- *When a solution counts.* At the CPU time at which the replay from scratch has confirmed it, not when it was first executed. The same for all methods.

**Development outcome (HP-B, 12 old scenes, 3 heights, 46.86 CPU s, partly tuning data).** Solved of 36: M1 27, M2 30, M3 33, M4 34, M4 with rankings 33, M5 18. Second run after CPU noise: M3 29, M4 32. Decisions: rankings off; M5 is not in the evaluation; the strongest baseline is **M3**, so the primary contrast M4 − M3 is also the mechanism ablation. M4 − M2 and M4 − M1 answer the practical question. One correction by the lead after this test: three passes over shorter sequences instead of one.

## 8. Benchmark

- **Operating region: 0.305 to 0.680 m**, measured before any method ran on evaluation scenes (`docs/reports/HP_A_calibration.md`). Rule: the unbroken run of tested heights around 0.55 m with a clear reference pose, valid development scenes, all 36 cells pickable for an isolated target of every tested size, and complete isolated transfers for at least 57 of 60 sampled pairs. The upper end is sharp. The lower end is soft and not monotone. No gap was found at the 25 tested heights inside; heights in between are not certified.
  - Below 0.47 m the low front step of the shelf sinks into the floor and no longer constrains the arm. This follows from translating the whole shelf, as in the earlier study (0.425 m), and it is kept. Results are also given separately for h ≥ 0.47 m and h < 0.47 m.
- **Development scenes.** Scenes of the earlier study.
- **Evaluation scenes**, three labelled strata, fixed before any of them is solved:
  - `upstream` (28 requested): new scenes from the unchanged upstream generator with new seeds, requested K 0/1/2/none = 8/6/8/6. Three-relocation requests are left out because they cost about 17 CPU min or more per scene.
  - `random` (24): a frozen generator of our own with 3–8 other objects in uniformly random cells and **no feasibility or difficulty filter**. Upstream construction checks solvability at 0.55 m; this stratum does not.
  - `heldout_k3` (8): existing K = 3 scenes of the earlier held-out tier that were never in the earlier panel, picked by hash without reading outcomes. They are unused by this planner's development but not new.
  - Any layout that occurs in the known 3,489 scenes is rejected in the first two strata. RIMOR decisions come from the frozen bundle.
- **Heights.** Per scene three real-valued draws: one in the lower, middle and upper third of the operating region. A nominal copy is not needed for the primary question.
- **All-comers set.** Every valid evaluation pair. Frozen before any solve: 60 scenes, 180 pairs, manifest SHA-256 `06544a7f9a056bf5af84ba8e9da862450b08a41326484ea4e5ec33ed71df9abe`.
- **Witnessed set (primary, as set by the assignment).** Pairs for which an offline source, independent of M1–M5's ranking, found a plan that passes section 4. Sources: the generator's own construction plan (parking cells and order), then unguided random legal sequences with a much larger budget. Witnesses are stored privately and never read by a method.
- **Audit.** For a random sample of unwitnessed pairs a second source is run (guided search with a large budget and other seeds). Pairs that only a method solves are reported, not added to the primary set.
- **Known bias.** The constructive source checks its blockers and parking cells at 0.55 m, so pairs it witnesses favour nominal knowledge, and random sequences rarely find three-move plans. The same paired difference is therefore always shown on the all-comers set, where no witness is needed: a pair no method solves adds zero.

## 9. Outcomes

Primary: paired difference in the contact-free continuous solve rate at the full budget on the witnessed set, M4 against the strongest of M1, M2, M3 and M5, chosen on development data. Mechanism ablation: M4 against M3. Checkpoints 23.43, 46.86 and 93.72 CPU s. All methods of a pair run one after another on the same pinned performance core, in an order rotated by hash, because the clock was seen to vary by a factor of 0.65 to 1.57 between runs.

Secondary: all-comers coverage, share solved with ≤ 0, 1, 2, 3 relocations, time to first solution, execution time, failure stage, rescues and losses, relocation cost on jointly solved pairs. Intervals: bootstrap over scene families with all heights of a scene together.

5 percentage points is a practical target, not a condition for reporting.

## 10. Sensitivity track

Same inputs without the planner's `arm_ceiling` rule (`ceiling_relaxed`), with separately generated witnesses. The physical ceiling and all other rules stay. Never mixed with the primary track.

## 11. Limits and freeze

At most four single-thread workers, 8 GB free RAM, 20 GB free disk, 24 CPU-hours in total and eight hours elapsed for pilot and evaluation.

**Frozen 2026-12-24, before any method ran on an evaluation scene.** The constructive witness source was already running, blind.

| Item | Frozen value |
|---|---|
| Evaluation set | 60 scenes, 180 pairs, manifest `06544a7f…` |
| Methods | M1, M2, M3, M4; rankings off; `max_moves` 3; seed 0 |
| Budget and checkpoints | 93.72 CPU s per solve; 23.43, 46.86, 93.72 |
| Order | balanced hash order of pairs; methods of a pair rotated, same pinned performance core |
| Cost basis | 139.5 CPU s per pair on 8 other development scenes, so about 7 CPU-hours (upper end of the interval 10.4) |
| Caps | methods 10.0 CPU-hours; if reached, the finished prefix of the balanced order is the sample |
| Witness sources | constructive, 60 CPU s (15 s in `random`, which has no construction and gets only the direct transfer); unguided, 120 CPU s, only where neither the constructive source nor M1 or M2 has a plan, cap 2.0 CPU-hours |
| Audit | guided search, other seed, 300 CPU s, 8 hash-drawn unwitnessed pairs |
| **Primary contrast** | M4 − M3, contact-free continuous solve rate at 93.72 CPU s, on W |
| W | pairs with a plan from the constructive or unguided source, M1 or M2. Nothing from M3 or M4 enters |
| Secondary | M4 − M2 and M4 − M1; all contrasts also on all-comers and on W_off (offline sources only); no multiplicity correction, so read them as descriptive |
| Interval | 95% bootstrap over scenes, 10,000 resamples |
| Speed | first confirmed solution on pairs both solve, M4 against M3, with and without the guidance cost |
| Splits | stratum, height third, h below or above 0.47 m, distance from 0.55 m |

How the primary contrast will be read, fixed now:

- interval above 0: height-specific sequence choice helps; "practically" only if the estimate is at least 5 points;
- interval contains 0 and lies below 5 points: no useful gain at this budget;
- interval contains 0 and 5 points: unresolved, with the sample size that would settle it;
- interval below 0: it hurts.

Expectation written down before the run: M4 and M3 tied in development (34 and 33 of 36; 21 and 23 of 24), so the first case is unlikely. M4 and M3 both beat M1 and M2 there.

**Timing parity.** On pinned performance cores the earlier study's default trials took 0.61 to 1.02 times their stored CPU time (median 0.83), with identical outcomes. The checkpoints therefore buy somewhat more work than the same seconds in the earlier study.

**Ceiling track.** Development scenes of the cost pilot only (8 scenes, 3 heights), M1, M3 and M4 without the `arm_ceiling` rule, cap 1.3 CPU-hours. It is descriptive.

## 12. Checks added after the results were opened (2026-12-24, 14:11 IST)

The primary contrast came out positive, against the written expectation, and mostly in the lower height third. Two checks were chosen after seeing this and are labelled post hoc. Both are written here before they run.

- **P1, second seed.** M3 and M4 with seed 1 on all 60 pairs of the lower third, same budget, cap 1.9 CPU-hours. The third was chosen because the effect is there; the pairs inside it are not selected. Question: does the difference survive new planner randomness? The scenes are the same, so this is not a new sample.
- **P2, longer budget.** M3 with seed 0 and 300 CPU s on every lower-third pair that M4 solved and M3 did not, cap 1.1 CPU-hours. Question: is the difference one of speed at this budget or does M3 stay without a plan? These pairs are selected on M3's failure, so some recovery is expected from selection alone.

Neither replaces the frozen result.
