# P3-K1: teacher IK-seed parameterization and falsification

Task P3-K1 (SOL_EXPERIMENTS), run by `claude-opus-5-5` at medium reasoning. Roots are named by stratum label (K0-a … NONE-b), poses as (lateral u, shelf height h) in cm. No root IDs, hosts or absolute paths appear here.

## 0. Pre-declared analysis (committed before any non-default IK seed was run)

**Question.** P2's (c) pose effects were shown to be stable under RRT seeds 0–7 and a 4× RRT budget, but every run used the teacher's fixed grasp-IK sampler. Do the failing sides of the P2 (c) instances become VERIFIED when only the IK sampler's seed (or its budget) changes?

**Units.**
- The 439 all-seed-stable (c) instances of P2-A1 (candidate VERIFIED at the good pose under RRT seeds 0–2, UNKNOWN at the bad pose under all three) reduce to **179 unique failing cells** (root, bad pose, candidate) and **171 unique control cells** (root, good pose, candidate). The selection script reproduces P2-A1's 439 instances, 113 (c) pairs and 9 (c) roots exactly, and every selected cell's recorded outcome is checked to be the stable one.
- The 77 non-VERIFIED rows of the 270 P2 RIMOR X/Y rows (51 FAIL_X, 26 FAIL_Y).

**Runs.** Each cell is executed as the full T5 candidate sequence (all relocations, then the target), fresh environment, RRT seed 0, all other settings pinned (margins, RRT budget 5000, grasp set, pool caps unchanged). Configurations:

| Name | IK seed | Random IK seeds | Solutions kept | Branches tried | Role |
|---|---:|---:|---:|---:|---|
| ik7 | 7 | 12 | 4 | 4 | pinned source; reproduction check |
| ik11, ik23, ik101, ik1009 | 11, 23, 101, 1009 | 12 | 4 | 4 | alternative seeds (primary) |
| ikB4 | 7 | 63 | 16 | 16 | 4× IK budget: 4× the 17 seeds (a superset of the default seed list), 4× solutions, 4× branches; supplementary, run last |

RIMOR failing rows are re-evaluated with the unchanged X/Y protocol under ik11 and ik23 at their recorded RRT seed.

**Statistics** (complete cases only; UNKNOWN, ADMIN_WALL and ERROR are never infeasible; Wilson 95% intervals):
1. Reproduction: ik7 rows vs recorded P2 seed-0 rows (outcome, failed step, witness IDs).
2. **Primary F_any**: fraction of the 179 failing cells VERIFIED under at least one of the 4 alternative seeds.
3. Per seed: fail→VERIFIED rate on failing cells; VERIFIED→not-VERIFIED rate on control cells; the same for "any of 4", "all of 4" and ikB4.
4. Step level: the step that failed in P2 now passes under some alternative seed.
5. Breakdowns of F_any: by failing-pose h and u, by candidate K (relocations), by root stratum; instance level by (c) pair type (lateral / height / diagonal). Descriptive only, no significance test.
6. Gate (c) recomputed with `gate_statistics`, replacing only the tested cells' T5 outcomes (all three RRT-seed rows set to the single RRT-seed-0 result, justified by P2-A1's 0/60 RRT flips): one variant per alternative seed ("seed s replaces 7"), ikB4, and the union variant (V' = V ∪ failing cells verified under any seed). Untested cells (UNKNOWN at both poses, or VERIFIED at both) keep their P2 values; this is stated as a limitation, not corrected.
7. Union curve: failing cells VERIFIED as IK seeds are added (fixed order 7, 11, 23, 101, 1009, and averaged over the 24 orders of the alternatives).
8. RIMOR: failing rows flipped to SUCCESS under ik11, ik23, either; split by recorded status and whether the teacher verified anything at that pose.
9. Cost: wall time per configuration and side.

**Decision rule (fixed now).**
- F_any ≤ 10% and every single-seed and union gate variant keeps (c) in ≥ 3 roots: the IK-seed artifact is negligible; H1 survives within the teacher's grasp set.
- 10% < F_any < 50%: material IK-sampler sensitivity. H1 survives only in the gate variants that keep ≥ 3 (c) roots; the sweep must use a union-over-IK-seeds success criterion.
- F_any ≥ 50%: most P2 failing-side evidence is an IK-sampler artifact; recommend REFORMULATE or STOP to the lead.
- The P2 gate (c) conclusion changes iff any variant in statistic 6 has fewer than 3 (c) roots.
- If the control flip rate's interval overlaps the failing flip rate's, single-seed teacher outcomes are seed-noisy on both sides; this is reported as such.
- Sweep protocol: the smallest number of IK seeds N (in the fixed order) after which the averaged union curve gains < 2% of failing cells per added seed; if no such N ≤ 5, recommend union-of-5 and flag that saturation is unresolved. The ikB4 result and cost decide whether a larger budget is preferable to more seeds.

## 1. Summary

- **Parameterization.** The seed is set at adapter level with exact-count text substitution; the teacher source is untouched. The default reproduces the source exactly: nominal parity on the 4 parity roots matches the P1 parity record in every field except wall time, and **350/350** default-sampler rows reproduce the recorded P2 seed-0 rows (outcome, failed step, witness IDs).
- **Pre-declared decision.** F_any = **6/179 = 3.4%** (95% CI 1.5–7.1%) ≤ 10%, and every gate variant keeps (c) in **≥ 8 roots**. By the fixed rule, the IK-seed artifact is **negligible overall** and H1 survives within the teacher's grasp set. The gate (c) conclusion does **not** change.
- **Qualification (the rule's own symmetry clause).** Control cells lose VERIFIED under some alternative seed at 10/171 = 5.8% (3.2–10.4%). That interval overlaps the failing side's, so **single-seed teacher outcomes are seed-noisy on both sides**.
- **Where the noise is.** All of it sits at **h = −10 cm**:
  - every one of the 10 failing cells that flipped (seeds or ikB4) is at h = −10;
  - 8 of 10 control flips are at h = −10 (8/13 = 62% of the h = −10 controls);
  - at h ∈ {0, +10} cm: 0/92 failing cells flipped (upper bound ≈ 4%) and 2/158 controls flipped.
  - No lateral-only instance flipped (0/51).

## 2. Where IK and grasp feasibility are seeded (pinned teacher, read-only)

| Location in `shelf_scene.py` | What is fixed | Parameterized as |
|---|---|---|
| `ik_candidates`, l. 908–935 | 5 deterministic seeds (q_home, q_ready, 3 base-yaw), then 12 seeds from `np.random.default_rng(7)` (l. 923–926), scale 0.9; keeps ≤ `limit=4` structure-clear solutions; per-environment cache | `ik_seed`, `ik_random_seeds`, `ik_limit` |
| `__init__`, l. 556 | `n_branches = 4` IK branches tried per grasp in `plan_pick_place` (l. 1206) | `ik_branches` |
| `ik_pose`, l. 888–905; `chain`, l. 944 | deterministic seeds / sequential IK, no RNG; `ik_pose` is used for the ready pose (the adapter already pins q_ref) and construction-time reach maps only | not changed |
| `rrt_connect.py` l. 72, `rrt_star.py` l. 389 (`shortcut`) | RRT / shortcut RNG from the query seed | the existing RRT seed |
| `bd_3dt.py` l. 156, `bd_3dt_plus.py` l. 190, `run_shelf66_full.py` l. 108 | scene-construction RNGs | not on the evaluated path |

- T4 (`bd_3dt.teach` through `teacher_at`), T5 (`run_sequence`) and the X/Y evaluator (`rimor_xy`, a re-implementation of `fin3d`/`bwlphys`) all build environments through the adapter's `PoseEnv`. One parameter therefore covers all three.
- Implementation:
  - `src/vheight/ik.py` holds the parameters, defaults, validation and the substitutions.
  - `scene_adapter.PoseEnv` compiles the edited `ik_candidates`, checks the source default `limit=4` and `n_branches=4`, and stores `ik_params` per environment.
  - The parameters reach worker processes through `$VHEIGHT_IK`.
  - The CLIs `--ik-seed / --ik-random-seeds / --ik-limit / --ik-branches` record the values in P1 manifests, P2 pilot/smoke rows and T6 rows.
- Tests: `tests/test_ik.py` (no simulator) and `tests/test_teacher_ik.py` (host; default output bit-identical to the source's `ik_candidates`, round-trip of the edit, alternative values reach the environment).

## 3. Run

- Plan: plan SHA-256 `18f5e9af11f1b8f1…`, built identically on the host and locally. 2,254 jobs: 1,750 T5 (5 samplers × 350 cells), 154 T6 (77 rows × 2 seeds) and 350 ikB4.
- Rows: rows SHA-256 `bcc63e20ec34…`. **2,254/2,254** rows, 0 ERROR, 0 ADMIN_WALL. Every row carries `ik`, `ik_seed`, the RRT seed, source commit and file hashes, root SHA-256, input `SHA256SUMS` and plan hash.
- Compute: run on the compute host only, at most 10 workers under `nice 10`, about 1.9 h of wall time and 18.5 h of summed job wall time; available RAM stayed ≥ 115 GiB. All P3-K1 processes have exited. No simulation ran on the laptop.

## 4. Results (all tables generated by `vheight.p3.k1_analyze` from the rows)

### Flip rates (cells; Wilson 95%)

| Configuration | Failing cells → VERIFIED | Control cells → not VERIFIED |
| --- | --- | --- |
| IK seed 11 | 1/179 (0.6%; 0.1–3.1) | 3/171 (1.8%; 0.6–5.0) |
| IK seed 23 | 3/179 (1.7%; 0.6–4.8) | 0/171 (0.0%; 0.0–2.2) |
| IK seed 101 | 2/179 (1.1%; 0.3–4.0) | 8/171 (4.7%; 2.4–9.0) |
| IK seed 1009 | 5/179 (2.8%; 1.2–6.4) | 7/171 (4.1%; 2.0–8.2) |
| Any of the 4 alternative seeds | 6/179 (3.4%; 1.5–7.1) | 10/171 (5.8%; 3.2–10.4) |
| All 4 alternative seeds | 1/179 (0.6%; 0.1–3.1) | 0/171 (0.0%; 0.0–2.2) |
| IK budget ×4 (seed 7 stream) | 9/179 (5.0%; 2.7–9.3) | 0/171 (0.0%; 0.0–2.2) |

- The step that failed in P2 now passes under some alternative seed in 16/179 failing cells (8.9%; 5.6–14.0%), but the sequence then usually fails at a later step.
- ikB4 (4× seeds, solutions and branches) found 9 flips. Five of them are also found by the seeds, so seeds ∪ ikB4 together give 10/179.
- ikB4 never lost a control (0/171), as expected for a seed list that is a superset of the default.
- One K2-a failing cell at (+10, −10) flips under every alternative seed. Its P2 failure at seed 7 is therefore a seed-specific branch choice.

### Breakdown of F_any

| Failing-cell group (any of 4 seeds) | Flipped to VERIFIED |
| --- | --- |
| Failing pose h = +0 cm | 0/11 (0.0%; 0.0–25.9) |
| Failing pose h = +10 cm | 0/81 (0.0%; 0.0–4.5) |
| Failing pose h = -10 cm | 6/87 (6.9%; 3.2–14.2) |
| Failing pose u = +0 cm | 2/55 (3.6%; 1.0–12.3) |
| Failing pose u = +10 cm | 2/61 (3.3%; 0.9–11.2) |
| Failing pose u = -10 cm | 2/63 (3.2%; 0.9–10.9) |
| Candidate relocations K = 0 | 1/7 (14.3%; 2.6–51.3) |
| Candidate relocations K = 1 | 0/30 (0.0%; 0.0–11.4) |
| Candidate relocations K = 2 | 5/70 (7.1%; 3.1–15.7) |
| Candidate relocations K = 3 | 0/72 (0.0%; 0.0–5.1) |
| Root stratum = K0 | 3/21 (14.3%; 5.0–34.6) |
| Root stratum = K1 | 1/21 (4.8%; 0.8–22.7) |
| Root stratum = K2 | 1/108 (0.9%; 0.2–5.1) |
| Root stratum = K3 | 1/29 (3.4%; 0.6–17.2) |

| (c) instance pair type | Instances whose failing side flipped (any of 4) |
| --- | --- |
| diagonal | 12/252 (4.8%; 2.7–8.1) |
| height | 6/136 (4.4%; 2.0–9.3) |
| lateral | 0/51 (0.0%; 0.0–7.0) |
| all | 18/439 (4.1%; 2.6–6.4) |

### Gate (c) under alternative samplers

| Gate variant | (c) roots | (c) pairs | Adjacent Jaccard | Extreme Jaccard |
| --- | ---: | ---: | ---: | ---: |
| P2 (ik7, recorded) | 9 | 113 | 0.682 | 0.651 |
| ik11 replaces ik7 | 9 | 115 | 0.684 | 0.664 |
| ik23 replaces ik7 | 9 | 117 | 0.689 | 0.673 |
| ik101 replaces ik7 | 9 | 121 | 0.679 | 0.655 |
| ik1009 replaces ik7 | 8 | 119 | 0.683 | 0.672 |
| ikB4 replaces ik7 | 9 | 112 | 0.699 | 0.688 |
| union ik7+4 seeds | 8 | 116 | 0.700 | 0.686 |

Changes in root membership:
- ik1009 and the union variant drop K1-c, whose only (c) pair rested on one failing cell that flips.
- The single-seed variants move pair counts in K0-b, K2-a, K2-b and K3-a by a few pairs either way.

No variant goes below 8 roots against the A4 GO threshold of 3. The adjacent-versus-extreme Jaccard gap stays small in every variant (0.011–0.031; P2: 0.031).

### Union curve and sweep protocol

| IK seeds in union | Failing cells VERIFIED, fixed order | Averaged over orders |
| ---: | ---: | ---: |
| 1 | 0/179 | 0.00/179 |
| 2 | 1/179 | 2.75/179 |
| 3 | 3/179 | 4.17/179 |
| 4 | 4/179 | 5.25/179 |
| 5 | 6/179 | 6.00/179 |

- The averaged gain per added IK seed is 2.75, 1.42, 1.08 and 0.75 cells out of 179 (1.5%, 0.8%, 0.6%, 0.4%), each below the pre-declared 2% threshold. The pre-declared rule therefore gives **N = 1** (the default seed).

### RIMOR X/Y failing rows

| RIMOR X/Y failing rows | Flipped to SUCCESS |
| --- | --- |
| ik11 | 8/77 (10.4%; 5.4–19.2) |
| ik23 | 9/77 (11.7%; 6.3–20.7) |
| either | 11/77 (14.3%; 8.2–23.8) |
| either, FAIL_X | teacher found nothing | 2/38 (5.3%; 1.5–17.3) |
| either, FAIL_X | teacher verified at pose | 3/13 (23.1%; 8.2–50.3) |
| either, FAIL_Y | teacher found nothing | 1/13 (7.7%; 1.4–33.3) |
| either, FAIL_Y | teacher verified at pose | 5/13 (38.5%; 17.7–64.5) |

- All 11 RIMOR rows that flipped are at h = −10, in K0-b, K1-b and K2-a.
- 3 of them are at cells where the default-seed teacher found nothing. P2's statement "RIMOR never succeeded where the teacher found nothing" therefore holds only for the pinned IK sampler. Under alternative seeds the teacher's own failing cells at those poses were not re-run, so this is not a contradiction of the teacher, only a narrowing of the claim.

### Cost

| Configuration, side | Runs | Median wall (s) | p90 wall (s) | Total (h) |
| --- | ---: | ---: | ---: | ---: |
| ik7, failing | 179 | 23.2 | 42.1 | 1.29 |
| ik7, control | 171 | 16.6 | 35.1 | 0.89 |
| ik11, failing | 179 | 23.1 | 44.1 | 1.28 |
| ik11, control | 171 | 15.0 | 33.1 | 0.87 |
| ik23, failing | 179 | 24.2 | 44.7 | 1.32 |
| ik23, control | 171 | 15.7 | 34.3 | 0.89 |
| ik101, failing | 179 | 22.9 | 43.1 | 1.32 |
| ik101, control | 171 | 16.3 | 30.4 | 0.89 |
| ik1009, failing | 179 | 23.7 | 44.9 | 1.32 |
| ik1009, control | 171 | 16.0 | 38.0 | 0.90 |
| ikB4, failing | 179 | 65.1 | 112.2 | 3.56 |
| ikB4, control | 171 | 32.1 | 77.1 | 1.90 |
| T6, rimor | 154 | 44.3 | 75.1 | 2.05 |

An alternative IK seed costs the same as the default. ikB4 costs about 2.8× on failing cells and 1.9× on controls.

## 5. Interpretation and recommendation for the placement sweep

1. **P2 gate (c) survives.** IK seeding explains at most a few percent of the failing-side evidence (3.4%; with ikB4 5.6%), with no flips away from h = −10 and none in lateral-only pairs. H1 is not an IK-sampler artifact at this resolution.
2. **At the reach-binding height, single-seed teacher outcomes are unreliable in both directions.** At h = −10: 7% of failing cells flip to VERIFIED, and 62% of controls (n = 13) lose VERIFIED under some other seed. This is exactly where P2's effects concentrate, and the planned sweep extends lower, to h = −12.5 cm.
3. **Recommended IK protocol** (the first item applies the pre-declared rule; the second is a post-hoc proposal for the lead to approve):
   - **Primary:** keep the default IK sampler (seed 7) for every sweep cell, as the pre-declared union-curve rule gives N = 1. This keeps parity with P2 and costs 1×.
   - **Robustness label (post-hoc, recommended):** re-check every non-VERIFIED cell with h ≤ −7.5 cm under **ikB4**, and report "VERIFIED (default)" and "VERIFIED (ikB4 only)" separately.
     - ikB4 recovered 9 of the 10 flips found by any sampler and never lost a success.
     - It costs about 2.8× only on those cells, cheaper than a union of 5 seeds at 5×.
     - In addition, re-run every VERIFIED cell at h ≤ −7.5 under one alternative seed, as a seed-noise audit of successes.
   - Report the pose effect at h ≤ −7.5 cm with this sampler caveat. Do not report it as a geometric fact.
4. **Unchanged limitations.**
   - Only cells that were asymmetric in P2 were re-run. Cells UNKNOWN at both poses could also flip, which would change V and the Jaccard values in ways these variants do not capture.
   - IK variation used RRT seed 0 only; P2-A1 showed RRT invariance only for the default sampler.
   - All non-VERIFIED outcomes remain UNKNOWN; nothing here is an infeasibility claim.

## 6. Reproduction

Commands run on the host with the P2 environment (`RIMOR_TEACHER_SNAPSHOT`, `PYTHONPATH=src`, `MUJOCO_GL=egl`, single-threaded BLAS):

```sh
python -m vheight.p3.k1 --pilot $P2_PILOT --manifest $P2_INPUTS/P2_root_manifest_FROZEN.json \
    --rimor-runs $P2_T6/runs.jsonl --out plan.json
python -m unittest discover -s tests                         # 55 tests, all pass on the host
for r in <4 parity roots>; do python -m vheight --out out/parity_$r --commit $C parity --roots $r; done
nice -n 10 python -m vheight.p3.k1_run --plan plan.json --inputs $P2_INPUTS --out main --commit $C --workers 10
python -m vheight.p3.k1_analyze --plan plan.json --rows main/rows.jsonl --pilot $P2_PILOT --out analysis \
    --check-report docs/reports/P3_K1_ik_seed.md               # reconciles every table line with the rows
```

- Execution code commit: `4573bf8`. The local, gitignored copies are in `experiments/p3/k1/` (`plan.json`, `main/rows.jsonl`, `main/analysis/`, `parity/`, `smoke/`).
