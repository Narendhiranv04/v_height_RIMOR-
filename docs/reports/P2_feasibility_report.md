# P2 — Matched-pose pilot: feasibility report and decision memo

**Lead:** Opus 5.5 High. **Date:** 2026-12-18/19. **Scope authorised:** P0–P2. **This is the stop point; P3+ requires explicit user approval.**

**Evidence base, all on local `main` and not pushed:**

| Report | Commit |
|---|---|
| `P0_audit.md` | `feda39c` |
| `P1_geometry_parity.md` | `3a30172` |
| `P1_G2_validation.md` | `e6a343a` |
| `P2_E1_harness.md` | `e01f4f1` |
| `P2_E1_pilot.md` | `5e328c8` |
| `P2_E2_rimor.md` | `2d70672` |
| `P2_V1_figures.md` | `3617622` |
| `P2_A1_validation.md`, the independent falsification audit | `da3e0ad` |
| Protocol `configs/p1_p2_protocol.yaml`, including amendments A1–A4 (A4 SHA-256 `a1159fee…`) | — |

Roots are named by stratum label (K0-a … NONE-b). Poses are (u, h) offsets in cm. Every K is a best-found **upper bound**.

---

## Decision

**GO, qualified, under the frozen pre-declared A4 gate.** The recommendation is narrow: the next step should be the single discriminating experiment in §8, not method development.

| Pre-declared criterion (config `p2_gate`, A4) | Result | Met? |
|---|---|---|
| Nominal parity passes | 4/4 roots byte- and label-identical; validator 9/9 | yes |
| Valid starts controlled | 108/108 root-poses valid (0 INVALID_START) | yes |
| ≥ 3 of 12 roots with a reproducible material effect | (c) in **9/12** roots, 113 pose pairs; (a) and (b) in 0 | yes |
| Adjacent poses share more verified structure than the ±D extremes | mean Jaccard 0.682 vs 0.651 | yes, **marginally** |
| STOP if the teacher is already cheap (median < 60 s) | median T4 110.8 s | not triggered |

Why the GO is qualified:

- **Only relative to the pinned teacher's fixed IK sampler.** All negatives are UNKNOWN; there is no DOMAIN_EXHAUSTED or certified result anywhere.
  - The effects survive new RRT seeds 3–7 (0/60 runs flipped) and a 4× RRT budget (0/12).
  - Neither of those varies IK branch seeding, which the source fixes at `default_rng(7)`, and 99.6% of failing grasp reasons are IK- or geometry-determined. That alternative explanation is untested.
- **Weak evidence of locality (H2).**
  - The 0.032 adjacent-vs-extreme gap is pooled. Over the 9 roots whose V varies, it holds in 5 roots and reverses in 4.
  - No dispersion statistic was pre-declared, and none is claimed here.
- **Height dominates.** Lateral-only shifts give (c) in 5 roots (15/87 eligible pairs); height-only shifts in 8 roots (33/85). The h = −10 cm row is where the effects concentrate and where static reach binds.

A sober reading: within the teacher's scope, small fixed placement changes reproducibly change which discrete retrieval plans are executable. In most roots this is not only single-action reachability. Whether that structure is local enough to be worth reusing is **not** established at 10 cm resolution.

---

## 1. What was fixed, what changed, conventions, task

- **Fixed.**
  - Robot: xArm7 at the world origin with a fixed base orientation, the same stand-off (x₀ = 0.42 m) and the same start joint vector q_ref, which is the nominal `q_ready` under MuJoCo 3.16.0. Its float64 SHA-256 is `07dcd830…`.
  - Shelf: confined 6 × 6 (pitch 0.075 m, floor z 0.55 m, clear height 0.60 m, no side walls).
  - Object set and dimensions, shelf-frame cells, target, goal cell, headroom, grasp set (16 azimuths × {middle, top} = 32), collision margins (static 3 mm, object 5 mm), RRT budget 5000, sequence tries 8, pool cap 6 (8 for K ≥ 4), first-parking-cell rule.
- **Changed.** Exactly two scalars: the lateral offset u and the relative shelf height h, each in {−0.10, 0, +0.10} m. That makes a 3 × 3 grid including nominal.
  - Base offset in the shelf frame: d = u·e_x − h·e_z.
  - Implementation: all shelf-attached geometry is translated by Δ_world = (0, +u, +h) while the robot stays fixed.
  - The range D = 0.10 m came from the frozen range rule (amendment A2). The empty-shelf calibration saturated (36/36 cells reachable at every candidate D), so the rule did not discriminate.
- **Task and termination.**
  - Retrieve the target `t0` into its recorded **in-shelf goal cell** after up to K relocations, each object going to its first parking cell (or RIMOR's sealed destinations for T6).
  - The task-level witness is `target_transfer_to_goal`: approach, grasp, lift, carry, lower, release and retreat, then the teacher checks end cell, |Δz| ≤ 0.01 m and no other object changing cell. The user confirmed this on 2026-12-18. There is no removal through the opening.
  - Two reset protocols are kept separate:
    - Legacy teacher (T3/T4/T5): carried arm state between actions.
    - RIMOR benchmark (T6): X = relocations plus a connector back to q_ref, Y = target from q_ref at the X endpoint.

## 2. Audit, parity, accessible and missing components

- **Source.** The pinned teacher is `rss-ebm-infeasibility @ 8fe96075`, used read-only. Its source-file IDs are shelf_scene `440ac53766f8`, rrt_connect `01972f63842d` and rrt_star `bc46b48d5e68`; the protocol is `XARM7_SHELF66_LEVELGRASP_V1:cd7f78f44022`.
  - Runtime: MuJoCo 3.16.0 / NumPy 2.2.6, on the compute host only.
  - The laptop's MuJoCo 4.1 gives a mirrored IK branch, so it was excluded.
- **Parity.** At (0, 0), the adapter is byte-identical to the source on 4 roots: XML, compiled physics and static models, initial state, finger calibration and all teacher labels, including witness IDs.
  - Transform error ≤ 2.6e-16 m at 25 offsets, plus 3 independent ones.
  - Independent validator P1-G2 passed 9/9 checks.
- **Inherited teacher properties, all unchanged and reported.**
  1. The static arm checker uses default finger joints, not the commanded preshape. A teacher-VERIFIED action penetrated the roof by 0.123 mm in sampled replay and 0.030 mm in dynamics.
     - This motivated A3, a read-only contact audit: 88/835 verified T5 rows have contact, and 3 of them exceed 1 mm (maximum 3.26 mm).
     - The gate is reported on both classes, and its results are unchanged under contact-free.
  2. Legacy `kind()` labels IK-sampler exhaustion as "CERTIFIED". It is stored only as `legacy_kind` (4,619 raw rows) and never used as evidence.
  3. The virtual arm ceiling is the floor + the tallest *present* object + 0.10 m. That makes T1, the target-alone test, sometimes **harder** than the cluttered scene: K1-b fails T1 at nominal under all seeds, while T4 and RIMOR succeed there.
  4. IK seeding is fixed in source.
- **Accessible.**
  - Teacher code and data; 395 sealed RIMOR V3.4 3D decisions; RIMOR checkpoints; benchmark X/Y code (`fin3d`, `bwlphys`, `perm3d`), re-implemented verbatim on the adapter.
  - `contracts.view3d`, which is pose-blind: there is no base or pose input, so the sealed decision is the decision at every pose. Its hash per root is shown in V08.
- **Missing or not used.**
  - No continuous-collision certificate.
  - No sound infeasibility certifier, so CERTIFIED_INFEASIBLE was never issued.
  - No IK-seed knob.
  - RIMOR scores were not re-run; only the sealed decisions were evaluated.
  - The full-text reads of the closest prior work (URAI 2019, B*) remain open.

## 3. Study design, denominators, budget, evidence, reproduction

- **Roots.** 12 BENCH_SHORT_3D pilot roots: K0 2, K1 3, K2 3, K3 2, NONE 2.
  - Selected in sha256 order by a scene-only rule. Manifest SHA-256 `c579c67d…`.
  - Amendment A1, made before any outcome, raised the NONE object cap from 6 to 8.
  - 3 separate VAL calibration roots were used for the range rule and the smoke run.
- **Tests per root-pose.**
  - T0 start; T1 target alone; T2, a reference to the P1 empty-shelf calibration; T3 direct; T4 the unchanged teacher.
  - T5: a frozen candidate matrix of 234 candidates. It covers the no-op, the nominal minimal sequence, RIMOR's sealed sequence, and every ordered sequence of length ≤ min(3, K+1) over the pool to first parking, capped at 40 per root. 9 roots were enumerated; K2-a and both NONE roots were sampled.
  - T6: RIMOR X/Y.
- **Seeds.** A4: seeds 0–2 on every T1, T3, T4 and T5 cell, with no selection of controls.
- **Rows.** 7,506/7,506 pilot rows, plus 270/270 T6 rows.
- **Budget actually used.**
  - Pilot: 43.4 CPU-h over 4.4 h on at most 10 workers, with no admin wall hit.
  - T6: 1.87 CPU-h.
  - D1: 0.29 h.
  - At least 29 GiB was always free on the host. The laptop ran no simulation.
- **Evidence classes.**
  - VERIFIED means executed in MuJoCo with the teacher checks. Its assurance is discrete (IK chain, sampled joint edges, physics execution), split by A3 into contact-free or with-contact.
  - UNKNOWN covers every failure: IK and RRT exhaustion, arm or object hits at sampled configurations, and execution not verified.
  - **0 DOMAIN_EXHAUSTED and 0 CERTIFIED_INFEASIBLE in all records.**
- **Reproduction.** The exact commands are in `P2_E1_harness.md` §Reproduction, `P2_E1_pilot.md` §Reproduction, `P2_E2_rimor.md` and `P2_A1_validation.md`.
  - CLIs: `python -m vheight` (`p2-freeze`, `p2-accept`, `p2-pilot`), `python -m vheight.p2.rimor_xy`, `python -m vheight.p2.diag_isolation`, `python -m vheight.p2.figures`.
  - Tests: the local suite runs 38 tests with 9 skipped (MuJoCo or matplotlib). On the host all pass.

## 4. Visualizations and witness provenance

59 PNGs, with SVG, CSV and GIF companions and an offline `index.html`, are in the gitignored `experiments/p2/figures/`. Every figure footer carries:
- records SHA-256 `8e247eab…` (325 files);
- candidates `7f324696…`, the pinned file;
- run commit `ded16ec`.

| ID | Content |
|---|---|
| V03 | Per-root (u, h) status maps for T0, T1, T3 and full retrieval |
| V04 | Best-found K heatmaps (≤k) and paired transitions |
| V05 | Per-pose grasp-reason maps |
| V06 | Sequence cards, plus MuJoCo frame grids and GIFs of stored witnesses |
| V07 | Candidate × pose matrices; Jaccard vs offset with the noise floor and UNKNOWN coverage |
| V08 | RIMOR outcome grid, RIMOR vs teacher, view3d hash invariance |
| V09 | Failure modes |

The V06 cases were chosen by a deterministic rule recorded in `V06_selection.json`:
- two strongest positives: K0-b, and K2-a with RIMOR's own candidate;
- a no-change control: K0-a;
- a failed/UNKNOWN case: K0-b.

The V06 frames are a kinematic replay of stored waypoints, not a physics re-check. One failing step is tagged "COMMANDED ONLY" because physics ended one cell short. UNKNOWN is always drawn gray and hatched, never as infeasible.

Deferred items:
- V05 scene renders.
- MP4 (the host has no ffmpeg).
- IK and collision count distributions (not instrumented).
- The record links in the local `index.html` point to host paths.

## 5. How placement affects retrieval (H1), static vs clutter, RIMOR vs baseline

- **Direct retrieval (T3).** Verified only in K0 roots. K0-a: all 9 poses. K0-b: 2 poses (−10, +0) and (+0, +0), with 11/108 per seed in total. No K ≥ 1 root ever retrieves directly.
- **Static reachability.**
  - T2: the empty shelf with the reference cylinder gives 36/36 cells at all 9 poses.
  - T1: the target alone is VERIFIED at 96/108 root-poses. All 37 non-verified T1 rows are no-grasp UNKNOWN, citing the virtual `arm_ceiling` 225 times and the floor board 184 times. They concentrate at h = −10 (T1 at (+0, −10): 24/36).
- **Feasible discrete sequences (T5).** Verified T5 rows per pose (of 702) are 144–153 at h = 0, 69–90 at h = +10 and 47–56 at h = −10.
  - Under the frozen (c), the verified set changes materially (Jaccard ≤ 0.5, T1 verified at both poses) in **9/12 roots**.
  - The three exceptions are K0-a, which is constant, and NONE-a and NONE-b, which have no verified plan anywhere.
  - Robustness:

    | Variant | (c) roots |
    |---|---|
    | Loose T1 eligibility | 9 |
    | Strict T1 eligibility | 8 |
    | Excluding the 47/113 pairs with an empty set at one pose | 8 |
    | Excluding h = −10 | 6 |
    | Lateral-only pairs | 5 |
    | Contact-free class | 9 |

- **Clutter vs single-action reachability.** This is post-hoc diagnostic D1, declared after the gate statistics; it does not change the gate.
  - Every one of the 432 failing grasp queries contains object-hit grasps.
  - Re-running each failing relocation alone from q_ref:

    | Scope | ISOLATED_OK (clutter- or carried-state-dependent) | ISOLATED_FAIL (single-action reachability) |
    |---|---|---|
    | Distinct relocation actions | 21/34 | 13/34 |
    | Relocation-step instances | 193/316 (61%) | 123/316 (39%) |

  - ISOLATED_FAIL is an **upper bound**. In 10 of those 13 actions the isolated virtual ceiling was lower, by 2.2–66.7 mm. 11 of the 13 are at h = −10.
  - D1 does not separate clutter from carried arm state.
- **Minimum-K bounds.** The best-found K varies across poses in 6 roots (K0-b, K1-a, K1-b, K2-b, K2-c, K3-a), but only as **upper bounds**. No lower bound was established anywhere, so criterion (a) is 0 and **no change in the minimum K is claimed**.
- **RIMOR (pose-blind) vs the teacher, over 81 REPAIR root-pose cells.**

  | RIMOR X/Y result | Teacher verified at that pose | Cells |
  |---|---|---|
  | Success under all 3 seeds | yes | 54 |
  | Success under some seeds | yes | 2 |
  | Failure under every seed | yes | 8 |
  | Failure under every seed | no | 17 |

  - RIMOR **never** succeeded where the teacher found nothing. *(Post-P2 correction, P3-K1: this holds only under the teacher's default IK sampler. With alternative IK seeds 11 or 23, 11 of the 77 RIMOR UNKNOWN rows flip to success, all at h = −10 cm, and 3 of them are at cells where the default-seed teacher found nothing. See `P3_K1_ik_seed.md`.)*
  - It was never shorter than the teacher's best-found K: 43 equal, 21 longer, 17 with no bound. "Longer" is relative to an upper bound, not to an optimum.
  - NOOP (K0-a) is supported at 9/9 poses. ABSTAIN (both NONE roots) is not contradicted at 18/18. This is not support: everything there is UNKNOWN, and only 40/157 candidates were sampled.
  - The teacher's T5 includes RIMOR's sequence, so the two sides are not independent.
  - Reading (H3): the pose-blind decision transfers at 56/64 poses where the teacher verified something (87.5%), plus 9/9 NOOP. The remaining 8 cells are the ones a geometry-conditioned check would have to catch.

## 6. Repeated-query reuse and what dominates cost (descriptive, no savings claimed)

- **Teacher cost.** T4, the full teacher, has a wall-time median of 112.7 s and p90 of 247.9 s over all 324 runs; at seed 0 the median is 110.8 s.
  - By stratum (seed 0): K0 22 s, K1 84 s, K2 156 s, K3 84 s, NONE 252 s.
  - One T5 sequence execution has a median of 13.5 s.
  - Collision-check, IK and node counts were not instrumented. What dominates *inside* a query is therefore not measured, and no profile is claimed.
- **Reuse signal.**
  - About 68% Jaccard overlap of the verified plan sets between adjacent poses (0.682), against 0.651 for the ±D extremes.
  - The pose-blind RIMOR sequence executes at 56/64 solvable cells. A RIMOR X/Y verification run has a median of 19.3 s and p90 of 52.9 s.
  - This suggests **propose-then-verify reuse is plausible**. It is not a measured saving: coverage, failures and fallback cost were not matched.
  - The weak distance dependence means that "nearer pose → more reusable" is **not** supported at this grid spacing.

## 7. Prior work, gap, limitations

- **Already solved** (`docs/literature/novelty_matrix.md`):
  - base placement for reachability or grasping (capability and inverse-reachability maps; B*, Saini et al.);
  - mobile-base pose chosen together with relocation planning (Kim, Nam et al., URAI 2019, the closest prior art; abstract only);
  - roadmap and edge-annotation reuse across arrangements (Leven & Hutchinson; Krontiris & Bekris; Wang–Miao–Bekris 2022);
  - Minkowski-sum C-obstacles (textbook).
- **Potential gap (hypothesis).** A controlled, verified characterisation of how small **fixed-base** placement offsets change discrete relocation-plan feasibility in a confined shelf, separated from static reachability. This pilot is one such characterisation for one teacher. Whether it amounts to a contribution beyond URAI 2019 and inverse-reachability practice is open until the full-text reads are done.
- **Limitations.**
  - 12 roots on one robot and one shelf.
  - One teacher, with a fixed IK sampler and a virtual ceiling that depends on the present objects.
  - Discrete assurance only.
  - A 10 cm grid, too coarse to test locality.
  - NONE and K2-a candidate domains were sampled, not enumerated.
  - D1 is post-hoc and confounded by the ceiling.
  - No lower bounds on K.
  - Pose replicates are not independent; the roots are the units.

## 8. The one next experiment

**IK-sampler falsification on the (c) cells.** It separates *pose geometry* from *a fixed-IK-seed artifact*.

1. Add an explicit, logged IK-seed parameter at the adapter level. This is a source text substitution with a count assert, like P1's.
2. Keep seed 7 as default and prove nominal parity at that default.
3. Change no margin or budget.
4. Re-run the failing side of all 439 all-seed-stable (c) instances with, for example, 5 new IK seed sets × the existing RRT seeds. Also re-run a matched sample of the stable VERIFIED cells as a control.

Decision rule, fixed before running:
- If most failing cells stay UNKNOWN, H1 survives within the teacher's grasp set. A finer-grid locality study (2.5–5 cm) would then be the justified follow-up.
- If a large fraction flips to VERIFIED, the pose effects are mostly IK-sampler artifacts. REFORMULATE (toward pose-robust verify-and-repair of pose-blind plans) or STOP.

This needs P3 authorisation.

## 9. Files, commits, jobs, routing, deviations

- **Commits** (local `main`, none pushed):
  - P0: `feda39c`.
  - P1: `898e4e7`, `869d50a`, `e6a343a`, `2538055`, `6aa12c5`, `3a30172`.
  - P2 harness and protocol: `a94dcae`, `f816e21`, `e01f4f1`, `8203c73`; pilot code `bca169c`, `eee95e9`, `eceb913`.
  - T6: `281d77b`, `2d70672`.
  - Figures: `dbf3bca`, `f31594c` … `3617622`.
  - Analysis and D1: `97cbf68` … `5e328c8`.
  - Validation: `da3e0ad`.
  - Task logs, and this report.
- **Run evidence** (local, gitignored, checksummed):
  - `experiments/p0`, `experiments/p1`;
  - `experiments/p2/{smoke,pilot,rimor,rimor/compare,d1,figures,figures_smoke}`.
  - Host copies under `~/vheight/{p2_inputs,p2e1/pilot,p2e2,p2e1c/d1,p2a1,p2v1b}`.
  - Pilot `SHA256SUMS` `b1225b92…`; T6 `runs.jsonl` `b9f73b87…`.
- **Jobs.** None active. All P2 host processes have exited. An unrelated job from another session was left untouched. Scheduled check-ins are complete.
- **Routing** (`docs/tasks/task_log.md`):
  - Gemini scouts were unavailable (quota), so P0 scouting was done by the lead.
  - Codex `gpt-6.2-sol` medium ran P1-G1, P1-G2, P2-E1 and P2-E2 until it hit its quota.
  - Then, per user instruction, Claude Sonnet 5.5 ran P2-V1, and Claude Opus 5.5 medium ran P2-E2b, P2-E1c, P2-V1b and P2-A1.
  - The validators were always different instances from the producers.
  - P2-EV (the Sonnet spot check) was folded into P2-A1 and P2-V1b. Their independent spot checks covered 14 figure cells, 12 replays, the class counts and the report wording. No separate EV run was made.
- **Deviations and decisions.**
  - **Amendments.** A1 (NONE cap), A2 (D = 0.10), A3 (contact audit), A4 (rerun-all and gate operationalisation). All were made before the pilot outcomes they could affect.
  - **Lead additions.** T1 seeds 1–2 were added. D1 was added post-hoc and labelled as such.
  - **Lead errors.** My P2-E2 brief miscounted the REPAIR roots (10 instead of 9). The frozen manifest governed.
  - **Interrupted run.** A quota interruption left the P2-E2 code uncommitted. The lead committed it unchanged (`281d77b`).
  - **Publication hygiene.** `src/vheight/source.py` and `P1_G2_validation.md` contain calibration and parity root IDs (VAL roots). They need user review before anything is pushed; no pilot root ID is in a committed file. The P1 figure legend (V01) shows a small blue marker that is easy to miss.

## Post-P2 corrections

- **2026-12-19 (P3-K1).** IK-seed falsification: across 4 alternative IK seeds, 6/179 failing cells flip to VERIFIED (3.4%, 95% CI 1.5–7.1%); with a 4× IK budget, 9/179 (5.0%). Gate (c) holds at 8–9 roots under every variant, so the GO decision stands. Every flip is at h = −10 cm, where single-seed outcomes are seed-sensitive in both directions. The claim about RIMOR's successes is qualified in §H3 above.
