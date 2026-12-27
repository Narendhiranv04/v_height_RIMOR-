# Planning at a given shelf height, fourth study: results

**Protocol:** [`rimor-hp-v4`](../protocols/height_planning_v4.md), frozen at `6c19190` before any method ran on a new scene. **Date:** 2026-12-27. **Lead:** Claude Opus 5.6, high effort requested. **Tables:** [height_planning_v4/tables](height_planning_v4/tables).
**Belongs to:** [Project 1B](../projects/1B_analytical_height_planning.md), planning without learned parts. The study of RIMOR's networks has its own [report](rimor_height_v1_report.md). **Independent review:** [HP4-R](HP4_R_review.md), accepted after fixes, all in this version.

Brackets are 95% intervals from resampling scenes, 97.5% where stated. "Time" is CPU time to the first verified plan with its final replay; a pair without a plan counts 93.72 s. A *pair* is one scene at one height. "Points" are percentage points.

## 1. Verdict

1. **On crowded scenes with up to five relocations, the search over blocking sets is faster, and batched carries do not explain it.** Both searches now compute carries, lowering and retreats with the same code. The new one (M7S) needs **0.65 of the time** of the old one (M6G) [0.57, 0.73] (97.5%) and solves 280 of 332 pairs instead of 241. This was the one planned test. With up to *three* relocations there is no gain in the mean there: 0.98 [0.93, 1.04], 43 against 44 of 80 solved.
2. **On ordinary scenes the gain is small.** 0.79 [0.68, 0.91] with up to five relocations. With up to three, 0.91 [0.82, 1.01], which is not a clear gain. The same pairs are solved.
3. **On low shelves, contact and the true height work together.** Height alone shows no saving, contact alone a small one (2.3 s [0.2, 4.5]), both together 6.7 s. The interaction is 4.0 s [1.8, 6.2].
4. **The proposed reason is supported in part.** Changes in the number of blocking objects come from arm postures that begin or stop to work: 32 of 34 changes on 32 other scenes, after 19 of 20 in v3. Plans found just below such a change mostly fail 3 cm above it (7 of 33 work, against 27 of 33 in matched windows). But the planned test that links the changes to saved *time* is **refuted by its own frozen rule** (5.7 s [−0.2, 12.1]).
5. **More relocations matter only in crowded scenes.** A fourth and fifth relocation add 31 points [21, 42] there and 2.5 points [0.5, 4.9] elsewhere.

One robot, one shelf, simulation, objects as columns of full height, a mounting that nobody has measured.

## 2. What was compared

| ID | What |
|---|---|
| M6G | search of v2: asks one question after another, "can the target be moved if these objects are gone?" Baseline |
| M6V | M6G, tuned after v3 |
| **M7S** | for every motion, computes once which objects block it, then searches over these sets. Carries computed one by one, as in M6G |
| M7X | the same decisions with batched carries. The geometric baseline of Project 1A |
| A, B, C, D | one planner with guidance that knows reach only (A, B) or also contact with objects (C, D), at 0.55 m (A, C) or at the true height (B, D) |

370 new scenes entered, none filtered by outcome. No crash and no invalid start in any track.

| Track | Scenes | Pairs | Relocations |
|---|---|---|---|
| `hard`: 9 to 12 other objects, or the generator's class "none" | 166 | 332 | up to 5 (80 pairs also up to 3) |
| `wide`: 3 to 8 other objects | 204 | 204 | up to 5 and up to 3 |
| `low`: scenes of `wide` below 0.47 m | 204 | 204 | up to 3 |

## 3. The planned test: search with the same software

| `hard`, 332 pairs | New (s) | Old (s) | Ratio [97.5%] | Solved | Scenes faster / slower |
|---|---|---|---|---|---|
| **M7S / M6G (planned)** | 26.9 | 41.4 | **0.65 [0.57, 0.73]** | 280 / 241 | 127 / 25 |
| M7S / M6V | 26.9 | 37.1 | 0.72 [0.63, 0.81] | 280 / 252 | 121 / 32 |
| M6V / M6G | 37.1 | 41.4 | 0.90 [0.84, 0.96] | 252 / 241 | 78 / 69 |

- **Faster and useful** by the rule of the protocol. The solve rate rises by 11.7 points [6.9, 16.9]. 42 pairs are solved only by M7S and 3 only by M6G. At most 5.8% of scenes lose a solution (exact 97.5% limit).
- **The gain is spread out.** The three best scenes give 10% of the saving. It holds for random crowded layouts (0.69 [0.61, 0.77]), the original generator (0.48 [0.37, 0.59]), below 0.47 m (0.63) and above (0.68).
- **It is largest where many objects are moved.** Ratio by the fewest relocations that either search found: none 0.77 [0.65, 0.95], one 0.83 [0.67, 1.03], two 0.78 [0.48, 1.17], three 0.58 [0.45, 0.76], four 0.34 [0.25, 0.47], five 0.40 [0.33, 0.48]. This groups by a result, so it is descriptive. 49 pairs without a plan are in no group.
- **Why.** Guidance falls from 29.5 to 16.3 s, failed attempts from 23.0 to 10.2 per pair. The first candidate works in 54% of pairs instead of 36%.
- **What still differs between the searches**: which questions they ask, what they remember, when IK is computed, the hint to the executor, and that motions at a joint limit are postponed. Hints and wider limits alone do not help the old search (development, protocol section 4).
- Plans are also slightly better: 3% fewer relocations [1, 5] and 7% less robot motion [5, 9] on the 238 pairs that both solve.

![Saving per scene](height_planning_v4/figures/savings_by_scene.png)

![Pairs solved against CPU time](height_planning_v4/figures/solved_against_cpu.png)

**`wide`, planned as secondary.** Up to five relocations: 5.1 against 6.4 s, 0.79 [0.68, 0.91] (97.5%), 203 of 204 solved by both. Up to three: 7.2 against 7.9 s, 0.91 [0.82, 1.01], 198 by both. Most plans are found in a few seconds, and unsolved pairs cost both the same.

**`hard` with up to three relocations, planned as secondary.** 48.3 against 49.2 s on 80 pairs, **0.98 [0.93, 1.04]** (97.5%), 43 against 44 solved. No gain in the mean. 36 of the 80 pairs have no known plan with three relocations, and those cost both searches the full time. On the 43 pairs that both solve, the new search needs 0.73 of the time, which is under 2 s per pair ([table](height_planning_v4/tables/hard3/tests.csv)).

## 4. A fourth and fifth relocation

Same scenes and heights, pairs solved:

| | Pairs | M7S, up to 3 | up to 5 | Gain | M6G, up to 3 | up to 5 | Gain |
|---|---|---|---|---|---|---|---|
| Crowded | 80 | 43 | 68 | +31 points [21, 42] | 44 | 60 | +20 points [10, 30] |
| – of these, the generator's class "none" | 18 | 5 | 18 | +72 points [50, 90] | 5 | 17 | +67 points [44, 88] |
| Ordinary | 204 | 198 | 203 | +2.5 points [0.5, 4.9] | 198 | 203 | +2.5 points [0.5, 4.9] |

Mean time on the crowded pairs, up to 3 and up to 5: M7S 48.3 and 25.0 s, M6G 49.2 and 41.1 s. **The advantage of the new search on crowded scenes appears only with the larger limit.**

**In no pair is it proved that more than three are necessary.** The bound that holds at every height is too weak for that. "None" is the generator's label for scenes it could not solve with up to three relocations. All 18 have a plan with up to five.

## 5. Low shelves: contact and height

| Guidance knows | at 0.55 m | at the true height |
|---|---|---|
| reach | A: 20.8 s, 190 solved | B: 20.3 s, 191 solved |
| reach and contact | C: 18.5 s, 190 solved | **D: 14.1 s, 201 solved** |

- Contact at the true height (D − B): −6.2 s [−8.7, −4.1] and +4.9 points of solved pairs [2.0, 8.3]. v3 could not settle the second number. Now it is clear.
- Interaction: 4.0 s [1.8, 6.2]. **Neither the height alone nor contact alone explains the gain.** Height alone (B − A): −0.5 s [−2.4, 1.3]. Contact alone (C − A): −2.3 s [−4.5, −0.2], and more first candidates that work, 73 against 53%.
- True height, given contact (D − C): −4.5 s [−6.7, −2.5] and +5.4 points [2.5, 8.8]. This contrast and the two for one factor alone were not planned.
- **On the original generator's 44 scenes no effect is shown** (D / B 0.90 [0.76, 1.03]). The gain comes from random layouts.

![Low shelves](height_planning_v4/figures/low_shelves.png)

## 6. The mechanism

**What changes with the height.** Grasps and arm postures of the target were followed through 0.15 to 0.68 m in steps of 1 cm. This is new analysis of recorded tracks, not in the protocol.

| | 32 scenes new to this question (opened in v3) | the 24 scenes of the v3 finding |
|---|---|---|
| Changes of the smallest number of blocking objects, straight carries | 34, in 18 scenes | 20, in 15 scenes |
| – because a posture begins or stops to work | **32** | 19 |
| – because one posture comes nearer to an object | 2 | 1 |
| Postures whose working heights form one interval | 87% [85, 88] | 87% [84, 89] |
| Such intervals in which the blocking objects never change | 93% [90, 96] | 97% [95, 98] |
| Different pieces of the map from height to minimal blocking sets | 4.7 [3.4, 6.3] | 2.8 [2.1, 3.4] |
| Posture intervals that give the smallest number at every height | 2.3 [1.8, 2.8] | 2.1 [1.7, 2.5] |

![Height intervals](height_planning_v4/figures/height_intervals.png)

- **The finding of v3 holds on other scenes.** It is not independent of my method: same code, same robot, same straight carries of the target.
- **A correction of the wording.** v3 spoke of postures that "exist". What ends the changes that alter the *number* of blocking objects: contact of the arm with the shelf in 18 of 32 cases (15 of 19 in v3), a **jump** of the IK solution along the straight path in 7 (2), contact of the arm with itself in 4 (2), a posture at the grasp that cannot be followed further in 2 (0), a mixture in 1. A jump means that this way of moving breaks. It does not mean that no IK solution exists. Of *all* interval ends, 35% are jumps, 34% contact with the shelf, 14% a path out of reach.
- In 14 of the 32 scenes the smallest number is the same at every height.
- **This number is not what must be moved.** It counts the objects in the way of the sampled *straight* carries of the target. The executor may go around. Verified plans move fewer objects in 69 of the 201 solved low pairs (D), and at 56 of the 167 solved window ends below.

**Does it explain the saved time?** Planned test: guidance at 0.55 m should cost more where its blocking sets are wrong for the true height. It costs 8.8 s [3.3, 15.0] there (48 pairs) and 3.1 s [1.2, 5.2] where the sets are right (156 pairs). The difference is 5.7 s [−0.2, 12.1]. The interval includes zero, so by the rule frozen in the protocol **the prediction is refuted**. The estimate has the predicted sign, and a larger sample could still show an effect; this one does not. The direction prediction holds: sets of 0.55 m are more often too large (37 pairs) than wrong (11). Where they are too large, the first plan has 0.79 relocations more than needed [0.58, 1.00].

**Does a plan survive a change of the height by 3 cm?** Planned diagnostic on 56 opened scenes. A change of the smallest number was paired with a window in another scene in which nothing changes. The windows were chosen from geometry, before any planning. Of 54 changes, 46 have a window that fits into the height range and has no second change; 40 of these give a complete comparison. 17 of the 46 come from the scenes in which the switches were first found, and three are not posture switches.

| Plan found | tried | Works across a change | Works in the matched window |
|---|---|---|---|
| below a height at which more objects block | 3 cm higher | **7 of 33** | 27 of 33 |
| above it | 3 cm lower | 28 of 33 | 29 of 33 |

- As predicted, and with a direction: a plan for the harder height mostly works at the easier one, not the other way round. In 22 matched pairs only the plan across the change fails, in 2 only the other. The difference is 61 points [36, 82] when scenes with a change are resampled. It is the same in scenes new to the question (4 against 14 of 18) and old ones (3 against 13 of 15), and where both plans work again at their own height (4 against 21 of 25).
- The 7 pairs in which *fewer* objects block higher up are too few for a statement.
- **This links switches to plans.** The missing link to saved time (previous paragraph) stays missing.
- Even in still windows, 15 of 83 plans fail 3 cm away, and 11 of 83 fail again at their *own* height. The second try has 20 s and plans all motions anew. So part of the failures is the time limit.

![Plan transfer](height_planning_v4/figures/plan_transfer.png)

## 7. Mounting

36 opened pairs per variant, not measured on a rig. Both methods solve all 36 each time.

| | M7S / M6G |
|---|---|
| Nominal | 0.65 |
| Shelf 5 cm farther | 0.55 |
| Shelf 5 cm nearer | every start is invalid: the arm touches the shelf |
| Roof 0.50 m above the board | 0.60 |
| Roof 0.40 m above the board | 0.59 |

The comparison does not hinge on these numbers. Whether the nearer shelf is a real limit has to be measured.

## 8. What fails

M7S finds no plan in 52 of 332 crowded pairs. All 52 end at the time limit, 50 are random layouts with 9 to 12 other objects. Five were solved by one of the old searches.

- **The guided search runs out of proposals or time before anything reaches the executor.** In 48 of the 52 pairs no guided candidate was ever tried. Of 2,588 candidates tried, 2,568 are random tries that fill the budget. Guidance takes 81 of 94 s.
- So the recorded failures say how *random* tries fail (82% on the carrying route of an obstacle). They do not say why the search finds nothing. Sets that would free the target but have no complete sequence were kept in most of these pairs; in the hardest (12 other objects, shelf at 0.42 m) there were 23.
- Whether these scenes fail on where to put things, on the order, or only on time is **open**. This is not proof that no plan exists.

![Hardest failure](height_planning_v4/figures/example_missed_by_m7s.png)

*The hardest failure at its start. Green: the target.*

![Example solved](height_planning_v4/figures/example_solved_by_m7s.png)

*Solved only by M7S, in 6.3 s: 12 other objects, shelf at 0.27 m, four relocations. Frames from a replay of the stored motion.*

## 9. Limits

- "Same software" means the same motion code, IK, margins, executor and replay, not the same work (section 3).
- The gain in time is shown for up to five relocations. Nobody has shown that a real task allows that many.
- Seconds depend on the type of core. A later check, on a slower core of the same server, ran 1.2 to 1.5 times slower with the same plans, and one pair near the time limit was then not solved ([review](HP4_R_review.md#repeated-runs-with-the-final-code)). Ratios come from runs back to back.
- No run against REAP or another published planner. The baselines are my own.
- The hardest scenes are random crowded layouts. How often such shelves occur is unknown.
- Interval statistics cover *straight* carries of the target, which verified plans beat in a third of the cases, and postures found from five sampled heights. A missing posture is a miss of the sampling.
- Predicting the smallest number at a new height by copying from the nearest of a few stored heights was already 94 to 98% right (protocol section 4). The interval structure explains why. It is not yet shown to be useful beyond that.

## 10. Reproduce

Compute of the whole assignment, both projects: 53.4 CPU-hours in the ledger, and about 2.5 more for stopped labelling jobs and training that it missed (estimated). 72 were granted.

Raw rows and scenes are not public. From them:

```bash
PYTHONPATH=src python3 -m vheight.hp.metrics4 search      --scenes SCENES/hard --rows hard/rows.jsonl --methods M6G M6V M7S --out TABLES/hard
PYTHONPATH=src python3 -m vheight.hp.metrics4 search      --scenes SCENES/hard --rows hard3/rows.jsonl --methods M6G M7S --out TABLES/hard3
PYTHONPATH=src python3 -m vheight.hp.metrics4 relocations --scenes SCENES/hard --rows hard3/rows.jsonl --rows5 hard/rows.jsonl --methods M6G M7S --out TABLES/moves_hard
PYTHONPATH=src python3 -m vheight.hp.metrics4 factorial   --scenes SCENES/low  --rows low/rows.jsonl --excess excess.jsonl --out TABLES/low
PYTHONPATH=src python3 -m vheight.hp.mechanism report     --rows probe.jsonl --out TABLES/mechanism
PYTHONPATH=src python3 -m vheight.hp.intervals            --tracks NEW.jsonl --against OLD.jsonl --out TABLES/intervals
PYTHONPATH=src python3 -m vheight.hp.figures4             --tables TABLES --out FIGURES
```

A solve needs the simulator and the source repository: `python -m vheight.hp.runner --help`. A stopped track continues with the same command.
