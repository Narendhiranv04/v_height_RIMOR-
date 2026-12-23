# Command log of `rimor-height-v1`

Host names and absolute paths are left out. `$P1` and `$P2` are the private P3 output directories, `X` the private local output directory, `F=X/launch/frozen`, `C=configs/height_verification_v1.yaml`. All commands use `PYTHONPATH=src`. Simulation and rendering ran on the server only, with nice 10, one thread per worker and at most 12 workers.

| When (IST) | Where | Command | Result |
|---|---|---|---|
| 22 Dec, before 13:20 | server | `hv.panel`, `hv.bank`, `hv.jobs build`, `hv.geometry panel` | manifests frozen in `configs/height_verification_v1.freeze.json` |
| same | server | `hv.parity jobs`, runner, `hv.parity compare` | 88 of 88 exact |
| same | server | `python -m unittest` on `tests/test_hv_*.py` | 161 tests, no failure, 2 skipped |
| 22 Dec 13:20 | server | `hv.runner run --jobs F/{A,B,C,D,F}_A1.jsonl --out a1 --workers 12 --blind` | 13,862 of 13,862, ended 23 Dec 01:27 |
| 23 Dec | server | `hv.parity legacy` on A1 | 1,214 of 1,214 exact |
| 23 Dec | laptop | `hv.stats lock`, then `hv.stats run --unblind-a1` at `ce7c032` | lock written, A1 opened |
| 23 Dec | laptop | `hv.validate run`, `hv.validate compare` | no difference |
| 23 Dec 01:28 | server | `hv.runner run --jobs F/{A,C,D,F}_A0.jsonl --out a0 --workers 12 --blind` | 6,108 of 6,108, ended 06:01 |
| 23 Dec 06:25 | server | `hv.parity legacy` on A0 | 582 of 582 exact |
| 23 Dec 06:25 | laptop | `hv.stats cells`, `hv.jobs confirm --lock X/lock.json` | 132 retest and 99 continuity jobs |
| 23 Dec 06:26 | server | `hv.runner run --jobs CONFIRM.jsonl E.jsonl --out after --workers 12 --blind` | 231 of 231, ended 06:38 |
| 23 Dec | laptop | `hv.stats run --unblind-a0 --lock X/lock.json ... --out X/stats_final` | reconciliation OK |
| 23 Dec | laptop | `hv.validate run --confirm CONFIRM.jsonl ...`, `hv.validate compare` | no difference |
| 23 Dec | server | `hv.figures --tables X/stats_final --out X/figures --refmap refmap_identities.csv` | 15 figures |
| 23 Dec | laptop | `hv.bundle --stats X/stats_final --figures X/figures --after X/after/runs.jsonl --a1 X/a1/runs.jsonl --out docs/reports/height_verification_v1 --also-scan REPORT LOGS` | no match for private-text patterns; the hashes in the task log are of files and commits |
| 23 Dec | laptop | `python -m unittest` on `tests/` | 324 tests, no failure, 32 skipped |

Full argument lists are in [HV4_analysis.md](../reports/HV4_analysis.md) §2.
