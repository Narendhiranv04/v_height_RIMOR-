# HV-3: grasp-geometry diagnostics (Experiment B of `rimor-height-v1`)

**Date:** 2026-12-22. **Model:** Claude Opus 5.6, medium effort. **Scope:** code, tests, the full reference map, and a smoke on 4 train/validation roots. No A0 or A1 root was probed. The A1 job list was built (it reads scene IDs and decisions, no outcomes) but not run.

## 1. Main findings

1. **On the reference map, the low-height loss is a planner rule.** At −12.5 cm the primary map loses 224 of 607 nominal grasps. Removing only the planner-only slab (`arm_ceiling`) makes 214 of them reachable again. The relaxed total is 711, above both nominal totals (607 primary, 623 relaxed).
2. **The high-height loss is not.** From +2.5 to +12.5 cm, removing the slab brings back none of the lost grasps. At +12.5 cm, 158 of the 209 lost grasps have IK solutions, but every solution hits structure: the shelf floor board (in 157 of the 158) and the cabinet base (150). None is blocked by the slab alone.
3. **404 = 404 is a coincidence.** The two extremes share 297 grasps and differ in 107 each way (Jaccard 0.58).
4. **No lost grasp failed for lack of IK convergence, at any height.** P3's merged reason, for these grasps, always meant "IK converged, but every solution hit structure". That is not true of all failing grasps: many fail to converge at every height, nominal included (§4.5).
5. **More IK samples recover part of the low loss.** ikB4 raises −12.5 cm from 404 to 483 and nominal from 607 to 617. It does not remove the effect.
6. **The trace reproduces the source planner exactly** in every comparison made (§3).

These statements about the map concern reaching and approaching one cylinder on an empty shelf. They do not show how much of the end-to-end loss the slab explains. That is Experiment F.

## 2. Method

**Probe (`hv/geometry.py`).** All 32 grasps, no early stop. The exact pre-action state is restored before each grasp and checked by hash. For every grasp:

- every IK start: residuals, joint-limit slack, converged or not;
- every distinct converged solution: contacts by part, robot link and depth, clearance to the slab and to the physical shelf;
- every kept solution ("branch"), in source order: approach, free move, lift, carry route, carry, lower, retreat, up to the first failure;
- the footprint route once per grasp, since it does not depend on the arm.

**Split of the merged reason** "out of reach (or the arm would hit the structure there)":

| Class | Meaning |
|---|---|
| `ik_not_converged` | no start converged |
| `ik_converged_structure_hit` | at least one start converged and all solutions hit structure; the parts are listed, and whether some solution hits only the slab |
| `approach:object` | object hit |

The source never puts an object hit inside the merged reason. It does not test the grasp pose itself against objects; they first appear at the first approach waypoint. Object contacts at the grasp pose are recorded as information only.

**Both budgets in one trace.** They share the IK seed, so the default's 17 starts are the first 17 of ikB4's 68.

**Controlled checks.** A failed straight segment is repeated without the nullspace pull, with the pull towards its own start, and with a 1 mm step, under the same collision checks. If one completes, the failure was solver behaviour. If none does, it stays unresolved. When no IK start converges, the four best residues are polished without the pull.

**Isolation** keeps the original scene's tallest height when the static checker is built. The compiled static model is byte-identical to the full scene's, and only the remaining object has a column.

**Modified checks**, `modified(name)`; names can be joined with `+`:

| Name | Change |
|---|---|
| `all_branches` | an "out of reach" error no longer ends a grasp at the ready pose; the ReachError stop stays |
| `ceiling_relaxed` | the slab is not built; the real ceiling, self checks, margins and columns stay |
| `finger_preshape_static` | the static check uses the commanded finger opening |

- The context manager refuses to start if the source text it patches is not the pinned text, and restores everything on exit, also after an exception.
- **Environments must be built and used inside the block.**
- `all_branches` only changes which traced branch ends the loop. Every probe therefore reports that verdict too, for its own geometry check, in `verdicts_all_branches`. It needs no job of its own.

**Reconstructed later actions.** `reconstructed_relocation` places the first k moves by reset and teleport, with the arm at q_ref. It is labelled `reconstructed` and is not a state any run reached.

**Reference map (`hv/refmap.py`).** Same query as P3: one 0.15 m cylinder, 36 cells × 16 azimuths × 2 levels = 1,152 grasps per height, u = 0. It tests the grasp pose, the straight approach and the free move to hover. It does **not** test carrying, placing, retreating, other objects or execution, and its slab height is the cylinder's, not a real scene's.

## 3. Equivalence evidence

| Comparison | Result |
|---|---|
| Map totals at −12.5, −10, 0, +10, +12.5 | 404, 435, 607, 442, 404: equal to P3 |
| Per-cell counts against the P3 calibration log | equal at all 11 heights |
| Probe against unmodified `plan_pick_place`: feasible, reason, branch, joint path bytes | 3,520 grasp comparisons, 0 mismatches |
| Probe against unmodified `A.query`: chosen grasp, number tried, reasons | 110 of 110 equal |
| Same, with `all_branches` patched in | 1,152 grasps, 0 mismatches; 36 of 36 queries |
| Executed plans equal to the traced plan | 66 of 66 |
| Full X/Y evaluator, default before and after the patches (2 roots, −12.5 cm, ikB4) | identical record hashes |

The source-rule comparisons cover all 42 primary smoke probes (4 roots, 3 heights, 4 probe types, both budgets) and 13 of the 84 modified ones (8 `ceiling_relaxed`, 5 `finger_preshape_static`). A unit test adds one train/validation root at ±7.5 cm.

## 4. Reference map

### 4.1 Totals and overlap with nominal (default budget)

| h (cm) | Total | Kept | Lost | Gained | Jaccard | Lost, back without slab | Lost, still lost | Total without slab |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| −12.5 | 404 | 383 | 224 | 21 | 0.61 | 214 | 10 | 711 |
| −10 | 435 | 414 | 193 | 21 | 0.66 | 192 | 1 | 701 |
| −7.5 | 441 | 420 | 187 | 21 | 0.67 | 187 | 0 | 684 |
| −5 | 480 | 455 | 152 | 25 | 0.72 | 150 | 2 | 677 |
| −2.5 | 586 | 558 | 49 | 28 | 0.88 | 46 | 3 | 655 |
| 0 | 607 | 607 | 0 | 0 | 1.00 | 0 | 0 | 623 |
| +2.5 | 583 | 568 | 39 | 15 | 0.91 | 0 | 39 | 583 |
| +5 | 526 | 512 | 95 | 14 | 0.82 | 0 | 95 | 525 |
| +7.5 | 465 | 455 | 152 | 10 | 0.74 | 0 | 152 | 465 |
| +10 | 442 | 434 | 173 | 8 | 0.71 | 0 | 173 | 442 |
| +12.5 | 404 | 398 | 209 | 6 | 0.65 | 0 | 209 | 404 |

"Lost" is relative to the primary nominal set. At +5 cm the relaxed total is one lower: only the first four clear solutions are kept, so removing an obstacle can change which four.

### 4.2 ikB4

| h (cm) | −12.5 | −10 | −7.5 | −5 | −2.5 | 0 | +2.5 | +5 | +7.5 | +10 | +12.5 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Primary | 483 | 518 | 524 | 550 | 614 | 617 | 593 | 543 | 492 | 462 | 434 |
| Without slab | 716 | 705 | 686 | 679 | 657 | 629 | 593 | 543 | 492 | 462 | 434 |
| Lost against nominal | 154 | 121 | 116 | 91 | 25 | 0 | 35 | 84 | 134 | 162 | 188 |
| of these back without slab | 148 | 120 | 116 | 91 | 23 | 0 | 0 | 0 | 0 | 0 | 0 |

### 4.3 −h against +h

| \|h\| (cm) | Both | Only low | Only high | Jaccard | Jaccard, ikB4 | Jaccard without slab |
|---:|---:|---:|---:|---:|---:|---:|
| 2.5 | 528 | 58 | 55 | 0.82 | 0.88 | 0.88 |
| 5 | 398 | 82 | 128 | 0.65 | 0.76 | 0.77 |
| 7.5 | 354 | 87 | 111 | 0.64 | 0.75 | 0.68 |
| 10 | 345 | 90 | 97 | 0.65 | 0.71 | 0.63 |
| 12.5 | 297 | 107 | 107 | 0.58 | 0.67 | 0.55 |

### 4.4 Which grasps go (default budget; total, with losses against nominal in brackets)

| Depth row | 0 cm | −12.5 | +12.5 | −12.5 without slab |
|---|---:|---:|---:|---:|
| 0 (front) | 126 | 97 (−34) | 99 (−29) | 159 |
| 1 | 116 | 87 (−34) | 88 (−29) | 138 |
| 2 | 107 | 79 (−31) | 71 (−37) | 120 |
| 3 | 96 | 61 (−37) | 60 (−37) | 115 |
| 4 | 88 | 46 (−45) | 52 (−36) | 99 |
| 5 (back) | 74 | 34 (−43) | 34 (−41) | 80 |

| Column | 0 | 1 | 2 | 3 | 4 | 5 |
|---|---:|---:|---:|---:|---:|---:|
| 0 cm | 99 | 105 | 104 | 103 | 99 | 97 |
| −12.5 | 68 (−33) | 69 (−37) | 64 (−42) | 62 (−43) | 65 (−40) | 76 (−29) |
| +12.5 | 64 (−36) | 71 (−34) | 70 (−34) | 67 (−37) | 67 (−35) | 65 (−33) |

| Grasp level | 0 cm | −12.5 | +12.5 | −12.5 without slab |
|---|---:|---:|---:|---:|
| Middle | 312 | 201 (−125) | 164 (−151) | 357 |
| Top | 295 | 203 (−99) | 240 (−58) | 354 |

| Azimuth (°; 180 = straight in) | 0 cm | −12.5 | +12.5 | −12.5 without slab |
|---|---:|---:|---:|---:|
| 0, 22.5, 337.5 | 0 | 0 | 0 | 21 |
| 45 | 4 | 0 (−4) | 0 (−4) | 16 |
| 67.5 | 15 | 5 (−13) | 3 (−12) | 34 |
| 90 | 37 | 13 (−28) | 16 (−23) | 53 |
| 112.5 | 65 | 42 (−27) | 40 (−25) | 70 |
| 135 | 71 | 43 (−28) | 60 (−12) | 70 |
| 157.5 | 71 | 58 (−14) | 65 (−6) | 71 |
| 180 | 72 | 59 (−13) | 65 (−7) | 71 |
| 202.5 | 72 | 56 (−16) | 61 (−11) | 68 |
| 225 | 70 | 57 (−15) | 45 (−26) | 71 |
| 247.5 | 63 | 47 (−19) | 33 (−32) | 69 |
| 270 | 41 | 19 (−25) | 13 (−28) | 52 |
| 292.5 | 20 | 5 (−16) | 3 (−17) | 31 |
| 315 | 6 | 0 (−6) | 0 (−6) | 14 |

- Back rows lose a larger share than front rows at both extremes.
- Side and rear approaches lose the largest share at both extremes.
- High shelves cost mid-height grasps more than top grasps. Low shelves cost both.
- All breakdowns for every height, budget and check, and the class of every grasp, are in the local tables.

### 4.5 Mechanism of the losses (default budget)

| h (cm) | Lost | IK not converged | Converged, all solutions hit structure | Approach hits structure | Approach out of reach or branch jump |
|---:|---:|---:|---:|---:|---:|
| −12.5 | 224 | 0 | 166 | 47 | 11 |
| −10 | 193 | 0 | 138 | 43 | 12 |
| −7.5 | 187 | 0 | 113 | 60 | 14 |
| −5 | 152 | 0 | 79 | 58 | 15 |
| −2.5 | 49 | 0 | 16 | 22 | 11 |
| +2.5 | 39 | 0 | 9 | 29 | 1 |
| +5 | 95 | 0 | 29 | 59 | 7 |
| +7.5 | 152 | 0 | 88 | 57 | 7 |
| +10 | 173 | 0 | 116 | 49 | 8 |
| +12.5 | 209 | 0 | 158 | 40 | 11 |

"Lost" excludes grasps that already fail at nominal. Over all 1,152 grasps, P3's merged reason splits as follows (default budget):

| h (cm) | −12.5 | −10 | −7.5 | −5 | −2.5 | 0 | +2.5 | +5 | +7.5 | +10 | +12.5 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Converged, all solutions hit structure | 368 | 315 | 269 | 216 | 155 | 150 | 170 | 215 | 280 | 285 | 314 |
| IK not converged | 216 | 227 | 232 | 237 | 251 | 263 | 281 | 295 | 313 | 344 | 366 |

For the "all solutions hit structure" column of the first table:

- **Low.** At −12.5 cm, 164 of 166 grasps have a solution blocked by the slab alone. The links touching it are mainly link 4 (154 grasps) and link 5 (158), then link 3 (63) and link 6 (40), so this is the elbow and forearm. The other solutions go under the shelf and hit the floor board or cabinet base. The shallowest slab-only solution of a grasp is a median 30 mm deep in the slab (quartiles 8 and 51 mm, maximum 80 mm).
- **High.** At +12.5 cm no grasp has a slab-only solution. Solutions hit the floor board (157 of 158 grasps) and the cabinet base (150).

**Approach chains are partly solver behaviour.** At −12.5 cm, 156 of 393 failed branch approaches complete under one of the three other continuations; at 0 cm 166 of 472; at +12.5 cm 98 of 234. The rest are unresolved. These count branches, not lost grasps.

### 4.6 Finger pre-shape gap

Over 64,060 distinct converged solutions, the commanded finger opening changes the static verdict of 222: 211 from hit to clear and 11 from clear to hit. The inherited check is therefore mostly conservative at the grasp pose. The 11 are cases where the source would accept a pose that violates its own margin.

## 5. Smoke (4 train/validation roots, one per decision length 0–3)

126 probes: 3 heights × 4 probes × 3 geometry checks, less 18 redundant direct-plan cells. No exceptions. **These are instrument checks on 4 scenes, not rate estimates.**

Complete plans found per probe, summed over roots (default budget, source branch rule):

| Probe | Queries | Grasps | −12.5 | 0 | +12.5 | −12.5 without slab | 0 without slab | +12.5 without slab |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Target isolated | 4 | 128 | 17 | 46 | 24 | 64 | 52 | 24 |
| Target, original clutter | 4 | 128 | 6 | 10 | 8 | 10 | 10 | 8 |
| Target, planned endpoint | 3 | 96 | 4 | 21 | 11 | 27 | 24 | 11 |
| First relocation | 3 | 96 | 12 | 19 | 14 | 28 | 20 | 14 |

- **Slab.** Removing it adds 90 plans at −12.5 cm, 10 at nominal and 0 at +12.5 cm, and loses none. One target query at −12.5 cm goes from no plan to a plan. Here the whole transfer is planned, not only the approach.
- **`all_branches`.** `at_ready` was true for all 4,032 traced grasps. The rule adds 5, 6 and 1 plans at −12.5, 0 and +12.5 cm (default budget) and 3, 11 and 5 (ikB4). It rescues the same target query at −12.5 cm.
- **ikB4 is not always better under the source rule.** In 4 of 42 primary probes it finds fewer plans than the default, because a new nearest branch goes out of reach and ends the grasp. With `all_branches` it never finds fewer.
- **`finger_preshape_static`** changed no grasp verdict in 42 probes × 2 budgets. At the grasp pose, 14 of 7,321 solutions change (13 to clear, 1 to hit).
- **Execution.** 66 complete transfers were replayed, all VERIFIED, 65 contact-free. One touched the real ceiling with the finger pads (0.43 mm), at −12.5 cm. 18 of 18 connectors passed. Only primary plans were replayed by the probes.
- **End to end.** The unchanged X/Y evaluator ran under `all_branches`, `ceiling_relaxed` and both on 2 roots at −12.5 cm. All passed, as did the default. On one root the default run was VERIFIED with contact and the relaxed run contact-free.

## 6. Cost

| Item | CPU |
|---|---:|
| Reference map, both budgets and both checks, 11 heights | 2.1 h |
| Smoke, including source comparisons and replays | 3.0 h |
| One probe, both budgets and both branch rules | mean 40 s, max 124 s |
| Full 32-grasp source comparison and two replays, per primary probe | about +90 s |

Mean CPU seconds per probe, without comparisons:

| Probe | Primary | `ceiling_relaxed` | `finger_preshape_static` |
|---|---:|---:|---:|
| Target isolated | 46 | 37 | 44 |
| Target, original clutter | 25 | 25 | 30 |
| Target, planned endpoint | 55 | 49 | 53 |
| First relocation | 52 | 39 | 42 |

**Full B panel:** 1,290 probe jobs (24 roots × 5 heights × 3 geometry checks × 4 probes, less 150 redundant direct-plan cells). Tracing costs **14.6 CPU-h**. The flags on 10% of the primary probes (source query check) and 10% (two replays) add an estimated 1–2 CPU-h. That is about 1.3–1.5 h of wall time at 12 workers. Records are about 190 KB each, 0.25 GB in total. The smoke ran beside another task on the same machine, so its CPU times are, if anything, high.

## 7. Limits

- The map and probes use one RRT seed and one IK seed. A failure is never an infeasibility proof: IK starts, kept solutions and RRT iterations are all finite.
- "Back without the slab" means reachable under a check that breaks a planner rule. All physical checks stay, but the slab may have been chosen for reasons not tested here.
- The reference map has one object height. The slab follows the tallest object, so its effect in a real scene depends on that scene.
- Contact depths are MuJoCo's penetration estimates between convex geoms.
- Later stages are reached only by grasps that pass the earlier ones, so their failure counts are conditional.
- The later-action helper is tested for its state logic only. No reconstructed probe was run.
- Not tested: A0 and A1 roots; replays of slab-relaxed plans inside the probes; other modified combinations end to end; heights ±7.5 cm in the smoke beyond one unit-test scene; the shared runner with `probe` and `refmap` jobs.

## 8. Proposed amendments

1. **Count `all_branches` in B as a second verdict on each probe**, not as separate jobs. Those would repeat the same planning calls.
2. **Compare relaxed heights with relaxed nominal.** The slab also removes 16 grasps at nominal.
3. **Report the two directions separately.** The low side is bound by the slab and the high side by the shelf floor and cabinet, so a pooled "height effect" mixes two mechanisms.
4. **Read ikB4 together with `all_branches`.** Under the source rule, a larger IK budget can remove plans.
5. **Optional saving:** drop `finger_preshape_static` as a separate trace (about 5 CPU-h of 14.6). The pose-level audit is already in every probe. The protocol keeps it for now.

## 9. Commands

Run from the repository root with `src` on the Python path.

```
PYTHONPATH=src python -m unittest tests.test_hv_geometry   # without the teacher source, 11 of 21 tests skip
python -m vheight.hv.refmap run --out DIR --workers 3
python -m vheight.hv.refmap report --runs DIR/runs.jsonl --out DIR --calibration P3_CALIBRATION
python -m vheight.hv.geometry smoke --config CONFIG --inputs DIR --out DIR --workers 3
python -m vheight.hv.geometry summary --runs DIR/runs.jsonl --out FILE
python -m vheight.hv.geometry panel --config CONFIG --inputs DIR --out DIR --costs FILE   # builds the list only
```

The host has no PyYAML, so `CONFIG` was a JSON copy of the YAML file there. `VHEIGHT_HV_INPUTS` and `VHEIGHT_HV_CONFIG` enable the real-scene test.

The smoke rows were written by two earlier commits of this branch. The planning trace is the same; the result fields `verify` and `verify_all_branches` were later renamed to `verified` and `verified_all_branches`, and the summary was made from a copy with the new names.

**Tests on the final code:** 21 run on the simulation host with real scenes, all pass, 1 skipped (needs PyYAML). Without the teacher source, 10 pass and 11 skip.
