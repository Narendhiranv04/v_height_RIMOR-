# HV-2: harness for `rimor-height-v1`

**Date:** 2026-12-22. **By:** Claude Opus 5.6, medium effort. **Scope:** code, tests, parity and smoke only. No evaluation experiment was launched. Pilots used tier B roots. A1/A0 roots ran only in the parity set, as repeats of stored P3 rows. No new A0 outcome was produced or read.

## 1. Result

| Item | Result |
|---|---|
| Parity with both P3 logs | **88 / 88 rows exact**, 244 witness IDs included; repeated on the final code with the same result |
| Hook checks | all pass (§4) |
| Kill and resume | 48 / 48 rows, no duplicate, all identical to an uninterrupted run |
| **B** (median default REPAIR CPU) | **23.430 s**, so the policy limit 4 × B is 93.72 s |
| Bank | 144 / 144 REPAIR roots have six legal plans; none has only one |
| To run after reuse | 16,625 jobs, about **156 CPU h**, about **13 h** wall at 12 workers (A1 104, A0 52), without B, CONFIRM and E |
| Tests | 57 hv tests pass on the compute host. Locally the four MuJoCo tests skip |

**Needs a decision before the freeze:** with ikB4 at a median 54 s per trial, R2, R3 and S2 fit only about two retries into 4 × B. R3 is the prespecified comparator, so P3 compares many cheap attempts with few costly ones (§8, item 1).

## 2. Design facts verified from source

- `evaluate` runs X and the connector in one environment and Y in a new one. For an empty plan the connector still runs, from q_ready to q_ready. X is therefore trivial but not skipped.
- `at_ready` is |q − q_ready| < 1e-6 rad. It was true for the first action and the Y query in all 700 checked trials (largest deviation 7e-10 rad) and false after all 18 executed connectors.
- The IK start list is five fixed starts, then the random ones. The generator is recreated for each pose, so a seed is one fixed set of 12 (or 63) offsets, not fresh draws. The first 12 ikB4 starts equal the default ones at the same seed.
- Branches are tried nearest to the current arm pose first. ikB4 can therefore choose another branch and path even where the default succeeds. It is not "default, then more".
- The planner stores only the first branch's error per grasp, so an RRT cap on a later branch is invisible in P3 reasons. The harness counts capped RRT calls per query and separates `RRT_CAP_REACHED` from `CANDIDATES_EXHAUSTED`.
- Planner code catches only `RuntimeError` and `ValueError`; `rimor_xy` catches its own `AdminWall`. The CPU timer raises a `BaseException` from SIGPROF, and SIGALRM still works inside it.
- The main P3 sweep predates the IK hook. Its `scene_adapter` and `rimor_xy` differ from today's files and it had no `ik.py`. The IK pass used today's eight evaluator files byte for byte.

**Where a seed has no effect**

- The RRT seed does nothing when the straight line is free. In the hook example 2 of 4 free moves and 1 of 3 carries were sampled.
- The IK seed does nothing for poses whose kept solutions come from the fixed starts. Seeds 7 and 11 kept bit-identical solutions for 16, 18 and 23 of 32 target grasps at −12.5, 0 and +12.5 on one root.
- The IK seed never affects start checks, Cartesian chains, the connector or q_ref.
- Grasp order cannot change which grasps are feasible for a single query, only which feasible one is used and the cost.

## 3. Parity and reuse

The set has one row per available stratum of log × variant × length × height, chosen by hash: 60 main rows (48 at RRT seed 0, 12 at seeds 1 and 2), 14 ikB4 and 14 IK seed 11. Lengths L0–L3 have 23, 21, 21 and 23 rows. Heights are −12.5, −7.5, −5, 0, +2.5, +5, +7.5, +10 and +12.5. Stored outcomes are 48 contact-free, 4 with contact, 16 X failures and 20 Y failures. Every field except the three timing fields was compared. The one addition is `xy.ik`, which the main log never wrote.

A stored row is reused only if root hash, plan, height, all four IK parameters, RRT seed, protocol, teacher commit, input hashes and pinned launch commit match, its record repeats the same values, and it has both bits. Reuse also requires that the parity run used the present evaluator and teacher files. `code_sha256` is not compared.

| Manifest | Jobs | Reused (main + IK) | To run |
|---|---|---|---|
| A, A1 / A0 | 4,800 / 2,400 | 954 + 259 / 456 + 126 | 3,587 / 1,818 |
| C, A1 / A0 | 5,184 / 2,592 | 288 / 144 | 4,896 / 2,448 |
| D, A1 / A0 | 1,440 / 720 | none | 1,440 / 720 |
| F, A1 / A0 | 1,176 / 540 | none | 1,176 / 540 |

## 4. Hook checks

| Claim | Evidence |
|---|---|
| IK seed | Seeds 7, 11 and 17 give different random starts at all three heights |
| ikB4 | 68 starts instead of 17, 16 branches instead of 4. Kept solutions over 32 target grasps rise 31 → 52, 36 → 62 and 19 → 27 at −12.5, 0 and +12.5 |
| RRT seed | The job's seed, and no other, reached free moves, carries, both shortcut routines and the connector |
| Grasp order | IDs and geometry unchanged, order changed, repeatable, seed-dependent, source order restored |
| No leaks | A trial repeated after others with different height, budget, seeds and order is identical; so is one after an interrupted attempt |
| Policies | The first attempt equalled the stand-alone trial in 90 / 90 runs. Used CPU never exceeded the limit by more than 0.06% |

## 5. Bank

No plan is missing. The V3.4 record holds proposals for every panel root and agrees with every original decision. Its SHA-256 is `11de7ed5890638eb3f38babb4f07146dac9880e5384e3c80811911d99880d66e`. Bank code sees a view of the root without label fields; deleting or corrupting `parking`, `labels`, `roles` or `verified_K` leaves the bank unchanged.

| Tier, length | Roots | Unavailable categories (roots) | New destinations: proposal / fallback |
|---|---|---|---|
| A1 L1 | 12 | order 12, object 5, longer 5 | 43 / 5 |
| A1 L2 | 30 | object 10, longer 10 | 87 / 0 |
| A1 L3 | 54 | longer 54, object 15 | 129 / 0 |
| A0 L1 | 6 | order 6, object 3, longer 3 | 21 / 3 |
| A0 L2 | 15 | object 8, longer 8 | 38 / 0 |
| A0 L3 | 27 | longer 27, object 8 | 64 / 0 |

Object and longer are unavailable when every non-target object is already moved. Empty slots are filled.

## 6. Measured CPU per job (mean seconds, tier B)

Columns are −12.5 / 0 / +12.5 cm. HV-3 used one to four further cores during these runs, so total load was above 12 processes.

| Configuration | L0 | L1 | L2 | L3 |
|---|---|---|---|---|
| Original, default (A, C) | 8.5 / 3.4 / 6.1 | 25.7 / 10.0 / 11.8 | 35.9 / 13.8 / 22.4 | 39.0 / 23.2 / 30.6 |
| Original, ikB4 (A) | 19.6 / 5.7 / 12.4 | 35.8 / 16.8 / 26.5 | 62.0 / 21.5 / 43.1 | 90.9 / 50.8 / 75.7 |
| Other bank plans, default (C) | – | 24.7 / 14.4 / 16.6 | 29.8 / 16.3 / 22.6 | 37.7 / 27.6 / 30.7 |
| F `all_branches` | 16.3 / 5.3 / 14.2 | 31.5 / 23.7 / 26.6 | 41.4 / 17.1 / 30.4 | 98.0 / 45.9 / 80.9 |
| F `ceiling_relaxed` | 4.0 / 5.0 / 11.5 | 17.0 / 30.4 / 20.7 | 20.4 / 12.3 / 25.0 | 54.6 / 47.6 / 73.4 |
| F both | 4.1 / 4.5 / 11.4 | 13.0 / 23.8 / 25.1 | 18.7 / 12.6 / 26.3 | 48.8 / 42.6 / 73.1 |
| D, mean of five policies | – | 91.9 / 49.5 / 52.0 | 30.9 / 7.5 / 24.2 | 69.0 / 12.3 / 58.9 |
| E continuity | – | 69.8 / 46.9 / 33.6 | 57.2 / 14.4 / 30.0 | 65.7 / 17.8 / 59.0 |

Roots per cell: originals 12, 5, 13 and 22 for L0–L3; F 12, 3, 6 and 11 (a subset, so do not compare F with the original rows as a paired effect); bank 3, 6 and 11 roots × 5 plans; D and E only 2.

B is the median of 120 default REPAIR trials on 40 roots (5 L1, 13 L2, 22 L3). Medians by height are 32.2, 17.6 and 23.6 s; the ikB4 median is 54.0 s.

## 7. Projection

A, C and F scale each panel root's own stored P3 cost by the tier B cost ratio of that configuration, length and height. ±5 and ±7.5 cm use the ratio at ±12.5 cm. D uses the smoke means and is the weakest number.

| CPU h | A | C | D (hard cap) | F | Total |
|---|---|---|---|---|---|
| A1 | 38.6 | 36.9 | 16.3 (37.5) | 12.3 | 104 |
| A0 | 19.2 | 18.7 | 8.2 (18.7) | 5.9 | 52 |

- Wall time at 12 workers is about 8.7 h for A1 and 4.3 h for A0. If every policy reaches its limit, the total is 188 CPU h, or 15.7 h.
- CONFIRM has at most 144 jobs, about 3 CPU h. E has at most 108 jobs, about 1.5 CPU h. Experiment B is HV-3's estimate and is not included.
- Storage is 14–23 kB per trial or policy row with witnesses and 38 kB per continuity row: about 0.35 GB in total, against 34 GB free and the 20 GB floor. Peak memory was 0.5 GB per worker.

## 8. Proposed amendments and conservative readings

1. **D budget.** Decide whether 4 × B is enough for R3. Keeping it is defensible as an equal-compute test, but P3 > 0 could then mean only "cheap retries beat strong retries". R1 against S1 separates these and should be reported beside P3.
2. **End of a schedule.** Repeating a finished seed pair gives an identical trial, so R1, R2, S1 and S2 stop after the eighth pair (`SCHEDULE_EXHAUSTED`). R3 cycles the pairs, because each attempt has a new grasp order. None of the 90 smoke runs exhausted its schedule.
3. **Next seed pair.** R2 and R3 go from (7, 0) default to (11, 1) with ikB4. They never try (7, 0) with ikB4, whereas S2 uses that pair for the remaining bank plans.
4. **Start check** is charged on every attempt of every policy.
5. **Proposal rule.** §4C gives two orders, proposals first and smallest plan hash. The code picks the smallest plan hash among proposal-based candidates and uses other legal cells only if there are none. Fill slots use the same rule; order and removal edits rank with proposals.
6. **Reuse of the main sweep.** PA4 cannot hold literally for it, because three evaluator files changed when the IK hook was added. It is reused on the exact parity rows. Alternatively, rerun its 1,842 rows.
7. **E settings.** The protocol names no seeds. The builder uses default budget, (7, 0), all three heights, both plans of each crossover scene and the control's stable plan.
8. **Crossovers and controls** need all nine cells of a plan. A plan with a missing cell cannot qualify. A crossover without a matching control is listed, not replaced.
9. **D depends on machine load.** CPU time, and so truncation, varies between runs. Keep 12 workers and no other heavy jobs during D.
10. **F on A0** is blind like A, C and D. The protocol should say in which step F runs.

## 9. Continuity smoke

X passed in all 18 runs (6 roots × 3 heights). The continuous outcome agreed with the reset outcome in 16. The two mismatches were at target planning (`Y:PLAN`). The Y result agreed with the `all_branches` reset in 17. The chosen target grasp often differs: it was the same in 8 of the 13 runs where both chose one. The largest object offset from the reset state was 12.2 mm and the largest arm error 4e-4 rad. This is a check of the code on training roots, not evidence for E.

## 10. Commands

Set `RIMOR_TEACHER_SNAPSHOT`, `VHEIGHT_COMMIT`, `PYTHONPATH=<code>/src` and the three thread variables to 1. `$P1` and `$P2` are the P3 run directories.

```bash
# compile the config where a YAML parser exists
python -m vheight.hv.config --yaml configs/height_verification_v1.yaml --out config.json
# panel, bank, parity
python -m vheight.hv.panel --config config.json --scenes $P1/scenes.jsonl --decisions $P1/decisions/decisions.jsonl --manifest MANIFEST --out frozen/panel.jsonl
python -m vheight.hv.bank --panel frozen/panel.jsonl --roots $P1/roots --decisions $P1/decisions/decisions.jsonl --proposals $P1/decisions/pred_all.jsonl --out frozen/bank.jsonl
python -m vheight.hv.parity jobs --config config.json --scenes $P1/scenes.jsonl --decisions $P1/decisions/decisions.jsonl --main $P1/sweep/runs.jsonl --ik $P2/ikpass/runs.jsonl --out parity
python -m vheight.hv.runner run --config config.json --panel parity/panel.jsonl --roots $P1/roots --jobs parity/jobs.jsonl --out smoke/parity
python -m vheight.hv.parity compare --config config.json --runs smoke/parity/runs.jsonl --main $P1/sweep/runs.jsonl --ik $P2/ikpass/runs.jsonl --out parity/parity.json
# smoke: pilot panel, its bank, jobs, run
python -m vheight.hv.panel --config config.json --scenes $P1/scenes.jsonl --decisions $P1/decisions/decisions.jsonl --manifest MANIFEST --pilot 1:5,2:13,3:22 --out pilot/panel.jsonl
python -m vheight.hv.bank --panel pilot/panel.jsonl --roots $P1/roots --decisions $P1/decisions/decisions.jsonl --proposals $P1/decisions/pred_all.jsonl --out pilot/bank.jsonl
python -m vheight.hv.jobs pilot --config config.json --panel pilot/panel.jsonl --bank pilot/bank.jsonl --out pilot/jobs.jsonl
python -m vheight.hv.runner run --config config.json --panel pilot/panel.jsonl --roots $P1/roots --jobs pilot/jobs.jsonl --out smoke/pilot
python -m vheight.hv.parity hooks --config config.json --panel pilot/panel.jsonl --roots $P1/roots --bank pilot/bank.jsonl --out parity/hooks.json
# manifests
python -m vheight.hv.jobs build --config config.json --panel frozen/panel.jsonl --bank frozen/bank.jsonl --decisions $P1/decisions/decisions.jsonl --roots $P1/roots --base-cpu-s 23.43 --main $P1/sweep/runs.jsonl --ik $P2/ikpass/runs.jsonl --parity parity/parity.json --out frozen
# A1 (NOT RUN). F needs hv/geometry.py from HV-3
python -m vheight.hv.runner run --config config.json --panel frozen/panel.jsonl --roots $P1/roots --jobs frozen/{A,C,D,F}_A1.jsonl --out a1 --workers 12
# A0 (NOT RUN), only after the analysis code is committed
python -m vheight.hv.runner run --config config.json --panel frozen/panel.jsonl --roots $P1/roots --jobs frozen/{A,C,D,F}_A0.jsonl --out a0 --workers 12 --blind
# after unblinding: confirmation and continuity manifests
python -m vheight.hv.jobs confirm --config config.json --panel frozen/panel.jsonl --bank frozen/bank.jsonl --rows a1/runs.jsonl a0/runs.jsonl frozen/C_A1.reused.jsonl frozen/C_A0.reused.jsonl --out frozen
```

To resume, repeat the same run command. `touch OUT/STOP` stops launching; remove the file before resuming. `runner status --out OUT` shows progress; for a blind run it gives only rows and harness crashes. Reused rows are in `frozen/*.reused.jsonl`, not in `runs.jsonl`, so analysis must read both.

## 11. Not tested

- `probe` and `refmap` jobs through this runner. F and the continuity comparison were smoke-tested with HV-3's `geometry.py` at its commit `dc53e20` placed beside this code; the branches are not merged. Rerun parity after merging.
- `jobs confirm` on real Experiment C rows (synthetic rows only), and CONFIRM and E on evaluation roots.
- A blind run with real trials; blind mode is tested with synthetic jobs.
- The RAM guard, and the wall cap on a real planner job.
- Whether the D cost estimate holds beyond six roots.

## 12. Deviations and artefacts

- A mistake in an environment file made the first setup command create two empty directories in the host account's home folder, outside the allowed path. Both were confirmed empty and removed. Nothing else was written outside the allowed path.
- The host has no YAML parser, so the config is compiled to JSON with the YAML's SHA-256 inside.
- Twelve tier B direct-plan roots were added to the pilot to measure L0 cost. They do not enter B.
- Smoke, parity and pilot took about one hour of wall time at 12 workers.

| Private file | SHA-256 |
|---|---|
| panel | `4833da95ccdc82919cb678b61fc32e7abdd13c1bc4dd76f4cf208aa7bd995b65` |
| bank | `c7fb3e962e2c167ecadc1c8e26b3961c0e309c9474af470241e332052f62355d` |
| A_A1 / A_A0 | `a42c6bb287fc9f59f1a14da68cecbe9212fc06fe98069acefc152ea335ae04d1` / `db929b26ddfccd02144fa62467e50ce13c66cf50acb3a43cf9678a3d6db01a72` |
| C_A1 / C_A0 | `321ba8471e5ded647e72f88d4519d5f27a6444272860426100da9c51f904a87a` / `45e5b753fbcacfe0e2a4952ab0d130229c371735fe815dac9757a4289b618525` |
| D_A1 / D_A0 | `e144bd7625d13e5d043d85d93ae1bf619354bca86a0783786c6cece7886780e1` / `d117e445eaf6bc9d8bf69f64134653c8f57560c6c1ec79ee60ebfae0e43a59fd` |
| F_A1 / F_A0 | `aeac98d47dd1cd169c8f3a29955fea98d8cc4d9048babadc28266bcd3cd093ed` / `87dfc46ae8bddd28de130ff9d03694c25ddfc1ab74b3602379a54cb4214ef2ab` |
| parity report | `4de89b4b1bc330ed96dcf578225c2d50b0c006b8e6e6afc3f98eea0921897f73` |
| pilot rows | `ed6f797da103db915787b9781b2cdf9bd966c1fe0eaa055311398337220df3e3` |
