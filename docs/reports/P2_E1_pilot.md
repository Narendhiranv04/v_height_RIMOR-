# P2-E1 matched-pose pilot: results, A4 gate statistics, RIMOR comparison and post-hoc diagnostic D1

Task P2-E1c, run by `claude-opus-5-5` at medium reasoning in the SOL_EXPERIMENTS role, following user routing. This report presents evidence only. The GO / REFORMULATE / STOP decision belongs to the lead. Roots are named by stratum label (K0-a … NONE-b), using the same convention as `P2_E2_rimor.md`. Poses are given as (lateral u, shelf height h) offsets in cm. Every K value is a best-found upper bound.

## 1. Completion and validation

- **Execution.** The pilot ran at commit `ded16ec`. A4 protocol SHA-256 is `a1159fee…1fc73`. The frozen candidate file SHA-256 is `7f3246969a7e…24e5`, with 234 root-local candidates. Coverage was enumerated for 9 roots. The other three were sampled at the cap of 40: K2-a from a domain of 42, and NONE-a and NONE-b from 157 each.
- **Validation.** The finalizer's `validation.json` records 7,506 of 7,506 expected rows, 0 missing and 4,418 referenced witnesses rehashed. There was no stop reason and no ADMIN_WALL row.
- **Evidence copy (P2-E1c step 1).**
  - The host `SHA256SUMS` passed in full on the host: 5,183 entries, 4,848 of them witness NPZ files in the store.
  - The local copy in the gitignored `experiments/p2/pilot/` excludes the witness store but keeps its complete hash list in `SHA256SUMS`. All 335 non-witness entries verify locally: 324 shard JSONLs, `summary.md`, `validation.json`, `budget.json`, `candidates.json`, provenance, logs and the executed code snapshot.
  - `SHA256SUMS` itself has SHA-256 `b1225b92…0b10`.
  - The store holds 430 more witnesses than the rows reference. The content-addressed store is shared across all executions, including unrecorded T4 search attempts.
- **Executed code.** `src/` and `configs/` in the executed snapshot are byte-identical to this branch, apart from files added later: figures, `rimor_xy.py` and `diag_isolation.py`. The pilot code is on main as `bca169c`, `eee95e9` and `eceb913`.

## 2. Class counts

Counts are **VERIFIED / DOMAIN_EXHAUSTED / UNKNOWN / INVALID_START / NOT_RUN**, summed over roots, poses and seeds.

- T0 and T2 have seed-0 rows only. T2 is a reference to the P1 calibration, so it is NOT_RUN by design.
- T1 has seeds 0–2; the lead added seeds 1–2.
- T3, T4 and T5 have seeds 0–2.

| Stratum | Roots | Candidates | T0 | T1 | T2 | T3 | T4 | T5 |
| --- | ---: | ---: | --- | --- | --- | --- | --- | --- |
| K0 | 2 | 6 | 18/0/0/0/0 | 54/0/0/0/0 | 0/0/0/0/18 | 33/0/21/0/0 | 48/0/6/0/0 | 99/0/63/0/0 |
| K1 | 3 | 40 | 27/0/0/0/0 | 59/0/22/0/0 | 0/0/0/0/27 | 0/0/81/0/0 | 57/0/24/0/0 | 231/0/849/0/0 |
| K2 | 3 | 74 | 27/0/0/0/0 | 72/0/9/0/0 | 0/0/0/0/27 | 0/0/81/0/0 | 63/0/18/0/0 | 370/0/1628/0/0 |
| K3 | 2 | 34 | 18/0/0/0/0 | 51/0/3/0/0 | 0/0/0/0/18 | 0/0/54/0/0 | 30/0/24/0/0 | 135/0/783/0/0 |
| NONE | 2 | 80 | 18/0/0/0/0 | 51/0/3/0/0 | 0/0/0/0/18 | 0/0/54/0/0 | 0/0/54/0/0 | 0/0/2160/0/0 |
| All | 12 | 234 | 108/0/0/0/0 | 287/0/37/0/0 | 0/0/0/0/108 | 33/0/291/0/0 | 198/0/126/0/0 | 835/0/5483/0/0 |

The pilot has no INVALID_START, no DOMAIN_EXHAUSTED and no CERTIFIED_INFEASIBLE row. Every non-VERIFIED execution is UNKNOWN. NONE-a and NONE-b have no VERIFIED T3, T4 or T5 row at any pose. Their T5 coverage is a 40-of-157 sample.

By pose, with all roots and seeds pooled. T1/T3/T4 rows per pose: 36 each. T5 rows per pose: 702.

| Pose | T1 | T3 | T4 | T5 |
| --- | --- | --- | --- | --- |
| (−10, −10) | 29/0/7/0/0 | 3/0/33/0/0 | 12/0/24/0/0 | 53/0/649/0/0 |
| (−10, +0) | 36/0/0/0/0 | 6/0/30/0/0 | 27/0/9/0/0 | 148/0/554/0/0 |
| (−10, +10) | 36/0/0/0/0 | 3/0/33/0/0 | 21/0/15/0/0 | 69/0/633/0/0 |
| (+0, −10) | 24/0/12/0/0 | 3/0/33/0/0 | 18/0/18/0/0 | 47/0/655/0/0 |
| (+0, +0) | 33/0/3/0/0 | 6/0/30/0/0 | 30/0/6/0/0 | 153/0/549/0/0 |
| (+0, +10) | 36/0/0/0/0 | 3/0/33/0/0 | 24/0/12/0/0 | 90/0/612/0/0 |
| (+10, −10) | 27/0/9/0/0 | 3/0/33/0/0 | 15/0/21/0/0 | 56/0/646/0/0 |
| (+10, +0) | 33/0/3/0/0 | 3/0/33/0/0 | 30/0/6/0/0 | 144/0/558/0/0 |
| (+10, +10) | 33/0/3/0/0 | 3/0/33/0/0 | 21/0/15/0/0 | 75/0/627/0/0 |

The h = −10 cm row of poses has the fewest verified T5 rows (47–56 of 702) and the most T1 failures. h = 0 has the most (144–153).

VERIFIED counts by seed:

| Test | Seed 0 | Seed 1 | Seed 2 |
| --- | --- | --- | --- |
| T5 | 280/2106 | 278/2106 | 277/2106 |
| T4 | 66/108 | 66/108 | 66/108 |
| T1 | 96/108 | 96/108 | 95/108 |

The full per-root × pose × seed table is in the local `summary.md`.

## 3. Best-found K per pose (upper bounds)

Each cell shows the minimum T4 `verified_K` over seeds 0–2. A bracketed value is the broader best-found bound, used when it differs: the minimum over a verified T3 (K = 0), T4 `executed_K_upper_bound` and the lengths of verified T5 candidates. "—" means no verified retrieval was found. It is not an infeasibility claim.

| Root | (−10, −10) | (−10, +0) | (−10, +10) | (+0, −10) | (+0, +0) | (+0, +10) | (+10, −10) | (+10, +0) | (+10, +10) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| K0-a | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| K0-b | — | 0 | 2 | 2 | 0 | 2 | — (2) | 1 | 1 |
| K1-a | — | 2 | — | — | 1 | — (3) | — | 1 | — |
| K1-b | — (2) | 1 | 1 | — (2) | 1 | 1 | 1 | 1 | 1 |
| K1-c | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| K2-a | — (2) | 2 | 2 | 2 | 2 | 2 | — | 2 | 2 |
| K2-b | — (2) | 1 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |
| K2-c | 2 | 1 | 3 | — | 2 | 3 (2) | — | 1 | — |
| K3-a | 3 | 3 | — (3) | 3 | 3 | 3 | 3 | 2 | 3 |
| K3-b | — | — | — | — | 3 | — | — | 3 | — |
| NONE-a | — | — | — | — | — | — | — | — | — |
| NONE-b | — | — | — | — | — | — | — | — | — |

- Best-found K varies across poses in K0-b, K1-a, K1-b, K2-b, K2-c and K3-a.
- The bound is not tight evidence of a K change. Criterion (a) was met nowhere because no shorter-length domain was DOMAIN_EXHAUSTED.
- In K2-c at (+0, +10), a verified two-step T5 candidate is shorter than T4's best-found value of 3.

## 4. A4 gate statistics (recomputed)

`vheight.p2.diag_isolation gate` loads the copied rows and calls `gate.gate_statistics` on them, independently of the finalizer run. Every value equals `summary.md`. The per-root V(p) candidate sets for both classes are also identical to the sets listed there, for all 12 × 9 poses.

| Statistic | Primary VERIFIED | VERIFIED_CONTACT_FREE (A3 sensitivity) |
| --- | --- | --- |
| Roots satisfying (a) / (b) / (c) | 0 / 0 / 9 of 12 | 0 / 0 / 9 of 12 |
| Unique (c) pose pairs | 113 | 124 |
| Within-pose cross-seed mean Jaccard (noise floor) | 0.9668 (324 pairs) | 0.8775 (324 pairs) |
| Adjacent mean Jaccard (L1 = 1) | 0.6822 (144 pairs) | 0.6558 (144 pairs) |
| Extreme mean Jaccard (Δ = 2D in a coordinate) | 0.6507 (192 pairs) | 0.6305 (192 pairs) |
| Median T4 seed-0 wall | 110.8 s (108 jobs) | same |

- The median T4 seed-0 wall by stratum is 22.0 s for K0, 84.1 s for K1, 156.3 s for K2, 83.7 s for K3 and 252.3 s for NONE. The maximum is 401.9 s.
- The adjacent and extreme mean Jaccards differ by 0.032 (primary). This is computed exactly as A4 defines it. No dispersion or test statistic was declared for it, and none is added here.
- (a) and (b) are 0 because no pilot row is DOMAIN_EXHAUSTED. A4 anticipated this, and it is not relaxed.

### T1 eligibility and (c) pairs per root (primary class)

T1-eligible poses are those where T1 is VERIFIED under at least one seed. Eligible pairs are counted between T1-eligible poses as lateral-only / height-only / diagonal. (c) pairs use the same split.

| Root | T1-eligible poses | Poses without T1 | Eligible pairs (lat / ht / diag) | (c) pairs (lat / ht / diag) | Contact-free (c) pairs |
| --- | ---: | --- | --- | --- | --- |
| K0-a | 9 | — | 9 / 9 / 18 | 0 / 0 / 0 | 0 / 0 / 0 |
| K0-b | 9 | — | 9 / 9 / 18 | 4 / 6 / 14 | 4 / 6 / 14 |
| K1-a | 7 | (+0, −10), (+10, +10) | 5 / 5 / 11 | 0 / 4 / 8 | 0 / 4 / 8 |
| K1-b | 5 | (−10, −10), (+0, +0), (+10, −10), (+10, +0) | 3 / 2 / 5 | 0 / 1 / 3 | 0 / 1 / 3 |
| K1-c | 8 | (+10, −10) | 7 / 7 / 14 | 0 / 0 / 1 | 1 / 2 / 6 |
| K2-a | 8 | (+0, −10) | 7 / 7 / 14 | 0 / 4 / 8 | 0 / 5 / 9 |
| K2-b | 9 | — | 9 / 9 / 18 | 4 / 5 / 10 | 4 / 5 / 10 |
| K2-c | 7 | (−10, −10), (+10, −10) | 6 / 5 / 10 | 3 / 4 / 7 | 3 / 4 / 7 |
| K3-a | 8 | (+0, −10) | 7 / 7 / 14 | 2 / 5 / 6 | 2 / 5 / 7 |
| K3-b | 9 | — | 9 / 9 / 18 | 2 / 4 / 8 | 2 / 4 / 8 |
| NONE-a | 8 | (+0, −10) | 7 / 7 / 14 | 0 / 0 / 0 | 0 / 0 / 0 |
| NONE-b | 9 | — | 9 / 9 / 18 | 0 / 0 / 0 | 0 / 0 / 0 |
| All | 96 / 108 | | 87 / 85 / 172 | 15 / 33 / 65 | 16 / 36 / 72 |

The primary (c) rate is 15/87 for lateral-only pairs, 33/85 for height-only and 65/172 for diagonal.

#### What the (c) pairs are made of

- **Empty-V pairs.** 47 of the 113 primary (c) pairs have an empty V at one of the two poses. The other 66 have nonempty verified sets at both poses.
- **K3-b.** Every one of its (c) pairs is of the empty type. Its V is empty at 7 of 9 poses.
- **Roots with a both-nonempty pair.** Eight roots have at least one (c) pair with both sets nonempty under the primary class. Under the contact-free class it is seven: 51 of 124 pairs have one empty side, and K1-b no longer has a both-nonempty pair.
- **K1-c.** It qualifies through one diagonal pair under the primary class and through 9 pairs under contact-free.
- **K0-a, NONE-a and NONE-b** have no (c) pair. Their V is constant: the same two candidates at every pose for K0-a, and ∅ for the NONE roots.

#### Empty-shelf T1 failures

All 37 non-VERIFIED T1 rows are UNKNOWN with no feasible grasp. Their grasp reasons name the virtual `arm_ceiling` 225 times and the floor board 184 times. The rest are out-of-reach and IK classes.

K1-b fails T1 at the nominal pose under all three seeds. Two other tests do succeed there for K1-b:

- T4 verified K = 1.
- The sealed RIMOR Y-phase target transfer succeeds.

In K1-b the target is 42 mm shorter than the tallest object. The T1 scene therefore has a virtual arm ceiling 42 mm lower than the cluttered scene (protocol: ceiling = floor + tallest present object + 0.10 m). T1 eligibility is consequently not a pure "target reachable on an empty shelf" test. It is reported, not changed.

## 5. RIMOR comparison

`python -m vheight.p2.rimor_xy --summarize --pilot <pilot>` ran on the compute host in a fresh directory. It read a byte-identical copy of the T6 `runs.jsonl` (`b9f73b87…6b47`), and the original `runs/` directory was left untouched. The resulting `comparison.csv` (108 rows), `summary.md` and `outcomes.png` are in the gitignored `experiments/p2/rimor/compare/` with checksums.

Definitions used in this section:

- **Teacher verified at p:** any VERIFIED T3, T4 or T5 row at that pose under any seed.
- **Teacher candidate set:** T5 includes RIMOR's sealed sequence as one candidate under the teacher's carried-state semantics, so the two sides are not independent.
- **K relation:** RIMOR's sealed relocation count is compared with the T4 best-found value, as in `comparison.csv`, and with the broader bound in brackets (section 3).

| Root | Decision, sealed K | RIMOR VERIFIED poses: any seed / all seeds | Teacher verified at p | RIMOR K vs T4 best-found: equal / longer / shorter / no bound | RIMOR K vs broader bound: equal / longer / shorter / no bound |
| --- | --- | --- | --- | --- | --- |
| K0-a | NOOP, 0 | 9 / 9 | 9 | NOOP supported by T3 at 9/9 | same |
| K0-b | REPAIR, 2 | 7 / 7 | 8 | 3 / 4 / 0 / 2 | 4 / 4 / 0 / 1 |
| K1-a | REPAIR, 3 | 4 / 4 | 4 | 0 / 3 / 0 / 6 | 1 / 3 / 0 / 5 |
| K1-b | REPAIR, 2 | 7 / 7 | 9 | 0 / 7 / 0 / 2 | 2 / 7 / 0 / 0 |
| K1-c | REPAIR, 1 | 9 / 9 | 9 | 9 / 0 / 0 / 0 | same |
| K2-a | REPAIR, 2 | 8 / 8 | 8 | 7 / 0 / 0 / 2 | 8 / 0 / 0 / 1 |
| K2-b | REPAIR, 2 | 9 / 8 | 9 | 7 / 1 / 0 / 1 | 8 / 1 / 0 / 0 |
| K2-c | REPAIR, 3 | 4 / 4 | 6 | 2 / 4 / 0 / 3 | 1 / 5 / 0 / 3; at (+0, +10), equal to T4's 3 but longer than a verified two-step T5 candidate |
| K3-a | REPAIR, 3 | 8 / 7 | 9 | 7 / 1 / 0 / 1 | 8 / 1 / 0 / 0 |
| K3-b | REPAIR, 3 | 0 / 0 | 2 | 2 / 0 / 0 / 7 | same |
| NONE-a | ABSTAIN | — | 0 | ABSTAIN not contradicted at 9/9 | same |
| NONE-b | ABSTAIN | — | 0 | ABSTAIN not contradicted at 9/9 | same |

**Across the 81 REPAIR (root, pose) cells:**

| RIMOR X/Y result | Teacher verified | Cells |
| --- | --- | ---: |
| Succeeded under all three seeds | yes | 54 |
| Succeeded under some seeds | yes | 2 (K2-b at (−10, −10), K3-a at (+0, −10)) |
| Failed under every seed | yes | 8 |
| Failed under every seed | no | 17 |

RIMOR never succeeded at a pose where the teacher found nothing.

**K relation across the 81 cells:**

| Comparison | Equal | Longer | Shorter | No teacher bound |
| --- | ---: | ---: | ---: | ---: |
| vs T4 best-found | 37 | 20 | 0 | 24 |
| vs broader bound | 43 | 21 | 0 | 17 |

RIMOR's sealed sequence is never shorter than the teacher's best-found value. "Longer" compares with an upper bound, so it does not show that RIMOR is suboptimal at that pose. The sealed sequence is pose-invariant and K0-b's sealed REPAIR uses two relocations, while the teacher verified K = 0 at (−10, +0) and (+0, +0).

**NOOP (K0-a)** is supported at 9/9 poses: T3 is VERIFIED and RIMOR X/Y succeeds under all seeds. **ABSTAIN (NONE-a, NONE-b)** is not contradicted at 18/18 root-poses, because the teacher found no verified retrieval. This is not support: every NONE outcome is UNKNOWN, and T5 sampled only 40 of 157 candidates.

The eight cells where RIMOR failed and the teacher verified were:

- K0-b at (+0, −10).
- K1-b at (−10, −10) and (+0, −10).
- K2-c at (−10, −10) and (+0, +10).
- K3-a at (−10, +10).
- K3-b at (+0, +0) and (+10, +0). K3-b's sealed outcome is FAIL_X even at nominal.

## 6. Post-hoc diagnostic D1 (isolated failing actions)

**Post-hoc diagnostic.** The lead declared D1 after seeing the gate statistics. It does not change, replace or reinterpret the A4 gate. Its question is whether the (c) effects are explained by single-action reachability (the REFORMULATE condition) rather than clutter interaction.

### Method

The code is `vheight.p2.diag_isolation`, with unit tests on synthetic inputs in `tests/test_p2_diag_isolation.py`.

1. **Select failing steps.** For each primary (c) pair (p, q), take both directions: candidates in V(p) \ V(q) failing at q, and V(q) \ V(p) failing at p. This gives 466 candidate instances. For each instance, read the failing step from the seed-0 T5 row at the failing pose: its object, its cell before that step (following earlier steps of the sequence), its destination and its failure kind. Every instance had a step record.
2. **Collect distinct actions.** The instances map to 61 distinct (root, failing pose, object, source cell, destination) actions. 27 of them are target steps. Each target step is classified from the pilot T1 rows at the failing pose under seeds 0–2, without re-execution. The other 34 relocation actions were executed alone, with only that object on the shelf at its pre-step cell, starting from `q_ref`, under seeds 0–2. These runs used the teacher's `query` and `settle` and the harness end-cell / |z| ≤ 0.01 m checks, with the A3 audit on. No other objects means no displacement check.
3. **Classify each action.**
   - **ISOLATED_OK:** verified alone under some seed.
   - **ISOLATED_FAIL:** failed under all three seeds with no ADMIN_WALL.
   - **UNRESOLVED:** otherwise.
4. **Parity of the isolation instrument.** Before the run, executing the target alone with `run_action` reproduced 24 of 24 pilot T1 rows (8 root-poses × 3 seeds): outcome, witness IDs and A3 assurance all matched.

### Results

| Scope | ISOLATED_OK | ISOLATED_FAIL | UNRESOLVED |
| --- | ---: | ---: | ---: |
| All 61 distinct actions | 48 | 13 | 0 |
| 34 relocation actions | 21 | 13 | 0 |
| All 466 instances | 343 | 123 | 0 |
| 316 relocation-step instances | 193 | 123 | 0 |
| 150 target-step instances | 150 | 0 | 0 |

Target-step failures are ISOLATED_OK by construction: (c) requires T1 VERIFIED at both poses, and T1 is the isolated target action. The relocation rows are the informative part.

Isolated outcomes were seed-consistent. Every relocation action verified under 3 of 3 seeds or under 0 of 3.

Per root. ISOLATED_FAIL is shown as a fraction of relocation actions, then as a fraction of relocation-step instances:

| Root | Relocation actions ISOLATED_FAIL | Relocation instances ISOLATED_FAIL | Target-step instances (all ISOLATED_OK) |
| --- | --- | --- | ---: |
| K0-b | 3/5 | 10/16 | 40 |
| K1-a | 1/3 | 11/33 | 8 |
| K1-b | 0/0 | 0/0 | 12 |
| K1-c | 1/2 | 2/3 | 0 |
| K2-a | 0/3 | 0/40 | 30 |
| K2-b | 3/7 | 38/74 | 15 |
| K2-c | 2/4 | 50/99 | 18 |
| K3-a | 0/5 | 0/33 | 17 |
| K3-b | 3/5 | 12/18 | 10 |
| All | 13/34 | 123/316 | 150 |

All 466 instances by pair type, as relocation FAIL / relocation OK / target OK:

| Pair type | Relocation FAIL | Relocation OK | Target OK |
| --- | ---: | ---: | ---: |
| Lateral-only | 17 | 16 | 18 |
| Height-only | 35 | 66 | 45 |
| Diagonal | 71 | 111 | 87 |

Failing poses of the 13 ISOLATED_FAIL actions: 11 are at h = −10 cm and 2 are at (+10, +10).

**Original failing steps (seed 0, 466 instances).**

- 432 were grasp-query failures ("no feasible side grasp", all 32 grasps failing). 34 were EXECUTION_NOT_VERIFIED. All 34 EXECUTION_NOT_VERIFIED instances are ISOLATED_OK.
- By step role: 316 relocation steps and 150 target steps.
- Pooled per-grasp reason classes over the 432 query failures, using the P2_E1_harness reason table:

| Reason class | Grasps |
| --- | ---: |
| GRASP_POSE_OUT_OF_REACH | 6,729 |
| OBJECT_HIT | 3,934 |
| STRUCTURE_HIT | 1,911 |
| CARRY_OVERLAP | 976 |
| OUT_OF_REACH | 144 |
| IK_BRANCH_JUMP | 73 |
| NO_SIDEWAYS_ROUTE | 50 |
| FREE_MOVE_NO_ROUTE | 7 |

- Every one of the 432 query failures had at least one OBJECT_HIT grasp. Of these, 123 are ISOLATED_FAIL and 309 ISOLATED_OK.
- The isolated failures carry no OBJECT_HIT or CARRY_OVERLAP reasons. Their reasons are STRUCTURE_HIT 615, GRASP_POSE_OUT_OF_REACH 594, OUT_OF_REACH 24 and IK_BRANCH_JUMP 15. The structure hits name the virtual `arm_ceiling` 378 times and the floor board 219 times.

### D1 limitations

- **Virtual arm ceiling.** In isolation the teacher's planner-only arm ceiling follows the single present object, not the tallest object in the scene. The isolated ceiling was lower in 21 of the 34 relocation actions: 10 of the 13 ISOLATED_FAIL and 11 of the 21 ISOLATED_OK. The reductions range from 2.2 mm to 66.7 mm. Because isolated failures cite the arm ceiling often, part of ISOLATED_FAIL may come from this lowered ceiling rather than from reachability at the original ceiling. ISOLATED_FAIL is therefore an upper bound on "single-action reachability" explanations within D1. ISOLATED_OK is not affected in that direction.
- **Isolated start.** The arm starts from `q_ref`, not from the carried arm state. ISOLATED_OK therefore covers both clutter and carried-state dependence and does not separate them.
- **Seeds and finite search.** Only seed-0 failing steps were read, and a candidate's failing step under seeds 1–2 may differ. ISOLATED_FAIL is a finite-sampler result (UNKNOWN class), not infeasibility.

## 7. A3 contact audit

From the finalizer `summary.md`, verified with the local copy:

| Test | Audited actions | Actions with selected contact | VERIFIED contact-free / with contact | Verified rows with depth >0 / >0.5 / >1 mm | Max depth, all actions (mm) |
| --- | ---: | ---: | --- | --- | ---: |
| T1 | 287 | 8 | 279 / 8 | 8 / 0 / 0 | 0.443 |
| T3 | 33 | 1 | 32 / 1 | 1 / 0 / 0 | 0.006 |
| T4 | 1,409 | 50 | — | — | 3.264 |
| T5 | 6,434 | 234 | 747 / 88 | 88 / 3 / 3 | 3.264 |

- **By group.** Actions with contact split as 291 robot–shelf, 0 robot–non-handled object and 2 handled object–other.
- **VERIFIED_CONTACT_FREE restriction.** Restricting V to VERIFIED_CONTACT_FREE leaves the root counts unchanged. It increases (c) pairs from 113 to 124 and lowers the noise-floor Jaccard from 0.967 to 0.877 (section 4).
- **D1 isolated runs.** Of the 63 VERIFIED rows, 60 are contact-free and 3 have contact.

## 8. Resources

- **Pilot.**
  - Scheduler wall 4.416 h and CPU 43.43 h, under `nice 10`.
  - At most 10 simultaneous workers. The protocol allows 12 and the launcher caps at 10.
  - Minimum sampled host free RAM 29.02 GiB, maximum worker RSS 618.7 MiB, no ADMIN_WALL rows.
  - Median T5 job wall 13.5 s.
- **RIMOR comparison.** Summarization only, with no simulation.
- **D1.**
  - 102 isolated jobs (34 actions × 3 seeds) under `nice 10` with 8 workers. They took about 2.5 min elapsed and 0.29 h summed job wall.
  - The longest job took 29.7 s against the 1,800 s cap, and peak worker RSS was 687 MiB. Before each submission the runner checked MemAvailable ≥ 9 GiB. Host snapshots before and after the run showed about 121 GiB available.
  - The parity check was 24 jobs taking about 27 s elapsed.
  - No sampling was needed because the action count was far below the 2 h budget.
  - All remote processes started by this task have exited. Another session's unrelated figure job was left untouched.
- MuJoCo ran only on the compute host.

## 9. Deviations and notes

- **Execution commit.** The pilot ran at `ded16ec`. The same pilot code is on main as `bca169c`, `eee95e9` and `eceb913`. The executed `src/` and `configs/` match this branch byte-for-byte apart from later additions (section 1).
- **T1 seeds.** The lead directed T1 seeds 1–2 in addition to the protocol's seed-0 T1. T1 eligibility for (c) uses "VERIFIED under any seed", as `gate.py` implements.
- **Reruns.** A4(1) replaced matched controls with full seed 1–2 reruns of T3, T4 and every T5 candidate, so no controls were selected.
- **D1 is post-hoc.** The lead declared it after the gate statistics. Its isolated scene lowers the virtual arm ceiling for shorter objects, as T1 does (section 6).
- **No reruns or modification.** No pilot or T6 row was rerun or modified. The RIMOR comparison read a copy of `runs.jsonl`.
- **Unreferenced witnesses.** The witness store has 4,848 files and the rows reference 4,418 of them. The unreferenced witnesses come from unrecorded T4 search attempts in the shared content-addressed store, and all pass the host checksum.

## Reproduction

The compute host uses the pinned interpreter and teacher export from `P2_E1_harness.md`, with `PYTHONPATH=src MUJOCO_GL=egl OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1`:

```sh
nice -n 10 "$P2_PYTHON" -B -m vheight.p2.diag_isolation gate   --pilot "$PILOT" --inputs "$FROZEN_INPUTS" --out "$D1"
nice -n 10 "$P2_PYTHON" -B -m vheight.p2.diag_isolation plan   --pilot "$PILOT" --inputs "$FROZEN_INPUTS" --out "$D1"
nice -n 10 "$P2_PYTHON" -B -m vheight.p2.diag_isolation parity --pilot "$PILOT" --inputs "$FROZEN_INPUTS" --out "$D1" --workers 8
nice -n 10 "$P2_PYTHON" -B -m vheight.p2.diag_isolation run    --pilot "$PILOT" --inputs "$FROZEN_INPUTS" --out "$D1" --workers 8
nice -n 10 "$P2_PYTHON" -B -m vheight.p2.diag_isolation report --pilot "$PILOT" --inputs "$FROZEN_INPUTS" --out "$D1"
nice -n 10 "$P2_PYTHON" -B -m vheight.p2.rimor_xy --inputs "$FROZEN_INPUTS" --out "$COMPARE" --summarize --pilot "$PILOT"  # $COMPARE holds a copy of runs.jsonl
PYTHONPATH=src python3 -B -m unittest discover -s tests
```

The `gate`, `plan` and `report` commands need no MuJoCo, and the local `plan.json` is byte-identical to the host's (`5999e806…`). The D1 outputs (`gate_check.json`, `plan.json`, `parity.json`, `isolated.jsonl`, `report.json`, `run.log`, plus `SHA256SUMS`) are in the gitignored `experiments/p2/d1/`. `gate` and `plan` were executed at `588b717`, and `parity` and `run` at `f1d2c5d`. `f1d2c5d` changes only the parity selection. The final `report` ran at `7b083f5`, which only adds report splits. The local suite runs 38 tests and skips 5 MuJoCo-dependent tests. On the host, all 38 pass.
