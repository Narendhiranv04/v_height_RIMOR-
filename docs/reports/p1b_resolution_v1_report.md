# `p1b-resolution-v1`: how accurately does the search have to know the height?

Project 1B, 2027-01-02. Lead: Claude Opus 5.6. [Protocol](../protocols/p1b_resolution_v1.md), committed before the first run and pushed 33 s after its start, two amendments after the result. **Draft: corrections after the independent review are under way, check 3 of the protocol is still running.** 256 new layouts, one height each, simulation only.

**Answer: better than five levels give it.** With the nearest of five heights the search is wrong by 3.3 cm on average and 6.6 cm at most. It then ends with a worse plan or none in 32 of 256 scenes and with a better one in 5. By the frozen rule this is **too coarse**. Nine levels (1.9 cm on average) are **undecided**. Every plan is executed and checked at the exact height in all conditions, so this is about *choosing* what to move. It is not a tolerance for a badly measured robot.

| Against the exact height, 93.72 CPU s | Mean error | Worse : better, of | Net loss, points [95%] | Solved, exact : coarse | Solved loss |
|---|---|---|---|---|---|
| **5 levels, all scenes (primary)** | 3.3 cm | 32 : 5 of 256 | **+10.5 [6.3, 15.4]**, one-sided at least 7.0 | 241 : 234 | +2.7 [0.0, 6.0] |
| 9 levels | 1.9 cm | 5 : 3 of 128 | +1.6 [−3.3, 6.8] | 123 : 123 | 0 [−2.9, 2.9] |
| 5 levels, same scenes | 3.5 cm | 13 : 2 of 128 | +8.6 [3.1, 15.3] | 123 : 120 | +2.3 [−0.6, 6.7] |
| 3 levels | 5.8 cm | 17 : 3 of 128 | +10.9 [4.6, 18.3] | 123 : 116 | +5.5 [1.1, 11.2] |
| 0.55 m for every shelf | 16.2 cm | 35 : 2 of 128 | +25.8 [18.0, 34.4] | 123 : 105 | +14.1 [9.1, 21.1] |

![What a coarser height costs](p1b_resolution_v1/figures/quality.png)

- **What decides.** "Too coarse" needs a lower one-sided limit above 5 points. It is 7.0. With the conservative limits that are reported beside it, it would be 4.2, and the answer would be "a loss, size open". The solved loss alone decides nothing.
- **How it is lost.** 10 scenes lose their plan, 22 get a longer one. In the other direction 3 and 2. The exact search saves at least two relocations or the whole plan in 17 scenes, five levels in 4.
- **Nine levels are not shown to be enough.** Their one-sided limit is 5.8 points, above the margin. And this was not the planned test.

## It is not luck of the sampling

*Added after the result, reading written down first (amendment 1).* All 37 scenes that had differed were run again with the other seed. Of the 32 that five levels had lost, it **loses 24 again**, 7 are equal, 1 turns round (sign test p < 0.0001). If only the draw had decided, both sides would win alike. So the loss belongs to the scene. This is no new estimate of its size, because these scenes were chosen by their result.

## Where the shelf is counts as much as the centimetres

![Errors](p1b_resolution_v1/figures/errors.png)

- **High shelves lose most:** 15 : 0 of 64, although the error there is at most 5 cm. The nearest level is always 0.68 m, so the search always believes in too high a shelf.
- **This band weighs a lot.** It is 5 of 53 cm and a quarter of the scenes. Without it the loss is +6.3 [1.6, 11.5]: still a loss, but no longer "too coarse". If every centimetre of height counts the same: +8.0 [3.8, 12.6]. *Without any one band the loss stays above 0.*
- **No tolerance in centimetres.** Errors of ± 8 cm in 36 scenes between 0.23 and 0.60 m: 3 : 0 too low, 2 : 2 too high ([table](p1b_resolution_v1/tables/offset.csv)). Errors of 2.5 cm lose plans higher up. The theory says so (sets change in steps, [proposition 5](../p1b/THEORY.md)).
- **Correction of the last study.** "Nothing is lost within 8 cm of 0.55 m" was 1 : 1 of 42. Here five levels lose 5 : 0 of 64 in the same band.

## Too careful and too bold

*Too careful*: the search believes that more objects have to leave than is true. *Too bold*: fewer.

![Both errors](p1b_resolution_v1/figures/both_errors.png)

| Net loss against the exact height | Too careful | Too bold | Difference D, points [95%], p |
|---|---|---|---|
| Triples: 18 scenes, both at one real height, two seeds | 30 of 36 runs lost | 13 of 36 | **+47 [25, 69]**, 0.003 |
| Crossed: 20 scenes, sign of the height error swapped | 17 of 20 | 4 of 20 | **+65 [45, 85]**, 0.0004 |

Errors of 13 to 40 cm, chosen so that the sets differ. None of the 112 pairs of runs was won by the wrong picture.

- **The direction counts, not the sign.** Too careful costs more when it means "too high" and when it means "too low". That was the condition of the protocol.
- **Most of this is built in.** In 43 of the 47 lost runs of the careful side the exact plan is shorter than the smallest set that the search believes in. It *cannot* propose it ([proposition 16](../p1b/THEORY.md)). Where nothing was forced, careful loses 4 of 13 and bold 17 of 56. **So beyond the forced part no asymmetry is seen.** New are only the sizes.
- **Too bold is not free.** It loses 36% and 20% of the runs. Refusals cost the time: median 12.5 refused proposals against 0.
- **A prediction that failed.** Too bold was expected to end *without a plan* more often than too careful. In the triples it is 15 against 14 of 36 runs (exact: 4). Too careful hides plans altogether: in many of these runs not one proposal was refused.
- **Undecided:** whether time repairs the bold errors better than the careful ones (+19 [3, 39], p = 0.12, and +35 [0, 75], p = 0.14).
- **Chance:** the exact search gives the same number with both seeds in 18 of 18 scenes. In the 37 scenes that had differed in the panel, chosen for that, it is 27 of 37.

**The same shelf, rounded up and rounded down** (amendment 1, 64 high shelves, same size of error, 0 to 5 cm):

| | Worse : better | Longer plans | No plan, exact has one | Refused proposals, mean |
|---|---|---|---|---|
| assumed too high | 15 : 0 | **11** | 4 | 1.0 |
| assumed too low | 8 : 0 | **0** | **8** | 9.6 |
| exact | | | | 1.8 |

Which one loses *more* is undecided: +11 points [−2, 23], p = 0.14. But the *kind* of loss is as the theory says: too high gives longer plans, too low gives none in time. (The split by kind was not in the written reading, the band was picked for its large loss.)

## The smallest set does not explain most of it

With five levels, 227 of 256 scenes keep a smallest set in common. Still 20 of the 32 losses are among them: +7.0 points [3.1, 11.7]. Of these 20, 12 repeat with the other seed. Where the sets differ, all 12 repeat. So the sets mark the surest cases, but a height error also closes ways around, grasps and free cells that the set does not show. **A summary by blocking sets is not enough to decide which error is harmless.**

![It fits](p1b_resolution_v1/figures/supports.png)
![It does not fit](p1b_resolution_v1/figures/against.png)

Without any planner: two heights have no smallest set in common in 11% of the scenes (real height and nearest of five), 26% at 13 cm, 41% at 27 cm, 61% at 53 cm ([table](p1b_resolution_v1/tables/sets_by_distance.csv), quick look, one round).

## What does rounding save? Nothing

![Time](p1b_resolution_v1/figures/over_time.png)

- **Time to the first plan** is *longer* with five levels: × 1.12 [1.03, 1.22]. Whole runs use the same time by design (89 CPU s). Robot time where both solve: 74.2 against 71.9 s.
- **Nothing can be reused.** On 8 opened layouts at the same assumed height, none of 18,153 motions, 17,624 clearance maps and 3,072 grasps is shared, because every object has its own size. So no cache was built. With equal objects this could be different, and then an exact fixed shelf could reuse as much.
- The loss is there from 20 s on and does not shrink: +7.4, +9.0, +8.2, +10.5 points at 20, 40, 60, 93.72 s.

**Consequence.** Give the search the exact height. It costs nothing here, and checking the finished plan in the exact geometry does not repair a coarse search.

## What limits this

- One arm, one shelf, one generator, one planner. All geometry except the height is exact.
- "Too coarse" depends on the mix of heights and on where the five levels lie. Other five levels could do better on high shelves.
- 5 points is a margin that we chose. 1 in 8 scenes gets a worse result, where both solve, the mean plan is 0.13 relocations longer.
- The matched cases are chosen because their sets differ. They show *what* an error does, not how often. In the crossed cases the careful side has the easier real height.
- A scene without a plan is unknown, not infeasible. If plans that were verified after the deadline counted too, the result would be 31 : 5.
- No hardware. The [protocol for the robot](../protocols/p1b_hardware_v1.md) is written, with every measurement blank.

## Cost and reproduction

| CPU h | |
|---|---|
| Pilot, looks and tests before the freeze, generation | 1.7 |
| Panel, 772 runs | 19.0 |
| Looks at the sets | 2.9 |
| Triples 108, crossed 80, ± 8 cm 72 runs | 6.6 |
| Amendment 1: 74 + 64 runs | 3.5 |
| Review, replays, suites | open |
| **Sum, of 40** | **open** |

1,170 runs, no crash, no invalid one. In every run the heights were as asked and nothing was shared between search and executor ([audit](p1b_resolution_v1/tables/audit.csv)).

```
python -m vheight.p1b.resolution freeze | scan | panel | confirm | cases       # input, job lists, looks
python -m vheight.p1b.grammar run --jobs JOBS --mount floor_cabinet --blind --ceiling-relaxed --max-moves 8 --budget 93.72 ...
python -m vheight.p1b.resolution_result --frozen DIR --panel ROWS ... --out TABLES
python -m vheight.p1b.resolution_after tables --frozen DIR --panel ROWS --again ROWS --mirror ROWS --scan FILES --out TABLES
python -m vheight.p1b.resolution_figures --tables TABLES --out FIGURES
```

Every command continues where it stopped if it is given again. Runs used the package with the SHA-256 in the protocol, also those of the amendment. Raw rows, scene names and traces stay private.
