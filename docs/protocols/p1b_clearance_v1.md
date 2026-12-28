# Protocol `p1b-clearance-v1`: is checking the ends of the height tolerance better than keeping more distance?

Project 1B, secondary. Frozen on 2026-12-28, before any of the scenes below was opened.

**Why.** `p1b-margin-v1` found that a plan checked with the shelf 10 mm higher and 10 mm lower survives errors of ±8 mm more often (failures 26 → 7 of 60). It had left out the obvious rival: plan once, with 10 mm more distance to the shelf. The scenes were opened and the check had extra CPU. Here both get the same budget and new scenes.

**Pairs.** The first 60 of the 70 pairs of the track `error`: new scenes with 3 to 8 other objects, one height each between 0.17 and 0.66 m (scene list `62fc1489d3515066…`).

**Planners.** Same search (M7X, up to five relocations, seed 0), same total budget of 93.72 CPU s per pair.

| | |
|---|---|
| ordinary | first verified plan, 3 mm to the shelf |
| **clearance** | the same with 13 mm between shelf and arm, hand or carried object. This changes the margin on purpose and is named so everywhere |
| **checked** | the ordinary plan. If its trajectory fails at −10 or +10 mm, other motions for the same sequence, in what is left of the budget. If none is found in time the pair counts as not solved |

**Test.** Each joint trajectory is run unchanged with the shelf at *h* + *e*: *e* = ±2, ±4, ±6, ±8 mm (inside the tolerance) and ±12, ±16 mm (outside). A pair without a plan counts as a failure at every error.

**Measures.** Share of errors that a pair survives, inside and outside. Pairs that survive all inside. Solved pairs, CPU, relocations, duration.

**Rule.** *The check is worth going on with* only if checked − clearance, inside, is at least 5 points with a 95% interval above 0 (pairs resampled). *Otherwise the idea is dropped* and the larger clearance is recommended, if it is not worse than ordinary.

**No certificate.** Errors between the tested ones are untested.

Cap: 3 CPU h.
