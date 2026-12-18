# Novelty / baseline matrix (P0, 2026-12-18)

## Scope and sources

This builds on the upstream 51-reference review (`latent-causal-tamp` @ `cspace-connectivity` `6bef9d84`, `cspace_connectivity/reports/P1_literature_review.md`). That review read the roadmap-reuse and rearrangement papers in full text.

Rows marked † were re-verified in this session at abstract/metadata level only. The task requested a methods-level read; that remains **open** for these rows.

No novelty verdict is drawn from this table.

## Matrix

| Work | Actual problem | DOF / base mobility | Geometric model | Feasibility semantics | Reuse | Objective | Relation to this study |
|---|---|---|---|---|---|---|---|
| Kim, Nam, Kim, Lee, "Retrieving objects from clutter using a mobile robotic manipulator", URAI 2019, doi:10.1109/URAI.2019.8768576 † | target retrieval with relocation + **choice of base pose** | mobile manipulator; base chosen before execution | per-obstacle poses; base set from obstacle poses | simulation; compared with limited-range search | none reported (abstract) | end-effector travel during relocation | **Closest prior art.** Placement-dependent relocation planning is already studied. It optimizes placement; it does not measure plan variation under a fixed small offset. |
| Nam et al., arXiv 1907.03956 (2019) † | target retrieval, fixed base | fixed base | traversability graph | planner-based | none | number of relocated objects | Fixed-base K-minimizing retrieval baseline concept. |
| Cheong et al., "Where to relocate?", arXiv 2003.10863 † | in-workspace relocation slots | fixed arm | whole-arm kinematic check | executable by the robot | none | number of pick-and-place actions | Destination choice inside confined space. |
| Wang, Miao & Bekris, ICRA 2022, arXiv 2110.02814 | confined-shelf side-access rearrangement | arm, fixed base | labeled PRM*, transit/transfer modes | roadmap-relative, resolution complete | per-edge position labels reused across instances | motion and actions | Same setting. Reuse across **arrangements**, not across **base placements**. |
| Wang, Gao, Yu & Bekris, ICAPS 2022, arXiv 2203.10379 | lazy confined rearrangement | fixed base | lazy PRM* | lazy verification | lazy | actions | Search baseline concept. |
| Krontiris & Bekris, RSS 2015 | labeled rearrangement | arm | transit/transfer roadmaps + per-edge colliding-pose sets | roadmap-relative | precomputed sets reused across instances | — | Edge annotation by placement is established. |
| Leven & Hutchinson, IJRR 2002, doi:10.1177/0278364902021012001 | changing environments | arm | cell → node/arc maps | roadmap-relative | precomputed workspace-to-edge maps | — | The "mask" representation in plan §2.2 is established. |
| Garrett, Lozano-Pérez & Kaelbling, FFRob, arXiv 1608.01335 | TAMP | arm | conditional reachability graph, lazy (o, p, g) cache | probabilistically complete | per-instance cache | — | The conditional-reachability ingredient is established. |
| Ren & Qureshi, MS-MCTS arXiv 2305.17175; NRP arXiv 2402.06976 | confined shelf rearrangement / retrieval | fixed base | swept-volume / learned | planner-verified | none across placements | actions | Learned baselines; they assume a fixed placement. |
| Zacharias, Borst & Hirzinger, IROS 2007, doi:10.1109/IROS.2007.4399105 † | capability (reachability) maps | arm | voxelized reachability | sampled IK | map reused for placement queries | — | Static reachability only: our "T1/T2" control, not clutter. |
| Vahrenkamp, Asfour & Dillmann, ICRA 2013, doi:10.1109/ICRA.2013.6630839 † | robot placement by reachability inversion | base placement | inverse reachability | sampled | inverted map reused | — | Base placement for a grasp pose; no clutter or relocation plans. |
| Saini, Jacob, Nguyen & Hochgeschwender, arXiv 2405.16692 † | base placement for grasping | mobile | reachability + occupancy map | collision-free + grasp-feasible placements | none | ranking of placements | Placement for a single grasp in a mapped scene. |
| B*, arXiv 2504.12719 (RA-L 2025) † | base placement for fixed-base manipulators | fixed base after placement | continuous optimization over C-space + 3 base DOF | path-wide feasibility, self-collision | none | placement quality | Strongest recent placement optimizer. Single task path, not relocation sequences. |
| MoMa-Pos, arXiv 2403.19940 † | base placement for articulated-object tasks | mobile | inverse reachability + object kinematics | sampled | IRM | — | Same family. |
| Ly et al., R-LGP, arXiv 2310.02791 † | TAMP on mobile manipulators | mobile | reachability graph as LGP heuristic | prunes infeasible sequences | graph reused within a task | optimal TAMP | Reachability-guided pruning over discrete action sequences, with base motion. |
| LaValle, *Planning Algorithms*, Ch. 4–6 | C-space, obstacle regions | — | translational C-obstacle = Minkowski sum | — | — | — | Plan §2.2 forbidden region d(p) ∈ O ⊕ (−W_e) is textbook. |

## What is already solved

- Choosing a base placement for reachability or grasping: inverse reachability, capability maps, B*, Saini.
- Choosing a mobile-base pose together with a relocation plan: URAI 2019.
- Reusing roadmaps or edge annotations across object arrangements: Leven & Hutchinson; Krontiris & Bekris; Wang et al. 2022.
- Translational C-obstacles as Minkowski sums: textbook.

## Candidate gap (hypothesis only)

1. A controlled empirical characterization, for a **fixed-base** arm in a confined shelf, of how small **fixed** placement offsets change *verified* minimal relocation plans, separated from empty-shelf reachability.
2. A test of whether that variation has structure that is reusable across nearby placements.

Both are an empirical and diagnostic contribution at most. The strongest competing explanation is that the variation is dominated by static reachability, which inverse-reachability methods already capture. P2 tests exactly this (T1/T2 vs T4/T5).

## Open items

- Full-text, methods-level read of URAI 2019 (paywalled; abstract only).
- Full-text read of B*.
- Targeted check for 2025–2026 papers on "base placement + rearrangement + shelf". One extended search found none.
