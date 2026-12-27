# Protocol `rimor-hr-v1`: RIMOR at a shelf height that changes (public version)

Status: **FROZEN** 2026-12-27, completed. Results: [report](../reports/rimor_height_v1_report.md). Belongs to [Project 1A](../projects/1A_height_conditioned_rimor.md).

**About this version.** The protocol that was frozen contains details of RIMOR's software, which is private. It is kept with its full history. This page gives the same methods, tests and expectations without those details, and was written *after* the results. Development rows that were left out are named in section 4. To make later comparison possible, the SHA-256 of the private file:

- as frozen (05:12 IST, before any new scene was opened): `f2e2fe0b810a18780c5e36f40add0268f19c210a7b06e555384d7d94461797c3`
- with amendment 1 (05:36 IST, before any new scene was opened): `c1d8ac09a337e28dd6b529235d9166ad2b5205e8c42a99fbbb69d3bb73138078`

A hash published after the results proves only that the private file has not changed since. It does not prove the date.

Geometry, height input, executor, margins, replay, time accounting and evidence levels are those of [`rimor-hp-v4`](height_planning_v4.md).

## 1. Question

RIMOR was trained at one shelf height, 0.55 m. The frozen system does not see the shelf height and gives the same plan at every height. **Which part of it has to change?**

## 2. Methods

All use the same executor, replay and clock. The time of networks and geometry is charged, on one CPU thread. A query ends with its first verified plan.

| ID | What | Direction |
|---|---|---|
| **R0** | RIMOR as frozen. Its candidates in its own order. The first one is the frozen system's decision, except that R0 never abstains | – |
| **R1t** | the same candidates. Those that the geometry of the given height contradicts wait until the end. The estimate whether the target can be moved is replaced by the geometric test | 1 |
| **R2t** | geometry before the networks: only arrangements that leave a motion of the target are scored, then geometry checks each step | 1 |
| **R0b** | networks retrained on new labels, without height: the control for retraining | 2 |
| **R0s** | the same labels, the shelf height as a number | 2 |
| **R0h** | the same labels, height and three geometric maps per object and cell | 2 |
| **R4** | **the proposed extension**: R2t on RIMOR's own destinations, then the search over blocking sets of M7X, in which RIMOR orders the choices | 3 |
| **R4h** | R4 with the networks of R0h | 2 + 3 |
| **R3l** | R4 without its first part | 3 |
| **M7X** | geometry alone | baseline |
| **R4u**, **R4n** | *amendment 1.* R4 with its geometry in a separate copy of robot and shelf, and without passing arm postures to the executor: at the true height (u), at 0.55 m (n) | control |

Directions: 1 geometry without retraining, 2 networks that see the height, 3 hybrid.

- The networks inside the planner were checked against the original on 40 scenes: the same proposals and decisions.
- A failed step takes all candidates that begin in the same way out of the current pass, for every method.
- RIMOR's own evaluation returns to a reference posture and does not try a second plan. The share of queries whose *first* candidate works is the closest counterpart to its success rate.
- Retraining used only RIMOR's training scenes, labelled at random heights in 0.15 to 0.68 m. One fifth was held out. Three seeds; seed 0 in the planner, whatever its score.

## 3. Scenes

The new scenes of `rimor-hp-v4`. No method of this study ran on them before the freeze (05:12). **But the runs of [Project 1B](../projects/1B_analytical_height_planning.md) with M6G, M6V and M7S on the scenes of `hard` had ended at 04:24.** Their rows were not opened before the freeze. The only evidence for that is the blind runner and my log.

| Track | Pairs | Relocations | Methods |
|---|---|---|---|
| `wide` | 204: 3 to 8 other objects, one height each | up to 3 | R0, R0b, R0s, R0h, R1t, R2t, R4, R4h, M7X |
| `hard` | the first 120 in launch order: mostly 9 to 12 other objects | up to 5 | R4, R3l, M7X |
| `low` | *amendment 1.* the 204 scenes of `wide` below 0.47 m | up to 3 | R0, R4n, R4u |

## 4. Development

Opened scenes of `rimor-hp-v3`, 24 pairs, up to three relocations. "First": the first candidate works.

| | R0 | R2t | R3l | R4 | R4h | M7X |
|---|---|---|---|---|---|---|
| solved | 19 | 22 | 22 | 22 | 22 | 22 |
| first | 12 | 21 | 20 | 21 | 21 | 20 |
| time, s | 26.3 | 11.5 | 11.1 | 11.0 | 13.6 | 11.0 |

On 450 training scenes the geometric test at the given height agrees with the executor: 829 of 844 accepted plans are executed (98%), and 129 of 749 refused ones (17%). Part of this agreement is built in, because both use the same model of the arm. Dropped here: fewest relocations before RIMOR's score (same outcome), and masks of reachable cells before scoring (slower, same outcome).

**Crowded scenes** of v3 `deep`, where geometry was ahead before the freeze:

| | pairs, relocations | solved | first | time, s |
|---|---|---|---|---|
| R2t | 12, up to 3 | 6 | 5 | 52.4 |
| R3l | 12, up to 3 | 9 | 7 | 31.5 |
| M7X | 12, up to 3 | 9 | 8 | 28.1 |
| R4 | 20, up to 5 | 18 | 13 | 18.8 |
| R3l | 20, up to 5 | 18 | 13 | 18.0 |
| M7X | 20, up to 5 | 18 | 15 | 18.6 |

Left out: two variants that were given up (R2 with RIMOR's own estimate for the target, R3 with another order of cells) and the retrained networks of a small first training set. None changes the picture.

## 5. Tests

**Three primary comparisons**, each with a 98.33% interval (10,000 resamples of scenes), all on `wide`.

1. *Does the extension work?* Solve rate, R4 − R0. Yes if the lower limit is above 0.
2. *Do the learned parts add anything to geometry?* Mean capped time, R4 / M7X. They help if the upper limit is below 1. They cost if the lower limit is above 1. Otherwise undecided, and "no difference of practical size" only if the whole interval lies within 0.9 to 1.1.
3. *Do the networks use the height?* Share of first candidates that work, R0h − R0b. Yes if the lower limit is above 0.

**Secondary**, 95% intervals, no correction: R0b − R0, R0s − R0b, R1t and R2t against R0 and each other, R2t and R4 against M7X in first candidates, R4h against R4, all of `hard`.

**Control (amendment 1): is it the height, or only geometry?** On `low`, R4u against R4n. They differ in one number, the height given to the geometry. The height matters if the 95% interval of first candidates or of the time ratio excludes no difference. *Reason for the amendment:* a gain of R4 could come from exact geometry in general and not from the right height. The first version could not tell the two apart.

**Expectations written before the run.** (1) Yes, by 5 to 15 points. (2) No difference of practical size on `wide`, R4 slower on `hard`. (3) Small, probably undecided. R2t has the highest share of first candidates that work. On `low`: R0 < R4n < R4u, with the larger step from R0 to R4n.

*Afterwards:* (1), (3) and the control came out as expected. (2) was undecided on `wide`, and R4 was not slower on `hard`. R4 and M7X had more working first candidates than R2t.

## 6. Launch and deviations

- Blind runner, all methods of a pair back to back on one core, no extension after rows are opened. All tracks reached their last pair: `hard` 360, `wide` 1,836, `low` 612 runs, no crash, no invalid start. 2.5, 7.4 and 2.5 CPU-hours.
- `wide` waited for the end of the retraining. The first version of the queue would not have waited. It was corrected before anything started, and the hashes of the weights were logged at the start.
- The control was checked on 8 opened low pairs before its launch: R0 solved 5, R4n 8, R4u 7. So the wrong height was ahead there by one pair.
- Rows of `hard` were opened while `wide` and `low` were still running. No running code, method or test changed afterwards.
- *Not planned, descriptive:* the comparison pair by pair (`trajectory`), the reasons why first plans fail, the best choice between two methods.
