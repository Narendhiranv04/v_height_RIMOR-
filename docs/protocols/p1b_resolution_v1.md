# Protocol `p1b-resolution-v1`: how accurately does the search have to know the height?

Project 1B. Frozen 2026-12-31, before any run or look on the new scenes. Lead: Claude Opus 5.6. Planner frozen: the search of JD8. No new planner.

**Question.** Every plan is executed, checked and replayed at the real shelf height *h*. The *search*, which decides what to move, where to and in which order, reads the geometry at an assumed height *a*. How far may *a* be from *h* before the decisions get worse? Which kind of error does the damage? This is about the geometry used for *choosing*. It says nothing about how badly a real robot may be calibrated, because the executor always has the real geometry.

**Known before.** *a* = 0.55 m for every shelf against *a* = *h*: 36 better, 129 equal, 3 worse of 168 pairs ([report](../reports/p1b_guidance_v1_report.md)). Within 8 cm of 0.55 m: 1 better, 1 worse of 42. **That is no proof of an 8 cm tolerance.** With one win each way in 42 pairs, a loss of 8 points is not excluded (one-sided 95%, score limit).

## Conditions

One program, `JDH8`, with one number: the height that the search reads. Search and executor have separate simulators, postures, motions and clearances, IK starts 500 apart, no posture is handed over, nobody gives up before the deadline of 93.72 CPU s. *Every row records* both heights and whether any store is shared. A shared store makes the row invalid.

| Condition | *a* | Largest error |
|---|---|---|
| exact | *h* | 0 |
| nine levels | nearest of 9, evenly from 0.15 to 0.68 m | 3.3 cm |
| **five levels** | nearest of 5 | 6.6 cm |
| three levels | nearest of 3 | 13.3 cm |
| fixed | 0.55 m | 40 cm |

A tie goes to the lower level. The levels are nested, so two conditions often read the *same a*. Then they are the same computation with the same seed. **It is run once and counts for both.** (Running it twice would only measure the clock.)

## Scenes

New, salt `rimor-p1b-resolution-v1`, checked against all earlier layouts. 256 layouts, half with 9–10 and half with 11–12 other objects, **one height each**, so layouts are independent. Bands in turn by rank in a hash order: 0.15–0.30, 0.30–0.47, 0.47–0.63, 0.63–0.68 m, uniform inside. Nothing else about a scene is looked at.

- *Exact and five levels:* all 256, 32 per band and density.
- *Fixed, three, nine:* the first 128, 16 per band and density.
- *Order:* the conditions of a scene run back to back on one core, the first one rotates. Scenes start in an order that holds the eight cells equally often in every beginning. Seed 0 everywhere, except in stage 3b.

## Primary decision: are five levels good enough?

*Loss* = 100 × (share of scenes where exact has the better plan − share where five levels has it). A verified plan beats none, then fewer relocations. Equal numbers tie. *Solved loss*: the same for solved scenes only.

- **Good enough** if the upper one-sided 95% limit is below **5 points** for the loss **and** below **2.5 points** for the solved loss, **and** the fixed height shows a loss in the same scenes (lower one-sided limit above 0). Without the last part these scenes could not show a loss at all.
- **Too coarse** if a lower one-sided limit is *above* its margin. Two chances at 5% each: if both true losses lie on their margins, this is wrong in up to about 10% of studies.
- Otherwise **undecided**. If the lower limit of the loss is above 0, a loss is shown but not whether it matters. "Undecided" is not "no difference".

*Limits:* score method of Tango for paired proportions. Scenes are independent. It does not collapse without discordant scenes: 0 and 0 of 256 still give an upper limit of 1.05. Its error at the margin, by exact enumeration for 5 to 20% discordant scenes, is 3 to 5.6%. A conservative limit (Clopper-Pearson for each share) is reported beside it. The strata have equal size, so no weights are needed. The loss weighted per centimetre of height is reported as well.

*Chance of each answer with 256 layouts* (20,000 simulated studies per line, both margins together, the part about the fixed height taken as given):

| True loss, scenes that differ | True solved loss, scenes that differ | "Good enough" | "Loss shown" |
|---|---|---|---|
| 0 points, 5% | 0 points, 1% | .87 | .05 |
| 0, 5% | 0, 2% | .75 | .05 |
| 0, 8% | 0, 3% | .62 | .05 |
| 1, 7% | 1, 2% | .33 | .15 |
| 2, 7% | 0.5, 1.5% | .40 | .33 |
| 3, 8% | 1, 2% | .17 | .52 |
| 5, 10% | 1, 2% | .04 | .84 |

**So "undecided" is the likely answer for a true loss of about 2 points.** That is the price of the budget. The estimate and its interval are the result then.

*What an answer is about.* This grid of levels, with this mix of heights and errors (mean error about 3 cm). It is **not** a tolerance of 6.6 cm. The loss is also given for errors below 2, 2 to 5 and above 5 cm, without a decision.

Two practical margins: 5 points is a quarter of what the fixed height lost, 2.5 points was the margin for solved pairs in the last two studies.

**Failures.** A crash, a wall clock stop or a plan verified after the deadline is no plan. A crash is repaired only if it is a fault of the code. The rerun is reported beside the original and does not replace it. No scene is left out. A row with a wrong height, a shared store, the same IK starts in search and executor or another budget is *invalid*: the analysis stops, and the run is done again with the same code. No look at any comparison before the panel is complete.

**If the budget gets short**, this is dropped in this order: nine levels in scenes not yet started, stage 3a, crossed cases, triples. Never the primary pairs. If even these cannot be finished, the scenes done so far in the frozen order are analysed. 5 CPU h stay reserved for review and reruns.

## Secondary, described with intervals, no claims of sufficiency

1. Three levels, nine levels, fixed against exact. **No "coarsest sufficient number of levels" is selected**: that would need new scenes.
2. At 10, 20, 40, 60, 93.72 s. Capped time of the first plan, whole CPU time, robot time, different refused proposals, longer and shorter plans where both solve, severe losses (no plan, or two relocations more).
3. Bands, densities. Loss by size and sign of the error, over all runs.
4. Without any planner: how often the smallest sets of objects that have to leave have nothing in common for two heights at a given distance (quick look, one round of IK starts, seed of its own).

## Stage 3: which error does the damage?

*Too careful*: the smallest set of objects that have to leave is larger at *a* than at *h*. *Too bold*: it is smaller. The last study saw, afterwards, longer plans with the first and no plan with the second. There, direction was mixed up with the sign of the height error, the real height, the scene and chance. No single comparison removes all four, so there are three:

| Group | Held fixed | Not held fixed |
|---|---|---|
| **3a** *h* ± 8 cm | scene, real height, size of the error | direction rarely differs between the two signs |
| **3b triples** | scene, real height, about the size of the error | too careful is always too *high*, too bold always too *low* |
| **3b crossed** | scene, size of the error. The sign is reversed: too careful is too *low* | the two real heights differ, the careful case has the easier one |

**3a.** Up to 6 scenes per band and density, by hash, among those with all conditions, that have room for *a* = *h* − 0.08 and *h* + 0.08. *h* must lie in 0.23 to 0.60 m: **the high band is excluded by this rule**, parts of the low and nominal ones too. The exact run is that of the panel. Reported: loss by sign, and by what the error does to the smallest sets. Runs where the sets at *a* and *h* have a smallest one in common show what the sign does alone. In 30 opened scenes only 2 of 270 cases had both directions within ± 6.4 cm, so hardly any scene will show a reversal here. Reversals are counted.

**3b.** Chosen without any planner, from a quick look (one round) at the five levels in every layout.

- *Triples:* levels *u* < *h*′ < *o* with set(*u*) < set(*h*′) < set(*o*). *h*′ becomes the **real height**. Of several: the two errors most alike in centimetres, then the smallest. Runs: exact, *a* = *u*, *a* = *o*, each with **two seeds**. The first 28 cases.
- *Crossed:* two levels where the *lower* one asks for more objects. The nearest two. Each is the real height once: four runs, one seed. The first 20 cases.
- A set above 6 is only known to be larger, so it is taken last and never as the real one. **Every** candidate is looked at again with three rounds of other IK starts, and only those with the same order count. "First" is a hash order.

**Test, in each group.** D = loss(too careful) − loss(too bold), each against the exact run at the same real height and seed, seeds averaged. *More often* lost if the 95% bootstrap interval over scenes is above 0 **and** a sign-flip test over scenes gives p < 0.05, *less often* the other way round, else *undecided*. Below 12 cases only the numbers are given. **"The direction explains it, not the sign" needs the same decided answer in both groups.**

**What is there by construction, and what can fail.**

- A search that believes that 4 objects have to leave does not propose 3 (THEORY, proposition 16). So a loss with too careful pictures is largely built in, D is an *estimate of its size*, and these are checks of the program more than discoveries: **A.** too careful gives longer verified plans, **B.** too bold gives more refused proposals. The share of losses that is *forced according to the look* is counted.
- Not built in: whether too bold loses anything within the deadline. Whether it ends without a plan more often than too careful. **C.** Whether time repairs it (loss at 20 s minus loss at 93.72 s, larger for too bold). How often the exact search misses what its own picture allows. Losses in runs that are not forced.
- *Chance:* the same condition with the other seed, in the triples.
- Cases where the smaller set is empty are also reported apart: there the search tries the target alone first.
- These errors are 13 to 27 cm. They say what kind of error matters, not how often it occurs with five levels. Stage 2 says that.

One example that supports the prediction and the strongest one against it are shown.

## Stage 4: does rounding save anything?

Measured before the runs, on 8 opened layouts at the same assumed height: of 18,153 arm motions, 17,624 clearance maps and 3,072 grasps **none** is shared by two layouts, because every object has its own size. Nothing can be reused without changing the search, with rounded or with exact height. So no cache is built. The time of the conditions is compared as measured, all from a cold start.

## Checks before the freeze

All on scenes that were opened before, 1.6 CPU h with tests.

- **Same program as before.** With *a* = *h* and *a* = 0.55 m, the runs give the same proposals in the same order and the same numbers of relocations as the stored runs of the last study: 12 of 12 (6 pairs, both settings).
- **Heights and stores as asked** in 54 of 54 runs, none late, no crash.
- **Five levels on 42 opened pairs** against the stored exact runs: 5 worse, 1 better, 36 equal. +9.5 points [−2.5, 23.2], solved 42 against 41. Two pairs can share a layout. *This was used for cost and precision only. Nothing was changed after it.* It makes "good enough" less likely than I had thought.
- **The statistics on made-up cases:** all ties, few ties, one-sided losses, nothing solved by anybody, plans after the deadline, stores shared on purpose, missing runs. These are permanent tests.
- **Critic, once, before the freeze** (a separate agent without part in the design): 15 objections. The crossed cases, the sign-flip test, the "forced" count, the condition on the fixed height, the order of the cuts and the wording about direction and sign come from it. Two sentences of the theory were false and are corrected.

## Cost

Measured 90.4 CPU s per run.

| | CPU h |
|---|---|
| Spent: pilot, tests, generation | 1.7 |
| Panel, 772 runs | 19.4 |
| 3a, 72 runs | 1.8 |
| Looks: quick at 5 levels + own height, then three rounds for candidates | 3.5 |
| Triples, up to 168 runs | 4.2 |
| Crossed, up to 80 runs | 2.0 |
| Reserve: review, replays, suites, reruns | 5.0 |
| **Sum, of 40** | **37.6** |

At most 3 workers with one core each, together with the other project at most 6.

## Frozen

SHA-256. Scene lists and job lists stay private.

| | |
|---|---|
| 256 scenes with heights | `097b3a03327016cb46096cf89bf6f135d50219d7d0c7e484d4949f4c154b8ed3` |
| Design (which scene gets what) | `eb674a6ce1b148304225538dcae760d5186078316f26d9840b81fd73a64d3a11` |
| Panel, 772 runs in order | `b4e85af77b6dbf86bcd2cdc6d095466136d274e2197b81e8e273de617b1ef7db` |
| 3a, 72 runs in order | `c44e752e31b744101152a9ac6deb6ef21e78e4c263ca0d35bcc6ab7f6504961e` |
| Program package, all sources | `313778b60bc1403208481399407009017b586e0fc6f4b5368004ccffdcda7770` |

The cases of 3b are chosen by the frozen rule in the package, after the looks. The number of 3a scenes is 36.

## Amendment 1, 2027-01-02, after the result of all planned runs

Written after the tables of stages 2 and 3 were read, and before the runs below. **The decision of the frozen rule stays as it is. Nothing here can change it.**

**What was seen.** Five levels: 32 worse, 5 better of 256. The losses are not spread evenly: 15 and 0 of 64 in the high band, where the nearest level always lies *above* the shelf and at most 5 cm away. Errors of 2 to 5 cm cost more than errors above 5 cm. Two doubts are left that the planned runs cannot settle.

**Check 1, other seed.** Every scene where exact and five levels ended differently, both again with seed 1: 37 scenes, 74 runs. If the differences were only draws of the sampling, the second seed would favour both sides alike.
*Reading:* the loss belongs to the scenes, and not to one draw, if among the 32 scenes that the exact height had won it wins again more often than five levels does, sign test p < 0.05. The share that repeats is reported. It is **not** a new estimate of the loss, because these scenes are chosen by their result.

**Check 2, mirrored error.** Every scene of the high band once more with an error of the same size *below* the shelf, *a* = 2*h* − 0.68 m: 64 runs, seed 0. Stage 3a had to leave this band out.
*Reading:* with rounding up against rounding down in the same scene, net loss above minus below: up hurts more if the 95% interval is above 0 and the sign-flip test gives p < 0.05, down hurts more in the opposite case, else undecided. The band was picked because its loss was large, so a part of a difference can be luck of the first draw.

Runs with the frozen program, 74 runs `5109b11167b54779e1b0319bd7d0d3f205867cdd2df2e4d1972a5b7f728c8fdc` and 64 runs `c0d6829af01f740ac9e35cddd67d4261e836b529c414bb2461142f86ab80d397`. About 3.4 CPU h. Spent before: 30.1 of 40. Reserve of 5 untouched.

*Times, corrected after the review:* the protocol was committed before the first run and pushed 33 seconds after it had started. Amendment 1 was committed just before its runs and not pushed then.

## Amendment 2, 2027-01-02, after the independent review

**What the reviewer saw.** The order of the conditions on a core was drawn by a hash. Where five levels had run before the exact height the loss is 25 and 2 of 140, where the exact height had run first 7 and 3 of 116 (p = 0.005, looked at without a plan). Every run is a new process with the same budget, and nothing is handed over. So the order should not matter except through the clock.

**Check 3, order swapped.** All 37 scenes that had differed, both conditions, **same seed**, the one that had run later now first: 74 runs, `ab6195b367897b02fa6d43ce2c3624b0e28697f1888915e18f67c65c4d7c2dc9`, frozen program, about 1.9 CPU h.
*Reading:* the program is deterministic except for the time limit. The order did not make the loss if at least 29 of the 32 losses (90%) are there again. With fewer, the primary result is called unsafe in the report, and the number is given in its first paragraph. Spent before: 33.7 of 40.
