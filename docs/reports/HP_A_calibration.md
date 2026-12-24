# HP-A part 2: at which shelf heights can the arm work at all?

Protocol `rimor-hp-v1`. No method was run and no evaluation scene was used. All numbers come from one isolated target in an otherwise empty shelf, plus the start check of six development scenes. Full table: [HP_A_calibration.csv](HP_A_calibration.csv). Code: `python -m vheight.hp.calibrate region`.

## Result

**Proposed operating region: 0.305 m to 0.68 m** (shelf-floor elevation; nominal is 0.55 m). It is set in `heights.REGION`.

**Rule.** Take the largest unbroken run of tested heights around 0.55 m where all of these hold:

1. The reference pose touches no structure, with the empty shelf and in all six development scenes.
2. The target can be picked from all 36 cells, for every target size that was tested at that height.
3. At least 57 of 60 fixed (start, goal) pairs (95%) get a complete plan.

The rule was written down after the 25 mm sweeps had been seen and before the 5 mm results. The ends are the last 5 mm steps that pass; heights between tested points are assumed, not proven.

| Height (m) | Reference pose | Cells pickable, typical / smallest / largest | Pairs with a complete plan | Median approach directions per cell |
|---|---|---|---|---|
| 0.05 | clear | 33 / 34 / 33 | 28/60 | 4 |
| 0.15 | clear | 36 / 36 / 36 | 42/60 | 6 |
| 0.25 | clear | 36 / 36 / 36 | 49/60 | 5 |
| 0.275 | clear | 36 / – / – | 57/60 | 6 |
| 0.30 | clear | 36 / – / – | **56/60** | 6 |
| **0.305** | clear | 36 / 36 / 36 | 59/60 | 6.5 |
| 0.31 | clear | 36 / 36 / 36 | 57/60 | 6.5 |
| 0.35 | clear | 36 / 36 / 36 | 58/60 | 7 |
| 0.425 | clear | 36 / – / – | 59/60 | 8 |
| 0.45 | clear | 36 / 36 / 36 | 60/60 | 8 |
| 0.55 | clear | 36 / 36 / 36 | 60/60 | 9 |
| 0.65 | clear | 36 / 36 / 36 | 60/60 | 7 |
| **0.68** | clear | 36 / 36 / 36 | 60/60 | 7 |
| 0.685 | clear | **35 / 36 / 35** | 57/60 | 7 |
| 0.70 | clear | 33 / – / – | 51/60 | 7 |
| 0.725 | clear | 30 / – / – | 36/60 | 6 |
| 0.775 | clear | 24 / – / – | 23/60 | 4.5 |
| 0.80 | clear | 23 / – / – | 23/60 | 4 |
| 0.825 | **hits the front step** | 0 | 0/60 | – |

"–" means that size was not run at that height. All three sizes were run at every fourth 25 mm step, at all eight 5 mm steps and at 0.4375 and 0.6625 m.

## What the numbers say

- **The upper end is sharp and has a clear cause.** Row 5 of the grid is lost first: 6 of 6 cells at 0.68 m, 3 at 0.70 m, none at 0.725 m. Row 4 follows at 0.775 m. From 0.825 m the arm's reference pose is inside the front step, so no scene has a valid start.
- **The lower end is soft.** The number of solved pairs falls slowly and is not monotone: 58 at 0.325 m, 56 at 0.30 m, 57 at 0.275 m, 49 at 0.25 m, then 46, 48, 52 and 42 down to 0.15 m. A difference of one or two pairs is within what another planner seed could change. Reading the lower end as "about 0.3 m" is fair; the third digit is not.
- **No gap inside the region.** All 25 tested heights from 0.305 to 0.68 m pass. Five of them lie off the 25 mm grid and were added to look for gaps.
- **A pair without a plan is unknown, not infeasible.** Planning used one seed, 1,000 iterations per free move (the source default is 5,000) and 68 starts per grasp for the inverse kinematics.

## What the model does physically when the shelf moves

The whole shelf, with cabinet base and front step, is moved rigidly. This stops matching a real mounting in both directions:

| Height | Effect |
|---|---|
| Below 0.55 m | The cabinet base sinks into the floor by 0.55 − h (245 mm at 0.305 m). What remains above the floor is a shelf on a shorter base. |
| Below 0.47 m | The front step (top at 80 mm at nominal) is completely below the floor, so the arm no longer has to avoid it. |
| Above 0.55 m | Cabinet and step float above the floor by h − 0.55 (130 mm at 0.68 m). A real unit would need a plinth of that height. |

These effects are not part of the rule, because the source gives no mounting bounds. **If the front step must stay, the lower limit is 0.47 m, not 0.305 m.** That is a decision for the lead.

## Limits

- One object in the shelf. In a filled shelf fewer grasps survive, so the region says where the arm can work, not where a task is solvable.
- The ceiling that the source places above the tallest object was set as if that object were 0.168 m high, the median of earlier scenes. A taller or shorter tallest object moves it.
- The 60 pairs were tested with the typical target size only.
