# Variable-height RIMOR: pose-conditioned rearrangement planning
**Research plan v1.0 — 18 December 2026**  
**Status:** proposed research; no new experiments, results, or novelty claims are implied by this document.  
**Execution authority:** [AGENTS.md](AGENTS.md) · [T3 Code launch prompt](instruction_prompt.md)

## 1. Purpose and boundaries

Study how the **relative robot-to-shelf placement** changes the feasible rearrangement plans for retrieving a specified object from a confined shelf. The workspace, objects, grasps, and allowed operations should initially be those of the existing 3D RIMOR setting; preserve its task semantics where possible.

Two external parameters are varied between trials:

- `u`: lateral displacement of the robot along the front opening of the shelf.
- `h`: vertical displacement of the shelf support surface relative to the robot base, with the entire shelf (including its roof) translated rigidly.

The robot faces the opening with fixed orientation and fixed stand-off distance. Its base remains fixed throughout one task. The target, object dimensions, horizontal placements in shelf coordinates, shelf depth/width/internal headroom, and manipulation rules do not change within a paired scene sweep. No experimental manipulation of object heights or shelf headroom. In the initial synthetic controlled cohort, use one fixed, supported object geometry; retain each object's original geometry in matched legacy scenes and never perturb its height. If existing roots differ, report that explicitly; never confuse it with the independent variable.

A given initial joint configuration is supplied; initially use the existing nominal start exactly where valid. Alternative joint starts and their connectivity are a separate optional diagnostic, not a co-varying factor. Do not confuse joint configuration with relative base placement.

The task is **not** mobile manipulation during execution, multi-target retrieval, stacking, variable object height, variable ceiling clearance, or shelf arrangement optimization. Assume known geometry and prehensile rigid-body kinematic planning. Hardware execution, dynamics and training are out of scope for the initial feasibility study.

### 1.1 Why investigate this?

An identical shelf-frame scene can admit different IK solutions, feasible grasps, link clearances, relocation destinations, carried-object paths, or target retrieval paths at different robot placements. A geometric plan that is valid at one placement may fail at another. Even the number of required relocations might change; **whether that occurs often enough to matter is a hypothesis, not a fact**.

We are not seeking a new model simply to accommodate two extra input values. The goal is to understand and exploit shared geometric structure across poses, and use RIMOR's existing components only where they remain helpful.

### 1.2 Research questions and falsifiable hypotheses

| ID | Question / hypothesis | Evidence that would weaken it |
|---|---|---|
| H1 | With fixed object layout, pose changes alter physically realizable retrieval and/or relocation feasibility beyond simple empty-shelf reachability. | Changes mostly arise from invalid starts, unreachable targets in an empty shelf, numerical timeouts, or meaningless pose extremes. |
| H2 | Nearby placements share reusable motion information and candidate plan structure. | Feasible action/plan overlap is no better than distant placements; useful reuse requires almost the same work as fresh planning. |
| H3 | RIMOR's fixed-pose proposals or ranking can be retained in part, but geometry-conditioned checks can distinguish cases its unchanged observation cannot. | Existing inference and independent planning are already reliable and efficient, or the destination proposals are poor across poses. |
| H4 (later) | A parameterized geometric representation reduces amortized query work while preserving verified execution and coverage versus strong independent and cached baselines. | Preprocessing, memory, IK attachment, false negatives, or validation cost erase the speed advantage. |

The actual problem can be written as: for scene $S_0$, target $t$, valid start $q_0$, and pose parameter $p=(u,h)$, find a robot-executable plan $\pi$ minimizing the number of non-target relocations (ties may be broken by joint travel), or return a documented no-solution/unknown result. The bound on the task horizon is distinct from any X/Y chunk length.

A second, offline question is the feasible pose domain of a discrete plan:
$$
\mathcal P_\pi(S_0,q_0)=\{p\in\mathcal P:\exists\ \text{compatible grasp and motion witnesses executing }\pi\text{ from }(S_0,q_0,p)\}.
$$
This is not a plan that changes the base during execution. Pose-domain estimation is useful for repeated queries, choosing a fixed pose before a task, or understanding where plans generalize; a single isolated query may not justify offline preprocessing.

## 2. First-principles geometric formulation

### 2.1 Frames and transformation convention

Use metres and radians. Define the right-handed shelf frame: +x along its open edge, +y into the shelf, +z up. Record the nominal shelf-to-base transform, base rotation, stand-off, nominal support height, ceiling and complete geometry in a versioned configuration. The rough dimension discussed informally is not a simulator specification; measure the actual fixed dimensions from source.

In a canonical shelf frame, set $p=(u,h)$ to offsets from nominal. Positive $u$ moves the base to the right; positive $h$ raises the shelf support relative to the base. Thus the change in base translation in the shelf frame is
$$
d(p)=u\mathbf e_x-h\mathbf e_z.
$$
At fixed base orientation, ${}^{S}T_B(p)=\operatorname{Trans}(d(p))\,{}^{S}T_B(0)$. Equivalently, in a fixed robot frame apply the inverse relative transform to the shelf, all its rigidly attached geometry, associated virtual constraints, objects, and shelf-relative goal poses. Compute that inverse using the actual base rotation; do not assume world axes coincide with robot axes.

The following two views are schematic, not to scale:

```text
TOP VIEW (shelf frame)                  SIDE VIEW (relative height)
             +y / into shelf                       +z
     +-----------------------+                       ^
     |  A        T        B  |             roof  +---------+
     |       C       D       |                   | A  T  B |
     +--- OPEN FRONT --------+          support  +---------+
        b_-     b_0     b_+                           ^
          <------- u ------->                         | h
             fixed base                          [ robot ]
```

Keep external world geometry (e.g. the floor) consistent with the chosen physical interpretation and check it separately. Do not silently translate obstacles that are not rigidly attached to the shelf. The nominal start must still satisfy limits and collision margins; invalid starts are their own result class. If the existing retrieval goal is not shelf-relative, retain the original goal definition and explicitly document how its transform is handled.

### 2.2 What changes in configuration space?

For a 7-DOF arm,
$$
\mathcal C_{\rm free}(S,p)=\{q\in\mathcal C_{\rm joints}:\text{robot, shelf, and placed-object collision constraints hold at }(S,p)\}.
$$
Joint limits, base-frame FK and self-collision do not depend on a pure base translation. Environment collision sets and grasp IK do. A grasp at cell $c$ with grasp transform ${}^{S}T_{g,c}$ requires
$$
FK(q_g) = ({}^{S}T_B(p))^{-1}\,{}^{S}T_{g,c}.
$$
The solutions must satisfy contact, approach/retreat and collision constraints; a successful IK solve is not a successful relocation or target retrieval.

A possible analytic primitive: for a fixed joint-space edge $e$, let $W_e$ be the swept robot geometry at nominal base placement, including the gripper state and attached payload if appropriate. With obstacle geometry $O_c$ in shelf coordinates,
$$
(W_e+d(p))\cap O_c\ne\varnothing
\quad\Longleftrightarrow\quad
d(p)\in O_c\oplus(-W_e).
$$
Here $\oplus$ is Minkowski addition; the expression is valid for translation of the entire swept body with a fixed orientation of the base and unchanged mode geometry. Intersect the forbidden translation region with the two-dimensional parameter plane (and its allowed range). This is a representation of collision constraints for a **specific path**, not an analytic solution of the seven-dimensional robot C-space. Exact swept geometry can be costly. Use conservative or lazy approximations only with explicit error/validation semantics.

For a reusable roadmap with fixed joint nodes and edges, a possible discrete representation is:

- $B_{\mathrm{static}}(e,p)$: collision with robot self/static environment at the sampled placement.
- $M(e,p)$: mask of object cells (and, if needed, fixed geometry classes) colliding with that edge in its empty-hand or carry mode.
- $\mathrm{valid}(e,S,p)$: endpoints valid, static constraints satisfied, and no occupied obstacle intersects the edge's collision mask. Only the manipulated object is excluded from its former stationary cell during an appropriate grasp/transfer phase; include its attached geometry.

Reusing joint samples or swept volumes across placements is possible. **Reusing a whole trajectory as a pick/place action is not automatic**: a collision-free path at the new placement need not meet its translated grasp or placement endpoint. Recompute/attach pose-specific IK ports, and validate actual approach, pick, transfer, release, retreat, and final target extraction. Carry geometry depends on grasp and gripper mode. Approximate masks can conservatively reject feasible actions, and finite sample gaps may falsely disconnect a graph. Account for both; do not certify infeasibility from a missing path.

### 2.3 Plan composition is arrangement-dependent

Each action is `(object_id, source_cell, destination_cell)` with a declared grasp/motion witness. Carry the achieved terminal joint configuration (or a justified roadmap component representation) and updated occupancy into the next action. If RIMOR's exact benchmark requires resets to a reference pose, model those connectors explicitly and maintain that protocol in direct comparisons. Analyze no-reset only as a separately labeled diagnostic.

A single discrete plan can have multiple compatible motion-witness chains at a given placement. For a fixed chain, collision and endpoint constraints must hold across every segment in its own arrangement; plan feasibility is the union over admissible chains, not the product of independently tested actions. Do not intersect action-feasibility regions that ignore incompatible handoffs or treat collision-only edge annotations as full task feasibility.

```mermaid
flowchart LR
    A["Fixed shelf-frame scene S0, target, q0"] --> Q["Query at fixed p = (u,h)"]
    P["Lateral and vertical offsets"] --> Q
    Q --> I["Pose-specific grasp IK and static checks"]
    Q --> R["Shared roadmap / swept-geometry candidate"]
    I --> V["Current arrangement + empty-hand and carry validation"]
    R --> V
    V --> T["Search: update arrangement and terminal q"]
    T -->|next relocation| V
    T -->|retrieval possible| Y["Complete target extraction and replay validate"]
    T -->|budget exhausted| U["Unknown / unresolved"]
    Y --> D["Verified plan, motion witnesses, K, pose"]
```

This diagram is a **hypothesis for a later algorithm**, not authorization to implement it now. A simple independent per-pose planner is the baseline, not the contribution.

## 3. Upstream sources and prior art (read before writing code)

Use read-only checkouts/worktrees of [latent-causal-tamp](https://github.com/Narendhiranv04/latent-causal-tamp). The [cspace-connectivity index](https://github.com/Narendhiranv04/latent-causal-tamp/blob/cspace-connectivity/CSPACE_INDEX.md), [feasibility report](https://github.com/Narendhiranv04/latent-causal-tamp/blob/cspace-connectivity/cspace_connectivity/reports/FEASIBILITY_REPORT.md), accompanying literature review and [xArm7 roadmap code](https://github.com/Narendhiranv04/latent-causal-tamp/blob/cspace-connectivity/cspace_connectivity/xarm/crg3d.py) are the starting evidence. Check the actual RIMOR execution branch (the user previously identified `approach-d-v1`) and the gallery [cspace-gallery](https://narendhiranv04.github.io/latent-causal-tamp/) for the scene representation. Resolve actual simulator/data/model locations rather than assuming they are all in Git: some older scripts refer to external local datasets. Pin the commits used. Never edit upstream checkouts or copy private checkpoints, manifests, submitted manuscripts, or unpublished logs into this public destination.

The prior 3D roadmap models open-hand transit under fixed shelf/envelope geometry and has sampled collision checks, not verified full manipulation at variable placement. It cannot serve as a complete target retrieval oracle. Its fixed-world filtering can discard nodes that become valid at other placements. It also contains scene-dependent virtual ceiling logic: isolate the nominal ceiling policy and keep clearance constant for this study. Audit the X/Y inputs, actual reset convention, available 3D teachers and their certificates; distinguish the paper, training, teacher, and benchmark protocols. Do not extrapolate previous planar results to xArm7.

### 3.1 Reading list and novelty questions

Build a concise matrix (reference, actual problem, degrees of freedom/base mobility, geometric model, feasibility semantics, reuse, optimization criterion, how compared). Read methods/assumptions, not only abstracts. Relevant starting points:

| Work | Why it must be checked |
|---|---|
| LaValle, *Planning Algorithms*, [Ch. 4–6](https://lavalle.pl/planning/) | C-space, obstacle construction, connectivity, sampling and geometric planning. |
| Leven & Hutchinson, [A Framework for Real-time Path Planning in Changing Environments](https://doi.org/10.1177/0278364902021012001), 2002 | Reusable roadmaps and workspace-to-edge collision mapping are established. |
| Garrett, Lozano-Pérez & Kaelbling, [FFRob](https://arxiv.org/abs/1608.01335) | Conditional reachability graphs and manipulation-aware search. |
| Wang, Miao & Bekris, [Efficient and High-Quality Prehensile Rearrangement in Cluttered and Confined Spaces](https://arxiv.org/abs/2110.02814), ICRA 2022 | Side-access articulated-arm rearrangement; motion feasibility, preprocessing. |
| Wang, Gao, Yu & Bekris, [Lazy Rearrangement Planning in Confined Spaces](https://arxiv.org/abs/2203.10379), ICAPS 2022 | Lazy search, buffers, geometric tests. |
| Ren & Qureshi, [MS-MCTS](https://arxiv.org/abs/2305.17175), IROS 2024; [Neural Rearrangement Planning](https://arxiv.org/abs/2402.06976), ICRA 2024 | Confined shelf rearrangement, swept-volume reasoning, target retrieval. |
| [Retrieving Objects from Clutter Using a Mobile Robotic Manipulator](https://doi.org/10.1109/URAI.2019.8768576), 2019 | Relocation plan plus base placement already studied. Do not claim robot placement-dependent rearrangement itself is new. |
| Ly et al., [R-LGP](https://arxiv.org/abs/2310.02791), ICRA 2024 | Reachability-guided geometric constraint pruning for mobile manipulators. |
| Saini et al., [Planning Robot Placement for Object Grasping](https://arxiv.org/abs/2405.16692), 2024 | Base placement, environmental collision constraints and reachability. |

Perform a focused follow-up search through current work on parametric/dynamic roadmaps, base-placement and inverse reachability, motion-validation caching, translational Minkowski collision regions, and grasp-conditioned manipulation. Cite public sources with exact bibliographic identifiers. Identify the strongest competing solution and its limitations. No claim of first-ever method based on the table alone.

## 4. Repository layout and reproducibility

Keep the initial root lightweight. Add the following five directories only when required by a phase (no empty scaffolding or gratuitous framework):

```text
v_height_RIMOR-/
  README.md
  plan.md
  instruction_prompt.md
  AGENTS.md
  .gitignore                     # when implementation begins
  configs/                       # frozen trial grids, seeds, budgets, scene specs
  src/vheight/                   # transforms, scene adapter, queries, replay, plotting
  tests/                         # unit/property/integration/simulator regressions
  experiments/                   # local run manifests, records, figures and witnesses
  docs/
    reports/                     # reviewed stage reports, artifact index
    literature/                  # verified novelty / baseline matrix
    tasks/                       # handoffs and disposition (redacted for public storage)
```

Do not vendor the upstream project or modify it. Use configured paths/environment variables (e.g. `RIMOR_ROOT`, `RIMOR_DATA_ROOT`) with fail-fast validation; no personal absolute paths in committed files. Preserve upstream licenses. Prefer small modules, a single documented CLI with configuration-driven subcommands; keep per-file code below 1,000 lines, normally much smaller. Avoid new dependencies unless the evidence justifies them.

Each run must record `run_id`, pinned repo/source versions, config/hash, seeds, environment/dependency-lock hashes, robot/shelf geometry IDs, scene/partition IDs, offsets and actual transforms, start joint vector, action/goal semantics, planner settings, budget, commands, wall/CPU time, RAM/VRAM, outcomes and witness IDs. Use machine-readable JSONL/CSV + summary JSON rather than reports as data sources. Store raw logs, meshes, checkpoints, trajectory arrays, credentials and large caches outside tracked public files; only approved small, redacted summaries and reproducible figures can be committed. Never publish submitted-paper artifacts without the user's approval.

## 5. Staged execution (mandatory order)

**Current authorization is P0–P2 only. STOP after the pilot evidence report, even if promising. Each phase has its own exit gate. The user must approve P3 onward.** P0 can stop earlier on missing inputs, unclear geometry, model/provider issues, or a material resource risk. No phase may force a GO verdict.

```mermaid
flowchart TD
    P0["P0: audit geometry, source, teacher and literature"] --> G0{"Auditable nominal contract?"}
    G0 -->|yes| P1["P1: two-axis scene adapter + nominal parity"]
    G0 -->|blocked| B["Report / ask user; no speculative implementation"]
    P1 --> G1{"Tests and parity pass?"}
    G1 -->|yes| P2["P2: matched-pose pilot + real witnesses"]
    G1 -->|no| B
    P2 --> R["Pilot report with GO / REFORMULATE / STOP"]
    R --> STOP["STOP for user decision"]
    STOP -. approved .-> P3["P3: frozen expanded study"]
    P3 -. approved .-> P4["P4: geometric reuse prototype"]
    P4 -. approved .-> P5["P5: full baseline comparison"]
    P5 -. approved .-> P6["P6: research artifact / manuscript framing"]
```

### P0 — Contract, evidence, and literature audit (lead owns)

**Deliver:** `docs/reports/P0_audit.md`, `docs/literature/novelty_matrix.md`, source/version inventory and intended P1/P2 config.

1. Confirm the actual shelf/table geometry, base transform, shelf support height, internal headroom and intended virtual collision constraints, object poses, physical grasp policy, joint limits, reference start and external goal.
2. Inspect the existing RIMOR 3D scene generator, X/Y model inputs and weights, proposals/search, teacher and replay checks, including where code is inaccessible. Determine precisely whether two pose variants produce identical model input; record hashes or actual feature differences. Do not assume the model is pose-invariant merely because a top-down image looks unchanged.
3. Record the nominal reference release, compare train/eval semantics and frozen baselines. Verify data permissions and source pinning.
4. Identify the actual source for full pick/place/target trajectories. Evaluate its sound certificates, safety margins, and budgeted unknown results. Inventory available hardware, CUDA/CPU/RAM/storage without changes.
5. Scope the smallest controlled experiment. Freeze the pose range only after identifying attainable offsets and verifying the support and robot geometry. Choose a reference protocol and report any unresolved mismatch. Audit the closest papers; distinguish general prior art from candidate open questions.

**Exit:** known nominal geometry, accessible teacher/replay or clearly agreed substitute, start/goal semantics and source hashes; independent plan for paired measurements; no unexplained model dependencies. Missing full 3D teacher blocks task-level claims, although a separately labeled transit-only diagnostic can be proposed.

### P1 — Parameterize only the geometry; reproduce the nominal case

**Deliver:** minimal scene adapter plus tests, `docs/reports/P1_geometry_parity.md`, geometry visualization panel and nominal parity table.

- Implement frame-safe scene construction accepting `(u,h)`. Retain all shelf-frame object states and margins. In MuJoCo or the actual backend rebuild/forward static transforms and collision/broadphase correctly; confirm contact geom poses in simulator rather than just rendering changes. Do not globally alter original mesh/world definitions or fix a planned path by invisibly shifting geometry.
- Hold base yaw, depth, grasp convention, shelf headroom, object dimensions, target, and initial start policy fixed. Explicitly classify invalid starts and static target/grasp reachability independent of movable clutter. Test positive and negative offsets on each axis, combined offsets, inverse transform and roundtrip; verify floor, roof, cell centers and grasp ports agree with equations.
- At zero offset, compare original and adapter paths, model input, FK, geometry/collision checks, IK, targets and baseline outcomes on a small frozen set. Preserve exact semantics where feasible; document numerical tolerance and stochastic variation. A failed parity test blocks the main study.
- Replay at least one verified nonempty sequence and direct retrieval, checking endpoints, phase ordering, non-target collisions, intentional contacts, attached-object swept volume and final extraction. Include a deliberately blocked/invalid case. Log exact checks including conservative continuous verification or dense replay resolution. A sampled collision check is not a mathematical proof: label assurance level explicitly.

**Exit:** nominal replay/geometry parity, no undocumented collisions or clearance changes, no source edits; evidence for both axes. Use simulator only. If margins or certificates are missing, state exactly what is and is not verified.

### P2 — Minimal empirical study of plan variation (no new planner)

**Deliver:** frozen pilot manifest, reproducible run command, raw local records, generated figures/witnesses, `docs/reports/P2_feasibility_report.md` and decision memo.

**Sample design (proposed defaults, lead may adjust *before* observing results and log why):**
- Pilot 12 matched roots, stratified by nominal K=0, 1, 2, 3, and nominal NONE/UNKNOWN where available; reserve separate calibration roots for range selection. If a stratum is unavailable, declare and rebalance, never invent. Use supported fixed-dimension geometry. Scene identity, target, occupancy and object geometry hash are invariant within each root.
- For each root use a 3×3 symmetric pose grid including nominal. Start with physically meaningful offsets such as ±5–10 cm horizontally and vertically, subject to simulator/rig limits determined in P0/P1; no unsafe real-world robot movement. The same absolute offset range should be used across paired roots, not chosen to make individual scenes hard. Baseline at most 108 root/pose combinations per baseline before additional replay and selective retries. Start with 2 roots × 3×3 smoke run; estimate cost before scaling.
- Keep the same q0 within a root if valid at all evaluated poses. Record invalid q0 separately, do not make it an infeasible rearrangement. If many starts are invalid, use a separately labeled cohort with a documented common safe start (one fixed q for its entire sweep), not pose-by-pose cherry-picking.
- Fix the same allowed cells, grasp candidates, horizon (initial K ≤ 3), destination rules, collision margins, and termination convention for planner comparisons. Include the no-relocation plan. Do not add mobile-base motion, change headroom or silently enable buffer reuse/non-monotonicity. For each root use a common feasible-action candidate pool where practical; freeze selection using scene-only rules or predeclared proposal sets. Alternative grasp/motion witnesses are not alternative discrete action sequences.
- Choose seeds, per-query node/time limits, max jobs and repeat strategy in advance. Use paired deterministic seeds where supported; for discordant outcomes (and a matched random control sample), rerun with at least 3 seeds or a larger disclosed budget to separate planner misses. Each rerun is a separate record. Report uncertainty, no infinite retries. No long-horizon rework.

**Tests to run at each pose:** (i) valid start and direct target retrieval, including an obstacle-free diagnostic with the same static shelf; (ii) IK/reachability by cell and feasible grasp/transfer samples, actual collision failure modes; (iii) unchanged RIMOR outputs (if accessible) with original proposals/score/protocol plus pose-aware teacher evaluation; (iv) independently planned rearrangement and full target extraction using a verified scene-aware classical baseline under matched budgets. On small roots, explicitly enumerate a frozen common set of candidate sequences and check each to map support across poses. On larger roots report candidate coverage as sampled, not exhaustive. Check whether the nominal selected plan remains feasible under pose changes; record a replacement plan only after verified execution. Existing proposal generation may be kept as an ablation; no training.

**Evidence classification (apply to every action, plan, root/pose and chart):**

| Status | Meaning |
|---|---|
| VERIFIED | A concrete witness was replayed and passed the declared kinematic/collision/goal protocol; record discrete vs continuous assurance. |
| CERTIFIED_INFEASIBLE | Sound, explicitly scoped geometric or combinatorial certificate. State assumptions and proof. |
| GRAPH_NO_PATH / DOMAIN_EXHAUSTED | Negative only relative to finite roadmap or enumerated candidate domain; not continuous infeasibility unless complete under a stated proof. |
| UNKNOWN | Search timeout, IK sampler/planner exhaustion, insufficient roadmap, replay not established; record cause. |
| INVALID_START / INVALID_SCENE | Trial admission failure, not task infeasibility. |
| NOT_RUN | Configured but not executed; preserve denominator. |

A verified plan of length K proves an **upper bound** on the minimum K at that pose. Call it optimal or report a finite-domain optimum only if shorter plans were ruled out with the corresponding proof/completeness. When comparing poses, lower bounds and verified upper bounds (e.g. direct K=0 witness at one pose, certified impossibility of zero-relocation retrieval at another) are stronger evidence than differing best-found lengths. A failed witness replay at one pose proves that *witness* fails there, not that the discrete plan cannot be re-realized. Use explicit alternative IK/grasp search. Never equate RIMOR abstention with infeasibility.

**Analyze:**
- Root/pose counts and valid-start coverage; direct retrieval, verified K-best and certified bound interval, actual success/unknown rate by axis and pose; paired rather than aggregate-only comparisons.
- Which moved objects, destinations and verified orderings change; same-plan cross-pose validity or witness failure vs verified re-realization; Jaccard of *resolved* candidate sets with unknown coverage reported separately, nearest-vs-distant correlation. Report root-level paired confidence summaries/descriptive intervals rather than treating pose replicates as independent roots.
- Empty-shelf reachability vs clutter-induced failure: static impossible vs obstructed grasp vs transit/approach/transfer/retreat/target extraction; exact collision identities where available.
- Unchanged model observation/score compared with full teacher; found solution and tested candidate coverage separately; report original benchmark reset semantics and diagnostic carried configuration separately. No privileged teacher/witness use for learned inference.
- Profile wall/CPU time, collision and IK counts, roadmap attach failures, node expansions and memory. Measure warm and cold queries, not teacher cost alone.

**Pilot gate — recommendations, not automatic paper acceptance.** Predetermine criteria in P0 before main pilot; a practical default:
- GO candidate for P3 if nominal parity passes and valid starts/scene geometry are well-controlled; find at least 3 independent roots with reproducible, material clutter-dependent pose effects (verified plan replacement, demonstrated different feasible action sets with scoped negative evidence, or changed certified K bounds), and a credible prospect of adjacent-pose reuse. Give denominators and concrete replayable examples.
- REFORMULATE if only endpoint reachability changes, most variation is invalid starts/timeouts/unknown, or nominal RIMOR proposals fail everywhere. Diagnose the actual research question. An analytical representation might still be interesting for repeated queries, but do not conflate that with changes in discrete plans.
- STOP if no convincing effects after reasonable matched checks or the per-pose baseline already solves this efficiently; do not invent a paper.
- P2 may not prove H4. Do not build a new parametric planner to manufacture supporting results. Present the pilot, data and cost for user review, then **STOP**.

### P3 — Expanded measurement and frozen benchmark (only with user approval)

Select 30–50 new held-out roots or justify a smaller sample; freeze identities and 5×5 grid (with an optional denser withheld-offset panel) before outcomes. Restrict to hardware-relevant offsets with valid nominal semantics. Use the same attributes and budgets, analyze per-axis and interactions, and publish an auditable protocol and root-level uncertainty. Evaluate alternate valid initial joint configurations only on a separate matched subset if requested; study connected components without claiming exact topology from a finite roadmap. Require convincing effects and evidence of reuse before P4.

### P4 — Geometric reuse hypothesis and prototype (only with user approval)

Research the simplest method that addresses the demonstrated bottleneck:
1. Build a joint-limit/self-collision candidate roadmap without prematurely discarding nominal-world-colliding samples; reuse node coordinates, FK/collision geometry and candidate edge connectivity across placements. Validate static/environment contacts at the queried placement and ensure exact endpoints.
2. Baseline A: independent per-pose fresh planning. Baseline B: reuse samples and lazy exact collision checks (no two-axis domains). Baseline C: independent geometry cache per pose. Implement these before proposing complex machinery.
3. If justified, derive a pose-plane occupancy/clearance or forbidden-region representation for empty-hand and carry edges. Compare exact geometry, signed distance / conservative swept-volume bounds, discrete masks over sampled poses and lazy interval subdivision. Start with a tiny primitive/plan panel, no full dense 7D mapping. Size/preprocessing/time limits matter. If signed clearance bounds are proven for translation, certify only within their assumptions; otherwise use as filters, never as proofs.
4. Reuse the pose-specific IK ports/grasp families and connect them to shared nodes with individually validated paths. For continuous offsets do not extrapolate from sampled masks without checking; allow on-demand exact checks. Include attached-object collision checking and gripper modes.
5. Combine with (S,q) search and actual transfer/target verification, optionally using unchanged RIMOR candidates. Update arrangement occupancy and affected masks at each relocation. Conditional graph search and geometric caching are baselines/ingredients, not purported novelty on their own. Compare matching candidate sets, horizon and reset convention.

Potential new contribution: *efficient and verified reuse across the two pose parameters for robot-specific rearrangement*, or a clean characterization of when plan feasibility changes. If a direct recheck with common joint nodes and warm starts already matches performance, abandon the complex representation.

### P5 — Fair evaluation and failure audit (only with approval)

Use identical scenes, operation constraints, offsets, IK/grasp scope, time/node budgets, seeds and verification across baselines. Compare independent classical planner, repeated-query roadmap/warm-start, simple per-pose cache, unchanged RIMOR, RIMOR proposals with geometry checks, and any proposed analytical method. Pay preprocessing, amortized build-query break-even, cache/memory and all failed/unknown queries in reported cost. Use withheld poses/roots and adverse cases. Ablate lateral-only, height-only, both, static reachability, carry vs unsafe transit approximation (diagnostic only), endpoint attachment and reuse representation. Report complete-verified plan success, K bounds/counts, latency, collision calls, IK, reuse, witness validity, query coverage and limitations. Hardware is a later separate decision requiring suitable safety controls, not implied.

### P6 — Research framing and delivery (only with approval)

Provide a defensible problem statement, precise contributions vs literature, limitations, verified artifact, figures/videos, ablation, and possible paper vs negative-result recommendation. Do not assume that the feasibility study must turn into a paper.

## 6. Visualization deliverables — essential, not decorative

All figures must be regenerated directly from logged run records by scripts. Use consistent scene IDs, colors, coordinate scales, axes and legends across poses. Keep the target distinct (e.g. green); blockers orange/red only where identified; moved objects keep stable identities. For categorical charts: verified green/blue, certified infeasible red, finite domain negative purple, UNKNOWN gray/hatch, invalid start amber, not run white. Use redundant labels/patterns for accessibility. Gray/unknown must NEVER be displayed as infeasible. Save vector PDF/SVG when suitable, PNG previews, and lightweight MP4/GIF of verified witnesses. Schematic diagrams clearly say "illustrative"; measured figures link run/config/record IDs. No fabricated heatmaps, trajectories, counts, or mock results in a report.

| ID | Phase | Visualization (required if corresponding study runs) | Data / acceptance |
|---|---|---|---|
| V00 | P0 | Existing rig & simulator orthographic top/side/front and labelled coordinate-frame schematic; baseline dimensions and physical vs virtual shelf constraints | Source geometry dimensions; show +x, +z, nominal q and offset convention. |
| V01 | P1 | 3D side-by-side xArm7+scene at nominal, ±u, ±h and diagonal; overlay fixed shelf-coordinate object positions | Render from actual scene transforms. Equal scale, camera and color. |
| V02 | P1 | Side/front/top images of contact/clearance and IK/FK sanity; nominal parity panel | Actual meshes/geom positions, distances, goal pose errors and render checks. |
| V03 | P2 | Per-root lateral × height status maps: start, uncluttered target, cluttered direct, and full-retrieval outcomes | Label nominal pose; use explicit statuses, no interpolated negatives. |
| V04 | P2 | Per-root heatmaps of K-best and bound interval (mark unknown/upper bound); relocation count paired transitions and root-level summary | Include denominators; no minimum claim for best-found K. |
| V05 | P2 | Pose × cell grasp/placement reachability/failure maps for selected roots, same occupancy in each view | Verify static vs clutter effects; identify relevant link and actual obstacle when known. |
| V06 | P2 | Same-scene plan comparison: side-by-side sequences, object IDs, action destinations, grasp/transfer/retreat and extraction; camera synchronized video/frames | At least 2 strongest positive examples if available, a no-change control and a failed/unknown case. Show only actual replayed witnesses; annotate failed phase. |
| V07 | P2 | Candidate-plan × pose table/heatmap, order/relocation-set Jaccard vs offset distance, unknown coverage | Same frozen discrete plan IDs, distinguish collision of a particular witness from alternative full-plan search. |
| V08 | P2 | X/Y input-hash comparison, score versus verified outcome, proposal/ranking vs teacher coverage; runtime/collision/IK counts distribution | Only if checkpoints/input path are accessible; otherwise mark N/A and document. |
| V09 | P2/P3 | Failure-mode breakdown (invalid start, unreachable IK, collisions, transfer, target extraction, unknown/timeout, scoped negatives), paired confidence summaries | Outcomes derived from per-phase records; independent root denominator. |
| V10 | P4 | Swept body and projected forbidden regions in the (u,h) plane for selected edges, measured vs predicted overlay, valid/unknown boundaries; graph/node/edge reuse | Show nominal and revalidation, error bounds, no fabricated continuous region guarantee. |
| V11 | P4/P5 | Sampled plan-feasibility domain maps, port attachment, cache/reuse heatmaps, scaling and amortized break-even curves, coverage vs error/runtime/memory | Compare strong caches/baselines and measured preprocessing; report negative results. |

Make a self-contained local HTML index under each run directory (relative links, no external tracking) with filters/selectors for scene ID and pose, summary grid, image/plot and witness clip links, and links to JSON/CSV provenance. The browser viewer is a thin results explorer, not a new frontend engineering project. Static PNG/PDF figures and report are mandatory; if video rendering or HTML is unavailable, supply frame grids/index with precise blocker and do not stall the research. Inspect the visualizations for clipping, legends, frame alignment and correspondence to logged data. Review them in the phase report, not as an unindexed dump. Publish only approved redacted outputs to GitHub.

## 7. Execution governance

- [AGENTS.md](AGENTS.md) and [instruction_prompt.md](instruction_prompt.md) define Opus 5.5 High as lead; Sol 6.2 Medium for implementation/testing and intermediate analyses; Gemini 4 Hydrogen High for small read-only extraction and review-support tasks. Confirm exact aliases in the user's installed T3 Code providers, never silently substitute. Research scope and approval gates belong to the lead/user.
- Cap pilot costs before running; use calibrated budgets, smoke tests and modest worker counts. Reserve at least 8 GB host RAM free (or more as observed), keep GPU headroom, kill only this project's jobs on memory pressure, and never run overlapping memory-heavy tasks. No sudo, paid service, large dependency/model/dataset download or remote job without approval. Stop processes at phase exit. No hardware command.
- One lead-integrated commit per phase after review; isolated worktree per independent write task. Keep source read-only. No force push, destructive edits, hidden changes, automatic PR merges or new research direction without approval. Log commands, paths, commit hashes, partial failures, model identities and actual work done.
- This repository is public. Keep project-specific confidential information, raw inputs, unreviewed numbers and nonpublic manuscripts out of commits; lead checks diffs and obtains approval before publishing anything beyond the current public-safe planning package.

**Initial outcome sought:** a small, trustworthy answer to whether pose-conditioned rearrangement is empirically a worthwhile problem. The desired result can be GO, REFORMULATE or STOP. A new algorithm is not the required outcome of the first study.
