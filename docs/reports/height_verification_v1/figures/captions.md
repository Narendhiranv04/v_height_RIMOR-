# Figure captions

## height_curves_A0

**Verified rate by shelf height, before and after the stronger IK search**

Tier A0, n = 60 scenes, baseline plan. Points: IK seeds mean 7/11 at RRT seed 0. Bars: 95% percentile bootstrap over scenes within decision-length strata. Rates are weighted by the source tier's decision lengths. A trial without a witness is not shown to be infeasible.

## failure_stages_A0

**Where the same plan stops at −12.5 cm and at +12.5 cm**

Tier A0, baseline plan, IK seed 7, RRT seed 0. Counts of scenes, unweighted, no interval. Each scene is in one cell; outlined cells mean the same result at both heights. A failed stage means that the finite search found no witness there, not that none exists. Hatched: unknown.

## crossover_matrices_A0

**Every trial of the scenes selected as plan crossovers**

Tier A0. 3 of 3 selected scenes, first in the fixed hash order. P0 is the original plan; bold A and B are the selected pair. Default search, seed pairs (7, 0), (11, 1), (17, 2). Single trials, no interval. These scenes were selected for this pattern. If a plan's success did not depend on height, 7.9 of 48 scenes would show a crossover by chance; 3 do.

## success_vs_cpu_A0

**Contact-free success against CPU for the five retry policies**

Tier A0, n = 48 REPAIR scenes per height, weighted. B = 23.43 s. Only attempts finished inside the budget count; failed and interrupted attempts are charged. Curves carry no interval; paired differences with intervals are in D_contrasts. Solid: policies that switch plans. Seed pairs follow the frozen cycle.

## modified_check_gap_A0

**What the modified checks change**

Tier A0, n = 60 scenes, baseline plan, contact-free endpoint, ikB4, IK seed 7, RRT seed 0. Bars: 95% percentile bootstrap over scenes within decision-length strata. Modified checks break a rule of the planner or its search and never enter a primary rate. 'Planner slab removed' keeps every physical check.

## against_nominal_A0

**Change of success at each height against nominal height**

Tier A0, n = 60 scenes, baseline plan, contact-free endpoint, paired by scene and weighted by decision length. Left: mean of IK seeds 7 and 11, RRT seed 0. Right: ikB4, IK seed 7, RRT seed 0, n = 60. Bars: 95% percentile bootstrap over scenes within decision-length strata. If both sides are below 0, the gap between +12.5 and −12.5 cm can be near 0 although height matters.

## held_out_gain_A0

**Gain from choosing plans, measured on a seed pair not used for the choice**

Tier A0, n = 48 REPAIR scenes, up to six plans, three heights. Each choice uses two of the seed pairs (7, 0), (11, 1), (17, 2) and is scored on the third, over all three folds. Bars: 95% percentile bootstrap over scenes within decision-length strata. Dotted lines: intervals that also cover every completion of unknown cells. Grey band: ±5 pp, the smallest relevant difference. 'Height-specific information' (P2-matched) can be above 0 without any change of plan ranking, so it is no evidence of one. The hollow point reuses the trials it was chosen on and is not evidence.

## height_curves_A1

**Verified rate by shelf height, before and after the stronger IK search**

Tier A1, n = 120 scenes, baseline plan. Points: IK seeds mean 7/11 at RRT seed 0. Bars: 95% percentile bootstrap over scenes within decision-length strata. Rates are weighted by the source tier's decision lengths. A trial without a witness is not shown to be infeasible.

## failure_stages_A1

**Where the same plan stops at −12.5 cm and at +12.5 cm**

Tier A1, baseline plan, IK seed 7, RRT seed 0. Counts of scenes, unweighted, no interval. Each scene is in one cell; outlined cells mean the same result at both heights. A failed stage means that the finite search found no witness there, not that none exists. Hatched: unknown.

## crossover_matrices_A1

**Every trial of the scenes selected as plan crossovers**

Tier A1. 8 of 8 selected scenes, first in the fixed hash order. P0 is the original plan; bold A and B are the selected pair. Default search, seed pairs (7, 0), (11, 1), (17, 2). Single trials, no interval. These scenes were selected for this pattern. If a plan's success did not depend on height, 17.8 of 96 scenes would show a crossover by chance; 8 do.

## success_vs_cpu_A1

**Contact-free success against CPU for the five retry policies**

Tier A1, n = 96 REPAIR scenes per height, weighted. B = 23.43 s. Only attempts finished inside the budget count; failed and interrupted attempts are charged. Curves carry no interval; paired differences with intervals are in D_contrasts. Solid: policies that switch plans. Seed pairs follow the frozen cycle.

## modified_check_gap_A1

**What the modified checks change**

Tier A1, n = 120 scenes, baseline plan, contact-free endpoint, ikB4, IK seed 7, RRT seed 0. Bars: 95% percentile bootstrap over scenes within decision-length strata. Modified checks break a rule of the planner or its search and never enter a primary rate. 'Planner slab removed' keeps every physical check.

## against_nominal_A1

**Change of success at each height against nominal height**

Tier A1, n = 120 scenes, baseline plan, contact-free endpoint, paired by scene and weighted by decision length. Left: mean of IK seeds 7 and 11, RRT seed 0. Right: ikB4, IK seed 7, RRT seed 0, n = 120. Bars: 95% percentile bootstrap over scenes within decision-length strata. If both sides are below 0, the gap between +12.5 and −12.5 cm can be near 0 although height matters.

## held_out_gain_A1

**Gain from choosing plans, measured on a seed pair not used for the choice**

Tier A1, n = 96 REPAIR scenes, up to six plans, three heights. Each choice uses two of the seed pairs (7, 0), (11, 1), (17, 2) and is scored on the third, over all three folds. Bars: 95% percentile bootstrap over scenes within decision-length strata. Dotted lines: intervals that also cover every completion of unknown cells. Grey band: ±5 pp, the smallest relevant difference. 'Height-specific information' (P2-matched) can be above 0 without any change of plan ranking, so it is no evidence of one. The hollow point reuses the trials it was chosen on and is not evidence.

## grasp_overlap

**Reference-cylinder grasps reachable at −12.5 cm, at +12.5 cm, or at both**

Cells show grasps out of 32 (azimuth × level); panel titles give totals out of 1152. One reference cylinder, no other objects, IK budget default, IK seed 7. Deterministic map, not a scene sample, so no interval. It tests reach and approach only, not a complete transfer. 'Planner slab removed' is a modified check.
