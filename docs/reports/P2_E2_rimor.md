# P2-E2 sealed RIMOR V3.4 X/Y evaluation

P2-E2 ran on Sol 6.2 Medium from input checkout `8203c73`, using the teacher export at `8fe96075` with MuJoCo 3.16.0 and NumPy 2.2.6. The archived benchmark references teacher `fb1120a30`. The frozen root and export `source_files` hashes agree. All simulation ran on the designated compute host. The sealed decisions and the fixed root list were verified against their pinned manifest and SHA-256 checksums.

The frozen manifest contains **12 roots**. Nine are REPAIR, one is NOOP, and two are ABSTAIN. An earlier task brief listed ten REPAIR decisions. The lead has since confirmed that the brief miscounted and that the frozen manifest, with nine REPAIR roots, is correct. The evaluated denominator is 243 REPAIR and 27 NOOP executions across the nine poses and three seeds, plus two unexecuted ABSTAIN decisions per pose. No model execution or retraining occurred. The view function takes root JSON alone. The canonical SHA-256 of its output was stored once per root, and all 12 serialized views matched the functions extracted from the checksum-pinned `contracts.py:25–26,44–45,83–91`.

## Benchmark execution and assurance

- X follows `fin3d.py:98–126` and the relocation checks from `perm3d.py:64–95`. It uses a fresh posed environment, checks each relocation and carries its achieved arm state into the next action. There is no X target move. The connector follows `bwlphys.py:30,91–118`. It time-parameterizes and executes the return to fixed `q_ref`, opens the gripper and settles, then checks the endpoint joint deviation (≤0.02 rad), object displacement (≤4 mm), expected cells, released hand and zero robot–object contacts. The NOOP X executes only its connector.
- Y follows `fin3d.py:129–148,174–176`. It independently resets at `q_ref` and settles the cells implied by the sealed sequence, including when X rejects. It executes the target transfer to its original in-shelf goal and checks the target cell, target height within 10 mm and all other cell identities. A Y witness alone establishes the settled-endpoint target query. X and Y must both pass for the benchmark task to succeed.
- Both phases use the assigned seed for every query, with the same seed supplied to the X connector. Executed actions use the A3 contact auditor. Connector physics steps also record the A3 groups, with no handled object, and the connector retains the reference endpoint robot–object count. A witness ID is stored even when its planned execution later rejects. VERIFIED requires both phases to pass. Clearance assurance is based on the recorded physics samples. DOMAIN_EXHAUSTED is limited to the deterministic finite grasp checks in the failing query. A failed connector or a planner or execution miss is UNKNOWN. This is sampled and executed evidence under the benchmark protocol.

## Nominal acceptance

At `(0, 0)` and seed 0, all **9 of 9** REPAIR decisions reproduced the sealed outcome. The eight sealed successes completed X and Y. K3-b reproduced FAIL_X as an UNKNOWN rejection at the second relocation. The sealed row has no phase field, so phase parity for K3-b could not be checked against the seal. The NOOP also completed X and Y. All nine successful nominal executions were VERIFIED_CONTACT_FREE. The sweep began after the nominal gate passed.

## Reproduction

From the study checkout, set `RIMOR_TEACHER_SNAPSHOT` to the pinned teacher export and use the designated MuJoCo Python.

```sh
export PYTHONPATH=src MUJOCO_GL=egl OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
nice -n 10 "$P2_PYTHON" -B -m vheight.p2.rimor_xy \
  --inputs "$FROZEN_INPUTS" --out "$T6_RUN" --nominal-only
nice -n 10 "$P2_PYTHON" -B -m vheight.p2.rimor_xy \
  --inputs "$FROZEN_INPUTS" --out "$T6_RUN" --budget-s 14200
nice -n 10 "$P2_PYTHON" -B -m vheight.p2.rimor_xy \
  --inputs "$FROZEN_INPUTS" --out "$T6_RUN" --summarize   # without --pilot: results only
nice -n 10 "$P2_PYTHON" -B -m vheight.p2.rimor_xy \
  --inputs "$FROZEN_INPUTS" --out "$T6_RUN" --summarize --pilot "$TEACHER_RUN"  # after P2-E1 finalizes
PYTHONPATH=src python3 -B -m unittest discover -s tests -v
```

The local run outputs live under the gitignored `experiments/p2/rimor/`. The phase runner appends and syncs complete rows keyed by root, pose and seed. It resumes from those keys and honors the run directory's STOP marker. The administrative cap is 3600 seconds per reference-capped phase. The launcher prints its one-line nominal gate result to `nominal.log` for the nominal-only process and to `sweep.log` for the sweep process. Both read `nominal PASS`.

## Matched poses

All 270 planned execution rows completed: 10 executed roots × 9 poses × seeds 0–2. No row is missing, duplicated or outside the planned key set, and no row was rerun. Poses are given as (lateral u, shelf height h) offsets in cm. The two ABSTAIN roots, NONE-a and NONE-b, are not executed and are excluded from every denominator below. A label's stratum is the manifest's nominal K. The K column below is the length of the sealed sequence. K0-b is in the K0 stratum, and its sealed decision is REPAIR with two relocations.

**Overall.** 193 of 270 rows are VERIFIED. Of those, 173 are VERIFIED_CONTACT_FREE and 20 are VERIFIED_WITH_CONTACT. The other 77 rows are UNKNOWN. No row is DOMAIN_EXHAUSTED. In each of the 74 rejections at a grasp query, at least one of the 32 grasp reasons falls outside the deterministic classes (carry overlap or occupied cell). Those other reasons are IK, reach or arm collision, which the evidence mapping classes as UNKNOWN. No row hit the administrative wall.

- **By decision.** REPAIR: 166 of 243 VERIFIED, 147 of them contact-free. NOOP (K0-a): 27 of 27 VERIFIED, 26 of them contact-free.
- **By sealed length.** VERIFIED REPAIR rows: K = 1 in 27 of 27, K = 2 in 92 of 108, K = 3 in 47 of 108.
- **By seed.** VERIFIED in 64 of 90 rows at seed 0, 65 of 90 at seed 1 and 64 of 90 at seed 2. Contact-free: 58, 57 and 58.
- **Seed agreement.** 88 of the 90 (root, pose) cells have the same outcome class under all three seeds. The two exceptions are K2-b at (−10, −10) (FAIL_Y, SUCCESS, SUCCESS) and K3-a at (+0, −10) (SUCCESS, SUCCESS, FAIL_X at the connector). K2-a at (+10, −10) is UNKNOWN under every seed but changes rejecting phase: X at seeds 0 and 1, Y at seed 2.
- **Nominal pose (+0, +0), seed 0.** These rows are the nominal acceptance rows and match `acceptance.json`.

Per-pose VERIFIED counts and the per-root outcome grid are in the tables below. They are reproduced from `summary.md`, which `--summarize` wrote without `--pilot`. The figure `outcomes.png` sits beside it in the gitignored run copy and shows the same codes for each seed.

### Outcome codes by root and pose (seeds 0 / 1 / 2)

Codes: CF = Verified, contact-free; VC = Verified, with contact; DX = Domain exhausted in X; DY = Domain exhausted in Y; UX = Unknown after X rejection; UY = Unknown after Y rejection; U = Unknown, unresolved; – = Not run.

| Root | Decision | K | (-10, -10) | (-10, +0) | (-10, +10) | (+0, -10) | (+0, +0) | (+0, +10) | (+10, -10) | (+10, +0) | (+10, +10) |
| --- | --- | ---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| K0-a | NOOP | 0 | CF CF VC | CF CF CF | CF CF CF | CF CF CF | CF CF CF | CF CF CF | CF CF CF | CF CF CF | CF CF CF |
| K0-b | REPAIR | 2 | UX UX UX | VC CF CF | VC CF CF | UX UX UX | CF CF CF | CF CF CF | VC CF CF | CF CF CF | CF CF CF |
| K1-a | REPAIR | 3 | UX UX UX | CF CF CF | UX UX UX | UX UX UX | CF CF CF | CF CF CF | UX UX UX | CF VC CF | UY UY UY |
| K1-b | REPAIR | 2 | UY UY UY | CF CF CF | CF VC CF | UY UY UY | CF CF CF | CF CF CF | CF CF CF | CF CF CF | CF VC CF |
| K1-c | REPAIR | 1 | CF CF VC | CF CF CF | CF CF CF | CF CF CF | CF CF CF | CF CF CF | CF CF CF | CF CF CF | CF CF CF |
| K2-a | REPAIR | 2 | CF CF CF | CF CF CF | CF CF CF | CF CF CF | CF CF CF | CF CF CF | UX UX UY | CF CF CF | CF CF CF |
| K2-b | REPAIR | 2 | UY CF VC | CF VC CF | CF CF CF | CF CF CF | CF CF CF | CF CF CF | CF CF VC | CF CF CF | CF CF CF |
| K2-c | REPAIR | 3 | UX UX UX | CF CF CF | CF CF CF | UY UY UY | CF VC CF | UY UY UY | UY UY UY | VC CF CF | UY UY UY |
| K3-a | REPAIR | 3 | CF CF CF | CF VC CF | UY UY UY | VC CF UX | CF CF CF | CF CF CF | CF VC VC | VC VC VC | CF CF CF |
| K3-b | REPAIR | 3 | UX UX UX | UX UX UX | UX UX UX | UX UX UX | UX UX UX | UX UX UX | UX UX UX | UX UX UX | UX UX UX |

### A3 contact assurance of VERIFIED rows

| Root | Executed | Verified | Contact-free | With contact | Max penetration (mm) |
| --- | ---: | ---: | ---: | ---: | ---: |
| K0-a | 27 | 27 | 26 | 1 | 0.006 |
| K0-b | 27 | 21 | 18 | 3 | 0.157 |
| K1-a | 27 | 12 | 11 | 1 | 0.131 |
| K1-b | 27 | 21 | 19 | 2 | 0.087 |
| K1-c | 27 | 27 | 26 | 1 | 0.077 |
| K2-a | 27 | 24 | 24 | 0 | 0.000 |
| K2-b | 27 | 26 | 23 | 3 | 0.059 |
| K2-c | 27 | 12 | 10 | 2 | 0.126 |
| K3-a | 27 | 23 | 16 | 7 | 3.264 |
| K3-b | 27 | 0 | 0 | 0 | 0.000 |
| All | 270 | 193 | 173 | 20 | 3.264 |

### Rejecting phase of non-VERIFIED rows

| Phase | Status | Outcome class | Rows |
| --- | --- | --- | ---: |
| X connector | CONNECTOR_NO_PLAN | UNKNOWN | 1 |
| X relocation:0 | no feasible side grasp | UNKNOWN | 21 |
| X relocation:1 | EXECUTION_NOT_VERIFIED | UNKNOWN | 2 |
| X relocation:1 | no feasible side grasp | UNKNOWN | 15 |
| X relocation:2 | no feasible side grasp | UNKNOWN | 12 |
| Y target | no feasible side grasp | UNKNOWN | 26 |
| Total | | | 77 |

### VERIFIED rate by pose

| Pose (u, h), cm | All rows | REPAIR rows | NOOP rows | Contact-free | Roots VERIFIED under any seed |
| --- | ---: | ---: | ---: | ---: | ---: |
| (-10, -10) | 14/30 | 11/27 | 3/3 | 11/30 | 5/10 |
| (-10, +0) | 27/30 | 24/27 | 3/3 | 24/30 | 9/10 |
| (-10, +10) | 21/30 | 18/27 | 3/3 | 19/30 | 7/10 |
| (+0, -10) | 14/30 | 11/27 | 3/3 | 13/30 | 5/10 |
| (+0, +0) | 27/30 | 24/27 | 3/3 | 26/30 | 9/10 |
| (+0, +10) | 24/30 | 21/27 | 3/3 | 24/30 | 8/10 |
| (+10, -10) | 18/30 | 15/27 | 3/3 | 14/30 | 6/10 |
| (+10, +0) | 27/30 | 24/27 | 3/3 | 22/30 | 9/10 |
| (+10, +10) | 21/30 | 18/27 | 3/3 | 20/30 | 7/10 |

**A3 notes.** All 22 nonzero contact groups in the 20 VERIFIED_WITH_CONTACT rows are robot versus shelf structure. No row records robot contact with a non-handled object, and no row records handled-object contact. Nineteen of the 20 rows peak at 0.168 mm or less. The exception is K3-a at (+0, −10), seed 0, which peaks at 3.264 mm: the ceiling contacts robot geoms while X relocates the first object. Among VERIFIED rows, every connector ends with zero robot–object contacts. The largest connector endpoint deviation from `q_ref` is 0.00051 rad, against a tolerance of 0.02 rad.

**Rejection notes.** Of the 77 UNKNOWN rows, 74 were rejected because the query found no feasible side grasp. Each of those 74 records all 32 grasp reasons. In 67, the reasons mix deterministic and non-deterministic failures. In 7, none is deterministic. The three remaining rows:

- **Connector.** One row (K3-a, (+0, −10), seed 2) failed because RRT-Connect found no route back to `q_ref`.
- **Execution.** Two rows (K2-a, (+10, −10), seeds 0 and 1) planned and executed the second relocation, but the object ended one cell short of its destination with a z error of −51 mm. Both are recorded as EXECUTION_NOT_VERIFIED.

K3-b is rejected in X in all 27 rows. This matches its sealed FAIL_X outcome. Y runs independently of X, so Y can still succeed in rows where X has failed. Those rows are not VERIFIED, because both phases must pass.

**Witness spot checks.** For three rows, every witness was reloaded and compared with the row record:

- K2-b at (+0, +0), seed 0: SUCCESS.
- K3-b at (+0, +0), seed 0: FAIL_X at the second relocation.
- K1-b at (−10, −10), seed 0: FAIL_Y at the target.

In all three:

- Each content ID recomputed to its file.
- The phase order was the full open-to-retreat sequence.
- One witness existed per planned step. Steps rejected with no plan had no witness, and their 32 grasp reasons were all non-empty.
- The end of each carry trajectory equalled the destination cell centre in the shelf frame, including the lateral offset, with error 0.
- Both phases started at `q_ref` (within 4e-7 rad).
- Each connector started within 0.00075 rad of the last retreat state and ended at `q_ref`.
- The recorded phase, status and pass flag agreed with the step that failed.

These checks reload the stored kinematic witnesses. They do not re-execute physics.

## Teacher comparison

COMPARISON_PENDING

The teacher comparison runs after the P2-E1 pilot finalizes, with `--summarize --pilot`. The code for this path (`pilot_records` and `compare`) exists and is unit-tested on synthetic inputs. `pilot_records` returns nothing until the complete T3, T4 and T5 matrix is present.

## Resources and verification

**Execution.** The sweep ran on the compute host with the launcher's default of four worker processes under `nice -n 10`. The view-hash file and the last appended row are about 29 minutes apart, and the summed row CPU time is consistent with four workers.

**Totals across the 270 rows.**
- CPU time: 1.87 h. Summed row wall time: 1.87 h.
- Wall time per row: median 19.3 s, minimum 0.7 s, maximum 117.3 s.
- Peak worker RSS: 581 MiB.
- No administrative-wall stops. No rows were added in this task.

**Validation.** These checks ran read-only on the host, using NumPy only and no MuJoCo, and again on the local evidence copy.
- All 21 entries of the frozen inputs' `SHA256SUMS` match, and `load_inputs` accepts the manifest, the sealed rows and every root.
- The 270 keys are unique and equal the planned key set.
- Every row carries teacher commit `8fe96075`, the frozen manifest and sealed-row SHA-256s, test `T6_rimor_xy`, and the label, decision and decoded sequence of its frozen root.
- In every row, SUCCESS, a passing X and Y, and VERIFIED coincide, and assurance is present exactly on VERIFIED rows.
- All 852 referenced witness files are present, with none unreferenced, and each recomputes to its content ID.
- Nominal acceptance (`acceptance.json`) passed 9 of 9.

**Evidence hashes.**
- Run log `runs.jsonl`: SHA-256 `b9f73b87b1ca0245cc503f37ddb6ef1263d9c7b61b4976ca35c632a2cf976b47`.
- Witness set: the SHA-256 of the sorted map from witness ID to file SHA-256 is `148297b78883edd18283736bd67d4b842f79725e1b3b20b439f2fb2067cbd510`.

**Local copy.** The checksummed copy is in the gitignored `experiments/p2/rimor/`. It holds the run directory, the two launcher logs, the executed source snapshot, the host-side `SHA256SUMS.host` with 857 entries (which the copy passes), `summary.md` and `outcomes.png`.

**Executed code.** The executed `rimor_xy.py` (SHA-256 `45fa5342…`) is identical to the committed module through the launcher. The committed module only adds summary, comparison and table code after that point. The executed `run.py` and `teacher.py` come from the revision before the A4 pilot commit. Their differences from the committed files are confined to the T4 audit and the pilot launcher. `normalized()`, `build_env` and `capture_reasons`, which T6 uses, are unchanged.

**Partial snapshot.** A partial 43-row snapshot of the log, taken by the previous agent during the sweep, is not used.

**Tests.** `PYTHONPATH=src python3 -B -m unittest discover -s tests` passes 20 tests. These include synthetic tests of the comparison path (`compare`, and `pilot_records` waiting for the full matrix) and of the new result tables.
