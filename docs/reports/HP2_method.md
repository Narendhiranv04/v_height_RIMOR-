# From profile to method M6 (`rimor-hp-v2`)

Date: 2026-12-26. Old scenes only.

## Where M4 spends its time

Means until the first verified plan, arm ceiling off, solved development pairs: about 10 to 14 CPU s, of which guidance 4 to 6, the winning attempt 4 to 6, failed attempts about 1, final replay 1.2.

1. **The same geometry is computed twice.** The guidance finds IK solutions and arm chains at `h`, and the executor finds them again.
2. **Most guidance work goes into grasps that cannot work.** The arm chains of every IK branch were built before the cheap question whether the hand has room at the start and the goal. In one scene without any clearing set, 370,000 chain look-ups were spent on asking again about pairs of grasp and object that were already known to collide.
3. **300 rounds of smoothing per free move** cost 1.8 s where 60 rounds cost 0.6 s, with plans of the same length (2 scenes, 3 seeds: 19.0 and 18.7 s).
4. **Failed proposals are mostly searches that ran out of iterations.** In M4, 25 of 27 failed guided proposals with the arm ceiling and 6 of 10 without it were free-move searches at their cap. The stream then dropped the sequence and went on to another subset, so the larger caps of the executor were never used.

## What was changed

| Change | Answers | Evidence |
|---|---|---|
| Share IK and arm chains between guidance and executor | identical | host test |
| Ask first whether the hand has room; remember which object at which place blocks a pick | identical in 311 questions over 6 pairs | guidance CPU of those questions 68.6 → 40.2 s |
| Try a subset as soon as it is found; smooth in 40 rounds | order and path only | part of M6C |
| Repair: one longer search, then take back only the decision that failed | new proposals | M6 against M6C: 7.2 → 6.8 s without the slab (54 pairs), 13.8 → 8.5 s with it (27 pairs) |
| Hand the guidance's grasp and motion to the executor | – | **dropped**: no difference on 31 pairs |

## Prediction, falsification, rival explanation

- *Prediction.* The gain is mostly speed. M6 rarely solves what M4 cannot, because M4's misses mostly have no clearing set of up to three objects.
- *Cheapest falsification.* M6C against M4 on pairs both solve. If the time does not drop, the profile was misread.
- *Strongest rival explanation.* Any extra time or another seed would do the same. Restarting M4 with a second seed after 31.24 s gives a mean of 12.4 s, against 12.0 s without and 6.4 s for M6.

## Known work

The parts are known: feasibility checks ordered by cost and arm paths checked last (Wang et al. 2022), collisions reported back to the task level (Srivastava et al. 2014), culprit detection and geometric backtracking (Lagriffoul et al. 2012; Lagriffoul and Andres 2016), backjumping to the responsible decision (Sung, Wang and Stone 2022, learned; here a fixed rule), and tables from places to blocked arm motions (Leven and Hutchinson 2002). See [HP-1](HP1_method_challenge.md) for the search and for what was read. **No method novelty is claimed.**
