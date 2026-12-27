# Is a library of precomputed motions worth building? No

**Project 1B.** Protocol [`p1b-table-v1`](../protocols/p1b_table_v1.md), frozen before the runs. 2026-12-27. Lead: Claude Opus 5.6. Tables: [tables](p1b_table_v1/tables). Independent review: REVIEW_PLACEHOLDER

Opened crowded scenes, one new seed. Exploratory, except for the decision that the protocol fixed. A pair without a plan is unknown, not infeasible.

## 1. Decision

**The library of motions is stopped.** Even if a complete table of motions for the given height costs nothing, it solves **1 more** of the 52 failed crowded pairs than a new seed of the ordinary planner does. The rule asked for 13. It loses none of the 52 matched pairs (2 were allowed).

No run was open at the end on the clock of the rule, so the result does not depend on how long the runs were allowed to take.

| Solved within 93.7 s | 52 failed pairs | 52 matched pairs |
|---|---|---|
| S: M7S, new seed | 1 | 52 |
| X: batched, all CPU charged | 1 | 52 |
| X, motions free | 3 | 52 |
| P: slow postures too, all CPU charged | 2 | 52 |
| **P, motions free (what M7T is)** | **2** | **52** |
| X or P, no IK, arm motion or clearance map charged at all | 3 or 2 *(lower limits, see section 6)* | 52 |

## 2. What each part of the old test M7T does

M7T mixed four things. One run with three clocks separates them.

| Part | More failed pairs solved | Time on the matched pairs, where all solve |
|---|---|---|
| batching | 0 | 0.98 |
| precomputation alone | +2 | 0.84 |
| slow postures, paid when needed | +1 (and one pair more needs them) | 0.94 |
| slow postures, on top of free motions | −1 (one won, two lost) | 0.83 |
| all together | +1 | 0.68 |

- **Neither part gives what was hoped for.** With differences of one or two pairs, nothing about their order can be said.
- **A free table saves time on pairs that are solved anyway**: 7.7 instead of 11.4 s on the matched pairs. That is not a speedup, because the table is not free:

| Real tables, 12 pairs | Postures as in X | Slow postures too |
|---|---|---|
| CPU to build one for one scene and height | 17 to 39 s | 54 to 115 s |
| motions tested | 4,300 to 10,300 | 5,100 to 13,400 |
| motions that work | 2,600 to 6,800 | 3,200 to 8,600 |
| arm poses along them | 135,000 to 374,000 | 169,000 to 471,000 |
| memory above the planner without table | 50 to 170 MB | 80 to 210 MB |

A table with the postures of X saves about 1.8 s on a matched pair. It would pay off after some 15 to 20 queries **of the same scene at the same height**. Across scenes it could be shared only for equal start cells and equal sizes of the carried object. How much of it is shared was not measured, because nothing would be gained.

*Is the clock right?* On the 12 pairs with a real table, the stand-in run gives the same outcome in 24 of 24 cases, the same plan in all 12 that are solved, and its time differs by at most 1.1 s.

*Adaptive use of slow postures* is the simpler idea that the protocol names. It solves 1 of the 52 more. **Dropped** as a way to solve failed pairs.

## 3. Where the guided search ends

The earlier look at these failures had only recorded attempts, and nearly all of those were random. The diary writes down the guided search itself.

| S on the 52 failed pairs | |
|---|---|
| sets of objects kept by the search, per pair (median) | 54 |
| sets for which it found a complete sequence, all pairs together | **9 of 6,679** |
| pairs in which it never found one | **47 of 52** |
| end of the first pass (median) | **4.4 s** |
| candidates tried: guided, random | 14, 2,550 |
| pick orders left after geometric pruning | 7% |

**Why a set ends without a sequence:**

| Reason, first that holds | Failed pairs | Matched pairs |
|---|---|---|
| no order can begin: some object of the set cannot be picked in any order | **80%** | 78% |
| picks exist, but no route in the plane to an open cell | 16% | 19% |
| the arm cannot follow any route | 2% | 1% |
| other objects stop the arm on every route | 2% | 1% |
| limit of tries, cells taken, refused by the executor | below 1% | below 1% |

- **The search runs out of choices, not of time.** It has gone through its sets after 4 s. The other 89 s go into more IK starts and repeated passes.
- *CPU of the failed runs:* 58% for IK and picks, 18% for straight and other carries, 11% for sets, orders and cells, 7% for the executor. So most of the time *is* computing motions, and making them free still does not help.
- Early pruning works as intended: sets that cannot begin cost almost nothing. The limits of tries hardly ever bind.

## 4. What would have to leave

After the fact, for all 104 pairs: objects may be taken *out of the shelf*, so that no place has to be found for them. Slow postures and more IK starts are included.

| Smallest number of objects that must leave before some sampled carry of the target is free | Failed | Matched |
|---|---|---|
| up to 3 | 7 | 42 |
| 4 | 8 | 6 |
| **exactly 5, the limit of the task** | **20** | 4 |
| 6 to 8 | 15 | 0 |
| no number is enough | 2 | 0 |

- **17 of the 52 failed pairs are out of reach** with five relocations and the motions that were found. No order of choices, table or learned guide changes that.
- **20 more leave no slack**: every object that leaves must be one of the right five, in a right order, and each needs a place.
- In the other 15, places and routes are the obstacle.

**Four times the time** (added to the [margin protocol](../protocols/p1b_margin_v1.md) before it was run, descriptive). 14 failed pairs, the first in hash order for which at most five objects have to leave, ran with 375 instead of 94 s of CPU:

- **2 of 14 are solved, both at about 105 s**, just behind the ordinary limit, and both by the guided search in a pass with more IK starts. In the 270 s after that, nothing more.
- In the other 12 the guided search went through its sets 16 to 55 times and had at most one sequence to try. [Table](p1b_margin_v1/tables/long_runs.csv).
- So for most of these pairs neither time nor a better order of the *same* choices helps. What is missing may be another kind of choice: moving an object twice, cells between those of the grid, or motions outside the sampled families. Which of these, the data do not say.

## 5. A bound that was tried and dropped

A lower bound on relocations that also asks whether the moved objects can be picked is stronger than the old one in 1 of 370 scenes. Details and the propositions behind it: [theory](../p1b/THEORY.md).

## 6. Limits

- One new seed. The failed pairs were chosen for failing with seed 0. The new seed solves only 1 of them, so these failures are properties of the pairs and not bad luck.
- The clock without any motion cost is only a lower limit for the failed pairs: 49 of 52 runs of X were not at the end of that clock when they stopped. A machine that computes motions for nothing could go on. What it would go on with is further passes over the same kind of sets.
- "No order can begin" holds for sampled picks. Section 4 shows that more samples open some sets.
- One arm, one shelf, columns of full height, simulation.
- 104 pairs of 88 scenes. Several failed pairs share a scene.

## 7. Reproduce

Scenes, rows and traces are private.

```bash
python -m vheight.p1b.pairs --scenes FROZEN/hard --rows OLD/hard/rows.jsonl --out SET
python -m vheight.p1b.run run --scenes SET --methods F T --limit 12 --seed 1 --max-moves 5 --first-only --mount floor_cabinet --blind --ceiling-relaxed --cores 4,5,6 ...
python -m vheight.p1b.run run --scenes SET --methods S X P --seed 1 ...
python -m vheight.p1b.table --rows table/rows.jsonl --real table_real/rows.jsonl --out TABLES
python -m vheight.hp.runner run --roots LONG_ROOTS --methods M7X --seed 1 --max-moves 5 --first-only --budget 374.88 ...
python -m vheight.p1b.peel look --scenes SET --roots ROOTS --out PEEL.jsonl
python -m vheight.p1b.peel table --rows PEEL.jsonl --out TABLES/what_has_to_leave.csv
```

Runs: 336, no crash, all pairs complete. CPU: 4.8 h for S, X and P, 0.7 h for the real tables, 0.5 h for section 4, 1.3 h for the long runs, 0.3 h of development.
