# Protocol `rimor-hp-v3`: search over clearance fields at a supplied shelf height

Status: **frozen** 2026-12-26, before any method ran on a new scene (section 9).
It extends `height_planning_v2.md`. Geometry, height input, grammar (at most three relocations, each object once), executor, margins, replay rule and accounting are those of v2. All results of v1 and v2 are development evidence now.

## 1. Questions

1. **Method.** Does a search over clearance fields (M7) find a first verified plan faster than the strongest optimized version of the old planner, at equal coverage?
2. **Mechanism.** Does predicting arm–object contact *at the true height* help beyond what isolated reach at that height explains?

## 2. Methods

| ID | What | Role |
|---|---|---|
| M6 | the v2 planner, unchanged | link to v2 |
| **M6F** | M6's questions and search on M7's fast geometry: clearance maps, chains of all branches at once, grid routes, cheap free moves before random search, 20 IK starts | **strongest baseline** (section 4) |
| **M7** | lazy best-first search over clearance fields ([method](../reports/HP3_method.md)) | proposed |
| M7R, M7L, M7E, M7X | M7 with cells in random order; without lessons; with the free moves left to the executor; without both lessons and free-move reasoning | ablations |

M6F and M7 share all geometry and the executor. What M7 gains over M6F is due to its search and not to faster code.

2 × 2 study of the guidance, on the v2 code path of M4, everything else equal:

| | at 0.55 m | at the true height |
|---|---|---|
| Reach of the arm alone, room of the hand | A = M3H | B = M4H |
| Also arm–object contact | C = M3 | D = M4 |

## 3. New scenes

Known layouts are refused, including those of v1 and v2. Every accepted layout enters.

- `upstream`: 40 scenes of the unchanged generator with new seeds, requested classes 0/1/2/none = 8/12/12/8.
- `random`: 60 uniformly random layouts with 3 to 8 other objects. No filter apart from a valid start at 0.55 m.
- `dense`: 40 random layouts with 9 to 12 other objects. Same rule. New in v3, difficult by construction.

| Track | Scenes | Heights | Grammar | Methods |
|---|---|---|---|---|
| `main` | upstream, random (the v2 recipe) | one real height in each third of 0.15 to 0.68 m; 0.55 m for every fifth scene | up to 3 relocations | M6, M6F, M7 |
| `deep` | dense, upstream "none" | one in each third | up to 5 | M6F, M7 |
| `low` | as `main` | those of `main` below 0.47 m | up to 3 | M3H, M4H, M3, M4 |
| `ceiling` | as `main`, with the planner's arm ceiling | one in 0.305 to 0.68 m | up to 3 | M6F, M7 |
| `parts` | the first 60 pairs of `deep` in launch order | as `deep` | up to 5 | M7, M7R, M7L, M7E, M7X |

- `deep` exists because three moves are not enough for many scenes (section 4). It is a different task from `main`. Its results are never mixed with those of `main`, and a plan with four or five moves is never counted as an improvement over a three-move method.
- `ceiling` varies the only part of the mounting that was seen to change which objects must move.
- Offline witnesses for `main`, independent of all methods: the generator's construction plan (60 CPU s; 15 for layouts without one, where only the direct transfer can be tried), then random legal sequences (60 CPU s) where that found nothing.

## 4. Development evidence

Old v2 scenes. Not a test. CPU seconds to the first verified plan, methods of a pair back to back on one core.

| | pairs | M6 | M6F | M7 |
|---|---|---|---|---|
| Up to 3 relocations, pairs that M6 had solved: mean s | 90 | 8.1 | 5.3 | 4.1 |
| of this, choosing (guidance) | 90 | 3.6 | 1.8 | 1.3 |
| relocations of the first plan | 90 | 0.98 | 0.94 | 0.92 |
| Up to 5 relocations, pairs that M7 had not solved with 3: solved | 34 | – | 21 | 29 (final version: 29 of the 30 rerun) |
| mean capped s | 34 | – | 55.9 | 30.0 (earlier version; final 17.9 on 30 of them) |

- Parts of M7, mean s: on two draws of 90 three-move pairs M7 4.2 and 3.7, M7E 4.3 and 4.0, M7L 4.2, M7R 4.3, M7X 4.1 (second draw only); same relocations. On 30 five-move pairs M7 17.9, M7E 16.4, M7L 18.4, M7R 21.3; all solve the same 29. The variants of five-move pairs did not run back to back.
- On all 346 old pairs an earlier M7 solved 311 with three relocations, M6 had solved 307. In 24 of the 29 unproved misses no set of three objects that frees the target was ever found. Six more misses are proved to have none.
- M6F is faster than M6 on the same pairs, so **M6F is the baseline**.
- M4c, the old planner with all of its computational reuse, needs 1.14 times the time of M6 ([ablation](../reports/HP3_ablation.md)).

## 5. Contrasts

**Two formal tests, 97.5% intervals each** (5% shared). Ratio of mean capped time to the first verified plan, M7 / M6F, over all valid pairs of

1. `main` (same recipe, budget and denominator as v2),
2. `deep`.

A pair without a plan counts 93.72 s. Guidance and the final replay are charged.

- *Faster*: the upper limit is below 1. *Practically useful*: in addition the estimate is at most 0.80.
- *Coverage condition* for any speed claim: the lower limit of the M7 − M6F solve rate at 93.72 s is above −3 percentage points.

**Secondary**, 95% intervals.

- On `low`: the interaction (D − C) − (B − A) in solve rate at each budget and in mean capped time. And D − B: what contact prediction at the true height adds to reach at the true height.
- M7 against M6F on `main` and `deep`: coverage at 5, 10, 15, 23.43, 46.86 and 93.72 s; relocations and motion time where both solve; performance profile; by source, by height band, on pairs with a witness. On `ceiling`: the same ratio.
- *Time to an answer*: a verified plan, or a proof that the grammar has none.
- M7 / M6 and M6F / M6 on `main`; M7 against its ablations on `parts`.

**Costs** per solve: IK, chains, contact queries, path searches, executions, replay, peak memory. There is no preprocessing: everything is computed online and charged.

Bootstrap over scenes, 10,000 resamples. Sign tests over scenes. A tie or a wide interval is unresolved, not equivalence. Everything else is descriptive.

**Evidence levels.** A pair without a plan is UNKNOWN. The only exception is a run that ends with `proved_none`: the height-free planar bound exceeds the relocations of the grammar. Such a pair stays in the denominator.

## 6. Expectations written down before the run

- `main`: ratio near 0.9, because the 10 to 15% of pairs that need more than three relocations count 93.72 s for both. Below 1, but the 0.80 mark is probably missed. On pairs that both solve about 0.8. Equal coverage within two pairs or so.
- `deep`: ratio about 0.6 to 0.7, more pairs solved by M7.
- `low`: D has the best coverage and the best short-budget coverage. The interaction is positive but its interval may include zero.
- `ceiling`: a gain of similar relative size.
- `parts`: small differences. On old scenes no single part of M7 beyond its best-first search over obstruction sets changed the time by more than about 15%, and some differences changed sign between runs. If that repeats, the bare search M7X is the method to recommend.

## 7. Launch

Seed 0, 93.72 CPU s per solve. All methods of a pair run one after another on one pinned core, in a hash-rotated order. Blind runner: no outcome is shown before a track is complete. A stop at a cap leaves a balanced prefix, which is then the sample.

## 8. Limits

48 CPU-hours for the whole extension, six single-thread workers, 16 hours elapsed, 8 GB of free RAM, 20 GB of free disk. Caps in CPU-hours: `main` 8, `deep` 7, `low` 7.5, `ceiling` 2, `parts` 4, witnesses 2.5. Order: `main`, `deep`, `low`, `ceiling`, witnesses, `parts`.

## 9. Freeze and deviations

Frozen on 2026-12-26 with code `79927a3`. All 162 tests of the planner passed on it. No method had run on a new scene.

| Track | Scenes | Pairs | `scenes.jsonl` (SHA-256) |
|---|---|---|---|
| `main` | 100 | 321 | `ea23af03e8bebf7d` |
| `deep` | 48 | 144 | `bd3fb700a441d14d` |
| `low` | 100 | 178 | `58792c31268d7e30` |
| `ceiling` | 100 | 100 | `9eff089c66da3cb7` |

All 140 new layouts were accepted by the generator's own rules and entered. About 14 CPU-hours were used before the freeze.

**Deviations and additions**

1. The witness runs stopped at their cap: 283 of 321 constructive jobs and 87 random-sequence jobs ran. 136 pairs have an offline witness. Jobs ran in hashed order, so the pairs without one are not a selection by outcome.
2. *Post hoc table* `difficulty`: time by the fewest relocations found, added after `main` and `deep` were opened.
3. *Follow-up, written down before it runs.* `parts` showed that lessons, cell ranking and free-move reasoning do not help. By the rule in section 6 the bare search **M7X** is the method to recommend. It has no result on the full tracks. M6F and M7X therefore run back to back on all pairs of `main` and `deep`, same frozen code, caps 3.5 CPU-hours each. The scenes are not new any more, but nothing about M7X was changed after they were opened. The two formal tests stay those of M7.
   *(Result: see the report.)*
4. *A stronger baseline, written down before it runs.* Work counts on every tenth pair (table `work_counts`) showed that M6F spends much of its guidance on object checks for free moves. The ablation of M7 had just shown that this reasoning does not pay. So M6F is **not** the strongest baseline, contrary to section 4. **M6G** is M6F without free moves in the guidance, exactly the change that turns M7 into M7E. On 24 old pairs: M6F 8.7 s, M6G 6.2 s, M7X 4.7 s. M6G and M7X run back to back on all pairs of `deep` and `main`, caps 2.8 and 2.3 CPU-hours. **This comparison, and not the formal tests, decides what is claimed for the search.** It is post hoc on opened scenes. The rule stays: faster if the upper 97.5% limit is below 1 and the coverage condition holds; useful if the estimate is at most 0.80. Both runs stopped at their caps, with 138 of 144 and 311 of 321 pairs complete.
5. *A cleaner 2 × 2 study, written down before it runs.* The independent review pointed out that M3H and M4H lack two things that M3 and M4 have: arm-object contact and the free-move check, which also depends on the height. The interaction does not cancel this. **M3X** and **M4X** are M3 and M4 without the free-move check. They differ from M3H and M4H in arm-object contact only. They run back to back on `low`, cap 2.1 CPU-hours. A and B keep their rows from the frozen run. Contrasts as in section 5, with M3X as C and M4X as D. Post hoc on opened scenes. *What would refute the contact claim:* an interaction near zero. *(Result: stopped at its cap with 126 of 178 pairs complete, in hashed order. See the report, section 5.)*
6. *A wrong statement in the frozen text.* Section 2 says that M6F and M7 share all geometry. The review showed that they do not: carry, lowering and retreat are computed in batches only in M7, and M7 postpones slow postures. The frozen text stays as it is; the [method note](../reports/HP3_method.md) lists the differences.
