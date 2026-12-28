# Height error: a larger distance to the shelf does the job

**Project 1B, secondary.** Protocol [`p1b-clearance-v1`](../protocols/p1b_clearance_v1.md), frozen before the 60 new scenes were opened. 2026-12-28. Lead: Claude Opus 5.6. [Tables](p1b_clearance_v1/tables).

## Verdict

**Do not go on with the check.** The planned comparison favours it, but for a reason that has nothing to do with the check. Planning with 5 to 9 mm more distance to the shelf keeps every pair solved, every plan survives all errors up to ±8 mm, and it costs no time. This second result is exploratory, on easy scenes, with distances chosen after the first one.

## The planned comparison

60 pairs, one budget of 93.72 CPU s. A pair without a plan counts as a failure.

| | Solved | Errors survived up to ±8 mm | Pairs that survive all of them | ±12 and ±16 mm | Mean CPU |
|---|---|---|---|---|---|
| ordinary, 3 mm | 60 | 98.8% | 91.7% | 85.4% | 2.6 s |
| **clearance**, 13 mm | **42** | 70.0% | 70.0% | 67.5% | 29.8 s |
| **checked** at ±10 mm | 59 | 98.3% | 98.3% | 89.2% | 7.5 s |

Checked − clearance inside the tolerance: +28.3 points [16.7, 41.7]. The rule asked for 5. **Formally the check passes.**

**Why this does not count.** All 18 pairs that the larger distance loses have shelf heights between 0.27 and 0.40 m. There the arm's *fixed ready posture*, between any two motions, is 12.5 to 12.8 mm away from the board above. With 13 mm required every free motion is refused, whatever the plan (measured separately, the failed runs end in a free motion). So the comparison measured one posture of my setup. Where the larger distance gives a plan at all, it survives all errors in 42 of 42 pairs.

## A slightly smaller distance (exploratory, after the result)

| More distance than usual | Solved | Errors survived up to ±8 mm | All of them | ±12 and ±16 mm | Mean CPU |
|---|---|---|---|---|---|
| 2.5 mm | 60 of 60 | 98.8% | 95.0% | 89.2% | 2.6 s |
| 5 mm | 60 | 100% | 100% | 95.0% | 2.6 s |
| 9 mm | 60 | 100% | 100% | 98.8% | 2.7 s |
| *10 mm, planned* | *42* | *70.0%* | *70.0%* | *67.5%* | *29.8 s* |

At 9 mm the ready posture is just allowed. It also survives more of the larger errors than the check does (89.2%).

## Limits

- The three smaller distances were run after the result, on the same scenes. The choice of 9 mm was made knowing where the ready posture is. The planned test is reported as it came out, and is not replaced.
- Only the height is wrong here. Sideways, depth and tilt were not tested. Heights between the tested ones are untested, and nothing is certified.
- These scenes are easy (3 to 8 other objects). Ordinary plans survive 98.8% of the errors here. On the crowded scenes of the [earlier study](p1b_margin_v1_report.md) 26 of 60 plans failed somewhere within ±8 mm, here 5 of 60. Whether a larger distance loses pairs on crowded scenes is open.
- *For a real robot:* choose the ready posture with room at every shelf height first, then the distance.
