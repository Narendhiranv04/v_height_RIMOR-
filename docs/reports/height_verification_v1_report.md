# Does shelf height change which rearrangement plan is best?

**Study:** [`rimor-height-v1`](../protocols/height_verification_v1.md), height only (u = 0). **Date:** 2026-12-23. **Lead:** Claude Opus 5.6, high effort.
All numbers come from [key_tables.md](height_verification_v1/key_tables.md), [posthoc.md](height_verification_v1/posthoc.md) and the CSV files beside them.

## 1. Verdict

**Shelf height has a real effect in this benchmark, but the study does not support building height-aware plan selection.** Relaxing one rule of the benchmark planner removes the whole gap between low and high shelves that remains under the stronger search (A1: 25.8 to −8.5 pp).

Success means a contact-free verified execution of the original plan, unless stated. A1 is the main tier (120 scenes, 96 of them with relocations). A0 is a smaller benchmark that was already studied before this work (60 and 48). Brackets are 95% intervals; pp = percentage points.

| Question | Answer | A1 | A0 |
|---|---|---|---|
| How much of the gap between +12.5 and −12.5 cm is left after a stronger search? | **Most of it in a single trial:** 84% [66, 104] on A1. Pooling eight attempts removes about 60%, at about 411 CPU s per scene at the low shelf | 30.6 → 25.8 pp | 27.6 → 25.5 pp |
| Beyond that, do early exits explain it? | **No on A1; at most a minor part on A0.** Removed by trying every arm solution | −0.6 pp [−3.1, +2.2] | +3.0 pp [0.0, +7.4] |
| What explains the low-shelf loss? | **Mainly the planner's ceiling rule,** of the gap that remains under the stronger search. Gain at −12.5 cm without it | +34.3 pp [24.6, 43.9] | +24.6 pp [11.1, 37.8] |
| Is a better fixed plan enough? | **Modest gain only.** Fixed plan against original, held-out seeds | +5.3 pp [2.6, 8.0] | +4.8 pp [0.2, 10.0] |
| Does choosing a plan per height beat the fixed plan? | **No relevant gain** (threshold 5 pp; whether it is above 0 on A1 is borderline) | +0.9 pp [0.0, 2.1] | +2.1 pp [0.4, 3.9] |
| Does the plan ranking ever reverse with height? | **Yes, in a few scenes.** Candidates that reversed again on new seeds | 6 of 8 | 0 of 3 |
| Does switching plans beat retrying at equal CPU? | **Unresolved; no gain shown.** Against the best retry schedule. This says nothing about whether height matters | −0.2 pp [−3.7, +3.1] | 0.0 pp [−5.5, +6.0] |

**Scientific signal.** Under this planner and these search limits, height can reverse which of two plans is solved. Eleven of 144 scenes qualified (at least 2 of 3 trials against at most 1 of 3). Six reversed again on two new seeds; about one would by chance if height had no effect. Four of them did so in every trial. In four of the six, the low-shelf failure reached a path-search limit, so more search may remove it. All six are in A1. A0 has too few candidates to count for or against.

**Algorithmic benefit.** None was demonstrated. Even the optimistic comparison, which scores plans on the trials used to choose them, gives per-height choice only +1.9 pp on A1 and +2.6 pp on A0.

**Dependence on the simulator.** The low-shelf loss depends strongly on this planner. Its ceiling rule forbids any part of the arm above the tallest object plus 0.10 m over the shelf. The rule is deliberate, is not a shelf surface, and is not a bug. Without it a height effect remains, but it changes direction on A1: the high shelf becomes the harder one, 13.9 pp [6.6, 21.3] below nominal. The rule was relaxed only for the original plan, so we do not know whether the six reversals survive without it.

**Recommendation.**
1. Do not build height-aware plan selection on this evidence.
2. Decide first whether the ceiling rule belongs in the task. It matters more than anything else tested.
3. Better plans than the original exist, but they are not yet cheap to find. A chooser that has already tried the plans in the same scene gains about 5 pp. We have no method that achieves this at equal cost.
4. More motion search helps at low shelves but did not close the gap at any budget tested.

**Formal verdicts** (names and rules from the protocol; the same at the 98.33% level where it applies)

| Verdict | State |
|---|---|
| Search explains most of the gap | Not supported |
| Search closes the gap | Not supported |
| A better common plan suffices | Supported. It means only that the best fixed plan beats the original and that per-height choice adds less than 5 pp to it. It does not mean that the plan is good enough |
| Plan ranking depends on height (signal) | Supported |
| Height-aware selection is supported (benefit) | Not supported |
| Switching has algorithmic value | Unresolved |
| Low-height loss is mainly a planner-rule effect | Supported, of the gap that remains under the stronger search |

## 2. What was run

| Part | Question | Jobs |
|---|---|---|
| A | Original plan at 7 heights, default and 4× arm-solution search (`ikB4`), several seeds | 7,200 |
| B | Which grasps disappear, on 24 scenes | 1,550 |
| C | Up to six fixed plans per scene at −12.5, 0 and +12.5 cm, three seed pairs | 7,776 |
| D | Five retry or switching policies with equal CPU limits | 2,160 |
| F | Original plan with one planner rule changed at a time | 1,716 |
| Retest | Both plans of the 11 selected reversals on two new seeds, stronger search | 132 |
| E | Continuous execution instead of a reset between relocation and target; the same plans plus 11 matched controls | 99 |

432 jobs belong to both A and C and ran once, so 20,201 distinct jobs were planned and all 20,201 finished. There were no harness errors, unknown rows, missing keys or exclusions. The main runs used 201 CPU hours over 17.3 hours of wall time with at most 12 workers.

**What was already known.** All P3 results had been inspected before this study was designed, and A0 is a previously studied benchmark. The new trials test P3's height finding more closely; they are not a blind discovery. The reading rules were adjusted after simulations on synthetic data (PA14 to PA19), before any new outcome.

The rules, scenes, plans and job lists were fixed before launch (code `55e6b34`). The analysis code was locked at `ce7c032` before any new A1 or A0 outcome was read. "Stronger search" below means four times the arm-solution budget; the figures call it `ikB4`, and they call the ceiling rule the "planner slab". A trial without a witness means that a bounded search failed. It never shows that the task is impossible.

## 3. The height effect and motion search

![Height curves, A1](height_verification_v1/figures/height_curves_A1.png)

- **Low shelf.** Under the stronger search, −12.5 cm loses 34.6 pp [25.3, 43.7] against nominal on A1 and 27.1 pp [16.0, 38.6] on A0.
- **High shelf.** The loss at +12.5 cm is small on A1, 8.8 pp [1.2, 16.4], and not visible on A0, 1.6 pp [−7.5, 10.7].
- **Stronger search helps at −12.5 cm** by 8.4 pp [3.3, 13.7] on A1 (for one seed pair, 12 scenes gained and 4 lost), but it also helps at +12.5 cm. The gap falls by 4.8 pp [−1.0, 10.7], so even that reduction is uncertain.
- **If contact is allowed,** the gap is smaller (15.3 pp) and the stronger search removes 8.5 pp [2.9, 13.8] of it. More than half still remains.
- **Many retries remove more.** Pooling eight attempts, 54% of A1 scenes have a witness at −12.5 cm, 80% at nominal and 66% at +12.5 cm. The gap falls from 29.5 pp for one attempt to 11.6 pp [3.0, 20.0], and on A0 from 28.2 to 14.3 pp [4.3, 25.8] (intervals from the [final review](HV7_final_review.md)). This is a union of attempts, not a trial rate, and is descriptive.
- **But they do not close it.** Against nominal, the pooled low-shelf loss on A1 is still 26.2 pp. With the real limit of 93.72 CPU s, the best retry schedule leaves a gap of 25.9 pp on A1 relocation scenes and 20.4 pp on A0.
- **Low-shelf results are unstable.** Under the stronger search, changing only the path-planner seed changes contact-free success in 43 of 120 scenes at −12.5 cm, against 13 at nominal. With contact allowed it is 9 and 3. Much of the instability is therefore whether the motion touches something.

![Failure stages, A1](height_verification_v1/figures/failure_stages_A1.png)

On A1 the target move is the most common failing stage among scenes that work high but not low: 25 of 41 with default search and 17 of 36 with the stronger one (seed 7). Contact accounts for 6 and 11, and relocations for the rest. On A0 it is 8 of 18 and 6 of 15.

Early exits between actions cannot explain this: P3 logs show the same asymmetry for scenes with no relocation and for the target move tested alone ([HV-1](HV1_p3_recount.md)). Early exits inside a grasp were tested by trying every arm solution. Together with the stronger search this removes 3.1 pp [−3.8, 10.3] of the default gap on A1 and 7.4 pp [−1.7, 17.0] on A0.

## 4. Geometry

![Modified checks, A1](height_verification_v1/figures/modified_check_gap_A1.png)

**Low shelf: direct evidence for the ceiling rule.**
- Without it, 46 A1 scenes gain a contact-free witness at −12.5 cm and 5 lose one.
- The loss against nominal, with the rule relaxed at both heights, is then 5.4 pp [−0.9, 11.7]. On A0 it is 7.6 pp [−4.7, 19.8]. A smaller low-shelf loss may remain. If contact is allowed, the A1 loss is 0.6 pp [−3.6, 4.9].
- With one reference cylinder, 224 of 607 nominal grasps disappear at −12.5 cm. 214 of them return without the rule ([HV-3](HV3_geometry.md)).
- In the 24 probed scenes, a ceiling-only obstruction was recorded for 123 of 182 lost target grasps in the uncluttered test.

**High shelf: different cause.** None of the 209 lost reference grasps return without the rule. The arm meets the shelf floor and the cabinet base. Relaxing the rule changes nothing overall at +12.5 cm (0.0 pp [−2.5, +2.5]), and the gap then points the other way on A1: −8.5 pp [−15.6, −1.8]. Against a nominal shelf that is also relaxed, +12.5 cm loses 13.9 pp [6.6, 21.3] on A1 and 6.6 pp [−3.2, 16.5] on A0.

![Grasp overlap](height_verification_v1/figures/grasp_overlap.png)

At ±12.5 cm the original planner reaches 404 reference grasps each, but only 297 are shared. The equal totals are a coincidence and hide a different set of grasps.

Two audits support the grasp probes. Checking with the commanded finger opening instead of the default one changed almost no grasp verdict. All 43 replayed plans ran as planned, 40 of them without contact.

Results without the rule describe a different planner under the same physical checks. They do not show that removing the rule is wise.

## 5. Fixed plans, plans per height and reversals

![Held-out gain, A1](height_verification_v1/figures/held_out_gain_A1.png)

- **The fixed plan is chosen per scene from trials on that scene.** The gain shows that better plans exist. It does not give a method for finding them in a new scene. One simple rule for all scenes (always use the first alternative in the bank) loses 11.0 pp [5.7, 16.5] on A1.
- **The alternatives are not better in general.** The best single alternative gains only 1.0 pp [−3.4, 5.2] over the original on A1 and 2.6 pp [−3.5, 8.9] on A0. The gain comes from choosing between the original and the alternatives.
- **It does not close the height gap.** On held-out seeds the gap goes from 33.1 pp for the original plan to 31.5 pp for the fixed plan on A1, and from 33.8 to 37.1 pp on A0.
- **The A0 gain is fragile.** Its lower limit is close to 0, and the 98.33% interval is [−0.8, 11.3].
- **With contact allowed** the results are similar: +4.8 pp [2.1, 7.7] for the fixed plan and +0.8 pp [−0.1, 2.0] for choosing per height on A1.
- **Coverage is limited.** With default search on A1, 33 of 96 scenes have a plan that works in at least two of three trials at every height. 5 have only different plans for different heights. 58 have at least one height where no plan in the bank is that reliable.
- **The first-defined comparison (P2)** gives −1.1 pp [−2.7, +0.5] on A1 and +0.2 pp [−2.6, +3.0] on A0. It handicaps per-height choice, which sees fewer trials, so the verdict uses the version that breaks ties with all heights.
- **The largest bar in the figure is not a gain.** "Height-specific information in the trials", +15.4 pp [12.1, 18.7] on A1, compares plans chosen from trials at the test height with plans chosen from trials at another height. It can be above 0 without any change of ranking. The protocol requires it for the signal verdict but not as proof.

![Plan matrices, A1](height_verification_v1/figures/crossover_matrices_A1.png)

The figure shows the first round only; the retest is in [posthoc.md](height_verification_v1/posthoc.md).

**The retest.** Eleven scenes qualified, and at least four had to reverse again.

| Count | Observed | Expected if height had no effect |
|---|---|---|
| Reversed again (the rule fixed in advance) | 6 of 11 | 0.9 |
| Reversed again in every trial | 4 of 11 | below 0.1 |
| Plan A's advantage over plan B was larger at the low shelf than at the high one | 9 of 11 | 4.0 |

Cautions:
- In four of the six, the plan that fails at the low shelf reached a path-search limit in both retests.
- In the same four, some low-shelf grasps were rejected by the ceiling rule by name. The planner also has a combined "out of reach or hits the structure" message that can hide this rule.
- In all five scenes that did not repeat, the plan that had mostly failed at the low shelf found a contact-free witness there under the stronger search. Low-shelf failures are sensitive to search effort.
- If contact is allowed, five of the six reverse again (not A1-051).
- The two new seeds agreed in 58 of 66 cells, so they are weak replication.
- In the first round, 11 apparent reversals are fewer than shuffled height labels give (about 26). That comparison assumes height has no effect at all, so it is descriptive only.

## 6. Switching plans at equal CPU

![Success against CPU, A1](height_verification_v1/figures/success_vs_cpu_A1.png)

- At the full limit (93.72 CPU s) all five policies end within about 2 pp on A1 and 1 pp on A0.
- Switching gains 2.0 pp [−0.5, 4.7] over one retry schedule (R3) on A1, a borderline result. At half the limit that difference is 2.8 pp [1.0, 4.7], but it is 0.6 pp [−1.5, 2.7] against simple reseeding, the best schedule. The advantage therefore comes from a weak comparison policy. With the stronger search on both sides (S2 against R2), the difference is −0.1 pp [−2.5, 2.3] on A1 and +0.1 pp [−5.6, 6.4] on A0.
- At −12.5 cm switching gains 8 A1 scenes and loses 5 against reseeding. The interval is wide: +2.9 pp [−4.4, +10.1].
- Against the best schedule, a gain of 5 pp is excluded on A1 but not on A0. The formal state is **unresolved**.
- With contact allowed the A1 difference is −0.5 pp [−3.6, 2.6].
- None of this shows that height matters or does not matter. Trying different plans could help at every height.

## 7. Continuous execution

The benchmark resets the robot and scene before the target move. We repeated 99 cases without that reset. The contact-free outcome agreed in 93 (68 of 72 on A1, 25 of 27 on A0). Ten runs never reached the target move; where it was attempted, agreement is 83 of 89. In four cases the target move worked after a reset but not in continuous execution, and two cases differed only in contact.

The planner follows a slightly different branch rule after a real relocation. A reset run that tries every arm solution is therefore the fairer comparison. It agrees with the continuous target move in 63 of 65 cases on A1 and 22 of 24 on A0.

**Four of the six reversals also appear in continuous execution. A1-099 and A1-051 do not.** This check covers one seed.

## 8. Examples and counterexamples

Case numbers can be traced with a private key that is not in the repository.

| Case | What it shows |
|---|---|
| A1-037 | **Clean reversal.** P1 works low in 3 of 3 trials and never high. P2 does the opposite. Both repeated on new seeds and in continuous execution. No plan in our bank passed two of three default trials at every height |
| A1-051 | **Reversal without practical value.** P1 and P3 reverse, but P5 works in all nine trials. The reversal disappears in continuous execution and when contact is allowed |
| A1-066 | **False alarm.** It looked like a reversal but did not repeat, and the original plan works in all nine trials |
| A1-099 | **Reversal with a weak point.** It repeated on new seeds, but the plan favoured at +12.5 cm failed there in continuous execution |
| A1-003 | **Ceiling rule.** The target move fails at −12.5 cm with the rule and works without it |
| A1-063 | **Counterexample.** Contact-free with the rule, touches something without it |
| A1-001 | **Counterexample.** Fails at −12.5 cm with and without the rule |

A1-003, A1-063 and A1-001 are the first cases by number in their class. The others were picked by hand from the retested scenes.

## 9. Checks

- **Reproduction.** 1,796 trials overlap P3 (1,214 on A1, 582 on A0). All match exactly.
- **Independent recount.** A second analysis was written from the protocol before its author saw the first one. It gives the same verdicts and no differing count or estimate. 77 bootstrap limits differ slightly from random resampling.
- **Final review.** A new reviewer recomputed the headline numbers from the raw rows and found no difference. It asked for wording changes, which are included here ([HV-7](HV7_final_review.md)).
- **Tests.** 324 tests on the laptop (none failed, 32 skipped) and 161 on the server before launch (none failed, 2 skipped).
- **Other ways of counting.** Grouping repeated layouts changes no main result. Without training layouts, the A1 gap (24.3 pp), the fixed-plan gain (5.4 pp), the per-height gain (0.8 pp) and the ceiling-rule result keep their direction. Two small differences do not: the part of the gap removed by stronger search goes from +4.8 to −0.1 pp [−6.2, 6.2], and switching against the best schedule from −0.2 to +1.3 pp [−3.0, 5.6].
- **Stricter intervals.** Every verdict is the same at the 98.33% level, where that level applies.

## 10. Limits and deviations

- One robot, one simulator, one benchmark planner. No claim is made about hardware.
- Outcomes are deterministic for a seed, and different arm-solution seeds often give the same solutions. Three trials per plan is weak evidence for a single scene.
- C and D share some trials, so their results are not independent.
- The plan bank holds at most six plans, chosen by a fixed rule. Better plans may exist outside it.
- Another low-priority job from the same account ran on the server during part of A1. CPU limits are therefore slightly noisy. The five policies of one query ran close together to limit this.
- P3 rows were not reused, although the first protocol planned it. All trials were run fresh, and P3 served as an exact comparison (PA25).
- A0 was started before the analysis lock, blind (amendment PA33). No A0 outcome was read before the lock.
- Section 5's failure reasons and the pooled-attempt comparison in section 3 are descriptive and were not verdict rules.
- The attached instructions name Opus 5.5. The user's message names Opus 5.6, which was used throughout.

- There are no outstanding blockers.

## 11. The single next experiment

**Repeat the frozen plan bank (part C) with the ceiling rule relaxed**, on the same 144 scenes, heights and seeds. Retest the 11 old pairs and any new candidates on fresh seeds.

The largest effect found here comes from that rule, and it was relaxed only for the original plan. Two outcomes would matter:
- **The reversals disappear.** Then plan ranking depends on height only through a planner rule, for this planner, bank and height range.
- **The reversals remain, and choosing per height gains at least 5 pp on held-out seeds.** Then the recommendation changes in favour of height-aware selection. Reversals alone are not enough.

Part C took 57 CPU hours for its 7,344 new trials, which is about 5 hours with 12 workers. The experiment has not been started.

## 12. Files

| What | Where |
|---|---|
| Protocol and amendments | [height_verification_v1.md](../protocols/height_verification_v1.md) |
| Commands | [height_verification_commands.md](../tasks/height_verification_commands.md) |
| Threads, models, status | [task_log.md](../tasks/task_log.md) |
| Aggregate tables, figures | [height_verification_v1/](height_verification_v1/) |
| Code and tests | `src/vheight/hv/`, `tests/test_hv_*.py` |
| Raw rows, hashed manifests, case key | local only, not in Git; hashes in the task log and freeze file |
