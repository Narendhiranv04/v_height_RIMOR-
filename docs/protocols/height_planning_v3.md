# Protocol `rimor-hp-v3`: search over clearance fields at a supplied shelf height

Status: **draft**. It is frozen by the commit named in section 9, before any method runs on a new scene.
It extends `height_planning_v2.md`. Geometry, height input, grammar (at most three relocations, each object once), executor, margins, replay rule and accounting are those of v2. All results of v1 and v2 are development evidence now.

## 1. Questions

1. **Method.** Does a search over clearance fields (M7) find a first verified plan faster than the strongest optimized version of the old planner, at equal coverage?
2. **Mechanism.** Does predicting arm–object contact *at the true height* help beyond what isolated reach at that height explains?

## 2. Methods

| ID | What | Role |
|---|---|---|
| M6 | the v2 planner, unchanged | link to v2 |
| **M6F** | M6's questions and search on M7's fast primitives: clearance maps, chains of all branches at once, grid routes, pull-out free moves, 20 IK starts | **strongest baseline** (section 4) |
| **M7** | search over clearance fields (`docs/reports/HP3_method.md`) | proposed |

What M7 gains over M6F is due to the search and not to faster code.

2 × 2 study of the guidance, on the v2 code path of M4, everything else equal:

| | at 0.55 m | at the true height |
|---|---|---|
| Reach of the arm alone, room of the hand | A = M3H | B = M4H |
| Also arm–object contact | C = M3 | D = M4 |

## 3. New scenes

Known layouts are refused, including those of v1 and v2. Every accepted layout enters.

- `upstream`: the unchanged generator with new seeds, requested classes 0/1/2/none = 8/12/12/8.
- `random`: 45 uniformly random layouts with 3 to 8 other objects, no feasibility filter apart from a valid start at 0.55 m.
- `dense`: the same with 9 to 12 other objects, 28 layouts. Difficult by construction; no filter. New in v3.

The three sources are reported apart.

Tracks:

- `main` (arm ceiling off): one uniform real height in each third of 0.15 to 0.68 m, and 0.55 m for every fifth scene. Methods M6, M6F, M7.
- `low`: the heights of `main` below 0.47 m. The 2 × 2 study.
- `ceiling` (arm ceiling on, the only part of the mounting that was seen to change which objects must move): one uniform height in 0.305 to 0.68 m per scene. Methods M6F and M7. It asks whether a gain survives a change of the geometry.

Offline witnesses for `main`, independent of all methods: the generator's construction plan (60 CPU s; 15 for layouts without one, where only the direct transfer can be tried), then random legal sequences (60 CPU s) where that found nothing.

## 4. Development evidence

DEVELOPMENT_TABLE

## 5. Contrasts

**Primary, the only formal test.** Ratio of mean capped time to the first verified plan, M7 / M6F, over all valid `upstream` and `random` pairs of `main`: the same recipe and denominator as in v2. A pair without a plan counts 93.72 s. Guidance and the final replay are charged.

- *Faster*: upper 95% limit below 1. *Practically useful*: in addition the estimate is at most 0.80.
- *Coverage condition* for any speed claim: the lower 95% limit of the M7 − M6F solve rate at 93.72 s is above −3 percentage points.

**Secondary.**

- The same ratio on `dense`, and on all three sources together.
- *Time to an answer*: a verified plan, or a proof that no plan with three relocations exists. Capped in the same way.
- Interaction (D − C) − (B − A) on `low`: solve rate at each budget, mean capped time. And D − B: what contact prediction at the true height adds to reach at the true height.
- M7 − M6F: coverage at 5, 10, 15, 23.43, 46.86 and 93.72 s; relocations and motion time where both solve; the performance profile; the same on `ceiling`, by source, by height band, and on pairs with a witness.
- M7 / M6 and M6F / M6.

**Costs**: IK rows, chains, contact queries, path searches, executions, replay, peak memory, per solve. There is no preprocessing: everything is computed online and charged.

Intervals: 95% bootstrap over scenes, 10,000 resamples. Sign tests over scenes. A tie or a wide interval is unresolved, not equivalence. Everything else is descriptive.

**Evidence levels.** A pair without a plan is UNKNOWN. The only exception is a run that ends with `proved_none`: the height-free planar bound exceeds three relocations. Such a pair stays in the denominator of all contrasts.

## 6. Expectations written down before the run

EXPECTATIONS

## 7. Launch

Seed 0, 93.72 CPU s per solve. All methods of a pair run one after another on one pinned core, in a hash-rotated order. Blind runner: no outcome is shown before a track is complete. A stop at a cap leaves a balanced prefix, which is then the sample.

## 8. Limits

48 CPU-hours for the whole extension, six single-thread workers, 16 hours elapsed, 8 GB of free RAM, 20 GB of free disk. Caps: CAPS

## 9. Freeze and deviations

Not frozen yet.
