# Independent review P1B-HR: audit, history pilot, correction of 1A

2026-12-30. Reviewer: Claude Opus 5.6 Medium, a fresh thread, read-only, own code without our package, about 2 CPU minutes. It wrote none of the work.

| Piece | Verdict |
|---|---|
| [Audit of `p1b-final-v1`](p1b_audit_v1_report.md) | ACCEPT, minor fixes |
| [History pilot](p1b_history_v1_report.md) | ACCEPT AFTER FIXES: "stop" follows from the rule, several supporting statements were wrong or too strong |
| Correction of Project 1A (own branch) | ACCEPT |

**Recomputed from the raw rows and equal to ours:** five comparisons (JV8/XC8, JD8/JXC8, JA8/JXC8, JD8/JDr8, JVT8/JVN8) with their intervals; 755/226, 746/224, 970 and 979 placements; the error of the put-down along the approach (6.3 mm for targets, 3.7 mm for others, *too deep*, checked with own kinematics of the arm on 300 placements); all counts of the pilot; the runs of 1A.

| # | Finding | What was done |
|---|---|---|
| 1, high | "Splitting states would only repeat it" is contradicted by our own data: another order gives verified plans with 3 relocations in a pair that JD8 loses | sentence removed, result reported. Second look with 10 repeats: 4–5 of 10 against 0–1 of 10; JD8 with seeds 1 and 2 solves the pair itself |
| 2, high | "Four of 32 scenes" leaves out the corrected states. With them 7 of 32, 3.4 by chance. The constant correction also harms | added |
| 3 | "All five corrections find it": S1 finds nothing | corrected |
| 4 | "9 of 12 repeat one obstacle": the executor names candidates | 2 of 12, wording changed |
| 5 | Orders were hardly reached (21 of 329), H tried three | the negative is limited to hand directions |
| 6 | "Samples change more than histories" too strong | "at least as much", with interval |
| 7–9 | 30 refusals, not 38; 47 and 24 pairs, not 48 and 25; direction of the hand | corrected |
| 10 | the clock was read twice at the deadline (`hp/plan.py`) | read once |

*Not checked by the reviewer:* contacts and replays (no simulator), rows of six other methods, composed policies, low-roof tables, literature, stage 3. Stage 3 has its own review.

*For the lead:* the figure of the example shows the layout of one private scene without its name, as an earlier figure did. Kept: it is a random layout made by our generator.
