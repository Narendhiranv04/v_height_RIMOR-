# Two repairs of the extended RIMOR, and where learning has a chance

**Project 1A.** Protocol [`p1a-cheap-v1`](../protocols/p1a_cheap_v1.md), 2026-12-27. Lead: Claude Opus 5.6. Tables: [tables](p1a_cheap_v1/tables). Independent review: [P1-R](P1_R_review.md), findings corrected here.

All scenes are the opened ones of the [first study](rimor_height_v1_report.md). **The results are exploratory.** They are no second sample and confirm nothing from that study. Brackets are 95% intervals over scenes. RIMOR's networks and code are private; this page describes them only as far as the results need it.

## 1. Verdict

1. **Fewest relocations first: dropped.** R4 with this order still moves 0.26 objects more than geometry alone (M7X). The limit was 0.1.
2. **RIMOR's choice among equally short plans shows no gain.** If it may only propose plans as short as M7X's, it decides differently in most ordinary pairs, but time (ratio 1.00 [0.89, 1.12]) and first plans that work (89 against 93 of 102) are not better.
3. **The threshold did hide something, but not a use of the height.** With a new threshold for "nothing has to move", retrained networks give 5 to 9 points more working first plans. Networks with height are then 2.5 points better than those without [−1.6, 6.5]. A use of the height is **not shown**, and by the rule the input is dropped for this recipe.
4. **On crowded scenes RIMOR's destinations are not the problem.** They are the first obstacle in 1 of 120 pairs, and in 10 if five relocations were allowed. In 69 every *straight* carry of the target needs more objects gone than RIMOR can propose, in 32 the objects cannot be carried. At least 14 of the 69 can still be solved with three relocations, by going around.
5. **A perfect order of candidates would save M7X 4% of its time on crowded scenes and 11% on ordinary ones.** With everything about the choice known, the ceiling is about 20%. The large retraining proposed before is not warranted now.

## 2. Experiment A: fewest relocations first

92 of 204 ordinary pairs can change. They ran again with all methods back to back. The others keep their recorded run.

| All 204 ordinary pairs | Solved | First plan works | More relocations than M7X | Time / M7X | *Time / M7X, only the 102 pairs that ran again* |
|---|---|---|---|---|---|
| R4 | 198 | 180 | 0.35 [0.26, 0.44] | 1.07 [0.98, 1.16] | 1.24 [1.08, 1.45] |
| **R4f**, fewest first | 198 | 179 | **0.26 [0.18, 0.35]** | 1.04 [0.95, 1.13] | 1.16 [1.01, 1.36] |
| M7X, geometry alone | 198 | 182 | – | 1 | 1 |

- **Decision: dropped.** On crowded pairs the excess is small in any case (0.08 [−0.02, 0.19] for R4f, 0.10 for R4), because RIMOR rarely has a proposal there.
- **Why it does not help.** In all 37 pairs in which R4f moves more, RIMOR's smallest usable proposal is already larger than M7X's plan. Ordering cannot repair a list that does not contain the short plan.

**R4k** (exploratory) takes the number of relocations from M7X and lets RIMOR choose first among plans that are no longer. On the 102 ordinary pairs that ran again:

| | More relocations than M7X | Time / M7X | First plan works |
|---|---|---|---|
| R4k | −0.04 [−0.08, −0.01] | 1.00 [0.89, 1.12] | 89 |
| M7X | – | 1 | 93 |

RIMOR's proposal goes first in 60 of the 92 pairs, and the final plan differs from M7X's in 79. So the learned choice takes part, and in these two measures it gains nothing. On the 20 crowded pairs that ran again the picture is the same with a wide interval: time 1.16 [0.78, 2.10], first plans 16 against 17, no extra relocation. This repairs the length of the plans. A reason to keep the networks was not found, for time and first plans at equal length. Other measures were not tested.

*Checks.* 14 of 14 control pairs give the same plan. 244 of 244 repeated runs of R4 and M7X give the plan of the first study.

## 3. Experiment B: when does nothing have to move?

Each network was run on both sides of its decision, so that every threshold could be judged. The thresholds come from 150 older pairs, the numbers from 204 others.

| First plans that work, of 204 | Old threshold | New threshold | Perfect decision |
|---|---|---|---|
| R0, frozen | 104 | 104 | 121 |
| R0b, retrained without height (three training seeds) | 110, 115, 102 | 121, 123, 112 | 133, 135, 126 |
| R0h, retrained with height (three training seeds) | 106, 103, 108 | 130, 122, 119 | 135, 130, 125 |

| Difference, mean of three training seeds | Points |
|---|---|
| R0h: new − old threshold | +8.8 [5.4, 12.6] |
| R0b: new − old threshold | +4.7 [1.3, 8.2] |
| **R0h − R0b, new thresholds** | **+2.5 [−1.6, 6.5]** |
| R0h − R0b, perfect decision | −0.7 [−4.4, 3.1] |
| R0b − R0, new thresholds | +7.2 [1.6, 12.7] |

- **Retraining was worth more than the first study showed.** Its gain was hidden by the threshold. It comes from the retraining (new labels at many heights), not measurably from the height input.
- **The height input is dropped for this recipe.** With a perfect decision nothing of its small advantage is left. This fits the reading that the input at most helps to say whether something is in the way, which geometry answers anyway. The two differences are too close to each other to prove it.
- *Limits of this answer.* One recipe, three training seeds, with differences of +4.4, −0.5 and +3.4 points. The interval above is over scenes. Over training seeds alone it is [−4.0, 8.9], so an advantage of about 9 points is not excluded. On low shelves the estimate is +4.6 [−0.6, 10.0], one of several groups that were looked at.
- The best network reaches 130 of 204. Geometry alone reaches 182.
- Working first plans were counted here, not short ones.

## 4. Is there an opportunity for learning?

**What stops RIMOR's proposals first** (sampled *straight* carries of the target, at the given height). Descriptive; the code was written after the first rows were seen.

| | Ordinary, 204 | Crowded, 120 |
|---|---|---|
| a usable proposal exists | 157 | 18 |
| more than three objects stand in every straight carry | 18 | **69** |
| *… of these, solved by some method with at most three relocations* | *12* | *14* |
| RIMOR's destinations close every way of the target | 6 | **1** |
| destinations are fine, the objects cannot be carried there | 23 | **32** |

- *How to read it.* "A usable proposal exists" includes pairs in which nothing has to move: 45 of the 157, and 2 of the 18. The line "more than three" is about straight carries. It does **not** say that the target needs more than three relocations.
- **Object selection.** On crowded scenes RIMOR's best proposal mostly holds too few objects to free the target, on ordinary ones mostly enough.
- **Destination selection.** It is rarely the first obstacle, because enough of the proposed destinations are good. The answer depends on the order of the questions: among the 69 pairs there are 9 more in which RIMOR's destinations would close every way even if five objects could move. Retraining makes them clearly better at keeping the target's way open, to the same degree with and without the height input. The measurements of the networks themselves are kept with the private system.
- **Layout, not height.** At RIMOR's training height the picture is the same: more than three objects stand in every straight carry in 72 of 120 crowded pairs, against 19 of 204 ordinary ones.
- **Why 17 of the 18 usable proposals worked:** they had passed geometry, and they are the easy pairs. The same filter gives M7X its first plans.

**What a perfect order could save**, from recorded runs of M7X. Pairs without a plan count 93.7 s:

| Mean time (s) | Ordinary | Crowded |
|---|---|---|
| today | 7.1 | 24.6 |
| no failed candidate before the good one | 6.3 | 23.6 |
| and choosing costs nothing | 5.4 | 20.7 |
| *part of today's time in pairs never solved* | 2.8 | 14.1 |

![Value of a perfect order](p1a_cheap_v1/figures/value_of_order.png)

- **Ranking has a low ceiling.** Learning could save more only by solving pairs that M7X does not solve.
- **Were good proposals there but late?** For frozen RIMOR yes: in 73 of the 100 pairs in which its first plan fails, a later one works, in the median the sixth. Geometry removes most of these failures without learning. For M7X on crowded scenes a later candidate works in 34 of 52 pairs, but the failed ones cost only 1.2 s on average.
- **Dead ends of the search.** In the pairs that M7X fails, its guided search mostly finds no order of moves at all (measured in Project 1B on its own runs, commit `0aa2912`). A better order of the same choices does not change that. With four times the budget 12 of 14 such pairs stayed unsolved. The other two are solved at about 105 s, just behind the limit. Told *which set of objects* to move, M7X solves these two in 31 s. The order adds little to that, the cells help in one of the two (31 → 9 s).

## 5. What follows

- R4 stays as it is. As a planner, M7X alone is simpler and moves fewer objects.
- If RIMOR's networks are used without geometry, retrain them on the new labels and set the threshold again. Leave the height input out.
- The large learning campaign is **not started and not recommended in the proposed form**. The [design of the next learning experiment](../p1a/LEARNING_EXPERIMENT.md) says what would have to be true first.

## 6. Limits

- Opened scenes, whose outcomes led to both experiments.
- The table of obstacles uses straight carries and sampled postures. "Has to go" means: for every carry that was found. Plans that go around something can need fewer.
- R0 is RIMOR's decision rule in my executor, not RIMOR's own evaluation.
- During about four minutes of the crowded track, one development job of Project 1B shared a core with it. CPU time does not count waiting, but caches are shared. The rule of Experiment A does not use time.
- The diagnosis on ordinary scenes stopped at a scene without other objects. The fault was corrected and the part run again. It does not touch scenes with objects.

## 7. Reproduce

Learned methods need private modules, networks and rows.

```bash
python -m vheight.p1a.affected --scenes SCENES/wide --rows OLD/wide/rows.jsonl --out SET_WIDE
python -m vheight.p1a.run run --scenes SET_WIDE --methods R4f R4 R4k M7X --mount floor_cabinet --blind --ceiling-relaxed --first-only --cores 4,5,6 ...
python -m vheight.p1a.run run --scenes SCENES/wide --methods noop R0x R0bx R0hx ...
python -m vheight.p1a.cheap order --new A_wide/rows.jsonl --old OLD/wide/rows.jsonl --out TABLES
# Experiment B: analysis private, because it reads the decision of RIMOR's networks. Results: TABLES/decision_*.csv
python -m vheight.p1a.value --rows OLD/wide/rows.jsonl OLD/hard/rows.jsonl --methods M7X R4 R0 --out TABLES/value_of_order.csv
python -m vheight.p1a.opportunity --crowded LOOK_HARD --ordinary LOOK_WIDE --runs OLD/wide/rows.jsonl OLD/hard/rows.jsonl --out TABLES
```

CPU: 4.0 h. Experiment A 0.9 h, Experiment B 2.5 h, diagnosis 0.5 h, smoke tests 0.1 h.
