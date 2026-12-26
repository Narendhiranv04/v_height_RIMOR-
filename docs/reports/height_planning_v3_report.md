# Planning at a given shelf height, third study: results

**Protocol:** [`rimor-hp-v3`](../protocols/height_planning_v3.md), frozen at `a0ed5d2` before any method ran on a new scene. **Date:** 2026-12-26. **Lead:** Claude Opus 5.6, high effort requested.
**Method:** [HP3_method](HP3_method.md). **Literature:** [HP3_literature](HP3_literature.md). **What to measure on the rig:** [HP3_mounting](HP3_mounting.md). **Tables:** [height_planning_v3/tables](height_planning_v3/tables).

Brackets are 95% intervals from resampling scenes, 97.5% where stated. "Time" is CPU time to the first verified plan with its final replay; a pair without a plan counts 93.72 s. A *pair* is one scene at one height.

## 1. Verdict

**This is an experimental study with a useful planner (B), and it needs more work before publication. It is not yet a methods paper.** Section 9 gives the reasons.

1. **The low-shelf finding of v2 holds on new scenes.** Below 0.47 m, planning at the true height helps only if the planner also predicts contact between arm and objects at that height. With this prediction the true height adds 7.3 points of solved pairs [2.9, 12.4]. With reach alone it adds 1.1 [−2.8, 5.5]. The difference is 6.2 points [1.1, 11.6] and 6.9 s [3.0, 11.3].
2. **Height acts like a switch.** It decides which arm postures exist. What a given posture sweeps hardly changes with height.
3. **The new search is faster, mostly on difficult scenes.** Against the strongest baseline I could build it needs 0.91 of the time on ordinary scenes and 0.74 on difficult ones, where it also solves 7 points more.
4. **The planned tests looked better than that, because their baseline was too weak.** They gave 0.91 and 0.62. I found the weakness afterwards, built a stronger baseline and use that comparison here. It is post hoc.
5. **With three moves the ceiling seems to be reached.** Five runs of four planners solve exactly the same 295 of 321 pairs. Most of the others need more moves.

## 2. Methods and scenes

| ID | What it is |
|---|---|
| M6 | the v2 planner |
| M6F | M6's search on the new fast geometry. The baseline of the protocol |
| **M6G** (*post hoc*) | M6F without free-move checks in the guidance. **The strongest baseline** |
| M7 | the new search as frozen |
| **M7X** | M7 without two parts that did not help. **The recommended method** |

M7 computes, for each arm motion, how much room it leaves at every cell. It then picks objects, order and cells from these numbers. The hand's part of a motion needs no arm posture and no height, so it bounds the number of objects in the way from below. Motions with a bound above the current number are not computed.

140 new scenes entered, none filtered by outcome:

| Track | Scenes | Pairs | Relocations allowed |
|---|---|---|---|
| `main` | 40 from the original generator, 60 random | 321 | 3 |
| `deep` | 40 crowded (9 to 12 other objects), 8 of the generator's class "none" | 144 | 5 |
| `low` | `main` below 0.47 m | 178 | 3 |
| `ceiling` | `main` with the planner's arm ceiling, one height each | 100 | 3 |

No invalid start and no crash. `deep` is another task than `main`: its extra moves are never counted as an improvement over a three-move planner.

## 3. Planned tests: M7 against M6F

| | Pairs | M7 (s) | M6F (s) | Ratio [97.5%] | Solved | Result |
|---|---|---|---|---|---|---|
| `main` | 321 | 12.5 | 13.8 | **0.91 [0.83, 0.96]** | 295 / 295 | faster; the 0.80 mark is missed |
| `deep` | 144 | 27.2 | 44.1 | **0.62 [0.48, 0.75]** | 121 / 97 | faster and useful |
| `ceiling` (secondary) | 100 | 19.6 | 22.2 | 0.89 [0.78, 0.97] (95%) | 86 / 86 | lower time; coverage limit exactly −3 points, so no speed claim |

- The expectations written down before the run were 0.9 and 0.6 to 0.7.
- Against M6, the v2 planner, M7 needs 0.75 [0.64, 0.83] of the time on `main`.

![Pairs solved against CPU time](height_planning_v3/figures/solved_against_cpu.png)

## 4. The fair comparison: M7X against M6G (*post hoc*)

**Why.** The ablation on 60 pairs of `deep` showed that parts of M7 do not help:

| M7 against M7 without … | Time ratio | |
|---|---|---|
| ranking of cells (M7R) | 1.01 [0.96, 1.07] | no gain |
| lessons from failed moves (M7L) | 0.98 [0.88, 1.04] | no gain |
| free-move reasoning (M7E) | 1.07 [1.00, 1.15] | it costs time |
| lessons and free moves (M7X) | 1.05 [0.95, 1.15] | no gain |

The protocol had said that M7X is then the method to recommend. Work counts then showed that the baseline spends much of its time on the same useless free-move checks. M6G drops them.

| | Pairs | M7X (s) | M6G (s) | Ratio [97.5%] | Solved | Points |
|---|---|---|---|---|---|---|
| `main` | 311 | 11.3 | 12.5 | **0.91 [0.84, 0.95]** | 287 / 287 | 0 |
| `deep` | 138 | 26.9 | 36.2 | **0.74 [0.59, 0.89]** | 116 / 106 | +7.2 [1.5, 13.6] |

Both runs stopped at their CPU caps, 10 and 6 pairs short. The order of pairs was a hash, so the missing ones are not a choice.

**At short budgets** the gain is clearer: share of pairs solved, M7X minus M6G, in points.

| Budget (s) | 5 | 10 | 15 | 23.43 | 46.86 | 93.72 |
|---|---|---|---|---|---|---|
| `main` | +14.5 [9.2, 20.0] | +6.1 [2.3, 10.2] | +1.3 | +0.3 [−0.7, 1.4] | 0 | 0 |
| `deep` | +7.2 [1.5, 13.9] | +16.7 [10.1, 23.3] | +13.8 | +13.8 [5.7, 22.7] | +10.1 | +7.2 [2.2, 12.8] |

**The gain grows with the number of moves.** With up to two relocations it is small. With four or five the baseline needs 1.9 to 2.5 times as long.

![Time by number of relocations](height_planning_v3/figures/by_difficulty.png)

**By height** the order of the two methods is the same in every band, on both tracks.

![Main track by height](height_planning_v3/figures/by_height_main.png)
![Deep track by height](height_planning_v3/figures/by_height_deep.png)

**Quality of the plans**, pairs that both solve:

| | Relocations | Execution time | Fewer / more moves |
|---|---|---|---|
| `main`, 287 pairs | 0.985 [0.969, 0.997] | 0.92 [0.90, 0.94] | 5 / 0 |
| `deep`, 104 pairs | 0.97 [0.94, 1.00] | 0.93 [0.90, 0.95] | 10 / 2 |

For 43 of its 287 plans on `main` M7X also proves that no plan at any height can have fewer moves.

**Work per solve**, every tenth pair ([table](height_planning_v3/tables/work_counts.csv); M6F here, M6G was not counted):

| | IK rows | Shelf checks | Object checks | Moves planned | Executions |
|---|---|---|---|---|---|
| `main` M6F / M7X | 23,300 / 25,700 | 21,500 / 14,500 | 30,100 / 17,200 | 17 / 18 | 5.5 / 6.0 |
| `deep` M6F / M7X | 14,300 / 44,200 | 88,500 / 59,600 | 140,100 / 24,000 | 9 / 16 | 3.7 / 5.3 |

The new search does **not** save IK. It saves repeated questions and collision checks. There is no preprocessing. Peak memory is about 0.55 GB against 0.6 GB.

**Targets set in advance**, against the strongest baseline:

| Target | `main` | `deep` |
|---|---|---|
| +5 points at equal CPU time | up to 10 s only | yes, at every budget |
| 20% less time at similar coverage | no (9%) | yes (26%) |
| 10% fewer relocations | no (1.5%) | no (3%) |

## 5. Does the true height matter beyond reach? (planned)

178 pairs below 0.47 m, one planner, four kinds of knowledge:

| Guidance knows | at 0.55 m | at the true height |
|---|---|---|
| Reach only | A: 150 solved, 30.0 s | B: 152 solved, 30.1 s |
| Reach and arm-object contact | C: 148 solved, 29.8 s | **D: 161 solved, 23.0 s** |

![Guidance study](height_planning_v3/figures/guidance_study.png)

| Effect | Solved, 23.43 s | Solved, 93.72 s | Time (s) |
|---|---|---|---|
| True height, reach only (B − A) | −1.1 [−6.6, 4.4] | +1.1 [−2.8, 5.5] | +0.1 [−2.9, 3.1] |
| True height, with contact (D − C) | +9.0 [3.4, 14.8] | +7.3 [2.9, 12.4] | −6.8 [−10.5, −3.5] |
| **Interaction** | **+10.1 [2.8, 18.0]** | **+6.2 [1.1, 11.6]** | **−6.9 [−11.3, −3.0]** |
| Contact at the true height (D − B) | +12.9 [6.4, 19.8] | +5.1 [1.1, 9.8] | −7.1 [−10.8, −3.6] |

- **This confirms v2's explanation on new scenes.** Wrong contact knowledge is worth nothing: C is no better than A.
- **It is not more computation.** All four have the same budget and executor.
- **It costs time first.** At 5 s the guide with contact solves fewer pairs than reach alone (−3.4 points), at 10 s about as many.
- **The evidence is moderate.** Over scenes, the sign test of the interaction at full budget gives p = 0.049, and six budgets were looked at.
- A and B also skip the free-move check. The interaction cancels this; D − B does not.

## 6. Why: height switches postures

![Obstruction at three heights](height_planning_v3/figures/obstruction.png)

*One old scene. The same transfer has 3, 4 and 5 objects in the way. The posture used at 0.2 m would hit the shelf board further up, so the arm has to come from another side.*

24 old scenes, one height per cm from 0.15 to 0.68 m, all found postures followed continuously:

- The smallest number of objects in the way changed 20 times. **19 of the 20 changes came from a posture that began or ceased to work**, one from a posture that came nearer to an object.
- Along one posture, the room left for an object changes by a median of 0.004 mm per cm of height (99%: below 3 mm).
- 15 of the 18 increases were due to the shelf board. In 22 of 24 scenes the number never fell on the way up.
- A posture works over a median range of 19 cm.

![Mechanism](height_planning_v3/figures/mechanism.png)

I had expected smooth change with critical heights, and dropped that model. The new one: postures with fixed sets of blocking objects, switched on and off by height. It describes found postures. A missing posture is not a proof.

**Of the mounting parts** ([study](HP3_mounting.md)), only shelf height and the planner's arm ceiling change which objects must move. Front step and cabinet never did in 84 cases.

## 7. What is still unsolved, and why

**The 39 pairs that M6 missed in v2:**

| What they needed | Pairs |
|---|---|
| Another set of objects (M6 never tried the one that works) | 2 |
| Another order of a set that M6 did try | 2 |
| Four or five relocations | 30 |
| No plan found by anyone; for one of them three moves are proved too few | 5 |

I found no case where only a longer motion search was missing, but did not test this separately.

**The 26 misses of `main`.** For 21 no set of up to three objects that frees the target was ever found; for 5 a set was found but no order with cells. 18 of the 26 are also in `deep`: 14 are solved there with four or five moves.

**The misses of `deep`.** Here 20 of M7's 23 misses have a set but no complete sequence. In crowded shelves the bottleneck is where to put things. Moving an object twice is not allowed in this grammar and was not tested.

**Where M7 loses.** It was slower than M6F on 59 pairs of `main` and missed one pair of `deep` that M6F solves with two moves. I traced four such cases. In three, a needed move of an *obstructing* object exists only in a slow posture near a joint limit, and M7 asks for those too late. This can be repaired. I did not, because the scenes were open.

**Solved by M7 in 8.6 s, missed by M6F** (4 relocations, h = 0.251 m, replayed without contact):

![Example solved](height_planning_v3/figures/example_solved_by_m7.png)

**Missed by M7, solved by M6F** (2 relocations, h = 0.429 m):

![Example missed](height_planning_v3/figures/example_missed_by_m7.png)

## 8. Limits

- **One simulated robot and shelf, assumed mount, no hardware.** The rig is not measured yet.
- **The fair comparison and M7X on the full tracks came after the scenes were open.** M7X was chosen by a rule written before the run, M6G was not. It works against my method, but another reader may find a still stronger baseline.
- **The largest gains are on scenes made to be crowded.** On ordinary scenes 9% is little.
- **The column rule.** In this benchmark the arm may not pass over an object. Without it, one number per cell is not enough.
- **No run against REAP**, the closest published method. A complete table of straight motions in its style took 11 to 43 s per scene and height (12 old scenes), against about 5 s for a whole solve with M7. It could be reused for many queries at one height, and I did not build the planner on top.
- **Time ratios depend on the cap**, and on this implementation.
- **One seed** per pair. M7X ran twice on almost all pairs, and solved the same pairs both times.
- **Offline witnesses** cover 136 pairs of `main`; that run hit its cap. All planners solve all 136.
- **Move counts are best found**, apart from the proved ones.

## 9. Assessment

| Option | Verdict |
|---|---|
| A: methods paper | **Not yet.** The parts are known ([literature](HP3_literature.md)): stored collision sets (REAP), minimal blocking sets (Hauser), lazy checks. The gain over a strong baseline is clear only for four or five moves |
| **B: experimental study of planning under changed geometry** | **The best fit.** A prospectively confirmed interaction and a mechanism that explains it. I found no earlier systematic study of shelf height |
| C: engineering extension of RIMOR | Too modest: the finding is not about RIMOR's code |
| D: more research first | **Yes, before submitting B** |

**The claim a sceptical reviewer would attack first:** that the search, not the software, makes the planner faster. My own first baseline was too weak, which shows how easily this goes wrong.

**What would change the assessment**, in this order:

1. The measured mount, and a repeat of section 5 on it. If the board edge or the space for the elbow differs, the switch heights move.
2. A second robot or shelf, to see whether the switch is general.
3. For A: scenes from someone else's benchmark with four or more moves, a REAP-style planner as a baseline, and objects that the arm may pass over.

## 10. Cost and reproduction

About 45 of 48 CPU-hours: lead 41.6 (14 of them development), ablation 2.8, mounting 0.9. At most six single-thread workers. No learned model, no hardware, nothing pushed.

```bash
python -m vheight.hp.generate ...                                   # new scenes, see the protocol, section 3
python -m vheight.hp.freeze3 --build DIR --frozen DIR
python -m vheight.hp.runner run --scenes FROZEN/main --roots FROZEN/roots --witness W --mount floor_cabinet \
    --blind --ceiling-relaxed --methods M6 M6F M7 --cores 4,5,6,7,8,9 --cpu-cap-h 8 --out OUT
#   deep: --scenes FROZEN/deep --max-moves 5 --methods M6F M7 (or M6G M7X)
#   low:  --scenes FROZEN/low --methods M3H M4H M3 M4      ceiling: without --ceiling-relaxed
python -m vheight.hp.metrics3 main --scenes FROZEN/main --rows OUT/rows.jsonl --methods M6 M6F M7 --out TABLES
python -m vheight.hp.metrics3 factorial --scenes FROZEN/low --rows OUT/rows.jsonl --out TABLES
python -m vheight.hp.figures3 results --main T/main --deep T/deep --low T/low --ceiling T/ceiling \
    --fair-main T/fair_main --fair-deep T/fair_deep --out FIGURES
python -m unittest discover -s tests -p 'test_hp_*.py'              # simulation host; 162 tests at the freeze
```

Raw rows, scenes and traces are private and stay on the simulation host.
