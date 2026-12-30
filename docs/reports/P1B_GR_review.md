# Independent review P1B-GR: study of the height, second look of the history pilot

2026-12-31. Reviewer: Claude Opus 5.6 Medium, a fresh thread, read-only, own code from the raw rows. It wrote none of the work.

**Verdict: ACCEPT AFTER FIXES.** The primary result holds and follows the frozen rule, no run has to be repeated. Several explanations were stronger than the data.

**Recomputed and equal to ours:** the primary test (36 better, 129 equal, 3 worse, +19.6 [12.5, 27.4]; 162 against 149 solved; × 0.683), the second planner, the difference of the differences, JD8 against JXC8 (+1.2 [−1.2, 3.6]), bands, five times, relocations, easy scenes, the crash handled both ways, M1, M2, refused steps, the second look. *One difference:* 19 instead of 18 earlier pairs with a too bold picture. In one pair both sets are above 6 objects, which we count as one class.

| # | Finding | What was done |
|---|---|---|
| 1, high | "So these pairs are not just harder" does not follow: they are harder, and the control can hardly show a gap. The effect survives in a regression, 34 points [14, 53] | sentence removed, both facts and the regression reported |
| 2, high | "The search has to know the height" is too broad: nothing is lost below 8 cm of error, 0.55 m is a simple rival | said in the answer and in the project table |
| 3 | "Too careful costs more" depends on the measure: longer plans against missing plans | rewritten |
| 4 | The mechanism comes mostly from the too careful direction | added |
| 5 | "Time does not repair it" is half right: the gap in solved pairs falls from 19 to 13 | added |
| 6 | A refusal is no proof that the arm cannot do the step | wording |
| 7 | Three late plans, not one; one won pair is a near miss | corrected |
| 8 | "Only time" on easy scenes contradicts one shorter plan | corrected |

**Checked without a finding.** Arms differ only in the height of the search, no leak found by reading. The repair of the executor is correct. Its fault can have touched three other runs, all of the search at 0.55 m and all solved. Protocol frozen before the runs. JD8 as default is justified as "never clearly worse". Outgoing commits hold nothing private. Nine stored plans of its own choice replay with deviation 0.

*Not checked by the reviewer:* the contact model of the simulator, our negative controls, the command line, costs, literature, novelty of the scenes, the test suites, the first tables of the history pilot.

*For the record:* findings 1, 2, 3, 5 and 7 were checked again by the lead from the raw rows before they were used. The regression and the split of finding 4 were computed by the reviewers only.

## Re-check of the corrections, P1B-GR2

Another fresh thread, same model, own code. All numbers above confirmed, the regression as 33.7 [12.8, 52.6], the split as +50.5 [17, 79] and +13.1 [−5.5, 35]. Three wordings left, corrected as asked: "in both studies" was false for the longer plans, "inside band × density" and "side of 0.55 m" were missing.
