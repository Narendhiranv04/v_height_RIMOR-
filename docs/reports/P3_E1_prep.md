# P3-E1: sweep preparation and launch of the RIMOR V3.4 placement study

**Task:** P3-E1 (preparation, then launch on the lead's instruction). **Date:** 2026-12-19. **Executor:** Opus 5.5 (medium), no sub-agents.

**Scope:**
- Prepare the sweep: RIMOR V3.4's original decisions under the existing P2 X/Y protocol, at 21 placements.
  - Height sweep: h ∈ {−12.5, −10, …, +12.5} cm at u = 0.
  - Lateral sweep: u over the same set at h = 0.
  - The nominal placement is shared by both sweeps.
- No retraining, no new planner, and no change to collision margins or planner settings.
- After every acceptance item passed, Part A and then Part B were launched as one detached, resumable job, per the user-approved update from the lead.
- **This report contains no sweep results.** The smoke rows below are validation only. They are not a sample of the study.
- Root IDs, host names, IPs and absolute paths are not in this file. `<RUN>` stands for the task's run directory on the compute host.

## Acceptance summary

| Item | Result |
|---|---|
| 1. Decisions for the 3,094 undecided scenes; sealed decisions re-reproduce | **PASS.** The 10-root check matched 10/10. All 395 sealed roots were then re-predicted and matched **395/395**: decision, moves, proposal lists and n_scored all equal (max \|Δp11\| 3.0e-7). |
| 2. Calibration at the 21 placements (T0, T2) | **PASS, no blocking finding.** q_ref is valid at 21/21 placements, 36/36 cells are reachable everywhere, and 189/189 scene start checks are valid. There are **0 INVALID_START placements**. |
| 3. The nominal X/Y mismatch | **Diagnosed: not our bug.** It is the V3.4 benchmark's label precedence (§3). Raw X and Y bits match the original V3.4 verification exactly. |
| 4. Resumable runner and its unit tests | **PASS.** 74 tests (9 skipped, MuJoCo/matplotlib) on the laptop, covering resume, idempotency, SIGTERM kill-and-resume, wall cap, worker crash, STOP, disk guard, DONE marker and parity. |
| 4. Parity against P2-E2 rows | **PASS, exact 8/8**, run twice: smoke code and the committed code. All non-timing fields are equal, witness ids included. |
| 5. Smoke on the host (≤ 200 jobs, with kill and resume) | **PASS.** 171 jobs. 25 were recorded before a SIGTERM and 146 after resume. Every planned job appears exactly once, and 0 pending files are left. |

## 1. RIMOR V3.4 decisions

**Pipeline.** The pinned pipeline is V3.4 commit `c72eb1ef`: `benchmark.py predict --device cuda --threads 2` with bundle `APPROACH_B_BENCH_V1`. The settings are unchanged from P3-I1 §6:
- sampler `6a0e26c4…`;
- scorer s0 `c02afcbc…`;
- scalers `36a94926…`;
- proposal seed 0 and scorer seed 0.

**Input.** Public rows were built with the pinned `contracts.view3d`, in the `benchmark.py public` format. They are byte-identical to the sealed public rows for 395/395 roots. Public input SHA-256 is `6145b422…` (3,489 rows).

**Device.** The run used the host GPU (RTX PRO 5000 Blackwell, torch 2.11.0+cu128). It took 10.7 min of wall time for 3,489 scenes. The median model time was 0.06 s per scene and the maximum 3.4 s.

**Reproduction of the sealed decisions.**

| Check | Decision | Moves | Proposals | n_scored | max \|Δp11\| | max \|Δp_noop\| |
|---|---:|---:|---:|---:|---:|---:|
| 10 sealed roots (P3-I1's selection) | 10/10 | 10/10 | 10/10 | 10/10 | 6.0e-8 | 1.9e-8 |
| All 395 sealed roots (from the full run) | **395/395** | 395/395 | 395/395 | 395/395 | 3.0e-7 | 1.2e-7 |

**Decision table.** The local file `decisions.jsonl` (SHA-256 `21952024…`) has one row per scene. It uses the sealed decision where one exists, and the new prediction otherwise. Each row records:
- the input SHA-256 and the prediction SHA-256 (`11de7ed5…`);
- all 3D checkpoint SHA-256s;
- the device, torch version and seeds.

Sealed and private source files were only read.

**Decision mix.** The table gives the count of each decision length L per tier. L0 is NOOP, and ABSTAIN rows are not executed.

| Tier | Scenes | ABSTAIN | L0 | L1 | L2 | L3 |
|---|---:|---:|---:|---:|---:|---:|
| A0 sealed | 395 | 51 | 91 | 28 | 88 | 137 |
| A1 held-out | 470 | 68 | 94 | 36 | 94 | 178 |
| B train/val | 2,130 | 281 | 441 | 157 | 422 | 829 |
| C K4/K5 | 343 | 16 | 0 | 0 | 8 | 319 |
| D other | 97 | 0 | 31 | 11 | 15 | 40 |
| D′ unlabelled | 54 | 0 | 6 | 4 | 20 | 24 |

**What differs from the P3-I1 proxy.**
- NONE-labelled undecided scenes abstain 347 of 428 times.
- K4/K5 scenes are almost all 3-move repairs, which is out of design for K_max = 3.
- L3 is more frequent than the sealed P(L | K) proxy assumed.

## 2. Placement calibration (host)

**Method.**
- **T0_ref and T2** follow the P1 `checks.calibrate` semantics: the reference cylinder (0.018 m, 0.15 m), q_ref static hits, and the unchanged `reach_map()` (pick-approach reachability, objects not checked).
- **T0_scene** is P2 `check_start` (static hits, object hits and settled cells at q_ref). It ran on 9 real scenes at evenly spaced quantiles of the tallest-object height (0.120–0.180 m), at every placement. The tallest object sets the planner's virtual arm ceiling.
- Total: 189 checks.

| Placement (u, h) cm | q_ref start | Reachable cells | Min grasps per cell | Total reachable grasps |
|---|---|---:|---:|---:|
| (−12.5, 0) | VALID | 36 | 8 | 583 |
| (−10, 0) | VALID | 36 | 10 | 593 |
| (−7.5, 0) | VALID | 36 | 11 | 602 |
| (−5, 0) | VALID | 36 | 11 | 598 |
| (−2.5, 0) | VALID | 36 | 12 | 604 |
| **(0, 0)** | VALID | 36 | 11 | **607** |
| (+2.5, 0) | VALID | 36 | 10 | 598 |
| (+5, 0) | VALID | 36 | 11 | 600 |
| (+7.5, 0) | VALID | 36 | 11 | 604 |
| (+10, 0) | VALID | 36 | 10 | 589 |
| (+12.5, 0) | VALID | 36 | 9 | 592 |
| (0, −12.5) | VALID | 36 | 4 | 404 |
| (0, −10) | VALID | 36 | 4 | 435 |
| (0, −7.5) | VALID | 36 | 4 | 441 |
| (0, −5) | VALID | 36 | 4 | 480 |
| (0, −2.5) | VALID | 36 | 10 | 586 |
| (0, +2.5) | VALID | 36 | 11 | 583 |
| (0, +5) | VALID | 36 | 11 | 526 |
| (0, +7.5) | VALID | 36 | 7 | 465 |
| (0, +10) | VALID | 36 | 6 | 442 |
| (0, +12.5) | VALID | 36 | 4 | 404 |

**Reading.**
- No placement is INVALID_START, either for the reference or for any of the 189 scene checks.
- The T2 cell count still saturates at 36/36.
- The grasp count does not saturate. Height offsets remove up to a third of the reachable pick approaches (607 → 404 at ±12.5 cm). Lateral offsets remove at most 4%.
- This extends the P1 observation (36/36 at ±10 cm) to ±12.5 cm.
- Every sweep job also re-runs T0 for its own scene and placement. Any INVALID_START found there is recorded, never dropped.

**Provenance and deviation.**
- Wall time was about 6.5 min per reach map, with 4 workers.
- The host run used `calibrate.py` before the `--resume`/append edit. That edit changes only output handling, and the computation is identical.
- Local `calibration.jsonl`: 210 rows.

## 3. Diagnosis of the unexplained nominal mismatch (P3-I1 §7)

**The case.** One 11-object NONE root, sealed REPAIR L3. The sealed outcome is FAIL_Y. P3-I1 re-scored it FAIL_X, failing at the first relocation.

**Evidence.**
1. The original V3.4 verification cache (`verify_3d.jsonl`, batches A and B, "unchanged finalized teacher") stores this sequence as:
   - `x = 0`, phase `relocation:0`, status "no feasible side grasp";
   - `y = 0`, status "no feasible side grasp".
2. Our re-execution at (0, 0), seed 0, gives exactly that: `x_bit = 0` at `relocation:0` ("no feasible side grasp", all 32 grasps rejected), and `y_bit = 0` ("no feasible side grasp", 32 grasps rejected).
   - It was re-run three times (parity run, smoke, committed code) with identical non-timing records.
   - So there is no nondeterminism and no teacher or source drift.
3. The sealed label comes from the V3.4 benchmark's `cache_labels` → `scripts/v32b_phys.py:outcome` at `c72eb1ef`. That function returns **FAIL_Y whenever y = 0, before it looks at X**.
4. `rimor_xy` (P2-E2) reports `xy_status = FAIL_X` whenever x = 0, which is X first.
5. Across the 253 sealed REPAIR rows, 13 sealed FAIL_Y rows have cached x = 0 and y = 0. Each of them would read FAIL_X under the X-first convention. P3-I1's 18-root smoke hit one, and P2-E2's pilot hit none.

**Conclusion.** This is a labelling-convention difference between two correct evaluators, not an evaluator bug. No code was changed in `rimor_xy`.

**Change to the rows.** Sweep rows now carry the raw `x_bit` and `y_bit`, the X-first `xy_status`, and a `v34_outcome` computed with the V3.4 rule. Nominal comparisons against sealed rows must use `v34_outcome` or the raw bits. With that, nominal parity is **27/27**: P2-E2 9/9 plus the P3-I1 smoke 18/18. The smoke's two sealed nominal REPAIR rows also match.

## 4. Runner (`src/vheight/p3/sweep.py`)

**A job** is (scene, placement, seed). Each job runs in a freshly forked process:
1. The root SHA-256 is checked against the scene index.
2. T0 runs: P2 `check_start` on this scene at this placement.
3. ABSTAIN decisions are recorded without execution.
4. Otherwise the job runs the unchanged `rimor_xy.evaluate`.

**Behaviour.**
- **Log.** One JSON line per finished job is appended to `runs.jsonl`, as a single O_APPEND write followed by fsync. On restart, a partial last line is truncated and the truncation is logged.
- **Resume.** Jobs whose key is already recorded are skipped. The key is (scene hash, u, h, seed, IK seed).
- **Lock.** An exclusive lock allows only one runner per output directory.
- **Guards.**
  - Per-job wall cap: a job over 3,600 s is killed and recorded UNKNOWN(ADMIN_WALL). The inner 3,600 s phase caps of `rimor_xy` are unchanged.
  - A worker crash is recorded UNKNOWN(WORKER_EXIT).
  - An exception is recorded UNKNOWN(EXCEPTION).
  - None of these is ever recorded as infeasible.
- **Process hygiene.** Workers run under nice 10, and launch is refused unless OPENBLAS/OMP/MKL threads are 1.
- **Memory and disk.**
  - Launching pauses while MemAvailable is below 8 GB.
  - The runner stops launching, and exits with code 3, if free disk falls below 20 GB or its own output exceeds 5 GB.
- **Stopping.**
  - A `STOP` file stops launching and lets running jobs finish.
  - SIGTERM kills running jobs without recording them, so they rerun on restart.
- **Workers.** The worker count is re-checked every 60 s: 8 while a `vheight.p3.k1_run` process of the user exists, else 16. The runner's own forks are excluded from that check.
- **Progress.** A progress line reports done/total, rate, ETA, memory, disk, output size and outcome counts.
- **Completion.** When every planned job has a row, the runner writes `summary.json` and a `DONE` marker.

**Order.** Part A, then Part B, each in tier order: sealed 395 → held-out 470 → train/val 2,130 → K4/K5 343 → other 97 → unlabelled 54. Within each scene the nominal placement comes first. Part B covers the 437-scene robustness subset (P3-I1's rule) with seeds 1 and 2.

**Row fields.**
- Scene: scene hash, root id (local only), root SHA-256, tier, split, K, category, object count, robust flag.
- Job: part, placement (u, h) in cm, pose in m, seed, `ik_seed` (default 7).
- Decision: kind, its source (sealed or predicted), sequence (indices and decoded).
- `start`: the T0 record.
- `outcome`, one of:
  - INVALID_START;
  - ABSTAIN;
  - X_FAIL, with phase, step, reason and evidence class;
  - Y_FAIL, with phase, reason and evidence class;
  - VERIFIED_CONTACT_FREE;
  - VERIFIED_WITH_CONTACT;
  - UNKNOWN, with a reason.
- `x_bit`, `y_bit`, `xy_status` and `v34_outcome`.
- Per-query grasp summary: grasps tried, feasible found, blocked counts by reason class, and the executed grasp id and azimuth.
- `max_penetration_mm`.
- The full `rimor_xy` record (`xy`), including witness ids.
- `cpu_s`, `wall_s` and peak RSS.
- Provenance: scene-index, decision, code and teacher hashes, protocol, V3.4 commit, checkpoint SHA-256s and git commit.

**IK seed.**
- If P3-K1's `vheight.ik.sampler` is installed, the runner passes `ik_seed` through it.
- Otherwise only the source seed 7 is allowed, and any other value is refused.
- The committed tree has no `vheight.ik` (P3-K1 is not merged), so the launch records `ik_hook = source_default` and `ik_seed = 7`.

**Grasp reason classes.** These are a reporting aid only and never change an outcome. The classes are: feasible, neighbour_overlap, goal_occupied, grasp_pose_unreachable, hover_unreachable, chain_out_of_reach, arm_ceiling, floor_board, self_collision, other_static, object_collision, ik_branch_jump, no_sideways_route, rrt_no_route and other.

**Related modules.**
- `scenes.py`: index and root staging.
- `decide.py`: public inputs, comparison and decision table.
- `calibrate.py`: calibration.
- `estimate.py`: runtime model.

## 5. Smoke and measured runtime estimate

**Smoke.** 171 jobs at seed 0 on the host, run with 2 workers because of the 8-process limit while P3-K1 runs.
- 8 P2-E2 parity rows plus the mismatch root.
- 27 scenes × 6 placements: (0, 0), (0, ±12.5), (±12.5, 0) and (0, −5).
- The scenes cover every (L × object-count) stratum present, 7 scenes with ≥ 9 objects (up to 11), 5 K4/K5 scenes, 2 ABSTAIN scenes and 8 random scenes.
- Tiers: A0 27 rows, A1 18, B 78, C 36, D 12.

**Smoke outcomes (validation counts, not results).** X_FAIL 68, VERIFIED_CONTACT_FREE 67, Y_FAIL 21, ABSTAIN 12, VERIFIED_WITH_CONTACT 3, UNKNOWN 0, INVALID_START 0.
- All 89 failures carry evidence class UNKNOWN (no DOMAIN_EXHAUSTED).
- Failures are not infeasibility proofs.

**Kill and resume.**
- SIGTERM after 25 rows. The runner logged the kill, terminated both running jobs, and left no process behind.
- The restart (`done = 25`, `todo = 146`) completed the plan.
- 171 unique keys, equal to the planned set.
- The 9 jobs shared with the earlier parity run have identical non-timing records.

**Measured cost per job** (CPU-s; mean / p90 / max). ABSTAIN rows cost 0.3 s (T0 only).

| L | Nominal | Off-nominal (smoke placements) |
|---|---|---|
| 0 (NOOP) | 2.4 / 2.1 / 4.9 | 8.5 / 19.5 / 33.3 |
| 1 | 7.4 / 5.9 / 12.9 | 12.2 / 22.5 / 27.6 |
| 2 | 18.9 / 19.7 / 36.3 | 26.6 / 37.9 / 89.2 |
| 3 | 28.0 / 45.3 / 48.8 | 34.1 / 54.0 / 94.2 |

- Wall/CPU is 0.998 and peak RSS is ≤ 395 MiB per job.
- Storage is about 27 KB per row, including witnesses, so about 2.5 GB for the full run. That is under the 5 GB guard.

**Estimate model.** For each L and placement class, CPU = a + b × n_objects, fitted on the smoke rows with b ≥ 0. The fit is applied to every scene's **actual** decision length and object count, at all 21 placements. There are no INVALID_START placements to discount.

- **Bias.** Four of the five smoke off-nominal placements are the ±12.5 cm extremes. Applying their cost to all 20 off-nominal placements makes the central figure lean pessimistic.
- **Caveat.** The fit is thin for L0 and L1 at nominal (5 and 3 rows).

| Part | Jobs | Executed | CPU-h central | CPU-h ×2 | Wall-h @18 central | Wall-h @18 ×2 | Wall-h @8 central / ×2 |
|---|---:|---:|---:|---:|---:|---:|---:|
| A | 73,269 | 64,533 | 405.6 | 811 | 22.5 | 45.0 | 50.6 / 101 |
| B | 18,354 | 16,422 | 103.9 | 208 | 5.8 | 11.5 | 13.0 / 26 |
| **A+B** | **91,623** | 80,955 | **509.5** | **1,019** | **28.2** | **56.5** | 63.5 / 127 |

**Comparison with P3-I1.** P3-I1's proxy gave 592 CPU-h central. The measured central is 14% lower, because 432 scenes abstain and cost almost nothing. The per-executed-job cost is higher for NOOP off-nominal: 8.5 s here against P2-E2's 2.2 s, because NOOP Y queries now fail more often at ±12.5 cm.

**Expected duration.** The run starts at 8 workers while P3-K1 is active and moves to 16 afterwards. At 16 workers it would take about 32 h central and 64 h with the margin, plus any time spent at 8 workers.

## 6. Launch manifest

| Item | Value |
|---|---|
| Code commit (runner, pinned on host as `code_<sha>/src`) | `f1b203c91393c1107aa0b830983eaffedd91d52b` |
| Teacher export / protocol | `8fe96075` / `XARM7_SHELF66_LEVELGRASP_V1:cd7f78f44022` (source files `440ac53766f8 / 01972f63842d / bc46b48d5e68`) |
| V3.4 inference commit / bundle | `c72eb1ef` / `APPROACH_B_BENCH_V1` (3D sampler `6a0e26c4…`, scorer s0 `c02afcbc…`, scalers `36a94926…`) |
| Scene index `scenes.jsonl` (3,489 scenes, 437 robust) | `deb637427eeab2b04caefeec127bff28836fade1811f5031d4cf353fb467c337` |
| Decisions `decisions.jsonl` | `219520242b0fa183f4c26186b29ff9cc22b77027221f1da9a5ae2b489e9538f9` |
| Predictions / public inputs | `11de7ed5…` / `6145b422…` |
| P3-I1 manifest inputs | `manifest_meta.json` (registry `b917184d…`, snapshot `bc03d896…`, V3.4 results `1db48df7…`) |
| Launch script `launch.sh` | `12576232bc6abdaa0ee529d2a4232576d4f208979443cc1d687174372179544b` |
| Jobs | Part A 73,269 (3,489 × 21 × seed 0), then Part B 18,354 (437 × 21 × seeds 1, 2); 91,623 in total; `ik_seed` 7 |
| Launched | 2026-12-19 04:01 host time, detached (`setsid nohup`); started with 8 workers (P3-K1 active) |

**Exact command** (`launch.sh <sha>`, run from `<RUN>`). The environment is `RIMOR_TEACHER_SNAPSHOT=<teacher export>`, `PYTHONPATH=<RUN>/code_<sha>/src`, `VHEIGHT_COMMIT=<sha>`, `OPENBLAS_NUM_THREADS=OMP_NUM_THREADS=MKL_NUM_THREADS=1` and `MUJOCO_GL=egl`.

```sh
python -B -m vheight.p3.sweep run --scenes scenes.jsonl --decisions decisions/decisions.jsonl \
  --roots roots --out sweep --part AB --workers 16 --busy-pattern vheight.p3.k1_run \
  --busy-workers 8 --ik-seed 7 --wall-cap-s 3600 --ram-floor-gb 8 --disk-floor-gb 20 \
  --out-cap-gb 5 --log-every-s 300
```

**Monitor:**
- `tail <RUN>/logs/sweep.log` shows PROGRESS lines.
- `python -m vheight.p3.sweep status --out sweep` prints counts.
- The run is finished when `sweep/DONE` and `sweep/summary.json` exist.

**Stop cleanly:** `touch <RUN>/sweep/STOP`. Running jobs finish and are recorded. A SIGTERM to the runner also works, but its running jobs are not recorded and rerun on restart.

**Resume** (after STOP, a crash, a reboot or the disk guard): remove `sweep/STOP` if present, then run the same command again: `setsid nohup ./launch.sh f1b203c… > logs/sweep.log 2>&1 &`. Completed jobs are skipped and a partial tail line is repaired. If the disk guard fired (exit 3), free space first.

## 7. Limitations and deviations

- **Calibration is not a reachability proof.** T2 counts pick approaches for one reference object on an empty shelf, and T0_scene covers 9 height-quantile scenes, not all 3,489. Every job re-checks its own T0.
- **The runtime estimate rests on 166 smoke rows at sweep placements.** It is biased toward the ±12.5 cm extremes and thin for nominal L0 and L1, so the ×2 figure is the planning number.
- **The host smoke ran a pre-commit version of the code.** That version differed only in the DONE marker, the worker check and an import location. The 9 parity/mismatch jobs were re-run with the committed code and are identical. The calibration ran with the pre-`--resume` `calibrate.py` (same computation).
- **The IK-seed hook is in place but P3-K1's sampler is not merged.** The launch is seed-7 (source) only.
- **K4/K5 scenes are out of design** (K_max = 3). Report them as a separate stratum.
- **Tier B scenes were seen in V3.4 training.** Stratify every result by tier (P3-I1 §5).
- **The 131 registry scenes without root JSON are not in the sweep.**

**Resources.**
- Host: 1 GPU inference run (11 min), calibration (4 workers, about 45 min), smoke and parity (2–3 workers, about 45 min).
- MemAvailable stayed ≥ 115 GB. Host processes were within the 8-process limit while P3-K1 ran.
- The only process of this task now on the host is the launched sweep.
- The laptop ran unit tests and JSON work only.

**Local, git-ignored outputs** (`experiments/p3/e1/`):
- `scenes.jsonl`, `roots/`, `decisions/`, `sealed/` (copies), `calib/`;
- `smoke/` (jobs, parity, run, final), `estimate18.json`, `launch.sh`, `env.sh`.

**Committed:**
- `src/vheight/p3/{scenes,decide,calibrate,sweep,estimate}.py`;
- `tests/test_p3_sweep.py`;
- this report.
