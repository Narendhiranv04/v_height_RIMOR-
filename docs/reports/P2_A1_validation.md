# P2-A1: independent validation and falsification attempt of the P2 matched-pose pilot

Task P2-A1, SOL_VALIDATOR role, run by `claude-opus-5-5` at medium reasoning. The auditor did not produce the work under test. Nothing in the harness, the pilot records or the existing reports was modified. Roots are named by stratum label (K0-a … NONE-b), using the convention of `P2_E1_pilot.md`. Poses are given as (lateral u, shelf height h) in cm. Base: `main` at `5e328c8`.

## Verdict table

| # | Check | Verdict | Key evidence |
| --- | --- | --- | --- |
| 1 | Provenance | **PASS** | Protocol SHA-256 is `a1159fee…1fc73`. The candidate file (`7f3246…24e5`) was created 7 s before the first shard file, and it is the only candidate hash in all 7,506 rows. All `SHA256SUMS` lists verify. The executed code is byte-identical to `5e328c8`. Paired design: 0 defects. |
| 2 | Independent replay of 6 (c) effects | **PASS** | 12 of 12 executions match the recorded outcome, failed step and witness ID list exactly. |
| 3 | Falsification by alternative search | **PASS for RRT noise; UNRESOLVED for IK seeding** | Seeds 3–7 at the failing pose turned 0 of 60 runs (0 of 12 cells) VERIFIED. A 4× RRT budget turned 0 of 12 VERIFIED. No IK-seed knob exists: IK seeding is fixed in source. |
| 4 | T1 confound | **PASS** (claims reproduced) | Loose eligibility (T1 OR any verified retrieval): 9 of 12 roots, with 140 (c) pairs instead of 113. Strictest variant: 8 roots. 47 of 113 (c) pairs have an empty V; without them, 8 roots remain. |
| 5 | D1 audit | **PASS** | 4 actions × 3 seeds: 12 of 12 match outcome and witnesses. 21/13 OK/FAIL and the ceiling split (10/3/11/10, 2.2–66.7 mm) are confirmed. |
| 6 | RIMOR comparison | **PASS** | 2 of 2 rows match the X/Y status and every witness ID. The REPAIR cells contain no pose where RIMOR succeeded and the teacher found nothing; the cell table is 54/2/8/17 as claimed. |
| 7 | Counting | **PASS** | Every class-count cell of `P2_E1_pilot.md` §2 recomputes exactly. There are 0 DOMAIN_EXHAUSTED and 0 CERTIFIED_INFEASIBLE rows. Neither report describes an UNKNOWN as infeasible. |

**Claims under test**

| Claim | Recomputed |
| --- | --- |
| A4 frozen gate (c) roots | 9 of 12 (113 pairs) |
| A4 frozen gate (a)/(b) roots | 0/0 |
| Within-pose cross-seed Jaccard | 0.9668 (324 pairs) |
| Adjacent Jaccard | 0.6822 (144 pairs) |
| Extreme Jaccard | 0.6507 (192 pairs) |
| Median T4 seed-0 wall | 110.83 s (108 jobs) |
| Contact-free (c) | 9 roots, 124 pairs |
| Contact-free noise floor | 0.8775 |
| D1 relocation actions OK / FAIL | 21 / 13 |
| RIMOR success where the teacher found nothing | 0 cells |

Every value equals the report.

**Overall.** The audit found no defect in the recorded evidence. The (c) pose effects reproduce exactly. Within the teacher's stochastic component (RRT query seed and RRT budget), the effects are **not** sampler noise: 0 flips in 72 alternative-search runs. They stay above the GO threshold of 3 roots under every eligibility and restriction variant tried, with a minimum of 5. The findings below concern what the evidence can and cannot support, not its correctness.

## Severity-ranked findings

1. **MAJOR (interpretation). Seed reruns probe only the RRT, while the dominant failure classes are seed-invariant.**
   - The teacher's `query(seed)` passes the seed only to RRT-Connect and to shortcutting: `plan_carry_xy`, `plan_free_move` and `shortcut`.
   - IK candidates come from fixed seeds: `q_home`, `q_ready`, three base-yaw seeds and 12 perturbations from `np.random.default_rng(7)` in `ik_candidates`. `ik_pose` also uses fixed seeds.
   - Over the 432 failing grasp queries of D1, only 57 of 13,824 per-grasp reasons are RRT-dependent (FREE_MOVE_NO_ROUTE 7, NO_SIDEWAYS_ROUTE 50), or 0.4%. The rest are GRASP_POSE_OUT_OF_REACH, OBJECT_HIT, STRUCTURE_HIT, CARRY_OVERLAP, OUT_OF_REACH and IK_BRANCH_JUMP. These are deterministic given the fixed IK seeds and the pose.
   - Consequently, the A4 seed 1–2 reruns, the 0.967 "noise floor" and this audit's seeds 3–7 all measure RRT variability only. "Reproducible after reruns" does not exclude a pose-dependent IK-sampler artifact.
   - The shelf translation changes the IK problem while the IK seeds stay fixed, so a different seed set could find a collision-free branch.
   - No knob exposes IK seeding without editing source. `env.n_branches` (4) caps how many IK branches are tried, not how they are seeded. The audit did not edit the teacher.
   - **IK branch seeding is fixed in source (seed 7) and remains an unexplored alternative.** The pose effects are certified only relative to this fixed IK sampler.

2. **MAJOR (interpretation). "Adjacent > extreme" is marginal and not root-consistent.**
   - The pooled means are 0.682 vs 0.651, a difference of 0.032.
   - The three constant-V roots (K0-a, NONE-a, NONE-b) add Jaccard 1.0 to both sides. Over the 9 roots whose V varies, the means are 0.576 vs 0.534.
   - Adjacent exceeds extreme in only **5 of those 9 roots**: K0-b, K1-b, K2-a, K2-c and K3-a. The reverse holds in K1-a (0.333 vs 0.547), K1-c, K2-b and K3-b (0.583 vs 0.812).
   - The A4 definition is met literally. A reader should not take it as evidence of smooth pose structure.

3. **MODERATE. The (c) effects concentrate in shelf-height changes and in the h = −10 cm row, which is where static reach and the virtual arm ceiling bind.** The frozen (c) pairs, restricted after the fact:

   | Restriction | Roots | (c) pairs |
   | --- | ---: | ---: |
   | Lateral-only pairs | 5 | 15 |
   | Height-only pairs | 8 | 33 |
   | Excluding any pose with h = −10 | 6 | 51 |
   | Same, with both V nonempty | 5 | 35 |
   | Pairs touching nominal (0, 0) | 7 | 31 |

   - Every restriction stays at 3 roots or more.
   - Combined with D1, where 11 of 13 ISOLATED_FAIL actions are at h = −10, the share of effects explained by static reachability (REFORMULATE) is not small. The lead should weigh it explicitly.

4. **MODERATE (D1 scope). Ceiling confound.** Only 3 of the 13 ISOLATED_FAIL relocation actions have an unlowered isolated arm ceiling. The other 10 may fail because of the lower virtual ceiling in isolation. `P2_E1_pilot.md` §6 reports this correctly, and in the right direction: ISOLATED_FAIL is an upper bound. The audit confirms 10/3/11/10 (FAIL-lowered / FAIL-not / OK-lowered / OK-not) and reductions from 2.2 to 66.7 mm. One clean ISOLATED_FAIL action was re-executed (K1-a at (−10, −10), ceiling not lowered), and it reproduced.

5. **MINOR. The noise floor is inflated by empty sets.** 110 of the 324 within-pose seed pairs compare ∅ with ∅, and each contributes Jaccard 1. Excluding them, the floor is 0.950 over 214 pairs. The floor stays well above the 0.5 threshold, so (c) is unaffected.

6. **MINOR. The raw `legacy_kind` field reads CERTIFIED.** 4,619 raw rows carry the source's mislabel `legacy_kind: "CERTIFIED"`. The harness classifies every one of them as UNKNOWN, and neither report uses the field. Downstream readers of the JSONL could still misread it, so it should be documented beside the data.

7. **INFO. Two analysis files were added to the code snapshot after launch.**
   - `src/vheight/p2/gate.py` and `pilot_report.py` were added to the executed code snapshot at 18:57, after launch at 18:43. They are finalizer and analysis code, not execution code. Execution files (`run.py`, `teacher.py`, `pilot.py`, `protocol.py`, `contact.py`, adapter, source) carry the 18:42 snapshot time and are unchanged from `ded16ec` to `5e328c8`.
   - All 21 snapshot files (17 in `src/` and `configs/`, plus 4 tests) are byte-identical to `5e328c8`.

8. **INFO (auditor's own defect, corrected).**
   - In the first run of the audit executor, the supplementary 4× budget job set the module constant `bd_3dt.RRT_ITERS = 20000`. Worker processes are reused, so the value leaked into later jobs in the same worker.
   - It surfaced as a witness mismatch on the RIMOR FAIL_Y row, while the status still matched. A fresh-process rerun matched the recorded witnesses exactly, and setting RRT_ITERS = 20000 reproduced the mismatched IDs.
   - The executor now sets the budget on every job and asserts the pinned value of 5000. All 98 jobs were rerun, and every number in this report comes from that clean rerun. The contaminated v1 output (`results_v1_contaminated.jsonl`) is kept on the host but unused.
   - Side observation: the RRT witness changes with `max_iters` even when a path is found within 5,000 iterations. RRT output is budget-dependent, which matters for any future budget experiment.

No falsifying example was found.

## Check details

### 1. Provenance

- **Protocol.** `configs/p1_p2_protocol.yaml` SHA-256 is `a1159fee9cdaf20beb54562585ad12a12be170cbe02deabd99d393d7f8d1fc73`, both in the host code snapshot and at `5e328c8`. It equals `run.A4_SHA`. Every row's `input_hashes.protocol` equals it.
- **Candidate freeze order.**
  - `candidates.json` and `candidates.sha256.json` have birth time = mtime = 18:43:05.30. They are written once with `open("x")`, and any re-freeze must match byte-for-byte.
  - The earliest shard birth time is 18:43:12. Line 1 of `driver.log` is `candidates_sha256=7f3246…24e5`, and line 2 is `seed=0 shards_remaining=108 of 108`, a single launch with no prior shard.
  - All 7,506 rows carry the single candidate hash `7f3246969a7e…24e5`.
- **Checksums.**
  - Host: frozen inputs, 21/21 OK. `SHA256SUMS` is `82539f0f…7f03`, which equals the rows' `input_sha256sums`, and the manifest is `c579c67d…8401`.
  - Host: pilot, 5,183/5,183 OK, with `SHA256SUMS` `b1225b92…0b10`. D1 `SHA256SUMS` is OK. T6 `runs.jsonl` is `b9f73b87…6b47`.
  - Local: the 335 non-witness pilot entries are OK, D1 is OK, and `runs.jsonl` has the same hash.
  - The audit's analysis output is byte-identical whether computed from the host originals or from the local copies: `a17f786b…280a`.
- **Code identity.** Every file of the executed snapshot (`src/`, `configs/`) is `cmp`-identical to `5e328c8`. `git diff ded16ec 5e328c8` is empty for the execution files (see finding 7).
- **Paired design.** For every root × 9 poses × seeds 0–2, the T5 candidate set equals the frozen set exactly, and T1, T3 and T4 occur exactly once. `input_hashes` and `commit` are constant within each root. Total defects: 0. Budgets are carried by the frozen root records, which `verify_inputs` checks (RRT 5000, seq tries 8, pool cap). The audit executor asserted the pinned source value `RRT_ITERS == 5000` in every worker.

### 2. Independent replay (seed 0)

The selection is deterministic. Candidate instances that are VERIFIED at p under all 3 seeds and absent from V(q) (439 such instances over the unique (c) pairs) are ordered by `sha256("p2a1:"+root|p|q|candidate)`. Picks go round-robin over pair types, preferring unused roots.

| Root | Type | p → q | K | p: recorded / observed | q: recorded / observed | Witnesses match |
| --- | --- | --- | ---: | --- | --- | --- |
| K2-c | lateral | (+0, +10) → (−10, +10) | 2 | V / V | U / U (step 0) | yes / yes |
| K2-b | height | (+0, +0) → (+0, +10) | 2 | V / V | U / U (step 0) | yes / yes |
| K3-a | diagonal | (+10, +0) → (+0, +10) | 3 | V / V | U / U (step 2) | yes / yes |
| K0-b | lateral | (−10, +0) → (+10, +0) | 0 | V / V | U / U (target) | yes / yes |
| K2-a | height | (+10, +0) → (+10, −10) | 3 | V / V | U / U (step 1, EXECUTION_NOT_VERIFIED) | yes / yes |
| K1-a | diagonal | (+0, +0) → (−10, −10) | 3 | V / V | U / U (step 2) | yes / yes |

V = VERIFIED, U = UNKNOWN. In every case the failed step also matches.

### 3. Alternative search at the failing pose

The 6 cells above plus 6 more come from the same ordered pool, chosen to spread roots. Each cell ran with new query seeds 3–7, and once more with seed 0 and `RRT_ITERS = 20000` (4×; supplementary, outside the frozen budget).

| Root | Type | q | K | Seed-0 failing step | Failing step under seeds 3–7 | VERIFIED under seeds 3–7 | 4× budget |
| --- | --- | --- | ---: | --- | --- | ---: | --- |
| K2-c | lateral | (−10, +10) | 2 | 0 | 0,0,0,0,0 | 0/5 | U |
| K2-b | height | (+0, +10) | 2 | 0 | 0,0,0,0,0 | 0/5 | U |
| K3-a | diagonal | (+0, +10) | 3 | 2 | 2,2,2,2,2 | 0/5 | U |
| K0-b | lateral | (+10, +0) | 0 | target | target ×5 | 0/5 | U |
| K2-a | height | (+10, −10) | 3 | 1 (execution) | 1, target, target, target, 1 | 0/5 | U |
| K1-a | diagonal | (−10, −10) | 3 | 2 | 2,2,2,2,2 | 0/5 | U |
| K3-b | diagonal | (+0, −10) | 3 | 0 | 0,0,0,0,0 | 0/5 | U |
| K1-b | diagonal | (+0, −10) | 2 | target | target ×5 | 0/5 | U |
| K1-c | diagonal | (+0, −10) | 2 | 0 | 0,0,0,0,0 | 0/5 | U |
| K0-b | diagonal | (+10, +10) | 1 | target | target ×5 | 0/5 | U |
| K2-b | lateral | (+10, +0) | 2 | 0 | 0,0,0,0,0 | 0/5 | U |
| K2-c | diagonal | (+0, −10) | 3 | 0 | 0,0,0,0,0 | 0/5 | U |

**Flip count: 0 of 60 seed runs, 0 of 12 cells. 4× budget: 0 of 12.**

- K2-a is the only cell where the seed changed the failure. Its seed-0 relocation physics miss (z error −51 mm) became a target-step failure under seeds 4–6.
- **Selection bias.** The cells were chosen as failing under all 3 recorded seeds. 439 of the 466 asymmetric D1 instances (94%) are of this all-seed-stable kind.
- Knobs available without editing source:
  - the query `seed`, which reaches the RRT only;
  - the module constant `bd_3dt.RRT_ITERS`;
  - `MAX_SEQ_TRIES` and `POOL_CAP`, which govern T4 search only;
  - `env.n_branches`, the number of IK branches tried.
- None of these knobs seeds the IK (finding 1).

### 4. T1 confound

The (c) root count was recomputed with `vheight.p2.gate.gate_statistics`. Only the T1 rows' outcome was rewritten to express each eligibility rule.

| Eligibility rule | Eligible poses | (c) roots | (c) pairs |
| --- | ---: | ---: | ---: |
| Frozen: T1 VERIFIED under any seed | 96 | **9** | 113 |
| Loose: T1 OR any verified T3/T4/T5 at the pose | 104 | **9** | 140 |
| No T1 filter | 108 | 9 | 152 |
| Strict: T1 VERIFIED under all 3 seeds | 95 | 9 | 113 |
| Strict: T1 at seed 0 only (the protocol's original T1) | 96 | 9 | 113 |
| Strict: T1 AND verified retrieval at the pose | 65 | 8 (drops K3-b) | 70 |

- Eight root-poses fail T1 but have a verified retrieval: K1-b at (−10, −10), (+0, +0), (+10, −10) and (+10, +0); K1-c at (+10, −10); K2-a at (+0, −10); K2-c at (−10, −10); K3-a at (+0, −10).
- Loosening adds 27 pairs but no root. The remaining three roots have constant V.
- **Empty-V pairs.** 47 of 113 (c) pairs are confirmed to have an empty V on one side. Excluding them leaves 8 roots (K3-b drops) and 66 pairs: 11 lateral, 19 height and 36 diagonal. Loose eligibility combined with this exclusion also gives 8 roots.

### 5. D1 audit

The audit executor rebuilds the single-object scene: `build_at` with only that object at its pre-step cell, `settle`, one teacher `query` from `q_ref`, the teacher's end-cell and |z| checks, and `run_plan`. Selection: hash-ordered, one action per root.

| Action | Recorded | Seeds 0/1/2 observed | Witnesses match | Isolated ceiling lowered |
| --- | --- | --- | --- | --- |
| K1-a at (−10, −10) | ISOLATED_FAIL | U/U/U | yes (none) | no |
| K3-b at (+10, +10) | ISOLATED_FAIL | U/U/U | yes (none) | yes |
| K3-a at (−10, +10) | ISOLATED_OK | V/V/V | 3/3 | no |
| K2-b at (−10, +10) | ISOLATED_OK | V/V/V | 3/3 | yes |

Results: 12 of 12 match. The totals 21 OK / 13 FAIL out of 34 relocation actions recompute from `plan.json` and `isolated.jsonl`. The ceiling-confound reporting is accurate (finding 4).

### 6. RIMOR comparison

The audit's X/Y executor follows the benchmark protocol:

- **X phase.** The relocations run from the initial cells. A connector `plan_free_move` returns the arm to `q_ready`, then a gripper open and 200 waits. The connector is checked against dq ≤ 0.02, push ≤ 4 mm, the cells, the held object and robot–object contacts.
- **Y phase.** A fresh environment is settled at the X endpoint cells, and the target moves from `q_ready`.

| Row | Recorded | Observed | Witness IDs |
| --- | --- | --- | --- |
| K1-b at (+10, −10), seed 1 | SUCCESS | SUCCESS | 4/4 identical |
| K1-b at (−10, −10), seed 2 (the teacher verified at this pose) | FAIL_Y | FAIL_Y | 3/3 identical (clean rerun) |

From the 270 T6 rows, the 81 REPAIR cells split into 54 all-seed successes, 2 partial successes, 8 failures where the teacher verified something and 17 failures where it found nothing. No REPAIR cell is VERIFIED where no T3, T4 or T5 row is VERIFIED. Rows by decision, status and outcome:

| Decision | Status | Outcome | Rows |
| --- | --- | --- | ---: |
| NOOP | SUCCESS | VERIFIED | 27 |
| REPAIR | SUCCESS | VERIFIED | 166 |
| REPAIR | FAIL_X | UNKNOWN | 51 |
| REPAIR | FAIL_Y | UNKNOWN | 26 |

### 7. Counting

- Every stratum × test cell of the §2 table in `P2_E1_pilot.md` recomputes from the raw JSONL. Examples: All T5 835/0/5,483/0/0 and All T1 287/0/37/0/0.
- VERIFIED by seed is T5 280/278/277, T4 66/66/66, T1 96/96/95 and T3 11/11/11.
- Outcomes outside the five classes: 0. DOMAIN_EXHAUSTED: 0. CERTIFIED_INFEASIBLE: 0.
- Every non-VERIFIED row in either report is called UNKNOWN or "no verified retrieval found". Section 3 of the pilot report explicitly states "It is not an infeasibility claim". D1 states "not infeasibility". `P2_E2_rimor.md` uses "rejected" and "failed" for sampler and execution outcomes, and never "infeasible".

## Commands

Host interpreter and teacher export are as in `P2_E1_harness.md` (`$P2_PYTHON`, `$RIMOR_TEACHER_SNAPSHOT`). Each run used `MUJOCO_GL=egl OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1` and `nice -n 10`. The audit work directory is `$A1`, holding a copy of `src/` and `validation/p2a1/`.

```sh
# no MuJoCo (run both locally on the copies and on the host originals; outputs byte-identical)
python3 -B validation/p2a1/analyze.py --pilot "$PILOT" --rimor "$T6_RUNS" --d1 "$D1" \
    --manifest "$FROZEN_INPUTS/P2_root_manifest_FROZEN.json" --out "$A1/analysis"
python3 -B validation/p2a1/extra.py "$PILOT" "$FROZEN_INPUTS/P2_root_manifest_FROZEN.json"
python3 validation/p2a1/make_jobs.py "$A1/analysis/analysis.json" "$A1/jobs.json"          # 98 jobs
# MuJoCo, compute host only, 6 workers, 1800 s per-job alarm
nice -n 10 "$P2_PYTHON" -B validation/p2a1/executor.py --inputs "$FROZEN_INPUTS" --jobs "$A1/jobs.json" \
    --out "$A1/results_v2.jsonl" --store "$A1/store" --workers 6
python3 -B validation/p2a1/summarize.py "$A1/analysis/analysis.json" "$A1/results_v2.jsonl" "$PILOT" "$D1" "$T6_RUNS"
# checksums
(cd "$FROZEN_INPUTS" && sha256sum -c SHA256SUMS); (cd "$PILOT" && sha256sum -c SHA256SUMS); (cd "$D1" && sha256sum -c SHA256SUMS)
```

- Result file `results_v2.jsonl` has SHA-256 `4e8bd5f2…42f5`: 98 jobs, 0 ADMIN_WALL, longest job 45.5 s.
- Resources: 2 × 98 jobs, about 7 min elapsed each, at most 6 workers under `nice 10`. Host MemAvailable stayed at 119 GiB or more.
- All audit processes have exited. No MuJoCo ran on the laptop. No pilot, D1 or T6 file was written.
