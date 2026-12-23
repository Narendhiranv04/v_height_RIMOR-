# Does shelf height change which rearrangement plan is best?

**Study:** [`rimor-height-v1`](../protocols/height_verification_v1.md), height only (u = 0). **Date:** 2026-12-23. **Lead:** Claude Opus 5.6, high effort.
All numbers come from [key_tables.md](height_verification_v1/key_tables.md), [posthoc.md](height_verification_v1/posthoc.md) and the CSV files beside them.

## 1. Verdict

**Shelf height has a real effect in this benchmark, but the study does not support building height-aware plan selection.** Most of the low-shelf loss comes from one rule of the benchmark planner, not from the shelf.

Success means a contact-free verified execution of the original plan, unless stated. A1 is the main tier (120 scenes, 96 of them with relocations). A0 is a separate, smaller check (60 and 48). Brackets are 95% intervals; pp = percentage points.

| Question | Answer | A1 | A0 |
|---|---|---|---|
| How much of the gap between +12.5 and −12.5 cm is left after a stronger search? | **Most of it.** 84% [66, 104] on A1 | 30.6 → 25.8 pp | 27.6 → 25.5 pp |
| Do early exits explain it? | **No.** Trying every arm solution changes the remaining gap by little | −0.6 pp [−3.1, +2.2] removed | +3.0 pp [0.0, +7.4] removed |
| What explains the low-shelf loss? | **Mainly the planner's ceiling rule.** Gain at −12.5 cm without it | +34.3 pp [24.6, 43.9] | +24.6 pp [11.1, 37.8] |
| Is one better fixed plan enough? | **It gives a modest gain, and choosing per height adds little.** Fixed plan against original, held-out seeds | +5.3 pp [2.6, 8.0] | +4.8 pp [0.2, 10.0] |
| Does choosing a plan per height beat the fixed plan? | **No relevant gain** (threshold 5 pp) | +0.9 pp [0.0, 2.1] | +2.1 pp [0.4, 3.9] |
| Does the plan ranking ever reverse with height? | **Yes, in a few scenes.** Reversals that repeated on new seeds | 6 of 8 | 0 of 3 |
| Does switching plans beat retrying at equal CPU? | **Not shown.** Against the best retry schedule | −0.2 pp [−3.7, +3.1] | 0.0 pp [−5.5, +6.0] |

**Scientific signal.** Height can reverse which of two plans works. Six of 144 scenes showed this in three trials and again on two new seeds, which meets the rule fixed in advance. All six are in A1; none of the three A0 candidates repeated. Two of the six scenes also have a third plan that works at all three heights, so only four scenes lack a common plan in our bank.

**Algorithmic benefit.** None was demonstrated. Even the optimistic comparison, which scores plans on the trials used to choose them, gives per-height choice only +1.9 pp on A1 and +2.6 pp on A0.

**Dependence on the simulator.** The size of the low-shelf loss depends on this planner. Its ceiling rule forbids any part of the arm above the tallest object plus 0.10 m over the shelf. The rule is deliberate, is not a shelf surface, and is not a bug. We did not test whether the six reversals survive without it.

**Recommendation.**
1. Do not build height-aware plan selection on this evidence.
2. Decide first whether the ceiling rule belongs in the task. It matters more than anything else tested.
3. If a planner change is wanted, look for a better common plan per scene. Expect about 5 pp, not a closed gap.
4. More motion search alone is not the answer, although it does help at low shelves.

## 2. What was run

| Part | Question | Jobs |
|---|---|---|
| A | Original plan at 7 heights, default and 4× arm-solution search (`ikB4`), several seeds | 7,200 |
| B | Which grasps disappear, on 24 scenes | 1,550 |
| C | Up to six fixed plans per scene at −12.5, 0 and +12.5 cm, three seed pairs | 7,776 |
| D | Five retry or switching policies with equal CPU limits | 2,160 |
| F | Original plan with one planner rule changed at a time | 1,716 |
| Retest | Selected reversals and matched controls on two new seeds, stronger search | 132 |
| E | Continuous execution instead of a reset between relocation and target | 99 |

432 jobs belong to both A and C and ran once, so 20,201 distinct jobs were planned and all 20,201 finished. There were no harness errors, unknown rows, missing keys or exclusions. The main runs used 201 CPU hours over 17.3 hours of wall time with at most 12 workers.

The rules, scenes, plans and job lists were fixed before launch. The analysis code was locked before A0 was opened. A trial without a witness means that a bounded search failed. It never shows that the task is impossible.

## 3. The height effect and motion search

![Height curves, A1](height_verification_v1/figures/height_curves_A1.png)

- **Low shelf.** Under the stronger search, −12.5 cm loses 34.6 pp [25.3, 43.7] against nominal on A1 and 27.1 pp [16.0, 38.6] on A0.
- **High shelf.** The loss at +12.5 cm is small on A1, 8.8 pp [1.2, 16.4], and not visible on A0, 1.6 pp [−7.5, 10.7].
- **Stronger search helps at −12.5 cm** by 8.4 pp [3.3, 13.7] on A1, but it also helps at +12.5 cm. The gap falls by 4.8 pp [−1.0, 10.7], so even that reduction is uncertain.
- **If contact is allowed,** the gap is smaller (15.3 pp) and the stronger search removes 8.5 pp [2.9, 13.8] of it. More than half still remains.
- **Many retries help more at low shelves.** Pooling eight attempts, 54% of A1 scenes have a witness at −12.5 cm, 80% at nominal and 66% at +12.5 cm. The gap between the ends is then about 12 pp. This is a union of attempts, not a trial rate. It costs about 411 CPU s per scene at −12.5 cm, and the curve had not levelled off there. Search effort therefore matters more than the single-trial result suggests.
- **Low-shelf results are unstable.** Under the stronger search, changing only the path-planner seed changes contact-free success in 43 of 120 scenes at −12.5 cm, against 13 at nominal. With contact allowed it is 9 and 3. Much of the instability is therefore whether the motion touches something.

![Failure stages, A1](height_verification_v1/figures/failure_stages_A1.png)

Most scenes that work high but not low fail at the target move. Early exits between actions cannot explain this: P3 logs show the same asymmetry for scenes with no relocation and for the target move tested alone ([HV-1](HV1_p3_recount.md)).

## 4. Geometry

![Modified checks, A1](height_verification_v1/figures/modified_check_gap_A1.png)

**Low shelf: direct evidence for the ceiling rule.**
- Without it, 46 A1 scenes gain a contact-free witness at −12.5 cm and 5 lose one.
- The loss against nominal, with the rule relaxed at both heights, is then 5.4 pp [−0.9, 11.7]. On A0 it is 7.6 pp [−4.7, 19.8]. A smaller low-shelf loss may remain.
- With one reference cylinder, 224 of 607 nominal grasps disappear at −12.5 cm. 214 of them return without the rule ([HV-3](HV3_geometry.md)).
- In the 24 probed scenes, a ceiling-only obstruction was recorded for 123 of 182 lost target grasps in the uncluttered test.

**High shelf: different cause.** None of the 209 lost reference grasps return without the rule. The arm meets the shelf floor and the cabinet base. Relaxing the rule changes nothing overall at +12.5 cm (0.0 pp [−2.5, +2.5]), and the gap then points the other way on A1: −8.5 pp [−15.6, −1.8].

![Grasp overlap](height_verification_v1/figures/grasp_overlap.png)

At ±12.5 cm the original planner reaches 404 reference grasps each, but only 297 are shared. The equal totals are a coincidence and hide a different set of grasps.

Results without the rule describe a different planner under the same physical checks. They do not show that removing the rule is wise.

## 5. Fixed plans, plans per height and reversals

![Held-out gain, A1](height_verification_v1/figures/held_out_gain_A1.png)

- **The fixed plan is chosen per scene from trials on that scene.** The gain shows that better plans exist. It does not give a method for finding them in a new scene. One simple rule for all scenes (always use the first alternative in the bank) loses 11.0 pp [5.7, 16.5] on A1.
- **It does not close the height gap.** On held-out seeds the A1 gap is 33.1 pp for the original plan and 31.5 pp for the fixed plan.
- **Coverage is limited.** On A1, 33 of 96 scenes have a plan that works in at least two of three trials at every height. 5 have only different plans for different heights. 58 have at least one height where no plan in the bank is that reliable.
- **The first-defined comparison (P2)** gives −1.1 pp [−2.7, +0.5] on A1 and +0.2 pp [−2.6, +3.0] on A0. It handicaps per-height choice, which sees fewer trials, so the verdict uses the version that breaks ties with all heights.

![Plan matrices, A1](height_verification_v1/figures/crossover_matrices_A1.png)

**The retest.** Eleven scenes qualified. Six reversed again, where at least four were needed. The outcome does not depend on any missing cell. Three cautions apply:
- In four of the six, the plan that fails at the low shelf reached a path-search limit in both retests. More search could still make it work.
- The low-shelf failure includes named ceiling-rule rejections in the same four scenes. The planner also has a combined "out of reach or hits the structure" message that can hide this rule.
- The number of apparent reversals (11) is below what shuffled height labels give (about 26). That comparison assumes height has no effect at all, so it is descriptive only.

## 6. Switching plans at equal CPU

![Success against CPU, A1](height_verification_v1/figures/success_vs_cpu_A1.png)

- At the full limit (93.72 CPU s) all five policies end within about 2 pp on A1 and 1 pp on A0.
- Switching beats one retry schedule (R3) by 2.0 pp [−0.5, 4.7] on A1. At half the limit that difference is 2.8 pp [1.0, 4.7], but it is 0.6 pp [−1.5, 2.7] against simple reseeding, the best schedule. The advantage therefore comes from a weak comparison policy.
- At −12.5 cm switching gains 8 A1 scenes and loses 5 against reseeding. The interval is wide: +2.9 pp [−4.4, +10.1].
- A small benefit is not excluded, hence "not shown" and not "no effect".

## 7. Continuous execution

The benchmark resets the robot and scene before the target move. We repeated 99 cases without that reset. The contact-free outcome agreed in 93 (68 of 72 on A1, 25 of 27 on A0). In four cases the target move worked after a reset but not in continuous execution. The other two differed only in contact. The reversals are therefore not an artefact of the reset in general, but the continuous check covers one seed.

## 8. Examples and counterexamples

Case numbers can be traced with a private key that is not in the repository.

| Case | What it shows |
|---|---|
| A1-037 | **Clean reversal.** P1 works low in 3 of 3 trials and never high. P2 does the opposite. Both repeated on new seeds and in continuous execution. No common plan |
| A1-051 | **Reversal without practical value.** P1 and P3 reverse, but P5 works in all nine trials |
| A1-066 | **False alarm.** It looked like a reversal but did not repeat, and the original plan works in all nine trials |
| A1-099 | **Reversal with a weak point.** It repeated on new seeds, but the plan favoured at +12.5 cm failed there in continuous execution |
| A1-003 | **Ceiling rule.** The target move fails at −12.5 cm with the rule and works without it |
| A1-063 | **Counterexample.** Contact-free with the rule, touches something without it |
| A1-001 | **Counterexample.** Fails at −12.5 cm with and without the rule |

A1-003, A1-063 and A1-001 are the first cases by number in their class. The others were picked by hand from the retested scenes.

## 9. Checks

- **Reproduction.** 1,796 trials overlap P3 (1,214 on A1, 582 on A0). All match exactly.
- **Independent recount.** A second analysis was written from the protocol before its author saw the first one. It gives the same verdicts and no differing count or estimate. 77 bootstrap limits differ slightly from random resampling.
- **Other ways of counting.** The main A1 results keep their direction when scenes with repeated layouts are grouped and when training layouts are removed. On A0 without layouts shared with A1, the fixed-plan gain is 4.7 pp [0.3, 10.0].
- **Stricter intervals.** Every verdict is the same at the 98.33% level, where that level applies.

## 10. Limits and deviations

- One robot, one simulator, one benchmark planner. No claim is made about hardware.
- Outcomes are deterministic for a seed, and different arm-solution seeds often give the same solutions. Three trials per plan is weak evidence for a single scene.
- C and D share some trials, so their results are not independent.
- The plan bank holds at most six plans, chosen by a fixed rule. Better plans may exist outside it.
- Another low-priority job from the same account ran on the server during part of A1. CPU limits are therefore slightly noisy. The five policies of one query ran close together to limit this.
- A0 was started before the analysis lock, blind (amendment PA33). No A0 outcome was read before the lock.
- Section 5's failure reasons and the pooled-attempt comparison in section 3 are descriptive and were not verdict rules.
- The attached instructions name Opus 5.5. The user's message names Opus 5.6, which was used throughout.

## 11. The single next experiment

**Repeat the frozen plan bank (part C) and the reversal retest with the ceiling rule relaxed**, on the same 144 scenes, heights and seeds.

The largest effect found here comes from that rule, and it was relaxed only for the original plan. If the reversals disappear without it, plan ranking depends on height only through a planner rule, and the case for height-aware selection ends. If they remain or increase, that case becomes stronger. It has not been started.

## 12. Files

| What | Where |
|---|---|
| Protocol and amendments | [height_verification_v1.md](../protocols/height_verification_v1.md) |
| Commands | [height_verification_commands.md](../tasks/height_verification_commands.md) |
| Threads, models, status | [task_log.md](../tasks/task_log.md) |
| Aggregate tables, figures | [height_verification_v1/](height_verification_v1/) |
| Code and tests | `src/vheight/hv/`, `tests/test_hv_*.py` |
| Raw rows, hashed manifests, case key | local only, not in Git; hashes in the task log and freeze file |
