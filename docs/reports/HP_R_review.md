# HP-R: independent review of the height planning results

**Date:** 2026-12-24. **Reviewed:** [report](height_planning_v1_report.md) and [protocol](../protocols/height_planning_v1.md) at `62bbed1`. **Reviewer:** Claude Opus 5.6, wrote none of the code, protocol or report. "Low third" is the lower third of the heights.

## Verdict: ACCEPT AFTER FIXES

I could not break the data. Every solve count I recomputed matches, eight replays reproduce exactly, and I found no leak and no unfair difference between the two searches. The gain at low shelves on all pairs is real for these scenes.

Four statements in the report need correction. The most important one is the explanation: the stored rows already show that most low-shelf failures of the 0.55 m search are reach or shelf collisions with no other object involved. That makes "check reach at the real height" the leading explanation, not just a possible doubt.

## Must fix

**1. The primary result is weaker than "interval above 0" suggests.**
- The lower limit of [0.8, 10.4] depends on the random seed of the resampling. With 10,000 resamples and 300 other seeds it is exactly 0.0 in 97 of them and about 0.8 in the rest. With one million resamples it is 0.77, so the rule is met, but only just: 2.4% of the resamples are at or below 0, against a limit of 2.5%.
- Other standard methods include 0. A cluster-robust t interval gives [−0.2, 10.2]. A sign-flip test over scenes gives p = 0.11.
- Leaving out one scene moves the estimate between 3.4 and 6.0 points.
- The recount cannot notice this, because it uses the same generator and seed as the tables. Section 4 calls it "independent" without saying so.
- *Fix:* say that the frozen rule is met but the primary result is borderline, and that the evidence comes from the secondary comparison on all pairs (17 : 1, sign-flip p = 0.0005). State that the recount shares the seed.

**2. The "Why" paragraph is not supported as written.**
- *"8% against 45%"* mixes pairs with very different numbers of attempts. One pair gives 112 of the 482 attempts. Its scene has no other object at all, so every attempt is the same direct plan, and no method solved it.

| Low third, guided sequences | Planned at 0.55 m | Planned at given height |
|---|---|---|
| As reported | 39 of 482 (8%) | 59 of 132 (45%) |
| Each different sequence of a pair once | 39 of 354 (11%) | 59 of 121 (49%) |
| First guided sequence of a pair | 13 of 52 (25%) | 23 of 50 (46%) |
| Mean of the rates per pair | 37% | 66% |

- *"In 13 of the 17 pairs … never the winning cells and order"* is close to true by definition: had that sequence been tried, the pair would probably have been solved. The count of 13 is right. One of the 13 had the set only from a random sequence.
- *"Height decides which cells and orders work more than which objects must move"* does not follow from these numbers.
- *What the rows do show:* at the furthest stage reached, 300 of the 443 failed low-third sequences of the 0.55 m search were stopped only by arm reach, the shelf or a joint jump, with no other object named. Without the 112 repeats it is 188 of 331. For the given-height search it is 2 of 73.
- *Limit of this evidence:* in the 12 low-third pairs won, those attempts took only 193 of 1,125 CPU s; guidance took 697. Dropping them after the fact would save little. Whether a reach filter inside the search closes the gap is still open.
- *Fix:* replace the paragraph with the per-pair numbers and the reach finding, and move this doubt into the verdict.

**3. "Every fifth sequence is random" is wrong for what was run.**
- Over all pairs, 1,329 of 2,146 sequences of the 0.55 m search (62%) and 1,513 of 1,871 of the given-height search (81%) were random. The code also gives a random turn after empty passes and after 100 questions without a proposal.
- They were cheap and nearly useless: they gave the first solution in 2 and 1 pairs.
- The 59 of 132 and 39 of 482 leave the random ones out, and the report does not say so.
- *Fix:* give the real shares and say that the rates cover guided sequences only.

**4. The "separate search" with 300 CPU s is the given-height search itself.**
- It is the same method with another seed and 3.2 times the budget. All 6 pairs where it found a plan had already been solved by that method in the main run, 5 of them also by the 0.55 m search. The 2 others stayed unsolved in both.
- It still shows that the known-plan set misses solvable pairs, but it adds almost nothing to the 30 pairs already listed.
- *Fix:* name the method and state the overlap.

## Should fix

**5. "Clear at low shelves" holds on all pairs, not on the known-plan set.** Below 0.47 m:

| Set | Difference | Wins : losses | Sign test over scenes |
|---|---|---|---|
| All pairs (80) | +17.5 [8.4, 27.1] | 15 : 1 | p = 0.001 |
| Known plan (46) | +13.0 [2.0, 26.0] | 7 : 1 | p = 0.125 |

The gain is larger below 0.47 m than above on all pairs (difference of differences +15.5 [6.4, 25.5]), so the split itself is supported.

**6. The verdict hides the scene group.** Below 0.47 m the wins are 7 : 0 in `random`, 5 : 0 in `heldout_k3` and 3 : 1 in `upstream` (+5.1 [−5.7, 17.9]). For scenes from the original generator there is no clear gain, even at low shelves. This stands only in section 7 and belongs in the verdict.

**7. "Both beat the existing RIMOR plans" lacks its numbers.** The 0.55 m search against the six-plan bank is +16.7 [7.2, 26.7] on all pairs (38 : 8), but +8.3 [−1.6, 19.0] on the known-plan set (18 : 8). No table holds this comparison. It also answers the assignment's question whether a broader search alone is enough: it gives most of the gain over the bank on all pairs (30 of 46).

**8. Results promised in the protocol are missing from the text.**
- Earlier checkpoints, given height against 0.55 m: at 23.43 s 115 to 104 on all pairs and 96 to 93 with a known plan; at 46.86 s 138 to 119 and 113 to 105 (+6.7 [1.8, 11.8]).
- With the guidance cost removed, the full-budget difference does not change.
- The difference grows with distance from 0.55 m: +10.6 points per 0.1 m [3.3, 18.5] on all pairs, not clear with a known plan (+8.2 [−1.2, 18.1]).

**9. No multiplicity warning.** The protocol says the secondary results are uncorrected and descriptive. The report shows many splits and never says this.

**10. "Overtake the other two after about 20 CPU s"** needs its set. On all pairs both searches are ahead from about 15 s. With a known plan the given-height search is ahead from about 20 s and the 0.55 m search from about 25 s.

## Notes

- **Two of the 60 scenes contain only the target.** They test nothing about rearrangement. They cannot favour the choice of sequence in either search, but the scene table should mention them.
- **Second seed.** It rules out planner luck, not scene luck, and the report says so. The 0.55 m search solved 40 of 60 pairs with either seed, still below the 47 of the given-height search with each seed.
- **Post hoc checks.** The commit that describes them is one second older than the launch of the first. The order is right, and the report labels them as post hoc. The known data had been opened, so they are not confirmation on new scenes.
- **Commit metadata.** The committed files are clean, but the author field of the local commits contains a user name and a machine name. Check this before any push.

## What I checked

**Numbers.** I wrote my own script on the raw rows, without `metrics.py` or `recount.py`. These match the report: solves per method on all sets, thirds and scene groups; all wins and losses; the 0.47 m split; known-plan counts (95, 7, 18, 30, 30); joint move counts; solved with at most 0 to 3 moves; median time differences; the rescue breakdown; failure stages; second seed; longer budget; the ceiling runs without the rule; 720 finished solves with no rejected replay; 22.9 CPU-hours in the ledger. I did not recompute the runs with the ceiling rule or the sample-size estimate from raw rows. The only mismatches are items 3 and 10, and item 10 is minor. My intervals differ from the report by up to 0.8 points through the seed alone (item 1).

**Freeze.** The evaluation set, primary comparison, known-plan rule, interval and reading rule were committed at `f526702`, about eight minutes before the first solve. Section 11 has not changed since. All evaluation, witness and post hoc runs used the same code hash. The small code change inside the freeze commit only passes an option for heights outside the range.

**Fairness.** In the code the two searches differ in one value, the height of the hypothetical shelf. Seeds, caps, retries, stop rules, replay charge and motion planner are shared. Each solve ran in a fresh process, and the four solves of a pair on one core. The given-height search ran after the other in 141 of 180 pairs. I found no cache or file that carries over, so the order should not matter. A method gets objects, cells, goal, height, budget and seed; only the original sequence and the bank also get their frozen plans. I found no path from witnesses to a method.

**Replays.** I drew eight stored plans at random: four that only the given-height search found below 0.47 m, two of its other solves, one of the original sequence and one of the 0.55 m search. For each I ran the command-line replay and a second replay with my own contact scan at every physics step.
- All eight: contact-free, deviation 0.0 from the stored states, target at its goal, move count as recorded.
- Start: every object in its recorded cell, arm at the reference pose within 4e-10 rad, shelf floor at the requested height.
- My scan saw only hand to handled object and object to shelf floor.
- A replay at a height 1 cm higher is refused.
- In two plans a handled object turns quickly about its vertical axis for some tens of steps. The motion is smooth, with no jump or teleport.

**Wording and privacy.** Unsolved pairs are called unknown throughout, and move counts are called best found, not minimal. I found no host names, addresses, absolute paths, user names, emails or scene ids in the report, its tables and figures, the protocol or the HP reports.

**Compute.** 45 CPU s on the simulator host, one process at a time.

## Strongest alternative explanation

The 0.55 m search loses at low shelves mainly because it proposes moves the arm cannot make there, whatever the other objects do. The test that would decide it: the same 0.55 m search, plus a check at the given height that each proposed move is reachable with all other objects removed. If that closes the gap, the finding is about reach. If not, planning around the objects at the real height matters. Until then the safe claim is: **using the given height somewhere in the choice of the sequence helps at low shelves, on these scenes and at this budget.**
