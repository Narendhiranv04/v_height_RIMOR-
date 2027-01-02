# Research log, Project 1B

Newest first. Earlier history: [research log](../RESEARCH_LOG.md) and the log section of the [project document](../projects/1B_analytical_height_planning.md).

## 2026-12-31 to 2027-01-02, how exact does the height have to be

- **[`p1b-resolution-v1`](../protocols/p1b_resolution_v1.md) done.** 256 new layouts, one height each, the search of JD8 with the height as a parameter. **Five levels are too coarse** by the frozen rule: 32 worse, 5 better, +10.5 points [6.3, 15.4]. Nine levels undecided. [Report](../reports/p1b_resolution_v1_report.md).
- **Amendment 1, after the result:** 24 of the 32 losses repeat with another seed. High shelves rounded down lose 8 : 0 and up 15 : 0, down only as missing plans, up mostly as longer ones.
- **Too careful costs more than too bold**, also with the sign of the error swapped. Most of it is built in. The prediction "too bold means no plan more often" failed in the triples.
- **Rounding saves nothing**, nothing can be reused between layouts. No cache.
- **Theory:** propositions 15 and 16, nothing new in them, two sentences corrected by the critic before the freeze.
- **Old wording corrected:** JD8 and JXC8 can differ before the first plan. Nothing within 8 cm of 0.55 m was no tolerance.
- **For the robot:** [protocol only](../protocols/p1b_hardware_v1.md). Nothing measured, nothing run.

## 2026-12-30 and 31, after the final study

- **Study of the height, [`p1b-guidance-v1`](../protocols/p1b_guidance_v1.md), done.** 168 new pairs. True height against 0.55 m in the search of JD8: +19.6 points better minus worse [12.5, 27.4], 162 against 149 solved. Largest where other objects have to leave, nothing within 8 cm of 0.55 m. JD8 and JXC8 are equal here. [Report](../reports/p1b_guidance_v1_report.md).
- **Seen on the way:** a picture that is too careful gives longer plans, one that is too bold no plan, in this study. In the earlier one 6 of the 13 gains over a too careful picture were missing plans too. Not planned, and mixed with the height band.
- **Fault of the executor** found by one crash in 672 runs: an old entry in the queue dropped a state that had been made again. Repaired, permanent test.
- **History pilot, [`p1b-history-v1`](../protocols/p1b_history_v1.md): stopped by its rule.** One sure example, against our own planner, which another seed finds as well. [Report](../reports/p1b_history_v1_report.md), [independent review](../reports/P1B_HR_review.md).
- **Independent review P1B-GR** of the study of the height: numbers equal, nine replays of its own choice hold, explanations were too strong and are corrected. [Review](../reports/P1B_GR_review.md).
- **Final revision:** simulator suites 195 + 84 tests, host suite 603 (89 skipped), all passed. CPU: 28.2 of 32 h.

- **Audit** of the final study from the raw rows. A plan verified too late gave its motion and trace to the plan that counted. Corrected in tables, command line and planner. Robot times change by at most 3.6 s, nothing else does. 979 placements = 970 that count + 9 of late plans. [Audit](../reports/p1b_audit_v1_report.md).

## 2026-12-29 and 30

- **Diagnosis on opened pairs.** 30 of 143 plans of JV8 are longer than a plan known from any run: 19 because a posture was sampled late, 7 or 8 because the bound had cut a step too early, 3 never found again. The reviewer's counterexample is a permanent test.
- **Candidates.** JA8 (restart with one relocation less), JD8 (cut steps are asked again). Strongest simple rival on opened pairs: JV8 and then XL8. Slow postures from the start: no gain, dropped.
- **Mounting checked in the simulator:** the base plate is 0.12 m above the floor and the base does not move with the shelf. 0.434 m above the base plate is 0.554 m above the floor.
- **Frozen:** [`p1b-final-v1`](../protocols/p1b_final_v1.md), before the 264 new scenes were planned on.
- **Done.** All four planned tests pass. The choice of the sets gets no credit. The older search is faster on the held-out family. [Report](../reports/p1b_final_v1_report.md), [method](METHOD.md).
- **Corrected:** the picks in the bound do matter (+5 points), against the earlier ablation.
- **Independent review P1B-FR.** All main numbers agree. H3a was not at equal time, proposition 13 is false for JD8 (small constructed case, now a test), several sentences too strong. [Review and handling](../reports/P1B_FR_review.md).
- **After the review.** Two rivals that use all of the time: the restart is not better than a second planner, JD8 still is. The height control on 48 other scenes: clear with the Panda arm, not in the same shelf and not under the low roof.
- **Second review P1B-FR2**, with 12 difficult plans replayed in the simulator: numbers and replays hold. Found: XL8 wastes time on random sequences, JXA8 gives up early, placed objects stand 5 mm off the cell centre and not within 3.
- **Strongest rivals XC8 and JXC8.** Search over arrangements +7.9 points (was +10.0), JD8 at equal time +4.6 (was +5.4), the plain restart is worse than a second planner. In the transfer conditions the gain in solved pairs is not established.
- **Final revision:** simulator suites 191 + 47 tests, host suite 562 (87 skipped), all passed. CPU: 81.4 of 96 h with Project 1A.

## 2026-12-28

- **Relaxations on the failed pairs**, one at a time, no executor. Repeats add little, vacated cells little, more relocations a lot.
- **Method J built**: search over arrangements, bound from the clearance of the full arm at the given height. Development on opened pairs only: 9 of the first 12 failed pairs, 14 of 14 matched.
- **Frozen:** [`p1b-joint-v1`](../protocols/p1b_joint_v1.md) and [`p1b-clearance-v1`](../protocols/p1b_clearance_v1.md), before the new scenes were opened.
- **`p1b-joint-v1` done.** 150 new crowded pairs, 1,050 runs, no crash. All four planned tests pass: +13.3 points over M7X, +13.3 with the same choice of moves, +16.7 over my adaptation of a published idea, +9.3 for the true height. [Report](../reports/p1b_joint_v1_report.md).
- **Ablation, after the result:** more than five relocations matter most. The picks in the bound, the part with the proposition, hardly matter.
- **Independent review P1B-R.** Numbers confirmed. Proposition 12 was false for the program and is corrected. The comparison J2 was against slow listing, and J4 changed more than the height: two controls added, with their reading written down first.
- **Controls done.** M7X with lazily drawn orders solves 134, JV8 143: +6.0 points [2.0, 10.7]. Height with separate layers: +8.7 [4.0, 14.0].
- **Height and the scene:** in 63% of 30 scenes the size of the smallest closed set changes with the height, another seed changes it in 1 of 90 cases.
- **`p1b-clearance-v1` done.** Formally the check wins by 28 points. The cause is the fixed ready posture of the arm, too close to the board above at some heights for 13 mm. With 9 mm more distance no pair is lost and every plan survives ±8 mm (60 easy scenes, exploratory). **The check is dropped.** [Report](../reports/p1b_clearance_v1_report.md).
- **M7X unchanged** by the shared code: 16 of 16 opened pairs give the same sequences as before.
- **Final revision:** simulator suites 191 + 25 tests, host suite 540 (91 need the simulator and are skipped there), all passed. CPU of this assignment on Project 1B: 18.5 of 32 h, failed and development runs included.

## 2026-12-27

- **Start of the separate branch** from the common history `54756c3`, with the shared hooks `52febf9`.
- **Meter and diary** for the guided search (`src/vheight/p1b/probe.py`). Development on six opened pairs that M7S had solved: S and X give the recorded plans and candidates in 6 of 6.
- First observation from development, three pairs with a real table: a table of all straight motions costs 28 to 35 CPU s, with slow postures 87 to 127 s, and the solves themselves take 4 to 16 s.
- **Frozen:** [`p1b-table-v1`](../protocols/p1b_table_v1.md), before any run on a failed pair.
- **Dropped:** a lower bound on relocations that also asks whether the moved objects can be picked. It is stronger than the old one in 1 of 370 scenes ([theory](THEORY.md), proposition 3).
- **`p1b-table-v1` done: the library of motions is stopped.** A free table of the first-pass motions solves 1 more of 52 failed pairs than a new seed, 13 were needed. No matched pair is lost.
- **Frozen:** [`p1b-margin-v1`](../protocols/p1b_margin_v1.md), plans that survive an error in the height, and the reasons why crowded pairs fail.
- **`p1b-margin-v1` done.** Trajectories: 26 of 60 ordinary plans fail within ±8 mm of height error, 7 of 60 after a check at ±10 mm, with the same relocations: go on. Sequences chosen by height range: +1.4 and +7.9 points, below the 10 that were asked: dropped.
- **Why crowded pairs fail.** With places for free, 15 of 52 need more than five objects to leave or cannot be freed, 21 exactly five, 16 fewer. The guided search has gone through its sets after 5 s.
- **Added to the frozen protocol before it was run:** 14 failed pairs that need at most five objects to leave, with four times the budget.
- **Long runs done:** 12 of 14 stay unsolved. The other two were known from `p1b-table-v1`.
- Next, proposed only: clearance in planning against the check, new scenes, errors in all directions.
- **Independent review P1-R.** All numbers reproduced, frozen decisions confirmed. Corrected: "free motions do not help" was only tested for the first pass; the long runs had counted two known solves again; H6 holds by the criterion of the protocol; shares over all sets hid that three pairs hold 43% of them; two assumptions were missing in the theory.
- **Checks after the review.** Contacts at a wrong height are real overlaps, up to 4.5 mm. Told the right set of objects, the search solves the two late pairs in 31 s. With every motion free in all passes 0 of 5 hard pairs are solved.
- **Final revision:** simulator suite 191 + 19 tests, host suite 534 (69 need the simulator and are skipped there), all passed. CPU of this assignment: 10.8 h for this project, 14.9 of 16 h with Project 1A, failed and development runs included.
