# HV-7: final independent review of the height-verification report

**Reviewed:** commit `076ae2c`. **Reviewer:** Claude Opus 5.6, high effort, no sub-agents, no simulation. **Date:** 2026-12-23.

## Verdict: ACCEPT AFTER FIXES

The numbers are right, and the decision ("do not build height-aware plan selection on this evidence") survives every check I tried. The wording does not yet: one sentence contradicts its own figure, the reversal claim is stronger than the retest supports, and several sentences that the protocol makes mandatory are missing. All fixes are text or bundle changes. No new runs are needed. M = must fix, S = should fix, N = minor.

## Must fix

**M1. False sentence about failure stages (§3).** "Most scenes that work high but not low fail at the target move."
Evidence: true only for A1 with default search (25 of 41 and 23 of 45 for IK seeds 7 and 11). With stronger search on A1 it is 17 of 36 and 19 of 36. On A0 it is 8 of 18 at default and 6 of 15 or 6 of 17 with stronger search. The right panel of the figure above the sentence shows 17 of 36.
Replace: "On A1 the target move is the most common failing stage among scenes that work high but not low: 25 of 41 with default search and 17 of 36 with the stronger one (seed 7). Contact accounts for 6 and 11, and relocations for the rest."

**M2. The reversals do not all hold in continuous execution (§7, §8).** "The other two differed only in contact. The reversals are therefore not an artefact of the reset in general."
Evidence (raw rows, primary endpoint, one seed): of the six reversals, **four** also reverse in continuous execution (A1-028, 037, 087, 093). A1-099 does not, because its high-shelf plan fails. A1-051 does not, because its P3 becomes contact-free at −12.5 cm, which is one of the "only contact" mismatches. The report mentions A1-099 only. Also, 10 of the 99 runs never reached the target, so they agree trivially; where the target was attempted, agreement is 83 of 89.
Replace: "Four of the six reversals also appear in continuous execution. A1-099 and A1-051 do not. Agreement is 83 of 89 where the target move was attempted." Add the A1-051 result to its row in §8.

**M3. The reversal claim is too strong in the one-page verdict (§1).** "Height can reverse which of two plans works. Six of 144 scenes showed this in three trials and again on two new seeds, which meets the rule fixed in advance."
- "Works" means "was solved by a bounded search". The path-limit caveat (four of six) is only in §5.
- The rule is loose: at least 2 of 3 against at most 1 of 3, then "more often" on two seeds. Only A1-037 was 3/3 against 0/3 in the first round. Only **4 of 11** pass the original strict retest; 9 of 11 pass the directional one. PA16 requires both counts and the null to be reported; the report gives neither count and omits the retest null (0.9 of 11 expected).
- If contact is allowed, only five of the six reverse again (not A1-051).
- In all five scenes that did not repeat, the plan that had mostly failed at the low shelf then found a contact-free witness there with the stronger search (2 of 2 in four, 1 of 2 in A0-046). Low-shelf failures in this sample are therefore sensitive to search effort.
- The two retest seeds gave the same outcome in 58 of 66 cells, so they are weak replication (PA30).
- The signal verdict also needs P2-matched above 0 (+15.4 pp [12.1, 18.7]). The report never mentions it.
Replace: "Under this planner and these search limits, height can reverse which of two plans is solved. Eleven of 144 scenes qualified (at least 2 of 3 trials against at most 1 of 3). Six reversed again on two new seeds; about one would by chance if height had no effect. Four of them did so in every trial. In four of the six, the low-shelf failure reached a path-search limit, so more search may remove it."

**M4. Pooled attempts conflict with the headline (§1 row 1, §3, recommendation 4).** "Most of it. 84%" and "More motion search alone is not the answer".
Evidence, my bootstrap: on A1 the gap falls from 29.5 pp for one attempt to **11.6 [3.0, 20.0]** for eight, a reduction of 17.9 [10.6, 25.5]. About 60% is removed. On A0 it goes from 28.2 to 14.3 [4.3, 25.8]. The report gives "about 12 pp" without an interval, does not say that more than half is gone, and leaves this out of the verdict page.
Two facts already in the data support the recommendation and should be used: against nominal, the pooled low-shelf loss is still −26.2 pp [−34.2, −18.6]; and with a real limit of 93.7 CPU s, the best retry schedule still leaves 25.9 pp [15.4, 36.7] on A1 relocation scenes and 20.4 pp [8.2, 32.9] on A0.
Replace row 1: "**Most of it in a single trial** (84% [66, 104]). Pooling eight attempts removes about 60%, at about 411 CPU s per scene at the low shelf." Replace recommendation 4: "More motion search helps at low shelves but did not close the gap at any budget tested."

**M5. Mandatory protocol sentences are missing.**
- PA31, borderline: P2-pooled "above 0" on A1 has a lower limit of 0.0, and S1 − R3 "above 0" has −0.49. Both lie within 0.5 pp of the threshold and must be called borderline. The word is absent.
- PA20, switching: "this does not show that height matters" is absent from §1 and §6.
- PA20, ceiling rule: the claim must read "of the gap that remains under ikB4". §1 says "Most of the low-shelf loss comes from one rule". Suggested: "Relaxing the ceiling rule removes the whole ±12.5 cm gap that remains under the stronger search on A1 (25.8 to −8.5 pp)."
- PA7: S2 − R2 must stand beside S1 − R3. It is −0.1 pp [−2.5, 2.3] on A1 and +0.1 [−5.6, 6.4] on A0.
- PA5: the like-for-like comparison (reset with all arm solutions) is not reported. It agrees with the continuous target move in 63 of 65 on A1 and 22 of 24 on A0.
- Section "What was already known": say that all P3 results were inspected first and that A0 is a previously studied benchmark. "A separate, smaller check" hides this. The user's section 2 asks for it too.

## Should fix

**S1. Relaxing the rule does not remove the height effect (§1, §4).** PA23 asks for both directions against the relaxed nominal. Only the low side is given (−5.4 pp). The high side is **−13.9 pp [−21.3, −6.6]** on A1 and −6.6 [−16.5, 3.2] on A0. So on A1 the high shelf becomes the harder one. Add this, and change "not from the shelf" in the headline: the rule only bites because the shelf moves. Suggested: "not from the shelf structure itself".

**S2. "Suffices" is never explained (§1 row 4, §5).** The locked verdict is "A better common plan suffices: SUPPORTED". The report shows neither this name nor its meaning. Add: "The protocol calls this 'a better common plan suffices'. It means only that per-height choice adds less than 5 pp to it. It does not mean that the plan is good enough." Also add:
- the user's comparison 1, best alternative against original: +1.0 pp [−3.4, 5.2] on A1 and +2.6 [−3.5, 8.9] on A0. So the gain comes from choosing between the original and the alternatives, not from the alternatives being better in general;
- on A0 the fixed plan widens the gap, from 33.8 to 37.1 pp;
- the lower limit on A0 (0.2) is not robust: my resampling gives −0.0, and the 98.33% interval is [−0.8, 11.3].

**S3. Recommendation 3 promises too much.** "Look for a better common plan per scene. Expect about 5 pp." The 5 pp uses earlier trials on the same scene (six plans, three heights, two seeds). With equal CPU, trying the bank gives −0.2 pp against reseeding. Replace: "An oracle that has already tried the plans in the scene gains about 5 pp. We have no method that achieves this at equal cost."

**S4. "Do early exits explain it? No."** Fair for A1. On A0 the interval reaches 7.4 of 23.8 pp, and with contact allowed 5.2 [0.0, 11.8] of 13.6 pp. Write: "**No on A1; at most a minor part on A0.**" Say that this row measures the effect beyond the stronger search. Route 2, both changes against default, is 3.1 pp [−3.8, 10.3].

**S5. Sensitivity sentence is not quite true (§9).** "The main A1 results keep their direction ... when training layouts are removed." The gap reduction goes from +4.8 to −0.1 pp [−6.2, 6.2], and S1 − R1 from −0.2 to +1.3. P1, the fixed-plan gain, P2-pooled and the ceiling result do keep theirs. Name those and state the two that change.

**S6. A0 result of 0 of 3.** Three scenes cannot confirm or refute a rate: if the true rate were 6 in 11, none of three would occur about 9% of the time. Add: "A0 has too few candidates to count for or against."

**S7. Switching is slightly underclaimed (§1, §6).** Against the best schedule the A1 interval ends at +3.1 pp, so a gain of 5 pp is excluded there. A0 (+6.0) does not exclude it. Say so instead of only "not excluded". Keep the formal state UNRESOLVED and use that word.

**S8. "No common plan" depends on the default search.** A1-012 has no common plan by the 2-of-3 rule, yet its original plan passed 6 of 6 in the stronger retest. Write "no plan in our bank passed two of three default trials at every height" in §1 and for A1-037.

**S9. Next experiment (§11).** The choice is right: it is the test most likely to remove the signal, since four of the six low-shelf failures name this rule. Three corrections:
- "The case for height-aware selection ends" is too strong. It would end for this planner, bank and height range.
- Reversals that remain are not enough. The held-out per-height gain must also be read, and it must reach 5 pp to change the recommendation. Today even the in-sample gain is 1.9 pp.
- New candidates must be selected and retested on fresh seeds, besides retesting the old pairs. State the cost: part C used about 57 CPU h for 7,344 runs.

## Missing from what the user's section 7 (and 5) asks

- The eight named verdict states in the report itself; they are only in `key_tables.md`.
- The local commit hashes (launch, analysis, report) and the test result (161 run, 2 skipped); outstanding blockers, or "none".
- Contact-allowed results beside the main ones for plan choice, switching and the ceiling rule. For example, without the rule the A1 low-shelf loss is −0.6 pp [−4.9, 3.6] when contact is allowed.
- Raw gains and losses for the stronger search at −12.5 cm: 12 gained and 4 lost at seeds (7, 0) on A1.
- The default-finger against commanded-preshape audit (it changed almost no grasp verdict), and replay coverage (43 replays, all as planned, 40 contact-free).
- Deviations: no P3 row was reused (PA25), and the reading rules were changed after synthetic simulations but before any outcome (PA14 to PA19).

Present: the five requested plots, reconciliation, intervals, both tiers, layout sensitivities, independent recount, traceable examples with counterexamples, job counts, compute, recommendation and one next experiment.

## `bundle.py`

I reran it: output is byte-identical to the commit. The example rule is applied as described (first two cases by number per class, −12.5 cm, ikB4, seeds (7, 0)), and the report's three rule-chosen cases are correct.
- **S10.** `key_tables` drops the `note` column of `V_verdicts.csv`. That removes the mandatory slab and switching sentences from the public table. Add the column.
- **N1.** The privacy check scans only the output folder. It misses the report, logs, PNG metadata, hashes shorter than 32 characters and upper-case hashes, and it leaves the files in place on a hit. The message "no private identifier found" claims more than this.
- **N2.** `bad[0]` takes the first failing action only. When a relocation and the target both fail, the second is not shown. Say so in `posthoc.md`.

## Figures (all 15 opened)

No wrong number, clipping or hidden interval. Minor:
- **N3.** Figures say "planner slab" where the report says "ceiling rule", and "ikB4" is used without a definition. Use one name or add a line in the report.
- **N4.** `height_curves`: the title and axis say "verified" for the contact-free panel.
- **N5.** `held_out_gain`: "Height-specific information in the trials" (+15.4) is visually the largest effect and is not discussed in the text. Explain it (see M3) or readers will take it as the gain. The caption explains dotted lines that do not occur.
- **N6.** `crossover_matrices` show the first round only. Say that the retest is in `posthoc.md` and `C_confirmation.csv`.

## Privacy

Clean. I searched the 47 text files for every panel scene ID and for prefixes of its hashes, and for paths, IP addresses and email. None were found. I was not given the server's name, so for host names I can only say that the files use "server" and "laptop". The PNGs carry no text metadata. The hashes in the task log are of files and commits. The regular expression in `bundle.py` contains a generic dataset prefix, which identifies no scene.

## Recomputed from raw rows (own script, not `hv.stats`)

Estimates and counts all match; my interval limits differ by up to about 1 pp, as expected from a different random seed and 4,000 resamples.
- A1 and A0 rates at −12.5, 0 and +12.5 cm, both budgets, both endpoints; P1, default gap, reduction; both directions against nominal.
- Ceiling and all-solutions gains, gaps and the 46 / 5 / 43 / 26 split; seed instability 43 / 13 and 9 / 3; pooled attempts 65 / 97 / 79 of 120.
- Fixed − original, P2, pooled ties, in-sample gain, held-out rates by rule; common-plan counts 33 / 5 / 58 and 19 / 1 / 28.
- Crossover selection (8 + 3) and the retest, 6 of 11, scene by scene.
- All five policies at 1, 2 and 4 B; S1 − R1, S1 − R3, S2 − R2; 8 gained and 5 lost at −12.5 cm.
- Continuity: 93 of 99 (68 of 72, 25 of 27); four target failures and two contact differences.
- 20,201 distinct jobs, 432 shared, 201.1 CPU h, no unknown outcome.

Checked against tables only: grasp-map counts, 123 of 182 probes, layout sensitivities, P2-matched, 98.33% limits, parity counts, and the 77 interval differences of the recount.
