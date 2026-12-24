# Planning a rearrangement at a given shelf height: results

**Protocol:** [`rimor-hp-v1`](../protocols/height_planning_v1.md), frozen at `f526702` before any method ran on the evaluation set. **Date:** 2026-12-24. **Lead:** Claude Opus 5.6, high effort.
Tables: [height_planning_v1/tables](height_planning_v1/tables). Brackets are 95% intervals from resampling scenes. "Points" are percentage points. Corrected once after an [independent review](HP_R_review.md).

## 1. Verdict

**Using the given shelf height when choosing the sequence helps at low shelves, on these scenes and at this budget. At 0.47 m and above there is almost no gain. The likely reason: the arm cannot make many of the moves chosen at 0.55 m when the shelf is low, whatever the other objects do.**

- **All 180 scene-height pairs, 93.72 CPU s each:** 147 solved when planned at the given height, 131 when planned at 0.55 m, 101 with the six-plan bank, 86 with the original RIMOR sequence.
- **Primary comparison (120 pairs with a known plan): borderline.** Given height against 0.55 m, 117 to 111, +5.0 points [0.8, 10.4]. This meets the rule and the 5-point target set in advance, but only just. It rests on eight pairs (7 won, 1 lost), and other standard tests do not exclude zero.
- **The firmer evidence is secondary:** on all pairs +8.9 points [4.4, 13.3], 17 won and 1 lost. Below 0.47 m it is 15 won and 1 lost; at 0.47 m and above 2 won and none lost, out of 100 pairs.
- **It depends on the scenes.** The low-shelf wins come mostly from random scenes and hard three-move scenes. For new scenes from the original generator there is no clear gain, even at low shelves (3 won, 1 lost).
- **A broader search gives most of the improvement over the old plans.** Searching at 0.55 m already solves 30 more pairs than the bank; the given height adds 16.
- **Not settled:** whether a cheap reach check at the given height would do as well as planning there. That is the next test (section 7).

## 2. The problem and the test set

**Input:** a scene, a target with a goal cell in the shelf, and the height of the shelf floor in metres (nominal 0.55). **Output:** the best plan found at exactly that height. Best means a contact-free continuous run from the real start, then fewest objects moved, then shortest execution time.

**What counts as solved.** All moves run in one simulation without reset, from the first move to release and retreat of the target. The contact check covers the whole run. The plan is then replayed from scratch and must give the same result. The replay time is charged.

**Heights.** Usable range 0.305 to 0.680 m, measured with a single object in an empty shelf before any method was run ([calibration](HP_A_calibration.md)). The upper end is sharp, the lower end is soft. Below 0.47 m the front step of the shelf sinks into the floor, because the whole shelf is translated.

**Scenes.** 60 scenes, each at three random heights (one in each third of the range): 180 pairs, all with a valid start.

| Group | Scenes | Pairs | Filter |
|---|---|---|---|
| `upstream` | 28 | 84 | new scenes from the original generator, which checks solvability at 0.55 m |
| `random` | 24 | 72 | new scenes with 3–8 other objects in random cells, no check of any kind |
| `heldout_k3` | 8 | 24 | existing three-move scenes, never used in development, but not new |

Two of the scenes contain only the target, so nothing can be rearranged there.

**Pairs with a known plan.** 120 of 180 pairs (47 of 60 scenes).

| Source | Pairs with a plan |
|---|---|
| Construction plan of the scene, replayed at the height | 95 |
| Unguided random search, 120 CPU s | 7 more |
| Original sequence or six-plan bank | 18 more |
| **Primary set** | **120** |
| Only the two new searches found a plan (not in the primary set) | 30 |
| No plan from anyone: unknown, not infeasible | 30 |

By height third the primary set has 34, 43 and 43 pairs. Of the 47 scenes, 32 have a known plan at all three heights and 9 at two. The unguided source reached its 2-hour cap after 65 of 67 jobs, so two pairs never got that attempt.

**The known-plan set misses solvable pairs.** We ran the given-height search again, with another seed and 300 CPU s, on 8 randomly drawn pairs without a known plan. It found a plan in 6. It had already solved those 6 in the main run, so this is not independent evidence. We always show all 180 pairs too.

## 3. The methods

All methods hand sequences ("move object A to cell x, then …") to the same motion planner, which works at the true height. They differ only in which sequences they propose and in what order.

| Method | Which sequences |
|---|---|
| Original sequence | the RIMOR V3.4 plan, retried with new seeds |
| Six-plan bank | the six plans of the earlier study in turn, retried with new seeds |
| Planned at 0.55 m | search over small sets of objects, checked in a simulated shelf at 0.55 m |
| **Planned at given height** | the same search, checked in a shelf at the given height |

The search asks, for sets of up to three objects, whether the target can be moved once they are gone. For each set that works it looks for an order and for free cells. At least every fifth sequence is random, so that a wrong guess cannot hide a solution. More are random when the search has nothing to propose: in the evaluation 62% of the sequences at 0.55 m and 81% at the given height. They were cheap and gave the first plan in only 2 and 1 pairs. Each part of this is known from earlier work ([method challenge](HP1_method_challenge.md)), so we claim no new method. Finer rankings of objects and cells did not help in development and are off.

**Pilot (development scenes).** The two searches tied: 34 and 33 of 36 pairs, then 21 and 23 of 24, given height first. Before the evaluation we wrote down that we expected a tie.

## 4. Results

720 of 720 solves finished, with no crash, no time-out and no plan rejected on replay. A second program recounted all 4,034 numbers from the raw rows with no difference. It uses the same random seed for the intervals, so it does not test how stable they are. The reviewer recomputed the counts and most intervals separately.

![Pairs solved by shelf height](height_planning_v1/figures/recovery_by_height.png)

| Solved within 93.72 CPU s | Known plan (120) | All pairs (180) | Low third (60) | Middle (60) | High (60) |
|---|---|---|---|---|---|
| Original sequence | 86 | 86 (48%) | 22 | 32 | 32 |
| Six-plan bank | 101 | 101 (56%) | 26 | 38 | 37 |
| Planned at 0.55 m | 111 | 131 (73%) | 36 | 45 | 50 |
| **Planned at given height** | **117** | **147 (82%)** | 47 | 49 | 51 |

| Planned at given height against | Known plan: difference, wins : losses | All pairs: difference, wins : losses |
|---|---|---|
| **Planned at 0.55 m (primary)** | **+5.0 [0.8, 10.4], 7 : 1** | +8.9 [4.4, 13.3], 17 : 1 |
| Six-plan bank | +13.3 [5.2, 22.4], 18 : 2 | +25.6 [16.1, 35.0], 48 : 2 |
| Original sequence | +25.8 [14.2, 38.5], 33 : 2 | +33.9 [22.8, 45.0], 63 : 2 |

**Primary result.** The rule fixed in advance was: interval above 0 and estimate at least 5 points means a practical gain. That is met, but only just.

- The estimate is exactly 5.0 and rests on eight pairs.
- The lower limit moves with the random seed: in 97 of 300 other seeds it is 0.0. With a million resamples it is 0.8.
- Other tests do not exclude zero: a cluster-robust interval gives [−0.2, 10.2], a sign-flip test over scenes p = 0.11, a sign test p = 0.125.
- If known plans come from the offline sources only, the difference is +2.9 [−1.1, 8.4] on 102 pairs.

All other comparisons are secondary. They are not corrected for the number of comparisons, so read them as descriptive.

**Is a broader search alone enough?** Mostly. Against the six-plan bank, the search at 0.55 m gains 16.7 points [7.2, 26.7] on all pairs (38 : 8) and 8.3 [−1.6, 19.0] with a known plan (18 : 8).

**Where the gain is.** At low shelves.

| Shelf height | Pairs | Planned at 0.55 m | Planned at given height | Wins : losses |
|---|---|---|---|---|
| below 0.47 m | 80 | 46 | 60 | 15 : 1 |
| 0.47 m and above | 100 | 85 | 87 | 2 : 0 |

On pairs with a known plan the low-shelf gain is weaker: +13.0 [2.0, 26.0], 7 : 1, sign test p = 0.125. On all pairs the difference grows by 10.6 points per 0.1 m away from 0.55 m [3.3, 18.5].

By group, all pairs: `random` +12.5 (9 : 0), `heldout_k3` +20.8 (5 : 0), `upstream` +2.4 [−2.4, 8.3] (3 : 1). Below 0.47 m: 7 : 0, 5 : 0 and 3 : 1.

**Why: most likely what the arm can reach without hitting the shelf.** In the low third we looked at the guided sequences (random ones left out).

| Low third, guided sequences | Planned at 0.55 m | Planned at given height |
|---|---|---|
| First sequence of a pair could be executed | 13 of 52 (25%) | 23 of 50 (46%) |
| All sequences | 39 of 482 (8%) | 59 of 132 (45%) |
| Failed sequences stopped only by reach, the shelf or a joint jump, with no other object named | 300 of 443 | 2 of 73 |

The first row is the fair one. In the second, a single scene with no other objects gives 112 of the 482 attempts. The last row says that most sequences chosen at 0.55 m fail at a low shelf for reasons that have nothing to do with the other objects.

In 13 of the 17 pairs that only the given-height search solved, the 0.55 m search had tried the same set of objects, with other cells or another order.

**Fewer objects moved.** Where both methods solve a pair:

| Planned at given height against | Pairs both solve | Fewer moves | Same | More |
|---|---|---|---|---|
| Planned at 0.55 m | 130 | 11 | 118 | 1 |
| Six-plan bank | 99 | 22 | 75 | 2 |
| Original sequence | 84 | 23 | 61 | 0 |

Median execution time is the same in all three comparisons. Move counts are the best found, not proven minimal.

| Solved with at most … moves, all pairs | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| Original sequence | 33 | 44 | 68 | 86 |
| Six-plan bank | 37 | 57 | 78 | 101 |
| Planned at 0.55 m | 40 | 75 | 109 | 131 |
| Planned at given height | 41 | 79 | 124 | 147 |

**Speed.** On pairs both solve, the search gives its first plan 1.4 s later than the original sequence (median) and 0.3 s earlier than the 0.55 m search. On all pairs both searches lead from about 15 CPU s. With a known plan the given-height search leads from about 20 s and the 0.55 m search from about 25 s.

| Given height against 0.55 m, solved by | All pairs (180) | Known plan (120) |
|---|---|---|
| 23.43 CPU s | 115 to 104 | 96 to 93 |
| 46.86 CPU s | 138 to 119 | 113 to 105 |
| 93.72 CPU s | 147 to 131 | 117 to 111 |

Leaving out the time spent on guidance does not change the difference at the full budget.

![Pairs solved against CPU time](height_planning_v1/figures/solved_against_cpu.png)

**What the rescued pairs needed.** Of 63 pairs the original sequence missed, none was solved by the original sequence with a new motion. That is partly by design: the original sequence had already been retried for the full budget.

![What changed in rescued pairs](height_planning_v1/figures/rescues.png)

**Where failures end.** All 33 misses of the given-height search end at the target itself: approach 18, planning the carry route 7, carry 5, other 3. The original sequence fails at a relocation in 52 of 94 misses.

## 5. Two checks added after seeing the results

Written into the protocol before they ran, but chosen because the gain was in the low third. They do not change the primary result.

**Second seed.** All 60 pairs of the low third, same scenes, new planner randomness.

| Solved of 60 | First seed | Second seed | Both |
|---|---|---|---|
| Planned at 0.55 m | 36 | 34 | 30 |
| Planned at given height | 47 | 47 | 47 |
| Difference | +18.3 [8.3, 30.0], 12 : 1 | +21.7 [11.7, 31.7], 13 : 0 | |

The gain at low shelves is not luck of one planner seed. Both seeds use the same scenes, so this is not a new sample.

**Longer budget.** The 0.55 m search got 300 CPU s, 3.2 times the normal budget, on the 12 low-third pairs that only the given-height search had solved. It then solved 6, after 96 to 240 s. The given-height search had needed 14 to 85 s for the 12. So for half of these pairs the gain is speed. The other half stayed unsolved, which does not show that the 0.55 m search could never solve them. These pairs were picked because the 0.55 m search failed on them, so some recovery is expected.

## 6. Sensitivity: the arm ceiling rule

The earlier study found that a rule of the benchmark planner, which keeps the arm below a height above the objects, causes most of the low-shelf loss. We kept the rule and repeated 24 development pairs without it.

| Solved of 24 | With the rule | Without |
|---|---|---|
| Original sequence | 15 | 17 |
| Planned at 0.55 m | 23 | 23 |
| Planned at given height | 21 | 23 |

On these pairs the given height brings no gain either way. The evaluation gain was not tested without the rule.

## 7. Strongest reasons this could be wrong

1. **The finding may be about reach, not about planning at the height.** Most low-shelf failures of the 0.55 m search involve no other object. **Next test:** the same 0.55 m search, plus a check at the given height that each proposed move can be reached with all other objects removed. If that closes the gap, checking reach at the real height is enough. If not, planning around the objects at the real height matters. Filtering afterwards would not settle it: in the 12 low-third pairs won, the failed reach attempts took only 193 of 1,125 CPU s.
2. **The primary result is borderline** (section 4). The set also favours plans that work at 0.55 m, which should shrink the difference, but we cannot say by how much.
3. **The gain is at heights where the shelf is odd.** Below 0.47 m the front step sinks into the floor. The arm therefore has more room there than at a real shelf with that step.
4. **It may depend on the arm ceiling rule**, which hurts low shelves most. Without it the two searches tied on 24 development pairs, but the given height brought no gain there with the rule either.
5. **Development did not predict the result.** Two development samples showed a tie. Those scenes were mostly from the original generator, where the evaluation gain is also small (+2.4). The gain comes mainly from the two other groups, and how common such scenes are in practice is our choice, not a measurement.
6. **The original sequence and the bank were not made for every group.** RIMOR was built for scenes like `upstream`. There, the given-height search beats the original sequence by 13.1 points [4.8, 23.8], not 33.9.

This is one robot, one shelf type and one simulator, with a fixed base. Nothing was run on hardware.

## 8. How this fits the earlier study

The earlier study found no useful gain from choosing among six fixed plans by height. That still stands. The six plans were made at 0.55 m, and at low shelves the plan that works is often not among them: none of the 48 plans that beat the bank here was in the bank. The gain comes from searching for the sequence at the given height, not from choosing between old ones.

## 9. Commands

`env.sh` sets the simulator paths; `$PY` is the Python of the simulator host.

```bash
# one query: scene file and height in metres
$PY -B -m vheight.hp.cli --scene scene.json --height 0.475 --trace out.json
$PY -B -m vheight.hp.cli --scene scene.json --height 0.475 --replay out.json

# tests
$PY -B -m unittest discover -s tests -p "test_hp_*.py"

# full evaluation; the same line resumes a stopped run
$PY -B -m vheight.hp.runner run --scenes $SCENES --roots $ROOTS --witness $OUT/witness \
    --cores 4,5,6,7 --blind --out $OUT/methods --cpu-cap-h 10
```

Witness, audit, table, recount, figure and film commands: [HP_C_runner.md](HP_C_runner.md).

## 10. Compute

- **Used:** 22.9 of 24 CPU-hours for everything, including development. The evaluation's 720 solves took 8.8. At most four single-thread processes ran at once, about seven hours elapsed.
- **To settle the primary comparison** (80% chance to detect a true 5-point gain, using the spread seen here): about 340 pairs from 113 scenes, roughly 22 CPU-hours with all four methods and new known plans. This is a rough estimate.
- **Replays:** two films of one `heldout_k3` scene, kept private. The reviewer replayed eight more plans, also without deviation or contact. At 0.338 m only the given-height search found a plan (three moves); at 0.477 m the original sequence works, moving other objects. Both were executed again from the stored paths with no deviation and no contact.
