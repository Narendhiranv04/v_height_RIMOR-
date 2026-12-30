# Protocol `p1a-scale-v1`: is there a size of problem at which judging by networks could pay?

Project 1A. Written on 2026-12-29 before any of these scenes was planned on. Lead: Claude Opus 5.6. This is the pilot named as the last open step in the [research document](../p1a/RESEARCH.md), section 9.

**Reason.** On this shelf exact geometry costs 1 to 8 s per scene, a wrong proposal of a learned model costs a failed motion planning attempt. Learning can only pay where geometry is expensive and judging stays cheap. Both grow with the number of objects.

**What was planned and cannot be done.** 12, 18 and 24 objects on a *larger* shelf, places at one and two times the resolution, was the plan. The frozen networks were made for this shelf and its places and cannot be applied to others. A larger shelf or a finer grid is **not representable** without new networks, and no training is allowed here. So these conditions are reported as *not representable*, not as failed. A larger shelf would also leave the reach of this arm. What remains:

| Condition | Scenes | Heights |
|---|---|---|
| 12, 18, 24 other objects, present shelf and grid | 5 each, new, own names, checked against all earlier layouts | one per scene from a hash, 0.15 to 0.68 m |

If the generator cannot place 24 objects, the largest number that it can place is used and reported.

**Runs.** M7X and RIMOR with the height table (TA2), at most five relocations, 93.72 CPU s per pair, first verified plan, seed 0, one core each. 30 runs, at most 0.8 CPU h.

**Measured.** Geometry: CPU of the search of M7X, without execution and replay. Learning: CPU to judge the candidates in TA2, without geometry. Both per pair, mean over the five pairs of a condition. Solved pairs are listed and not compared: five pairs cannot carry it, and the networks were not made for such dense scenes.

**Rule.** A training study is recommended only if in some condition

1. the search of M7X takes more than 30 s on average, **and**
2. judging takes less than a third of that, **and**
3. a gain of the whole run is plausible: replacing the search by the judging, at the success rate that RIMOR's plans have here, would shorten the mean time to a verified plan.

Otherwise the recipe "RIMOR with height, trained on this shelf" is closed.

*2026-12-30, after the audit:* "TA2" above is a mistake. TA2 is RIMOR's networks alone; the version with the table, which the sentence describes, is **TB2**. The 15 runs were made with TA2. TB2, and the table alone (TD2) as control, were run afterwards on the five scenes with 12 objects, everything else as above. Condition, measure and rule are the same.

*2026-12-30, before publication: one sentence about the frozen networks was reworded for privacy. No condition, measure or rule was changed.*
