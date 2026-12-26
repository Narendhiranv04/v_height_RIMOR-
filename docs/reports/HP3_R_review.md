# HP3-R: independent review of the third height-planning study

Date: 2026-12-26. Reviewer: Claude Opus 5.6, not involved in the work. Reviewed: commit `1d1f744`.

## Verdict: ACCEPT AFTER FIXES

- **The numbers are right.** I recounted them with my own code. Almost everything agrees.
- **The runs are clean.** I found no dropped, repeated or selected pair.
- **Several explanations go further than the data.** The main ones: what the 2 × 2 study isolates, that all speed comes from the search, what "proved" means, and why the crowded scenes fail.
- **Verdict B with D (experimental study, more work first) is fair.** Fixes 1 to 7 need text only. The clean test for fix 1 needs a run.

## 1. Recount

Own reader, own bootstrap (20,000 draws over scenes). All of sections 3, 4 and 5 was recounted, and what the rows allow of 1, 6, 7 and 10.

| Item | Report | Recount |
|---|---|---|
| `main` M7/M6F; M7/M6 | 0.91 [0.83, 0.96]; 0.75 [0.64, 0.83] | 0.906 [0.829, 0.956]; 0.749 [0.643, 0.827] |
| `deep` M7/M6F | 0.62 [0.48, 0.75], 121/97 | 0.618 [0.482, 0.754], 121/97 |
| `main` M7X/M6G | 0.91 [0.84, 0.95], 287/287 | 0.909 [0.836, 0.953], 287/287 |
| `deep` M7X/M6G | 0.74 [0.59, 0.89], 116/106 | 0.743 [0.592, 0.889], 116/106 |
| Interaction, solved and time | +6.2 [1.1, 11.6]; −6.9 s [−11.3, −3.0] | +6.18 [1.14, 11.60]; −6.88 [−11.35, −3.01] |
| Same 295 pairs in five runs; 136 witnesses | yes | yes, identical sets |
| Posture changes; increases due to the board | 19 of 20; 15 of 18 | same |

Ablation, budgets, moves, execution time, work counts, 18/14 and 23/20 also agree.

**Mismatches**
- **21 of 26 misses "no set was ever found".** True for M7 and for M6F. M6 kept 32 sets on one of these pairs, without a sequence. Over all planners it is 20.
- **CPU split (section 10).** The total of about 45 h holds. The split does not: 41.6 − 14 leaves 27.6 h after the freeze, but the stored rows alone hold 31.0 h (28.5 methods, 2.5 witnesses). The 14 h seem to include the ablation and mounting hours, which are then listed again.
- **Largest interval difference:** 0.2 points (`main`, 23.43 s, upper limit 1.6 against 1.4). This is resampling noise.

## 2. Integrity

- **Pairing.** All nine method runs: same height, seed 0, budget, grammar, core and code within each pair. No crash, no duplicate, no rejected replay.
- **Missing pairs.** 10 and 6, in the two fair runs only. The earlier run against M6F has them: M7X was faster or tied at the cap on 14 of these 16, so nothing suggests that leaving them out helped M7X.
- **Freeze.** The commit is 1 s older than the first run. The two follow-up notes are also 1 s older than their runs. Event logs agree. All clocks are the author's own and nothing was pushed, so this is consistent but not externally proved.
- **Labels.** Post hoc parts are marked. One slip: section 2 of the frozen protocol was edited in the report commit (role of M6F). Frozen text should stay, with a note in section 9.

## 3. Must fix

1. **The 2 × 2 study does not isolate contact (sections 1, 5; research log).**
   - Evidence: `HandOnly` in `hypo.py` switches off two things: arm-object contact and the whole free-move check. The free-move check also tests arm against shelf, at the guidance height. So C has it at 0.55 m, D at the true height, A and B not at all.
   - The report says the interaction cancels this. It does not: the free-move knowledge itself changes with height, so it stays in (D − C) − (B − A).
   - Fix: write "contact and free moves at the true height". For the clean claim, run C and D without the free-move check on `low`.
2. **"What M7 gains is due to its search" is too strong (protocol 2; method 2 and 4).**
   - Evidence: `FastGuide.prefetch` batches only approach and lift. Carry, lower and retreat run one by one in M6F and M6G, but in batches in M7. M7 alone also postpones slow chains and hands its grasp and posture to the executor.
   - Size, from my test (section 5): one-by-one chains were 27% of M6G's guidance time. They could explain at most about 40% of the guidance gap there. So a real search gain remains, but part of it is software.
   - Fix: list these differences and correct "share all geometry". Batch the rest in M6G before any methods claim.
3. **"Ordinary scenes: 0.91" hides a split (sections 1, 4).**
   - Evidence, M7X/M6G on `main`, 95%: random layouts 0.84 [0.72, 0.91], the original generator 0.97 [0.91, 1.00]. On `deep`: dense 0.71 [0.56, 0.86], generator 0.90 [0.72, 1.05].
   - Fix: show the split. On the benchmark's own scenes no gain is shown.
4. **"The bottleneck is where to put things" is not shown (section 7; hypothesis 3 in the log).**
   - Evidence: in 5 of the 20 `deep` misses with a set, M7 never asked about a cell. Every order was refused because some object could not be picked. Every other one has hundreds to thousands of refused orders too.
   - Fix: say "order, access or storage; not separated".
5. **"Proves that no plan at any height can have fewer moves" lacks its conditions (section 4).**
   - It holds for this grammar and collision model: the target moves once, a level hand in 16 directions, objects as columns.
   - The 43 pairs come from 15 scenes and have one or two moves only.
   - Fix: add both facts to the sentence.
6. **"Most of the others need more moves" (section 1, item 5).**
   - Evidence: the bound proved none of the 26 misses impossible. All 26 runs ended at the time limit. Of the 18 also tried with five moves, M7 solved 14. The other 8 were not tried.
   - The five runs also share IK seed, motion code and executor, so their agreement is weak evidence of a ceiling.
   - Fix: "14 of 18 were solved with four or five moves; the rest is unknown".
7. **The switch is described, not linked to section 5 (sections 1, 6, 9: "a mechanism that explains it").**
   - Evidence: 24 old scenes, straight carries of the target only, found postures. The 20 changes are in 15 scenes, and half of them lie above 0.47 m, outside the 2 × 2 study. No test connects a switch to a pair that D wins.
   - The tiny median change is partly built in: the hand's share of each margin cannot depend on height.
   - Fix: "consistent with". Put the scope into item 2 of section 1. Better: check whether D's wins are pairs whose blocking set differs from that at 0.55 m.

## 4. Should fix

1. **The effect in section 5 sits in few pairs.** D is slower than B on 91 pairs and faster on 72, and the median difference is 0.03 s. The 18 pairs with the largest gains (10%) carry 81% of the mean. The scene sign test for the time interaction gives p = 0.18. Report this beside the mean.
2. **Section 5 uses the old planner M4, not M7X.** Say so. On the same 178 pairs M6, M6F and M7 each solve 165; D solves 161.
3. **"Wrong contact knowledge is worth nothing."** C − A is −1.1 points [−5.7, 3.2]. By the protocol's own rule this is unresolved, not equal.
4. **The ablation removes only parts that do not help.** Best-first sets, cell fields and hints to the executor were never tested alone. So it is unknown which one gives the gain.
5. **"The gain grows with the number of moves" is not steady.** On `deep` the ratio M6G/M7X is 0.98, 1.34, 2.46 and 1.89 for 2, 3, 4 and 5 moves. The last two rest on 39 pairs from 20 scenes.
6. **Losses of the recommended method are missing.** Section 7 covers M7 against M6F. M7X against M6G: 12 pairs won and 2 lost on `deep`, slower on 23 pairs there and on 43 of `main`.
7. **"+5 points: yes, at every budget" on `deep`** is true for the estimates. The lower limits are 1.5 and 2.2 points at 5 s and 93.72 s.
8. **The first figure shows the comparison the report withdraws** (M7 against M6F). Add the curve of M7X against M6G and put it first.
9. **Hard to read for an outsider.** About a dozen method names, and terms such as "guidance", "grammar" and "arm ceiling" are not explained. "Reach only" also includes room for the hand. The target is not marked in the film figures.
10. **The proof text in `planar.py` has a gap.** The source's step can reach 4.5 mm (it rounds the count down), more than the 4 mm grid. The conclusion still holds, because a blocked grid point stands for a disc of over 3 mm. Correct the argument.

## 5. Is M6G the strongest reasonable baseline?

**Probably close, not shown.** I tried one simpler change: M6G that also postpones slow chains, as M7 does. Seven `deep` pairs with three or more moves, drawn by hash from those both methods had solved in under 60 s (M6G), back to back on one core:

| 7 pairs, 0.15 CPU-hours | M7X | M6G | M6G, slow chains postponed |
|---|---|---|---|
| Sum of time to first plan (s) | 119 | 156 | 236 (one miss) |

- **My change made M6G worse.** This supports the report. The sample is small and selected.
- **Still open:** batched carries, hints to the executor, and M6's limits of 12 cells and 60 questions, which were set for three moves and not retuned for five.
- **Checked and fair:** clock, replay charge, IK starts, executor, fallback sequences. Early stopping by proof acts only after the first plan.
- **Reuse of pairs is harmless.** On the 78 `deep` pairs outside the ablation the ratio is 0.79 [0.61, 0.96] (95%).

## 6. Other claims

- **Lower bound.** I recomputed it for all 134 scenes with a plan, with my own connectivity code. It never exceeds a found plan, and it confirms all 25 cases with a stop by proof. The hand model matches the source function.
- **REAP.** Described honestly: no run, and reuse over many queries is admitted. Add that the 11 to 43 s come from the author's own table builder, not from REAP's code.
- **Verdict.** "Not a methods paper yet" is right. "Prospectively confirmed" fits the interaction as run, not "contact alone" (must-fix 1).

## 7. Not checked

- The 39 old misses of v2, the four traced regressions, the 11 to 43 s tables and the mounting counts: no raw rows were given.
- No stored trace was replayed. I relied on the replay recorded in each row.
- Whether the bootstrap over scenes is wide enough for `deep`: three scenes carry 41% of the total time gain.
