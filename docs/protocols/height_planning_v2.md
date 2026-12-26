# Protocol `rimor-hp-v2`: reach, clutter and repair at a supplied shelf height

Status: **frozen 2026-12-26, 04:12 IST**, before any method ran on a new scene. The frozen code is commit `4e3ee47` (section 9); an earlier text wrongly gave 04:20.
It extends `rimor-hp-v1` (`height_planning_v1.md`). Sections 1 to 5 of that protocol (question, height input, grammar, what counts as solved, common executor) still hold, except for the changes named here. The results of v1 are development evidence now.

## 1. Geometry

- **Mount.** `floor_cabinet`: the cabinet body reaches from the floor to the underside of the shelf board, and the front step stays on the floor (0 to 0.08 m). Board, back wall, roof and objects move with `h`. This is an engineering assumption (a cabinet built or jacked to the wanted height), not a measurement. The old `translated` shelf sinks the cabinet and the step into the floor at low heights and lifts them off it at high ones. At 0.55 m both compile to the same model.
- **Arm ceiling: off (primary).** The source planner adds a slab from 0.10 m above the tallest object up to the roof. It exists in the planner's static checker only. No part of the simulated shelf corresponds to it. The real roof, the no-overpass columns above the objects and all margins stay.
- **Usable region.** 0.15 to 0.68 m without the slab, 0.305 to 0.68 m with it. Rule as in v1: valid starts, all 36 cells pickable and at least 57 of 60 isolated transfers, measured without any planner under comparison.

| h (m) | 0.12 | 0.15 | 0.20 | 0.275 | 0.305 | 0.3625 | 0.47 | 0.55 | 0.6125 | 0.68 | 0.6875 | 0.70 | 0.725 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Isolated transfers of 60, slab off | 60 | 60 | 60 | 60 | 60 | 60 | 60 | 60 | 60 | 60 | 57 (35 cells) | 51 | 36 |
| slab on | – | – | 48 | 57 | 59 (0.30: 56) | 58 | 59 | – | 60 | 60 | 57 (35 cells) | 51 | 36 |

## 2. Methods

One executor, one replay rule, the same grammar (at most three relocations, each object at most once).

| ID | Discrete guidance | Difference |
|---|---|---|
| M3 | subset sweep asked at 0.55 m | unchanged from v1 |
| M3-R | as M3; every nominal "yes" must also pass at `h` for the arm alone (IK, approach, lift, the same carry route, lower, retreat; no other object). A refused grasp is replaced, up to six tries, and refusals are forgotten at the next pass | with the check off it gives M3's proposals exactly |
| M4 | subset sweep asked at `h` | unchanged from v1 |
| **M6** | as M4, with *memory* and *repair* (below) | the proposed method |
| M6C | M6 without repair | control for repair |
| M6N | M6 with the guidance at 0.55 m | control for height inside the new planner |

*Memory* (changes no single answer of the guidance, tested): guidance and executor share IK solutions and arm-only chains; a hand without room at the start or the goal is refused before its arm chains are built; the object and place that block a pick are remembered per grasp and IK branch. In addition, a subset is tried as soon as it is found instead of after all subsets of its size, and free moves are smoothed in 40 rounds instead of 300.

*Repair*: v1 dropped a sequence after one failed attempt, although most failures were path searches that had reached their iteration cap. M6 asks such a step once more with a larger cap. If it still fails, it takes back only the decision the step depended on (the last placement before a blocked pick, or the step's own cell) and keeps the executed prefix. At most three repairs per subset and pass. Nothing is excluded for good.

*Tried and dropped*: passing the guidance's grasp and motion to the executor. On 31 development pairs it changed neither coverage nor time.

Parts of this are known: lazy and reach-first checks, culprit detection, geometric backtracking and backjumping. No method novelty is claimed.

## 3. Development evidence

Old scenes only. Pairs were chosen among those that some planner or witness of v1 had solved, so coverage is high by construction.

| | pairs | M3 | M3-R | M4 | M6C | M6N | M6 |
|---|---|---|---|---|---|---|---|
| Slab on, h < 0.47: solved | 27 | 21 | 26 | 27 | 27 | – | 27 |
| Slab on, h < 0.47: mean capped time (s) | 27 | 35.5 | 26.6 | 19.1 | 13.8 | – | 8.5 |
| Slab off: solved | 54 | 54 | 54 | 54 | 54 | 54 | 54 |
| Slab off: mean capped time (s) | 54 | 12.7 | 13.4 | 12.2 | 7.2 | 9.3 | 6.8 |
| Slab off: mean relocations | 54 | 1.44 | 1.44 | 1.37 | 1.35 | 1.44 | 1.33 |

- *Same time spent on the unchanged planner.* M4 restarted with a second seed after 31.24 s: mean 12.4 s against 12.0 s without a restart and 6.4 s for M6 (44 pairs).
- *Old M4 misses.* Of the 33 pairs that M4 did not solve in v1 (slab on, translated shelf), M6 solves 12 without the slab. On 17 of the other 21 the guidance never found a set of up to three objects whose removal clears the target.
- *What clutter at `h` adds* (12 pairs). Take target transfers that work in clutter at 0.55 m and alone at `h`: 6 of 69 fail in clutter at `h` without the slab, 14 of 69 with it. Of those that fail in clutter at 0.55 m but work alone at `h`, 7 of 99 and 5 of 99 work in clutter at `h`.

M4 has the lowest mean time and the fewest relocations of the three baselines without the slab, so **M4 is the baseline of the improvement contrast**.

## 4. New scenes

- `upstream`: the unchanged generator with new seeds, requested classes 0/1/2/none = 12/14/10/12. `random`: 60 uniformly random layouts, no feasibility filter apart from a valid start at 0.55 m. Known layouts are refused, including those of v1.
- Track `main` (slab off): one uniform height in each third of 0.15 to 0.68 m, and 0.55 m as a control for every fifth scene. Track `slab` (slab on, as in v1): the same scenes, one uniform height in 0.305 to 0.47 m. Heights come from a salted hash of the scene.
- All heights of a scene are in the same split. Every valid pair is kept and reported. Invalid starts are counted separately.
- Offline witnesses, independent of all methods: the generator's own construction plan (60 CPU s; for `random`, which has none, only the direct transfer, 15 CPU s), then random legal sequences (60 CPU s) where that found nothing. Stored privately, closed to the methods.

## 5. Contrasts

- **Primary, the only formal test: improvement.** Ratio of mean capped time to the first verified plan, M6 / M4, over all valid pairs of `main`. A pair without a plan counts 93.72 s. Guidance and the final replay are charged.
  - *Faster* if the upper 95% limit is below 1. *Practically useful* if in addition the estimate is at most 0.80.
  - *Coverage condition*, needed for any speed claim: the lower 95% limit of the M6 − M4 solve rate at 93.72 s is above −3 percentage points.
- **Mechanism contrast (secondary): M4 − M3-R** on valid `main` pairs with h < 0.47 m: difference in solve rate, and difference in "better plan" (a plan where the other has none, or fewer relocations). The same on `slab`, where v1 saw the gain.
- Further, descriptive: M6 − M3, M6 − M3-R, M6 − M6C (repair), M6 − M6N (height inside M6), M4 − M3; coverage at 23.43 and 46.86 s; share solved within 0 to 3 moves; the pairs with a witness; sources; height bands; the controls at 0.55 m.
- Intervals: 95% bootstrap over scenes, 10,000 resamples. Sensitivity: sign test over scenes, and a second planner seed on development pairs.
- A tie or a wide interval is reported as unresolved, not as equivalence.

## 6. Expectations written down before the run

M6 is faster than M4 on most pairs that both solve, ratio about 0.55 there. Pairs that nobody solves pull the overall ratio towards 1, so 0.80 may be missed on all pairs. Coverage at the full budget will be nearly equal. M4 and M3-R will solve the same number of low `main` pairs. M4 may need fewer relocations on some.

## 7. Launch

Seed 0, 93.72 CPU s per solve. All methods of a pair run one after another on the same pinned core, in a hash-rotated order. Blind runner: no outcome is shown before a track is complete. Pairs start in the balanced hash order of v1, so a stop at a cap leaves a balanced prefix, which is then the sample.

## 8. Limits

36 CPU-hours for everything in this extension, four single-thread workers, 12 hours elapsed, 8 GB of free RAM, 20 GB of free disk. Caps: `main` 17 CPU-hours, `slab` 3.5, witnesses 3.

## 9. Freeze and deviations

Frozen 2026-12-26 at `4e3ee47`; the evaluation started at 04:12 IST with that code. `main`: 108 scenes, 346 pairs, scene list SHA-256 `7473018d…`. `slab`: 108 pairs, `5f17b951…`.

- 04:13, before any outcome was visible: the constructive witness source got 15 instead of 60 CPU s for `random`, where it only has the direct transfer.
- 09:05, `main` complete but not opened: the `slab` cap was raised from 3.5 to 5.2 CPU-hours and the witness cap from 3 to 5, because `slab` cost more per pair than estimated and the total budget had room.
- 09:05, `main` opened. `slab` stayed closed until 10:15. It ended at its cap with 107 of 108 pairs complete.
- After opening, *post hoc*: (1) the smallest clearing sets at 0.55 m and at `h` on 66 low pairs (`diagnose --sets`); (2) one more control, **M4H**, on all 191 `main` pairs with h < 0.47 m, with 24 M4 solves repeated to check the clock. M4H is M4 whose guidance never compares an arm pose with an object: it knows arm-only reach at `h` and the room of the hand and the carried object, which the source tests in the plane and which is the same at every height. It has no tuned parameter. Its result is descriptive.
- After the review, *post hoc*: a second control, **M3H**, the same contact-blind guidance asked at 0.55 m, on the same 191 pairs.
