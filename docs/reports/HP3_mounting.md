# Mounting of the real rig: what to measure, and why (`rimor-hp-v3`)

Date: 2026-12-26. **Every number in the drawing and in the column "Model" is a value of the simulation model. None is a measurement.**

![Side and top view of the nominal model with letters A to M](height_planning_v3/figures/rig_measurements.png)

*Drawn from the compiled model at h = 0.55 m, also as [SVG](height_planning_v3/figures/rig_measurements.svg). The arm is shown at its start pose (light) and grasping (dark).*

## 1. Checklist

Most important first. "Axis" is the vertical axis of joint 1. Left and right are seen from the robot. Take each length twice, and write down which edge you used. Please add one photo from the side and one from above.

| | Letter | Measure from – to | How | Accuracy, and why | Model (m) | Yours |
|---|---|---|---|---|---|---|
| 1 | **A** | Room floor – top of the shelf board, for every height you will use | Steel tape at the front left, front right and back; note the differences | 3 mm. Height changes what must move; the planner keeps 3 mm from the shelf | 0.55; studied 0.15 to 0.68 | |
| 2 | **B** | Room floor – mounting plate under the robot base (origin of the base frame) | Tape. Check: the axis of joint 2 is 0.267 m above it | 3 mm. The arm only knows A minus B | 0.12 | |
| 3 | **C** | Axis – front edge of the board, horizontally | Plumb line or square from the centre of the base | 3 mm. Shifts all cells and the board edge, the most frequent obstacle | 0.155 | |
| 4 | **E** | Top of the board – lowest thing above it: roof, lamp, camera, cable | Tape, at the front edge and at the back | 5 mm. A low limit above the objects had the strongest effect of all (section 2) | 0.60, clear | |
| 5 | **K** | Anything within reach of the elbow: walls, posts, table, cables, camera stand | Distance from the axis (front, side) and height, with a photo | 1 cm. **The model has nothing here** | none | |
| 6 | **D** | Axis – centre line of the shelf, sideways; note left or right | Halve the board width, then square to the axis | 3 mm. Shifts all cells | 0 | |
| 7 | **L** | Turn of the base against the front edge; is the base level? | Compare C at the left and right of the base; spirit level | 0.3°. At the back wall that is about 4 mm | 0° | |
| 8 | **I** | Front edge – inner face of the back wall | Tape on the board | 5 mm. Stops up to 10% of the motions at low heights | 0.53 | |
| 9 | **M** | Front edge – centre of the first object row; distance between cells | Tape or printed grid | 2 mm. Objects are checked with 5 mm | 0.0775; 0.075 | |
| 10 | **F** | Top – underside of the board at the front edge, with any lip or rail | Calliper | 3 mm. The arm bends around this edge | 0.03, no lip | |
| 11 | **J** | Width of the board; are both sides open; nearest object on each side | Tape | 1 cm if open, 5 mm if there is a side wall | 0.77; both open | |
| 12 | **G** | What is below the board: closed cabinet, legs or nothing; how far its front is behind the board edge | Tape, photo | 2 cm. Hardly matters if it does not stand out in front of the board | closed, flush, down to the floor | |
| 13 | **H** | Front step or foot: height, depth, gap to the axis | Tape | 2 cm. No effect as modelled. If yours is higher or deeper, measure to 5 mm | 0.08 high, 0.055 deep, from 0.10 to 0.155 | |

**Three questions that decide the geometry:** When the height changes, what moves: the whole shelf, only the board, or the robot? Do the roof and back wall move with the board? Is there a step at all?

For K: in the valid motions below, the arm from joint 2 to joint 5 stayed within 0.41 m behind and 0.67 m in front of the axis, 0.55 m to each side, and 0.05 to 1.02 m above the floor. (Boxes around the links, so slightly too large; the hand is not included.) Note everything in that space.

The accuracies are engineering judgement from the planner's margins (3 mm to the shelf, 5 mm to objects). **C, D, L, F, M and J were not varied**, so their rank is reasoning, not a result.

## 2. Which part of the mounting matters?

**Shelf height and the planner's arm ceiling change the objects that must move. Front step and cabinet never did, at any height. Joint limits matter little.**

![First reason per motion, and scenes whose clearing sets change](height_planning_v3/figures/mount_mechanisms.png)

*12 old development scenes at 7 heights. Numbers: [reasons](height_planning_v3/figures/mount_reasons.csv), [changes](height_planning_v3/figures/mount_changes.csv).*

A *clearing set* is a smallest set of objects whose removal lets the guidance find the target's transfer. Reference: cabinet on the floor, arm ceiling off.

| Mechanism | Valid straight motions | Clearing sets changed (scene-height pairs) | Where |
|---|---|---|---|
| Shelf height, against 0.55 m | 297 of 2,040 at 0.55 m; 368 of 1,848 at 0.20 m; 107 of 1,745 at 0.68 m | 25 of 72: more objects in 8, fewer in 12, others in 5 | mostly 0.20, 0.305 and 0.68 m |
| Arm ceiling added | 368 → 29 at 0.20 m; 395 → 128 at 0.47 m; 297 → 262 at 0.55 m | 25 of 84: more in 14, others in 4, no set found in 7; never fewer | only 0.47 m and below |
| Front step removed | no change | 0 of 84, also with the arm ceiling | nowhere |
| Cabinet removed, with or without step | none up to 0.47 m; +1, +3, +1 at 0.55, 0.62, 0.68 m | 0 of 84, also with the arm ceiling | nowhere |
| Joint limits, ranges of the robot file | not counted | 7 of 84: more in 1, fewer in 4, others in 2 | scattered |
| Joint limits opened to ±2π (no real arm) | not counted | 8 of 84: fewer in 6, others in 2 | mostly 0.40 m |
| *Control: same geometry, other IK seed* | not counted | 3 of 84 | |

- **Height acts through the board.** The board is the first obstacle for 22% of the motions at 0.20 m and 78% at 0.68 m. Low down, reach, joint limits and the arm itself take over.
- **Low shelves need fewer objects moved more often than more** (0.20 m: 4 scenes fewer, 1 more). With the arm ceiling this turns around: 4 more, 1 fewer, 2 without any set found. So the low-shelf difficulty of v1 belongs to the ceiling, which the simulated shelf does not contain.
- **The step was never the only thing in the way** of any arm pose checked in the clearing-set searches. Removing it therefore cannot change those searches.
- **Joint limits** are the first reason for 4 to 14% of the motions, but opening them changes few sets, little more than another IK seed does. The planner clips joints 1, 3, 5 and 7 to ±3.1 rad, although the robot file allows ±2π.
- The roof at 0.60 m was never the first obstacle.

## 3. Method and limits

- **Variants**, made only by leaving parts out of `floor_cabinet`: `floor_cabinet_no_step`, `wall_board` (board, back wall, roof) and `wall_board_step`. `translated` and `floor_cabinet` are unchanged.
- **Motions.** One case is one grasp (32 per target) with one IK branch; a grasp without a solution counts once. Straight approach, lift, carry, lower and retreat, no other objects. With several contacts at one waypoint, the first in this order counts: itself, board, cabinet, step, back wall, roof, arm ceiling. A failed step is a "joint limit" if it works with open limits.
- **Clearing sets** use the guidance class of M4, all set sizes, one IK seed. Sets that leave a certain blocker in place are skipped. A variant is searched again only if its missing part alone had stopped some pose; otherwise the search would repeat itself. Both shortcuts are tested against the full search on one scene at two heights.
- **A set that is not found is unknown, not infeasible.** The guidance also accepts a transfer whose free move is still open, and no plan was executed.
- 12 scenes, chosen by name and not by difficulty. Many need no or one object, so counts are small and carry no confidence interval.
- The result holds for this step and cabinet. A higher step, or a cabinet in front of the board edge, was not tested.
- `mounts.py` is part of the validator hash, so new runs record another hash than v2 although the two old mounts are the same.

Cost: 0.86 CPU-hours on one core, tests included. Commands: `python -m vheight.hp.mount_study run | model | report | schematic`. Raw rows stay private.
