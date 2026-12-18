# P2-E1 matched-pose calibration harness

The harness runs the pinned shelf teacher at the nine `(u, h)` poses from amendment A2. The world translation is `(0, u, h)` m, with `u,h ∈ {-0.10, 0, +0.10}`. The robot, reset joint vector, orientation and stand-off remain fixed. The full-precision P1 reset vector has little-endian float64 SHA-256 `07dcd830e295bea03461be9c045e3baa678c8cf8da9815dbc9e4c3b5a494015c`. Each root retains its shelf-relative arrangement, dimensions, goal, headroom and parking rules. The target action transfers `t0` into the source goal cell and retreats. Execution checks the assigned end cell, absolute height error at most 0.01 m, and other objects' cell identities. The source reports smaller within-cell disturbances separately in `pushed`. The assurance is discrete kinematic checks plus physics execution.

T0 checks the fixed joints for source static and object collisions, and checks that each initially settled object is finite, in its assigned cell and within the teacher's height tolerance. T1 and T3 execute the source query's first feasible grasp and diagnose all 32 grasps on an independently reset copy of the same scene. Removing other objects for T1 also recomputes the teacher’s virtual arm ceiling from the remaining target height. The physical shelf geometry is fixed. T2 is a reference to the P1 calibration record, whose hash is in the run provenance. T4 uses the re-teacher's scene dictionary and pool cap (6, or 8 for construction K ≥ 4), 5,000 RRT iterations and 8 sequence tries. Its `verified_K` is the source's best-found upper bound when present. The separate `executed_K_upper_bound` also considers successfully executed non-minimal B labels. T5 uses the original carried-arm sequence logic with a fresh scene per candidate. Candidate lists are hashed before pose evaluation. Candidate caps keep the no-op, stored minimal sequence, and sealed RIMOR sequence when provided.

The P2-E1 CLI selects the two calibration strata from the frozen manifest. The reusable API is `vheight.p2.teacher.build_env`, `run_sequence` and `vheight.p2.protocol.classify`. The sealed sequence decoder follows `contracts.py:view3d` and `dest3`. Indices refer to the root's object list order and cells are encoded as `row * 6 + col`. T6 belongs to P2-E2.

## Per-grasp reason mapping

Line numbers refer to the pinned `shelf_scene.py` identified by `440ac53766f8`. `plan_pick_place` at lines 1210–1226 returns the first exception reason across tried branches. The table covers the source's explicit templates on the reachable planning call graph and the open-scene hover template on the alternate branch. Unexpected messages are classified as UNKNOWN. The full grasp reason strings are stored for T1, T3 and T5. T4 preserves the source's 90-character reason fields verbatim, and historical `negative_kind` fields are serialized under `legacy_kind`.

| Source line | Returned reason template | Evidence |
| --- | --- | --- |
| 949 | `out of reach at {point}` | UNKNOWN. `chain` runs numerical IK from the previous sampled joint solution before checking residuals. |
| 953 | `the arm / hand would hit the {structure list} near {point}` | UNKNOWN. Static collision check at the joint configuration returned by chain IK. Another arm branch can change this hit. |
| 956 | `the arm / hand would hit {object list} near {point}` | UNKNOWN. Object collision check at the returned joint configuration. The message does not distinguish hand-only contact from arm contact. |
| 958 | `IK jumps branch near {point}` | UNKNOWN. Joint jump threshold applied after numerical IK. |
| 983 | `goal cell {cell} is occupied by {object}` | Deterministic cell occupancy check after approach and lift, prior to the carry RRT. The pinned two-coordinate ShelfEnv cell convention prevents the comparison with the normalized three-coordinate cell from firing on this path. The harness preserves the source behavior. |
| 1034 | `the hand (closing axis {degrees} deg) would overlap a neighbour at the start` | Deterministic. Carry endpoint footprint predicate at the original grasp XY. The test occurs after approach and lift IK and depends only on object positions, dimensions and prescribed hand orientation and width (lines 974–1025). |
| 1036 | `the hand (closing axis {degrees} deg) would overlap a neighbour at the goal` | Deterministic. The same footprint predicate evaluated at the goal cell before carry RRT. |
| 1038, `rrt_connect.py:99,101` | `RRT-Connect: {start/goal} configuration is in collision` | UNKNOWN default. On the carry path the same footprint endpoints are checked first at lines 1033–1036. The unqualified planner message itself is insufficient evidence. |
| 1040 | `no sideways route for {object} to cell {cell}: other objects block it` | UNKNOWN. Emitted when the finite 2-D RRT search returns no route. |
| 1096, `rrt_connect.py:99,101` | `free move: RRT-Connect: {start/goal} configuration is in collision` | UNKNOWN. Free-space endpoint predicates check the full arm, with a goal derived from sampled IK and a start that may be the result of previous moves. |
| 1098 | `free move: RRT-Connect found no joint-space route` | UNKNOWN. Finite joint-space RRT search failure. |
| 1118 | `hover pose {point} is out of reach` | UNKNOWN. Multi-seed hover IK from the alternate open-scene branch. |
| 1123 | `grasp pose {point} is out of reach (or the arm would hit the structure there)` | UNKNOWN. Finite `ik_candidates` search and static filtering. Legacy `kind()` can call it CERTIFIED because the text contains “would hit”. |

DOMAIN_EXHAUSTED requires deterministic reasons for all 32 grasps of the failed step. A failed execution, grip failure or administrative wall produces UNKNOWN. The harness never emits CERTIFIED_INFEASIBLE.

## Seed propagation

`bd_3dt.py:96–107` passes the same query seed separately to each grasp. `shelf_scene.py:1211–1218` passes that seed to approach, carry and retreat planning. The joint-space transit RRT and shortcut use it at lines 1092 and 1099, and the planar carry RRT and shortcut at lines 1037 and 1041. Planner and shortcut each create their own NumPy generator from that seed (`rrt_connect.py:72`, `rrt_star.py:389`). Initial IK branch candidates use home, fixed ready joints, three base-angle variants and 12 offsets from an independent generator fixed at seed 7 (`shelf_scene.py:908–938`). The chained IK uses the previous joint solution as its initial guess (lines 940–961). Query seed changes the randomized route and smoothing, leaving the IK seed construction unchanged. Seed 0 is primary. A nonzero T4 seed is injected at its query boundary without changing `teach()`'s source, search budget, or reset semantics.

## A3 contact assurance

The source static arm checker uses its default finger configuration. Independent P1 replay observed 0.123 mm sampled ceiling penetration and 0.030 mm during dynamics for a nominal action the teacher verified. The primary P2 class is unchanged. The A3 instrument reads MuJoCo contacts after each original physics step in T1, T3, T5 and every T4 `run_plan` call. It records these groups:

- Robot and shelf structure, including the physical ceiling.
- Robot and other objects, using the selected action object as the handled object for the entire execution.
- The handled object and any geom except the support board and gripper bodies.

Each group includes its geom-name pairs and maximum `max(0, -contact.dist) × 1000` in millimetres. A selected pair at zero depth still counts as a contact. The instrument reads the contacts produced by the physics step without running any additional collision detection or changing state. A VERIFIED T1, T3 or T5 row carries a contact-free or with-contact assurance field. T4 reports contacts per executed action, including unsuccessful sequence attempts. The assurance counts use the T1, T3 and T5 rows. The optional waypoint check at commanded finger states was skipped to keep the smoke focused on physics execution.

## Reproduction

Use the pinned interpreter, the frozen input directory, P1 calibration file and harness commit `b5827087217b39c18448402a5d511172ff3d62cf`. Supply the frozen protocol from main commit `6aa12c5`. Set `RIMOR_TEACHER_SNAPSHOT` to the read-only teacher export and use `PYTHONPATH=src MUJOCO_GL=egl OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1`. The common CLI prefix is:

```sh
nice -n 10 timeout --kill-after=30s 9000s "$P2_PYTHON" -B -m vheight --out "$RUN" --commit "$HARNESS_COMMIT"
```

Run `p2-freeze`, then `p2-accept --stratum 1` and `p2-accept --stratum 2`, passing `--inputs`, `--protocol` and `--calibration` to each command. After both acceptance records pass, use `p2-smoke --stratum {1,2} --pose-index {0..8} --seed 0` with the same three inputs. Each root/pose/seed shard appends and syncs one row per test or candidate. Existing rows are retained on resume. A `STOP` file stops scheduling within each shard between jobs. The per-test or per-candidate alarm is 3,600 seconds and records UNKNOWN with reason `ADMIN_WALL`. Witness arrays use the teacher's content-addressed NPZ store.

## Nominal acceptance

The runtime was Python 3.10.22, MuJoCo 3.16.0 and NumPy 2.2.6. The P2-E1 implementation run used `gpt-6.2-sol` at medium reasoning. `PYTHONPATH=src python -B -m unittest discover -s tests -v` passed 10 tests locally and on the compute host. MuJoCo simulations ran on the compute host.

| Calibration stratum | Stored T4 `verified_K`, original and minimal witness IDs | Staged `perm3d.seq` comparisons | A3 bitwise checks | T4 wall (s) |
| --- | --- | --- | --- | --- |
| K1 | All matched | 17/17 matched | 2/2 passed | 58.4 |
| K2 | All matched | 5/5 matched | 2/2 passed | 50.6 |

Both candidate sets were enumerated within the frozen domain. The equivalence check ran the extracted staged function with its original teacher environment and compared its result and witness IDs to the adapter at nominal. The contact check separately compared audited and unaudited adapter executions on the no-op and minimal candidate of both roots, including exact qpos and qvel bits for the arm, gripper and objects. In both roots the no-op was rejected before physics execution. The verified minimal sequences exercised the instrumentation over two actions in K1 and three in K2. The preliminary A2 acceptance jobs were stopped when A3 arrived. The reported acceptance is from the A3 run.

| Input file | SHA-256 |
| --- | --- |
| Frozen manifest | `c579c67d2c550b79f7681045ad969649f772ba7a54b600e3893bb294326e8401` |
| Frozen A3 protocol | `5878fb94da7753c297c24f7406a1b5f95b0a166e9581458ec0041dcbc3ccadf5` |
| P1 static reach calibration JSONL | `287296e4889dcf490305ed286056b6a704a566c4a1a2f90f636757d4bd7f624a` |
| Staged sequence reference | `3879b41ee9014661283cec5b514c2f658cf96916b17c177d8abca1104a2f9a11` |
| Calibration candidate file | `0dc64cc24ce87157a1af66eb691845e71c660bff26595910772f4e5daf391612` |

## Calibration smoke results

The table gives exact class counts in the order **VERIFIED / DOMAIN_EXHAUSTED / UNKNOWN / INVALID_START / NOT_RUN**. T2 rows point to the P1 evidence. The per-pose wall column sums the individual job wall times. Contact and depth columns count VERIFIED T1, T3 and T5 rows. The nominal pose is (0, 0). The wall-time percentiles use nearest rank.

| Calibration stratum | u/h (cm) | T0 | T1 | T2 | T3 | T4 | T5 | T4 verified_K upper bound | Contact-free / with contact | Max depth >0 / >0.5 / >1 mm | Job wall (s) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| K1 | -10/-10 | 1/0/0/0/0 | 1/0/0/0/0 | 0/0/0/0/1 | 0/0/1/0/0 | 1/0/0/0/0 | 4/0/13/0/0 | 1 | 4 / 1 | 1 / 0 / 0 | 382.8 |
| K1 | -10/+0 | 1/0/0/0/0 | 1/0/0/0/0 | 0/0/0/0/1 | 0/0/1/0/0 | 1/0/0/0/0 | 8/0/9/0/0 | 1 | 9 / 0 | 0 / 0 / 0 | 300.3 |
| K1 | -10/+10 | 1/0/0/0/0 | 1/0/0/0/0 | 0/0/0/0/1 | 0/0/1/0/0 | 1/0/0/0/0 | 7/0/10/0/0 | 1 | 7 / 1 | 1 / 0 / 0 | 402.0 |
| K1 | +0/-10 | 1/0/0/0/0 | 1/0/0/0/0 | 0/0/0/0/1 | 0/0/1/0/0 | 1/0/0/0/0 | 4/0/13/0/0 | 2 | 4 / 1 | 1 / 0 / 0 | 490.9 |
| K1 | +0/+0 | 1/0/0/0/0 | 1/0/0/0/0 | 0/0/0/0/1 | 0/0/1/0/0 | 1/0/0/0/0 | 8/0/9/0/0 | 1 | 9 / 0 | 0 / 0 / 0 | 331.6 |
| K1 | +0/+10 | 1/0/0/0/0 | 1/0/0/0/0 | 0/0/0/0/1 | 0/0/1/0/0 | 1/0/0/0/0 | 7/0/10/0/0 | 1 | 8 / 0 | 0 / 0 / 0 | 317.8 |
| K1 | +10/-10 | 1/0/0/0/0 | 1/0/0/0/0 | 0/0/0/0/1 | 0/0/1/0/0 | 1/0/0/0/0 | 7/0/10/0/0 | 1 | 8 / 0 | 0 / 0 / 0 | 426.3 |
| K1 | +10/+0 | 1/0/0/0/0 | 1/0/0/0/0 | 0/0/0/0/1 | 0/0/1/0/0 | 1/0/0/0/0 | 8/0/9/0/0 | 1 | 7 / 2 | 2 / 0 / 0 | 345.0 |
| K1 | +10/+10 | 1/0/0/0/0 | 1/0/0/0/0 | 0/0/0/0/1 | 0/0/1/0/0 | 1/0/0/0/0 | 4/0/13/0/0 | 1 | 5 / 0 | 0 / 0 / 0 | 344.8 |
| K2 | -10/-10 | 1/0/0/0/0 | 1/0/0/0/0 | 0/0/0/0/1 | 0/0/1/0/0 | 1/0/0/0/0 | 2/0/3/0/0 | 2 | 2 / 1 | 1 / 0 / 0 | 434.9 |
| K2 | -10/+0 | 1/0/0/0/0 | 1/0/0/0/0 | 0/0/0/0/1 | 0/0/1/0/0 | 1/0/0/0/0 | 3/0/2/0/0 | 1 | 4 / 0 | 0 / 0 / 0 | 193.2 |
| K2 | -10/+10 | 1/0/0/0/0 | 1/0/0/0/0 | 0/0/0/0/1 | 0/0/1/0/0 | 1/0/0/0/0 | 3/0/2/0/0 | 1 | 4 / 0 | 0 / 0 / 0 | 365.3 |
| K2 | +0/-10 | 1/0/0/0/0 | 1/0/0/0/0 | 0/0/0/0/1 | 0/0/1/0/0 | 1/0/0/0/0 | 0/0/5/0/0 | — | 1 / 0 | 0 / 0 / 0 | 263.2 |
| K2 | +0/+0 | 1/0/0/0/0 | 1/0/0/0/0 | 0/0/0/0/1 | 0/0/1/0/0 | 1/0/0/0/0 | 2/0/3/0/0 | 2 | 3 / 0 | 0 / 0 / 0 | 219.7 |
| K2 | +0/+10 | 1/0/0/0/0 | 1/0/0/0/0 | 0/0/0/0/1 | 0/0/1/0/0 | 1/0/0/0/0 | 3/0/2/0/0 | 1 | 4 / 0 | 0 / 0 / 0 | 144.2 |
| K2 | +10/-10 | 1/0/0/0/0 | 1/0/0/0/0 | 0/0/0/0/1 | 0/0/1/0/0 | 0/0/1/0/0 | 0/0/5/0/0 | — | 1 / 0 | 0 / 0 / 0 | 291.1 |
| K2 | +10/+0 | 1/0/0/0/0 | 1/0/0/0/0 | 0/0/0/0/1 | 0/0/1/0/0 | 1/0/0/0/0 | 3/0/2/0/0 | 1 | 3 / 1 | 1 / 0 / 0 | 124.4 |
| K2 | +10/+10 | 1/0/0/0/0 | 1/0/0/0/0 | 0/0/0/0/1 | 0/0/1/0/0 | 1/0/0/0/0 | 0/0/5/0/0 | — | 1 / 0 | 0 / 0 / 0 | 228.9 |

| Calibration stratum | Test | Rows | Median wall (s) | P90 wall (s) |
| --- | --- | --- | --- | --- |
| K1 | T0 | 9 | 0.59 | 0.68 |
| K1 | T1 | 9 | 17.83 | 23.03 |
| K1 | T3 | 9 | 17.76 | 19.60 |
| K1 | T4 | 9 | 106.64 | 132.98 |
| K1 | T5 | 153 | 13.00 | 21.13 |
| K1 | T5 len 0 | 9 | 8.85 | 9.37 |
| K1 | T5 len 1 | 36 | 10.99 | 17.24 |
| K1 | T5 len 2 | 108 | 14.80 | 23.38 |
| K2 | T0 | 9 | 0.57 | 0.64 |
| K2 | T1 | 9 | 22.63 | 32.93 |
| K2 | T3 | 9 | 20.47 | 26.84 |
| K2 | T4 | 9 | 94.75 | 224.22 |
| K2 | T5 | 45 | 13.91 | 33.24 |
| K2 | T5 len 0 | 9 | 9.55 | 13.21 |
| K2 | T5 len 1 | 18 | 18.63 | 37.96 |
| K2 | T5 len 2 | 18 | 20.03 | 41.70 |

All 18 T0 starts and all 18 T1 empty-target executions verified. All 18 T3 direct executions were UNKNOWN. T4 verified a B-sequence execution in 17 of 18 rows. T5 verified 73 of 198 candidates across the matched poses (K1 57/153, K2 16/45). The other 125 T5 rows were UNKNOWN. There were no DOMAIN_EXHAUSTED rows or administrative caps. All 18 T3 failures and 110 T5 failures carried the legacy CERTIFIED tag while their evidence class remained UNKNOWN.

- **K1.** T4 reported an upper bound of one relocation at eight poses and two at (0, −10) cm. Per-pose T5 verification ranged from four to eight candidates. The stored minimal sequence verified at eight poses, with an UNKNOWN result at the other pose. Eight candidates verified at least once.
- **K2.** T4 reported one relocation at four poses and two at two poses. At (0, −10) and (+10, +10) cm, the source `verified_K` was absent and a two-relocation non-minimal B sequence independently passed the same teacher checks, establishing a best-found upper bound of two. At (+10, −10) cm, T4 remained UNKNOWN. Per-pose T5 verification ranged from zero to three candidates. The stored minimal sequence verified at six poses, with UNKNOWN results at the other three. Three candidates verified at least once.
- **Contact.** Seven of 91 VERIFIED T1/T3/T5 rows had audit contacts, including six of 73 VERIFIED T5 rows. All seven had positive penetration, and all were below 0.5 mm. The largest was 0.1373 mm. The pairs involved a finger pad and the physical ceiling or support board. T4 audited 84 action executions, with three robot–shelf contact events and maximum penetration of 0.0866 mm. In total the audit covered 361 action executions.
- **Resources and checks.** The smoke used 12 workers for 645.78 s elapsed. Summed operation CPU time was 1.558 hours, summed operation wall time was 1.557 hours, and peak per-worker RSS was 556.25 MiB. Host snapshots while the jobs ran showed at least 30 GiB free and 117 GiB available. Post-run validation confirmed all 288 unique rows and rehashed all 273 referenced witnesses. A completed nominal shard resumed with its JSONL SHA-256 unchanged. Worker processes exited. The checksummed evidence copy is in `experiments/p2/smoke/` in the main checkout.

The verified candidate sets changed between poses in each root. Eleven of 22 candidates verified at some poses and were UNKNOWN at others. No candidate verified at all nine poses. These are seed-0 observations on the calibration roots. UNKNOWN cells leave alternative executions unresolved.

## Pilot cost estimate

The estimate uses only the frozen pilot root JSON and sealed sequence metadata for pilot candidate counts. Candidate construction for sizing performs no simulation and does not freeze a pilot run. Estimate one unit of work per root × pose, plus one job per T5 candidate at that pose. For K1 and K2, use the calibration stratum's measured T0/T1/T3/T4 wall estimates and its T5 wall estimates by sequence length when available. For K0, K3 and NONE, use pooled calibration timings for T0/T1/T3 and T5, and the selected pilot roots' stored nominal legacy T4 times as proxies. For a candidate length absent in a calibration stratum, use the pooled value. If length 3 is absent from both roots, use 4/3 of pooled length-2 cost, reflecting at most four actions versus three. Multiply by 9 matched poses. Convert wall-work to CPU time with the smoke median CPU/wall ratio. P90 uses the nearest-rank statistic and a sum of component p90s as a planning scenario. The observed calibration tails and the proxy strata make these scenario estimates.

A discordant pose pair for one candidate adds up to four jobs, two poses by two rerun seeds. The same candidate × pose × seed key may occur in multiple pairs and is run once. Concordant controls also consume rerun jobs. The actual discordance and control cost can be counted only after seed 0. The smoke had mixed VERIFIED and UNKNOWN results on 11 of 22 candidates. With all pose pairs eligible, this would flag half of its unique T5 candidate-pose cells. Use that fraction as a workload scenario, and use all T5 cells as the workload envelope including possible controls. This estimate does not assume that a changed answer survived reruns.

For the pilot, freeze all candidates before any non-nominal run, then schedule T0 and release the valid root-pose jobs into the queue. Keep T4 in separate processes because the teacher binds its environment factory process-wide. Use small T5 shards carrying the frozen candidate hash and group them by root and pose where practical. Assign the larger predicted shards first to reduce the tail, and reuse the same content-addressed store across shards. Use at most twelve workers while available memory stays above the floor. T2 refers to the calibration artifact. T6 remains separate. Schedule discordant cells and predeclared matched controls after the primary pass.

| Pilot stratum | Roots | Candidates per stratum across roots | T4 median / p90 proxy (s) | Seed 0 CPU h median / p90 | T5-only CPU h median / p90 |
| --- | --- | --- | --- | --- | --- |
| 0 | 2 | 6 | 68.3 / 106.2 | 0.71 / 1.12 | 0.17 / 0.32 |
| 1 | 3 | 40 | 106.6 / 133.0 | 2.42 / 3.42 | 1.34 / 2.09 |
| 2 | 3 | 74 | 94.8 / 224.2 | 4.62 / 8.89 | 3.58 / 6.75 |
| 3 | 2 | 34 | 90.3 / 97.3 | 2.01 / 3.18 | 1.36 / 2.43 |
| NONE | 2 | 80 | 529.2 / 675.8 | 6.50 / 10.00 | 3.66 / 6.35 |

Across the 12 pilot roots, the metadata yields 234 distinct root-local candidates and 2,106 seed-0 T5 jobs. Seeds 1–2 were unused in the smoke. The table below uses 12 workers and excludes scheduling tails and communication overhead.

| Pilot workload scenario | CPU hours, median / p90 | Ideal wall hours, median / p90 |
| --- | --- | --- |
| Seed 0, T0–T5 | 16.26 / 26.60 | 1.35 / 2.22 |
| Seed 0 plus seeds 1–2 on 50% of unique T5 cells | 26.37 / 44.55 | 2.20 / 3.71 |
| Seed 0 plus seeds 1–2 on every T5 cell | 36.48 / 62.49 | 3.04 / 5.20 |

The last two rows assume that selected rerun cells cost the same on average as the full set. Actual costs depend on which candidates disagree and the runtime of their matched controls. K0, K3 and NONE have zero calibration smoke roots. Length-three candidate timings and those strata's posed T4 timings remain unmeasured. The 50% rate is a calibration scenario with two roots, and the pilot's discordance rate remains open.

The launcher is scoped to calibration roots. Pilot allocation, matched control selection and T6 are outside this run. No pilot scene was simulated and no seed rerun was executed.
