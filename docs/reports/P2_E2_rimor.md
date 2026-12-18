# P2-E2 sealed RIMOR V3.4 X/Y evaluation

P2-E2 ran on Sol 6.2 Medium from input checkout `8203c73`, using the teacher export at `8fe96075` with MuJoCo 3.16.0 and NumPy 2.2.6. The archived benchmark references teacher `fb1120a30`. The frozen root and export `source_files` hashes agree. All simulation ran on the designated compute host. The sealed decisions and the fixed root list were verified against their pinned manifest and SHA-256 checksums.

The frozen manifest contains **12 roots**. Nine are REPAIR, one is NOOP, and two are ABSTAIN. The task brief listed ten REPAIR decisions, which would imply 13 roots. The frozen manifest determines membership. The evaluated denominator is 243 REPAIR and 27 NOOP executions across the nine poses and three seeds, plus two unexecuted ABSTAIN decisions per pose. No model execution or retraining occurred. The view function takes root JSON alone. The canonical SHA-256 of its output was stored once per root, and all 12 serialized views matched the functions extracted from the checksum-pinned `contracts.py:25–26,44–45,83–91`.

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
  --inputs "$FROZEN_INPUTS" --out "$T6_RUN" --summarize --pilot "$TEACHER_RUN"
PYTHONPATH=src python3 -B -m unittest discover -s tests -v
```

The local run outputs live under the gitignored `experiments/p2/rimor/`. The phase runner appends and syncs complete rows keyed by root, pose and seed. It resumes from those keys and honors the run directory's STOP marker. The administrative cap is 3600 seconds per reference-capped phase. The nominal process and sweep share one log.

## Matched poses

RESULTS_PENDING

## Teacher comparison

COMPARISON_PENDING

## Resources and verification

RESOURCES_PENDING
