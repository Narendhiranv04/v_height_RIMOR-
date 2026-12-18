# P3-I1 — Inventory of existing 3D RIMOR scenes and cost of a placement-sensitivity study

**Task:** P3-I1 (inventory and costing; read-only on all source data). **Date:** 2026-12-19. **Executor:** Opus 5.5 (medium).
**Scope:** an inventory and a cost estimate only. No pose-varied experiment was run, no model was retrained, and no upstream or sealed file was written. Root identities, host names and paths are kept out of this file. They live only in the git-ignored local manifest.

**Recompute every number below:**

```sh
PYTHONPATH=src python3 -B -m vheight.p3.inventory build   --sources "$SOURCES" --out experiments/p3/inventory
PYTHONPATH=src python3 -B -m vheight.p3.inventory recount --out experiments/p3/inventory
PYTHONPATH=src python3 -B -m vheight.p3.inventory costs   --out experiments/p3/inventory --p2-runs "$P2E2_RUNS"
PYTHONPATH=src python3 -B -m unittest discover -s tests    # 54 tests, 9 skipped (MuJoCo/matplotlib)
```

- `$SOURCES` is a local JSON file that lists the private inputs (template in the module docstring).
- `$P2E2_RUNS` is the P2-E2 `runs.jsonl` (SHA-256 `b9f73b87…`).
- The build reads about 6,000 JSON files and takes about 4 s on the laptop. It runs no simulation.

## 1. Sources and how a scene is defined

| Source (private, read-only) | What it contributes |
|---|---|
| R10 split registry (release `LEGOLAS_FINAL_v1`, registry SHA-256 `b917184d…`) | All 3D partitions: TRAIN, VAL, TEST_SHORT_3D, BENCH_SHORT_3D, BENCH_COMP_3D, DEV_EXPOSED, POOL_TEST_UNUSED (3,175 rows) |
| V3.4 training snapshot `abf_v32_fb0eef4f5ff433ee` (`data3d.jsonl` SHA-256 `bc03d896…`) | The split the V3.4 sampler and scorer were trained (train) and selected (val) on; 2,500 roots (train 1,766 / val 364 / test 370) |
| V3.4 cohort index and sealed results (`results_3d.jsonl` SHA-256 `1db48df7…`) | The 395 BENCH_SHORT_3D roots, their decisions and outcomes |
| Teacher export `8fe96075` (`raw`, `raw_none`, `raw_k4_ordered` and `selected.json`) | The 2,220 dataset-teacher roots, selected and unselected |
| R11 fresh cohort (118 roots) and R12 long corpus (train 156 / val 63) | Later short and long (K4/K5) cohorts |

**Scene identity.** One manifest row per unique `scene_hash`. This is the SHA-256 of the canonical JSON of:
- the objects (id, shape, size, height);
- the initial cells;
- the target `t0` and the goal cell;
- the root's `geometry` block;
- the robot protocol, config hash and `source_files`.

Two weaker keys are also stored per row, to detect leakage:
- `layout_hash` ignores object ids, so it catches renumbered copies.
- `cell_key` keeps only the occupied cells, the target cell and the goal. It ignores shapes and dimensions.

**K label.** The K label comes from the dataset's own label:
- registry `K_legacy`, or `L_ref` for long roots;
- snapshot `K_legacy`;
- the V3.4 cohort's raw class;
- the R11 stratum.

Only when no dataset label exists does it fall back to the root's own `verified_K` or k45 witness length. The k45 witness length is an upper bound. There are 0 label conflicts between sources. K4/K5 labels are best-found lengths, not proven minima.

**Root files.** Root files were located through a local root index and extra directories. Every copy of a root was hashed:
- 0 roots have copies that disagree;
- 0 roots fail to match a SHA-256 recorded by the snapshot or cohort index.

## 2. Counts (unique scenes)

**3,620 unique scenes:**
- 3,489 have a root JSON. All 3,489 are compatible.
- 131 have no root JSON anywhere on the laptop or the compute host.

The table counts unique scenes per split. A scene that belongs to several splits is counted in each, so **columns do not sum to 3,620**. Splits prefixed `V34SNAP_` are the V3.4 training snapshot's own labels. They duplicate the registry's TRAIN, VAL and TEST_SHORT_3D, which is the intended consistency check.

| Split | K0 | K1 | K2 | K3 | K4 | K5 | NONE | no label | total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| TRAIN (registry) | 358 | 251 | 429 | 440 | 0 | 0 | 288 | 93 | 1,859 |
| VAL (registry) | 86 | 53 | 97 | 70 | 0 | 0 | 58 | 38 | 402 |
| TEST_SHORT_3D | 67 | 53 | 86 | 102 | 0 | 0 | 62 | 0 | 370 |
| BENCH_SHORT_3D (sealed V3.4 cohort) | 93 | 58 | 106 | 75 | 0 | 0 | 63 | 0 | 395 |
| BENCH_COMP_3D | 0 | 0 | 0 | 0 | 68 | 31 | 0 | 0 | 99 |
| DEV_EXPOSED | 0 | 0 | 0 | 0 | 10 | 10 | 0 | 0 | 20 |
| POOL_TEST_UNUSED | 0 | 0 | 0 | 30 | 0 | 0 | 0 | 0 | 30 |
| R11 fresh short, TEST / AUDIT | 13 / 7 | 12 / 8 | 12 / 8 | 12 / 8 | 0 | 0 | 14 / 6 | 0 | 63 / 37 |
| R11 fresh long, TEST / AUDIT | 0 | 0 | 0 | 0 | 9 / 3 | 3 / 3 | 0 | 0 | 12 / 6 |
| R12 long, TRAIN / VAL | 0 | 0 | 0 | 0 | 124 / 43 | 32 / 20 | 0 | 0 | 156 / 63 |
| V34SNAP_TRAIN / VAL / TEST | 358 / 86 / 67 | 251 / 53 / 53 | 429 / 97 / 86 | 440 / 70 / 102 | 0 | 0 | 288 / 58 / 62 | 0 | 1,766 / 364 / 370 |
| Teacher export, selected (K0–K3, NONE, K4-ordered) | 511 | 357 | 357 | 357 | 6 + 9 | 0 | 408 | 0 | 2,005 |
| Teacher export, unselected | 29 | 48 | 59 | 25 | 0 | 0 | 0 | 54 | 215 |

**By scene category** (the root's construction method):

| Category | Split counts |
|---|---|
| `bd_3dt` (direct construction, mostly K0) | TRAIN 336, VAL 85, TEST_SHORT 64, BENCH_SHORT 91 |
| `route` (blocking-route construction, K ≥ 1) | TRAIN 1,074, VAL 209, TEST_SHORT 224, BENCH_SHORT 194, POOL_TEST_UNUSED 30 |
| `dense_none_v1` (certified-and-trimmed NONE) | TRAIN 288, VAL 58, TEST_SHORT 62, BENCH_SHORT 63 |
| `K3_HARD` | TRAIN 68, VAL 12, TEST_SHORT 20, BENCH_SHORT 35 |
| `K3_REPARK` | BENCH_SHORT 12 |
| `k45` (long, K4/K5) | BENCH_COMP 99, DEV_EXPOSED 11, R11 long 18, R12 long 209 |

The full split × category × K table is printed by `recount`.

**Object counts per scene.** Over all compatible scenes the median is 5 and the range is 1–13:

| Objects | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Scenes | 144 | 205 | 409 | 727 | 832 | 365 | 328 | 223 | 137 | 74 | 36 | 7 | 2 |

The P2 pilot used ≤ 6 objects (≤ 8 for NONE). Larger scenes are a cost risk (§6).

### Evaluation tiers (each scene in exactly one tier; first match wins)

| Tier | Meaning | K0 | K1 | K2 | K3 | K4 | K5 | NONE | ? | Scenes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | sealed V3.4 decision exists (BENCH_SHORT_3D) | 93 | 58 | 106 | 75 | – | – | 63 | – | **395** |
| A1 | held-out evaluation, in K scope (TEST_SHORT_3D 370 + R11 fresh short 100) | 87 | 73 | 106 | 122 | – | – | 82 | – | **470** |
| B | in the V3.4 train or val snapshot | 444 | 304 | 526 | 510 | – | – | 346 | – | **2,130** |
| C | beyond RIMOR's K_max = 3 (K4/K5) | – | – | – | – | 250 | 93 | – | – | **343** |
| D | other unseen, labelled (unselected teacher-export roots) | 29 | 48 | 20 | – | – | – | – | – | **97** |
| D′ | unlabelled (unselected export roots with no verified class) | – | – | – | – | – | – | – | 54 | **54** |
| X | incompatible (root JSON not found) | – | – | – | – | – | – | – | 131 | **131** |

- **Compatible and within K scope (A0 + A1 + B + D): 3,092.**
- **All compatible: 3,489.**

## 3. Compatibility and exclusions

Every one of the 3,489 resolved scenes passes all checks. There are no SHELF66, protocol or hash mismatches in any existing 3D dataset. The checks are:
- `source_files` equal to `shelf_scene 440ac53766f8 / rrt_connect 01972f63842d / rrt_star bc46b48d5e68`;
- `XARM7_SHELF66_LEVELGRASP_V1:cd7f78f44022`;
- config hash `8d521b1f6d23db23`;
- the SHELF66 geometry block: 6 × 6, pitch 0.075, x0 0.42, floor 0.55, clear height 0.60, confined, no side walls, 16 azimuths, level grasps, middle/top, arm ceiling, no overpass, margin 0.10;
- valid, distinct cells and goal;
- object set equal to cell set.

**Exclusions.**

| Reason | Scenes | Detail |
|---|---:|---|
| `ROOT_JSON_NOT_FOUND` | 131 | The R10 registry's `LOCAL` family-derived variants (TRAIN 93, VAL 38). The registry lists them, but no scene file exists on the laptop or the compute host. Their registry `exposure` is "learning", and they are not in the V3.4 training snapshot. They can be evaluated only if the files are recovered from another machine. |

**Scope flags, not exclusions.**

| Flag | Scenes | Detail |
|---|---:|---|
| K beyond K_max | 343 | RIMOR V3.4 proposes at most 3 relocations, so on these scenes it can only abstain or propose a repair shorter than the labelled best-found length. Evaluating them measures out-of-design behaviour. |
| Unlabelled | 54 | Teacher-export roots that never received a verified class (rejected or construction-only). |
| Ordered K4 | 9 | Ordered K4 scenes violate the dataset's independent-moves rule (export README). |

## 4. RIMOR V3.4 decision coverage

| | Count |
|---|---:|
| Scenes with a stored V3.4 decision | **395**, exactly the BENCH_SHORT_3D cohort; all 395 sealed roots are in the manifest |
| Decisions | 253 REPAIR, 91 NOOP, 51 ABSTAIN |
| Decisions missing: in K scope | **2,697** |
| Decisions missing: all compatible | **3,094** |

Other 3D prediction files found locally belong to other methods (DISCO, XY-order). None of them is a V3.4 decision.

**Decision length given K** (sealed 395; used as the proxy for undecided scenes in §7):

| K | NOOP | L1 | L2 | L3 | ABSTAIN |
|---|---:|---:|---:|---:|---:|
| K0 | 81 | 4 | 7 | 1 | 0 |
| K1 | 9 | 22 | 21 | 6 | 0 |
| K2 | 1 | 1 | 59 | 45 | 0 |
| K3 | 0 | 0 | 1 | 74 | 0 |
| NONE | 0 | 1 | 0 | 11 | 51 |

## 5. Leakage and overlap

| Finding | Number |
|---|---|
| Evaluation scenes (TEST_SHORT_3D, BENCH_*, R11, POOL, DEV) whose exact `scene_hash` is in V3.4 train/val | **0** |
| … whose id-free `layout_hash` matches a V3.4 train/val scene (renumbered copy) | **0** |
| TEST_SHORT_3D scenes whose `cell_key` matches a V3.4 train/val scene | **110 / 370** |
| BENCH_SHORT_3D scenes whose `cell_key` matches a V3.4 train/val scene | **107 / 395** |
| R11 fresh short (TEST / AUDIT) with a `cell_key` match | 18 / 63, 9 / 37 |
| POOL_TEST_UNUSED scenes byte-identical in content to a TEST_SHORT_3D scene under a different root id | **30 / 30** |
| DEV_EXPOSED scenes identical to R12 long-train/val scenes (post-V3.4; irrelevant to V3.4, relevant to any R12-trained model) | 13 / 20 |
| Scenes appearing in more than one dataset under different root ids | 252 (182 TRAIN, 27 VAL, 30 POOL/TEST, 11 export unselected, 2 DEV/R12) |

The cell-level matches mean the same cell occupancy, target and goal, but different object shapes or dimensions.

The V3.4 cohort's own flag (`cell_fp_historical`, against all historical roots, including test) marks 112 of 395, plus 8 within-cohort collisions. That gives the 120 that its `cellclean` sensitivity set (275 roots) excludes.

**Recommendation.** Report placement results separately for:
- tier B (seen in training);
- the cell-clean subsets of A0 and A1.

## 6. How the 395 decisions were produced, and reproduction

**Pipeline** (`latent-causal-tamp @ naren/approach-b-v3-4-final-benchmark c72eb1ef`; batch A sealed 2026-11-18, batch B the same day):
- Entry point: `benchmark.py predict --bundle <bundle> --input public_3d.jsonl --output pred_3d.jsonl --device cuda --threads 2`. Then `validate` and `seal`.
- Input: one public row per root, `{"root_id", "domain", "inputs": contracts.view3d(root)}`.
- Bundle `APPROACH_B_BENCH_V1`:
  - sampler `6a0e26c4…` (TaskCVAE `scratch_all`, epoch 34);
  - scorer s0 `c02afcbc…` (s1 `88f49a60…` and s2 `948ac820…` are hash-checked but unused);
  - scalers `36a94926…`.
- Config:

  | Setting | Value |
  |---|---|
  | M | 4 |
  | propose_top | 6 |
  | n_z | 64 |
  | proposal rule | S1 |
  | proposal seed | 0 |
  | scorer seed | 0 |
  | K_max | 3 |
  | Decision rule | noop_gate 0.5, eta 0.3, alpha = beta = gamma = 0 |

- Original device: laptop RTX 5060, torch 2.9.1+cu128. Mean latency 0.24 s per root (p50 0.05 s, max 3.2 s).
- Inference **needs no retraining** and takes only the root JSON. View3d is pose-blind (P0 §5), so one inference per scene serves every placement.

**Input check.** The pinned `contracts.view3d`, applied to each resolved root, reproduces the sealed public inputs **byte-for-byte for 395/395 roots**.

**Reproduction on the compute host** (pinned code from `git archive` of `c72eb1ef`, bundle files hash-verified, written only to the task's own remote directory):

| Run | Decisions equal | Moves equal | Proposals equal | n_scored equal | max \|Δp11\| | max \|Δp_noop\| |
|---|---:|---:|---:|---:|---:|---:|
| 10 sealed roots, GPU (RTX PRO 5000, torch 2.11.0+cu128) | **10/10** | 10/10 | 10/10 | 10/10 | 6.0e-8 | 1.9e-8 |
| same 10, CPU | 10/10 | 10/10 | **9/10** | 10/10 | 1.2e-7 | 1.2e-7 |

- The 10 roots are 2 per K stratum, chosen in salted-SHA-256 order: 2 ABSTAIN, 3 NOOP and 5 REPAIR decisions.
- **GPU inference reproduces the sealed decisions exactly** across GPU model and torch version. CPU inference gives the same decisions here, but not byte-identical proposal lists (one ABSTAIN root), so CPU is not a parity path.

**Timing on 10 undecided held-out roots** (tier A1, 2 per K: 5 TEST_SHORT_3D and 5 R11 fresh short).

| Device | Wall, 10 roots incl. model load | Per root | Peak RSS |
|---|---:|---:|---:|
| GPU | 2.2 s | median 0.03 s, max 0.36 s | 1.6 GB |
| CPU | 2.6 s | median 0.05 s, max 0.82 s | — |

The GPU and CPU decisions and moves agree 10/10. Proposals agree 8/10.

**Inference cost for the missing decisions.**

| Scope | Roots | GPU wall at the sealed mean of 0.24 s per root |
|---|---:|---:|
| In scope | 2,697 | ≈ 11 min |
| All compatible | 3,094 | ≈ 13 min |

Both are negligible next to X/Y.

## 7. X/Y cost

### Per-job cost

- **Source.** P2-E2: 270 rows; executed `rimor_xy`, the fin3d/bwlphys/perm3d mirror. Wall/CPU = 0.999, peak RSS 581 MiB, ≈ 22 KB of log and witnesses per row.
- **By decision length L** (CPU-s):

  | L | Nominal mean | Off-nominal mean | Off-nominal p90 |
  |---|---:|---:|---:|
  | 0 (NOOP) | 2.1 | 2.2 | 3.2 |
  | 1 | 4.2 | 13.2 | 23.8 |
  | 2 | 8.0 | 20.4 | 37.3 |
  | 3 | 25.2 | 41.5 | 69.4 |

- **Rejections cost more than passes.** Off-nominal L3 rejections average 52.5 s against 23.0 s for VERIFIED rows, because a failing query evaluates all 32 grasps. Non-VERIFIED rows account for 59% of off-nominal CPU.

**Nominal timing smoke on the host.** 18 jobs on sealed roots outside the pilot, pose (0, 0), seed 0, 6 workers, 250 CPU-s in total.
- Selection: object-count quantiles per decision length.
- CPU per job rises with object count:
  - 2.6–7.5 s for 1–3-object scenes;
  - 19–26 s for 5–7 objects;
  - 27–33 s for the 7- and 11-object NONE repairs.
- **Outcome parity: 17/18 reproduced the sealed X·Y outcome.**
  - The exception is a NONE-labelled 11-object root, sealed REPAIR L3 = FAIL_Y.
  - It was re-scored FAIL_X: no feasible side grasp at the first relocation; Y also failed.
  - With P2-E2's 9/9, nominal outcome parity stands at **26/27**. The discrepancy is unexplained. The sealed row has no phase field, and the original verification's per-query seed convention was not re-derived.

### Cost table (21 placements; the 121-pose grid is withdrawn per the lead's scope change)

**Placements.** 21 unique placements: h ∈ {−12.5, −10, …, +12.5} cm at u = 0, plus u ∈ the same set at h = 0, with the nominal pose shared.

**Parts.**
- **A** = every scene in the set × 21 placements × seed 0.
- **B** = the robustness subset × 21 placements × seeds 1 and 2.
  - The subset is stratified by (primary split × K × category): ⌈10%⌉ per stratum, at least min(3, n).
  - Selection is deterministic: salted SHA-256 of `scene_hash`.
  - All compatible: 437 scenes in 73 strata (12.5%). In scope: 371. Sealed only: 48.

**Cost model.**
- Each job's expected CPU is computed from its decision length:
  - the sealed decision where one exists;
  - otherwise the sealed P(L | K) of §4;
  - K4/K5 and unlabelled scenes are costed as L3.
- ABSTAIN rows are not executed.
- **Central** variant: nominal means at (0, 0) and off-nominal means elsewhere.
- **Pessimistic** variant: the off-nominal p90 at the 4 placements with |offset| > 10 cm.
- **Wall time** assumes 18 workers (75% of 24 cores; other users' load average was about 10–12 during this task) and, alternatively, 12 workers (the P2 protocol cap). At about 0.6 GB per worker, the RAM floor is not binding.

| Scene set | Part | Scenes | Jobs | Executed | CPU-h central / pess. | Wall-h @18 central / pess. | Wall-h @12 central / pess. | Storage GB |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Sealed only (395) | A | 395 | 8,295 | 7,224 | 46.0 / 52.3 | 2.6 / 2.9 | 3.8 / 4.4 | 0.16 |
| | B | 48 | 2,016 | 1,806 | 10.4 / 11.9 | 0.6 / 0.7 | 0.9 / 1.0 | 0.04 |
| | A+B | 395 | 10,311 | 9,030 | 56.4 / 64.2 | 3.1 / 3.6 | 4.7 / 5.4 | 0.20 |
| In scope (3,092; 2,697 need inference) | A | 3,092 | 64,932 | 56,585 | 377.1 / 428.8 | 20.9 / 23.8 | 31.4 / 35.7 | 1.24 |
| | B | 371 | 15,582 | 13,740 | 89.6 / 102.0 | 5.0 / 5.7 | 7.5 / 8.5 | 0.30 |
| | A+B | 3,092 | 80,514 | 70,325 | 466.7 / 530.7 | 25.9 / 29.5 | 38.9 / 44.2 | 1.55 |
| **All compatible (3,489; 3,094 need inference)** | A | 3,489 | 73,269 | 64,922 | 471.4 / 535.3 | 26.2 / 29.7 | 39.3 / 44.6 | 1.43 |
| | B | 437 | 18,354 | 16,512 | 121.0 / 137.4 | 6.7 / 7.6 | 10.1 / 11.4 | 0.36 |
| | **A+B** | 3,489 | **91,623** | 81,434 | **592.3 / 672.7** | **32.9 / 37.4** | 49.4 / 56.1 | **1.79** |

### Multiplier if the IK rule becomes a union over k IK seeds

A job that passes on the first IK seed costs the same. Only failing work is repeated.

- **Expected multiplier:** 1 + (k − 1) × 0.592, where 0.592 is the off-nominal failing-CPU share.
  - k = 3: × 2.18.
  - k = 5: × 3.37.
- **Upper bound:** × k.

**All compatible, A+B, central:**

| k | Expected CPU-h | Upper-bound CPU-h | Expected wall @18 | Upper-bound wall @18 |
|---|---:|---:|---:|---:|
| 3 | 1,293 | 1,777 | ≈ 72 h | 99 h |
| 5 | 1,994 | 2,962 | ≈ 111 h | 165 h |

The pessimistic variant is about 14% higher.

## 8. Risks and limitations

1. **±12.5 cm exceeds the frozen ±10 cm P1/P2 range.**
   - q_ref validity, the empty-shelf reach and the h-dependent floor/cabinet geometry were **not checked** at ±12.5 cm here.
   - The range rule (A2) saturated at 10 cm and gives no information beyond it.
   - A T0/T2 calibration at the 21 placements must precede any sweep. INVALID_START rows would lower the cost, but must be reported, not dropped.
2. **The cost model may underestimate.**
   - Per-job costs come from 10 small (≤ 6-object) pilot roots at ±10 cm.
   - The host smoke shows 7–11-object scenes costing 3–6× small ones at nominal.
   - 807 compatible scenes have ≥ 7 objects.
   - The off-nominal failure rate at ±12.5 cm is unmeasured.
   - A **× 2 margin** on the central figure, about 1,185 CPU-h (66 h at 18 workers) for all-compatible A+B, is the prudent planning number.
3. **The decision mix of the 3,094 undecided scenes is a proxy** (sealed P(L | K)).
   - Inference is cheap (§6), so run it first and recompute the costs exactly.
   - Tier B scenes are in-distribution for the model, and their mix may differ.
4. **Nominal outcome parity is 26/27, not 27/27.**
   - Every new scene first needs a nominal seed-0 row.
   - For undecided scenes there is **no sealed outcome to check against**, so nominal parity is a self-consistency row only.
5. **Inference must run on CUDA.** CPU inference reproduces decisions but not byte-identical proposals (1/10 sealed roots, 2/10 undecided).
6. **Leakage.** 2,130 scenes were seen by V3.4 in training or selection, and about 30% of TEST_SHORT/BENCH scenes share a cell-level layout with a training scene. POOL_TEST_UNUSED duplicates 30 TEST_SHORT scenes, which dedupe removes. Results must be stratified by tier (§5).
7. **Out-of-design scenes.** For the 343 K4/K5 scenes, RIMOR (K_max = 3) can only abstain or propose a repair shorter than the labelled best-found length. Treat them as a separate, labelled stratum.
8. **Missing scenes.** The 131 registry `LOCAL` scenes are not evaluable until their files are found. The inventory is complete only with respect to the sources listed in §1. Construction-attempt stores that are not datasets (generator candidates never admitted) were not inventoried.
9. **Shared host.** It has about 40 logged-in users, a load average of 10–12 during this task, and 32 GB of free disk (93% used). Storage is ≤ 2 GB, but disk headroom should be checked before launch.

## 9. Resources used, deviations, outputs

**Host use.**
- Inference: 4 runs, about 15 s of wall time in total.
- One 18-job MuJoCo smoke: 6 workers, 250 CPU-s, about 1 min of wall time.
- Under 5 min of host wall time in total; the 2 h budget was not approached.
- No process of this task is left running. Two pre-existing processes owned by the same account belong to other work and were left untouched.
- RAM stayed ≥ 118 GB free.
- The laptop ran only JSON hashing.

**Deviations.**
- The lead's mid-task scope change replaced the 11 × 11 grid with the A/B design in §7. No 121-pose rows are reported.
- The bundle hash check requires all three scorer files, so scorers s1 and s2 were copied to the remote task directory. They are not used.
- Scope of the delegation: Opus 5.5 medium, no sub-agents.

**Local, git-ignored outputs** (`experiments/p3/inventory/`):

| File | Content |
|---|---|
| `scene_manifest.jsonl` | 3,620 rows |
| `manifest_meta.json` | Input hashes |
| `recount.txt` | Count tables |
| `costs.json` | Cost model |
| `inference_selection.json` | The 10 + 10 inference roots |
| `inference/` | Predictions, timings and comparisons |
| `smoke/` | 18 rows, their witnesses and the driver |

The same artifacts are on the host under the task's remote directory.

**Committed files.**
- `src/vheight/p3/inventory.py` and `src/vheight/p3/__init__.py`;
- `tests/test_p3_inventory.py`;
- this report.
