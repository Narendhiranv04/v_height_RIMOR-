# HP-A parts 1, 3 and 4: motion layer, scenes, witness sources

Protocol `rimor-hp-v1`. Calibration of the height region is in [HP_A_calibration.md](HP_A_calibration.md).

## Part 1: motion layer

The inverse kinematics is solved in batches, with the source's update rule and acceptance checks. Collision checks, free moves and carry moves are the source functions with the source margins.

Benchmark: 6 development scenes, 3 heights, 51 objects, 1,632 (object, grasp) pairs. "Recall" is the share of the pairs the source solves that we solve as well.

| Solver | Pairs solved | Solutions | Recall of source 12/4 | Recall of source 63/16 | CPU s per object |
|---|---|---|---|---|---|
| Source, 12 random starts, 4 kept | 944 | 2,047 | – | – | 8.60 (18 timed) |
| Source, 63 random starts, 16 kept | 1,033 | 3,622 | – | – | 35.57 (6 timed) |
| Batched, 12 random starts | 935 | – | 99.05% | 90.5% | 0.103 |
| Batched, 30 | 1,010 | – | 99.79% | 97.77% | 0.180 |
| **Batched, 63 (default)** | 1,032 | 3,596 | 100% | 99.90% | **0.315** |
| Batched, 126 | 1,041 | – | 100% | 100% | 0.579 |

The default needs about 1/113 of the CPU time of the source at the same number of starts. The batched solver finds different joint solutions in places, so it is not a bit-exact copy.

Replay in a new environment gives a deviation of exactly 0. Tests show that a trace with a changed path, height or order is refused, and that a real contact is reported.

## Part 3: evaluation scenes

60 scenes in three separately labelled strata, each with three heights: 180 scene-height pairs. The set is frozen, read-only and private. No evaluation scene was solved, witnessed or previewed.

| Stratum | Kind | Tried | Accepted | Rejected | CPU s |
|---|---|---|---|---|---|
| `upstream` | K = 0 requested | 9 | 8 | 1 known layout | 73 |
| `upstream` | K = 1 requested | 6 | 6 | 0 | 527 |
| `upstream` | K = 2 requested | 9 | 8 | 1 known layout | 2,760 |
| `upstream` | dense, "none" requested | 6 | 6 | 0 | 1,592 |
| `random` | no filter | 24 | 24 | 0 | 7 |
| `heldout_k3` | existing, K = 3 | – | 8 of 24 eligible | – | < 1 |

| Stratum | Scenes | Other objects | Frozen model: relocate / no relocation / abstain |
|---|---|---|---|
| `upstream` | 28 | 0 to 11 | 15 / 8 / 5 |
| `random` | 24 | 3 to 8 | 18 / 5 / 1 |
| `heldout_k3` | 8 | 3 to 6 | 8 / 0 / 0 |

- **`upstream`** uses the unchanged generator with new seeds. The expensive labelling step was skipped, so the class is what was *requested*, not a verified K. The stratum finished inside its 2 CPU-hour stop.
- **`random`** has no filter on difficulty or solvability. All 24 starts were valid at 0.55 m.
- **`heldout_k3` is not new.** These scenes come from an earlier tier, were never in the height-study panel, and their layouts do not occur in the model's training data. They were kept away from planner development, but the earlier P3 sweep ran the original sequence on them. No stored outcome was read.
- **Decisions** are new predictions of the frozen model for the first two strata and the stored ones for the third. Before that, 5 of 5 known scenes gave the stored decision, moves and proposals again.
- **Banks** hold six plans, except for two scenes with no other object, where only the direct plan exists.
- **Heights** are one uniform value in each third of 0.305 to 0.68 m, from a seed hashed from the scene, rounded to 0.1 mm.
- **Generator check.** Repeated queries are cached on their exact inputs. Five known scenes were rebuilt identically (objects, cells, goal, parking, blockers), and two of them are rebuilt in the host tests.

| Frozen file | SHA-256 |
|---|---|
| `MANIFEST.json` | `06544a7f9a056bf5af84ba8e9da862450b08a41326484ea4e5ec33ed71df9abe` |
| `scenes.jsonl` | `8b8961d97c4e395ec99cef6f96914005658d296e09db7f5eb88ddd1b188aa5aa` |
| `decisions.jsonl` | `0544aba590c7b566ed4d936ec7f67d630a2677dc3d4cdf7cfd4a6a74d9cef7e7` |
| `bank.jsonl` | `47cfb1d67d86534d3d3c97192d0292a1e40cb9a98c928e3529ede5240c59b306` |

## Part 4: offline witness sources

`constructive` starts from the generator's intended blockers and parking cells, then tries other objects. `unguided` ignores all of that. Every solution is replayed before it counts. Traces are private files, stored under a content hash, and `witness.deny(directory)` installs an audit hook that stops a process from opening them. The runner of the methods has to call it.

Smoke test on four development scenes, 90 CPU s each:

| Height | Constructive: first version | Constructive: final | Unguided |
|---|---|---|---|
| 0.45 m | not found, 38 tries | 1 relocation, 9 s | 1 relocation, 7 s |
| 0.60 m | 1 relocation, 3 s | 1 relocation, 4 s | 1 relocation, 4 s |
| 0.65 m | 2 relocations, 5 s | 2 relocations, 7 s | 3 relocations, 85 s |
| 0.50 m (10 objects) | budget used, 158 tries | budget used, 158 tries | budget used, 41 tries |

The final version adds one thing: when the intended blockers do not help, it tries the other objects with a parking cell. All solved rows are contact-free with a valid replay. The 0.50 m scene is **unknown**, not infeasible. Relocation counts are upper bounds.

## Contract changes

1. `plan` tests the carry route first and the free move last, because the free move is the most expensive check. The reported failing stage follows that order.
2. A failure carries an extra `reason`.
3. `first=False` returns the shortest plan found, with the others under `alternatives`.
4. `Motion` takes extra arguments: `n_random`, `free_iters`, `carry_iters`, `allow_untested`.
5. `replay` returns a dict with `valid` and `problems`. It also checks grasp identity, path continuity and the trace hash.
6. The scene id seen by a witness is replaced by a content hash.
7. For a scene where the frozen model abstains or proposes no relocation, the six-plan bank is the direct plan plus five one-relocation plans. `hv.bank` alone does not cover this case.

## CPU time

15,693 CPU s (4.4 h) of the 6 h limit, before the final test run.

| Work | CPU s |
|---|---|
| Upstream scenes | 4,952 |
| Height sweeps, including an early one that was stopped (290 s) | 7,186 |
| Known-scene rebuild and generator profile | 1,677 |
| Inverse kinematics benchmark | 1,133 |
| Witness smoke tests | 494 |
| Tests, decisions, rest | 251 |

## Open problems

1. **Physical lower limit.** Below 0.47 m the front step disappears into the floor. The lead has to decide whether the region may go down to 0.305 m.
2. **The runner must call `witness.deny`.** Nothing in the package calls it for the methods yet.
3. **Easy upstream scenes.** Two have no other object and four have one. They cannot separate planning methods.
4. **Dense scenes.** The 10-object development scene stayed unknown for both witness sources at 90 s. Expect many unknown rows for dense scenes unless the budget is larger.
5. **Duplicate check.** 131 of the 3,620 records of known scenes have no stored layout, so a new scene could not be compared with those.
6. **One CPU ledger entry is an estimate.** The early height sweep (290 s) was stopped by hand and its time read from the process list.
