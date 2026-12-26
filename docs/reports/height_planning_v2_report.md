# Planning at a given shelf height, second study: results

**Protocol:** [`rimor-hp-v2`](../protocols/height_planning_v2.md), frozen at `4e3ee47` before any method ran on a new scene. **Date:** 2026-12-26. **Lead:** Claude Opus 5.6, high effort requested. Corrected once after an [independent review](HP2_R_review.md).
**Tables:** [height_planning_v2/tables](height_planning_v2/tables). Brackets are 95% intervals from resampling scenes. "Points" are percentage points. "Time" is CPU time to the first verified plan, final replay included; a pair without a plan counts 93.72 s.

## 1. Verdict

**The new planner M6 finds a first verified plan in 78% of the mean time M4 needs [71%, 84%], on 346 new scene-height pairs, without losing coverage.** That meets the target set in advance (at least 20% less time), though the interval still allows a gain of only 16%. On the 304 pairs that both solve the figure is 58%.

**The given height matters for choosing the moves, beyond reach, on low shelves.** Below 0.47 m M4 solves 172 of 191 pairs and M3-R, the 0.55 m guide with a reach check, 161 (+5.8 points [2.1, 10.1], 12 won, 1 lost). I had predicted a tie.

Two controls added *after* the results were known show why:

- **Contact between arm and objects must be predicted at the given height.** Predicted at 0.55 m it shows no benefit on a low shelf: 159 pairs solved with it, 161 without any contact prediction. Predicted at the given height it brings 172, against 163 without.
- **Many contacts predicted at 0.55 m do not happen on a low shelf.** That is why guiding at 0.55 m moves more objects than needed. Extra reach at the low height adds little.

**Most of M6's gain is not smarter decisions but less repeated computation.** Repair, one of its two parts, saves only about 5% of the time. At full budget M6 solves 3 more pairs than M4 out of 346, which is too few to claim better coverage.

## 2. Test set

- **Scenes:** 108 new ones, 48 from the original generator and 60 random layouts without a feasibility filter. No scene was used before.
- **Pairs:** 346, at continuous heights from 0.15 to 0.68 m, 22 of them at exactly 0.55 m. No invalid start, no crash.
- **Second track:** 107 pairs at 0.305 to 0.47 m with the planner's artificial arm ceiling switched on, as in the first study. The 108th pair was not reached before the CPU cap.
- **Shelf:** cabinet and front step stay on the floor, the board moves with `h`. This is an assumption, not a measured rig. The arm ceiling is a slab in the planner's checker that has no counterpart in the simulated shelf ([geometry report](HP2_geometry.md)).
- **Offline check plans:** 223 pairs have a plan from a source independent of all methods. Another 85 were solved by some method, and 38 by nobody. Those 38 are unknown, not infeasible.

| Offline source | Jobs | Plans | CPU h |
|---|---|---|---|
| Construction plan, original generator | 155 | 114 | 0.91 |
| Direct transfer, random layouts | 191 | 60 | 0.62 |
| Random legal sequences, 60 s | 172 | 49 | 2.36 |

## 3. Methods

All methods propose sequences to the same executor, which plans, runs and replays at exactly `h`.

| Method | What chooses the moves |
|---|---|
| M3 | search over small sets of objects, asked at 0.55 m |
| M3-R | as M3; every "yes" must also be reachable at `h` for the arm alone |
| M4 | the same search, asked at `h` |
| **M6** | M4 that never computes the same geometry twice, and repairs a failed step instead of dropping the sequence |
| M6C / M6N | M6 without repair / M6 guided at 0.55 m |
| M4H / M3H (*post hoc*) | M4 / M3 without any prediction of arm-object contact: only reach and the room of the hand, at `h` / at 0.55 m |

## 4. Main result: M6 against M4

| 346 pairs | Solved in 23.43 s | 46.86 s | 93.72 s | Mean time (s) | Median (s) | Solved with ≤ 0 / 1 / 2 / 3 moves |
|---|---|---|---|---|---|---|
| M3 | 245 | 275 | 285 | 26.5 | 10.1 | 98 / 193 / 270 / 285 |
| M3-R | 249 | 285 | 291 | 25.2 | 10.4 | 98 / 193 / 275 / 291 |
| M4 | 259 | 292 | 304 | 22.5 | 10.0 | 106 / 205 / 287 / 304 |
| **M6** | **294** | **303** | **307** | **17.6** | **6.1** | 106 / 206 / 290 / 307 |
| M6C | 286 | 299 | 307 | 18.5 | 6.1 | 106 / 206 / 288 / 307 |
| M6N | 273 | 288 | 297 | 21.9 | 7.2 | 99 / 195 / 283 / 297 |

![Budget curve](height_planning_v2/figures/budget_curve.png)

![Recovery and time by height](height_planning_v2/figures/height_recovery.png)

| Comparison (new against old) | Time ratio | Solved at 93.72 s: won / lost / tied | Points | Solved at 23.43 s: won / lost | Fewer / more moves, both solved |
|---|---|---|---|---|---|
| **M6 against M4 (primary)** | **0.78 [0.71, 0.84]** | 3 / 0 / 343 | +0.9 [0.0, 2.0] | 35 / 0 | 3 / 0 |
| M6 against M3-R | 0.70 [0.61, 0.77] | 16 / 0 / 330 | +4.6 [2.0, 7.7] | 46 / 1 | 24 / 1 |
| M6 against M3 | 0.66 [0.57, 0.75] | 22 / 0 / 324 | +6.4 [3.5, 9.6] | 50 / 1 | 22 / 1 |
| M6 against M6C (repair) | 0.95 [0.91, 0.99] | 1 / 1 / 344 | 0.0 | 10 / 2 | 1 / 0 |
| M6 against M6N (height inside M6) | 0.80 [0.73, 0.87] | 10 / 0 / 336 | +2.9 [1.1, 5.1] | 22 / 1 | 22 / 1 |

- **Decision rule.** Faster: upper limit below 1, met. Practically useful: estimate at most 0.80, met. Coverage: lower limit above −3 points, met.
- **The time counts failures at the cap.** On the 304 pairs that both solve the ratio is 0.58.
- **It is not a few scenes.** M6 was faster on 305 of the 307 pairs that either solves, and in all 100 scenes with a difference.
- **M6 against M6N is not a clean test of height.** M6 also shares its geometry with the executor, which M6N at 0.55 m cannot. The clean test is M4 against M3: 0.85 [0.77, 0.92], 20 won and 1 lost.
- **By source.** Random layouts 0.65 [0.57, 0.73], original generator 0.89 [0.81, 0.94]. The second group has more pairs that nobody solves, and these pull the ratio towards 1.
- **By height.** Below 0.47 m 0.73 [0.64, 0.79], above 0.85 [0.78, 0.90].
- **Pairs with an offline plan (223).** Time ratio 0.55 [0.51, 0.60]. M6 solves all 223 within 23.43 s; M4 solves 212 by then and all by 93.72 s.
- **Arm ceiling on (107 pairs).** Time ratio 0.77 [0.68, 0.85]; solved 83 against 81, 3 won and 1 lost; fewer moves on 11 pairs, more on none.
- **Where the time went.** Mean guidance time fell from 13.2 to 10.1 s, remaining planning and execution from 4.0 to 2.0 s. Failed attempts did not get cheaper (4.3 and 4.5 s).
- **Cost.** M6's plans take 0.3 s longer to execute on average (about 1%). All of it comes from 27 pairs where M6 ended with another sequence; on the 277 with the same sequence there is no difference.
- **Seed.** On 45 development pairs with a second seed M6 was faster on 44. The new scenes were run with one seed only.

## 5. Why the given height helps on low shelves

| h < 0.47 m, 191 pairs | Solved | Mean time (s) | Against M3-R, solved: won / lost | Fewer / more moves |
|---|---|---|---|---|
| M3 | 159 | 27.5 | 1 / 3 | |
| M3-R | 161 | 26.4 | – | – |
| M3H (*post hoc*) | 161 | 28.1 | 4 / 4 | 15 / 3 |
| M4H (*post hoc*) | 163 | 26.9 | 5 / 3 | 17 / 1 |
| M4 | 172 | 22.2 | 12 / 1 | 19 / 1 |
| M6 | 174 | 16.1 | 13 / 0 | 20 / 1 |

- **M4 against M3-R**, the planned mechanism contrast: solved +5.8 points [2.1, 10.1]; a better plan (solved alone, or fewer moves) on 31 pairs, worse on 2. With the arm ceiling on: +7.5 points [2.8, 13.1], 8 won, 0 lost. From 0.47 m upwards: 2 won, 0 lost of 155. At exactly 0.55 m the two solve the same 17 of 22.
- **The reach check alone does little here**: M3-R against M3 7 won, 1 lost on all pairs, time ratio 0.95 [0.91, 0.99].
- **Part of the gain is only persistence.** In 8 of the 31 better plans, 2 of them solves, M4's plan was the direct transfer. M3-R had tried it too, once, and its path search ran out or the run touched something. M4 asked again with a longer search. Any planner could do that. Counted as ties, the contrast is 10 won, 1 lost (+4.7 points [1.1, 8.5]) and 23 better, 2 worse.
- **Fewer removals are needed.** On the 33 low pairs where M4 and M3-R differ, the smallest set of objects that clears the target is smaller at `h` than at 0.55 m on 25 and larger on 1. On 33 random pairs where they agree: 5 and 3 (*post hoc*).

**What the two controls separate** (*post hoc*, same 191 pairs, full budget):

| Guidance | Reach at 0.55 m | Reach at `h` |
|---|---|---|
| No prediction of arm-object contact | M3H: 161 solved, 121 with ≤ 1 move | M4H: 163, 123 |
| Contact predicted at the same height | M3: 159, 111 | M4: 172, 123 |

- **Contact predicted at `h` brings the extra solves.** M4 against M4H: 9 won, 0 lost (+4.7 points [1.6, 8.3]) in 0.83 of the time [0.75, 0.90]. M4 solved all nine with two or three removals. The guides without contact prediction lose their time on failed attempts: 10 to 11 s per pair instead of 4 s.
- **Contact predicted at 0.55 m shows no benefit there.** M3 against M3H: 4 won, 6 lost (−1.0 points [−4.8, 2.5]).
- **It also causes the unneeded moves.** Just leaving it out (M3H against M3) gives fewer moves on 14 pairs and more on 3. On 20 of the 25 pairs whose clearing set shrinks at `h`, the 0.55 m guide without contacts already finds one at least as small. This fits the arm's posture: the elbow stands about 0.3 m above a board below 0.35 m, and 0.1 m above it at 0.55 m.
- **Extra reach adds little that can be measured.** M4H against M3H: 5 won, 3 lost (+1.0 points [−2.1, 4.5]), fewer moves on 3 pairs, more on 1.
- **Not a perfect split.** M4H and M3H also skip the free-move check, including the shelf itself.

### One pair in pictures (h = 0.438 m)

Guided at 0.55 m with the reach check, two objects are moved (blue, then purple):

![M3-R moves two objects](height_planning_v2/figures/example_m3r.png)

Guided at the given height, only the blue one is moved. The hand then reaches the green target from behind, where the blue one stood:

![M4 moves one object](height_planning_v2/figures/example_m4.png)

At 0.55 m the smallest clearing set of this scene has two objects, at 0.438 m one.

### Cases against this explanation

- At 0.28 m M3-R solved a pair with two moves that M4 missed. One object is enough at both heights there, so the difference is in cells and path searches, not in the set. M6 solves the pair.
- On 4 of the 31 pairs that M4 won, its set also works at 0.55 m. There M3-R did not get to it, or placed the objects differently.
- M6 lost one pair that M6C solved after 88 s, and one arm-ceiling pair that M4 solved after 55 s. In the second, repairs and longer searches kept it on sets that did not work out.

## 6. How this relates to earlier work

The parts of M6 are known. Wang et al. 2022 check grasp constraints first and arm paths last in shelf rearrangement ([lazy planning](https://arxiv.org/abs/2203.10379)). Srivastava et al. 2014 report collisions back to the task level. Lagriffoul and Andres 2016 find the culprit of a geometric failure. Sung, Wang and Stone 2022 learn where to [backjump](https://arxiv.org/abs/2211.07847); M6 uses a fixed rule, and that part turned out to matter little. **No method novelty is claimed.** I found no paper that varies the shelf height in this way, but the search was short. Full list: [HP-1](HP1_method_challenge.md).

## 7. Limits

- **One simulated robot, one shelf, one planner grammar** (at most three removals, side grasps). The mount is an assumption, the slab choice changes the difficulty a lot, and nothing was run on hardware.
- **M4H, M3H, the clearing sets and the direct-plan reading came after the results were open**, on the same scenes. A confirmation needs new ones. The two controls ran in separate batches; 24 repeated M4 solves gave the same sequences and 19.2 s mean in both runs.
- **Time ratios depend on the cap.** With 38 pairs unsolved by everyone, a larger budget would move the ratio closer to 1.
- **The clearing sets come from a capped search.** "Smallest" means smallest found.
- **Move counts are best found**, not proven minimal.
- **M6's speed is mostly software economy** (shared calculations, less smoothing), not better decisions. On 268 of the 304 pairs that both solve, the first plan has the same sequence, found in 0.64 of the time. A faster implementation of M4 would close much of the gap.

## 8. Deviations and compute

The [protocol](../protocols/height_planning_v2.md) (section 9) lists the deviations: a shorter witness budget for random layouts, two raised CPU caps, the freeze time corrected, and the post hoc runs. None changed a method, a scene or the primary analysis.

About 34 of 36 CPU-hours: evaluation 19.0, offline plans 3.9, scene generation 2.0, development about 5.0 (of which about 1.4 estimated, from stopped runs that wrote no record), post hoc controls 3.4, diagnostics, tests and films 0.5, independent review 0.3. At most four single-thread workers.

## 9. Commands

```
# one query, new method (defaults: M6, cabinet on the floor, arm ceiling off)
python -m vheight.hp.cli --help
# batch
python -m vheight.hp.runner run --scenes DIR --roots DIR --mount floor_cabinet --ceiling-relaxed \
    --methods M3 M3R M4 M6 M6C M6N --cores 4,5,6,7 --cpu-cap-h 17 --blind --out DIR
# arm-ceiling track: the same without --ceiling-relaxed, --methods M3 M3R M4 M6
# tables, figures, clearing sets, films
python -m vheight.hp.metrics2 --scenes DIR --rows ROWS... --methods M3 M3R M4 M6 M6C M6N --out DIR
python -m vheight.hp.figures2 --tables DIR --out DIR
python -m vheight.hp.diagnose --sets --roots DIR --pairs PAIRS.jsonl --out OUT.jsonl
python -m vheight.hp.film show --root ROOT.json --trace TRACE.json.gz --out PREFIX
```

The defaults of the one-query CLI changed. To repeat a query of the first study, add `--method M4 --mount translated --arm-ceiling`. The simulation parts need the private RIMOR source snapshot.

## 10. Bottom line

- **Strongest supported claim.** On these new scenes, M6 gives a first verified plan in 78% of M4's mean time [71%, 84%] at no loss in coverage. On low shelves, predicting arm-object contact at the given height solves pairs that a 0.55 m guide with a reach check misses.
- **Principal limitation.** One simulated setup with an assumed mount, and a speed gain that is mostly software economy.
- **What improved over M4.** Speed: 294 instead of 259 pairs solved in 23.43 s. Not final coverage.
- **Next decision.** Whether to spend effort on the measured mount of the real rig before any further planning work. Heights, slab and usable region all depend on it.
