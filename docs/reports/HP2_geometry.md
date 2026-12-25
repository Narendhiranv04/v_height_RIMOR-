# Shelf geometry at low heights (`rimor-hp-v2`)

Date: 2026-12-26. Development scenes and an isolated target only. No planner comparison.

![Side views of both mounts](height_planning_v2/figures/shelf_geometry.png)

*Compiled models from the side at 0.20, 0.305, 0.55 and 0.68 m. Red: the planner's arm ceiling, taken from the static checker. The simulated shelf does not contain it.*

## Vertical extents (m above the world floor)

| Part | h = 0.305, translated | h = 0.305, on the floor | h = 0.55, both | h = 0.68, translated | h = 0.68, on the floor |
|---|---|---|---|---|---|
| Cabinet body | −0.245 to 0.275 | 0 to 0.275 | 0 to 0.52 | 0.13 to 0.65 | 0 to 0.65 |
| Front step | −0.245 to −0.165 | 0 to 0.08 | 0 to 0.08 | 0.13 to 0.21 | 0 to 0.08 |
| Shelf board | 0.275 to 0.305 | same | 0.52 to 0.55 | 0.65 to 0.68 | same |
| Roof | 0.905 to 0.935 | same | 1.15 to 1.18 | 1.28 to 1.31 | same |
| Arm ceiling (planner only) | tallest object + 0.10 m, up to the roof | same | same | same | same |

Checks: heights in metres, translation exact to 0.2 mm, starts valid, simulated model and static checker agree on every part except the arm ceiling, and the two mounts give the same model hash at 0.55 m with and without the arm ceiling. A stored plan names its mount, and a replay under another mount is refused.

The repository holds no measurement of a real shelf support. The `floor_cabinet` mount is an engineering assumption, so results are a sensitivity model of a height-adjustable shelf.

## What limits the arm

Pick motions of all objects in four old scenes, other objects removed: up to three IK branches per grasp, then approach and lift. Counted are branches that touch nothing.

| h (m) | arm ceiling on | arm ceiling off | first contacts with it on | first contacts with it off |
|---|---|---|---|---|
| 0.20 | 159 of 2,127 | 1,081 | links 4, 3, 5 with the arm ceiling | reach or joint limits, the arm with itself |
| 0.305 | 241 of 2,117 | 985 | links 4, 5, 3 with the arm ceiling | reach or joint limits, link 4 with the board |
| 0.40 | 401 of 2,133 | 964 | links 4, 5 with the arm ceiling | reach or joint limits, link 4 with the board |
| 0.55 | 723 of 2,049 | 766 | links 4, 3 with board and cabinet | the same |
| 0.68 | 510 of 1,908 | 522 | links 5, 4 with board and cabinet | the same |

- **The front step is not the cause of the low-shelf effect of v1.** The numbers are the same for both mounts at every height, and all 175 low-shelf plans stored in v1 clear a step that stays on the floor.
- **The arm ceiling is.** Below nominal the arm reaches down into the shelf, and the slab hangs exactly where links 3 to 5 have to pass. Without it, low shelves leave *more* pick motions than 0.55 m does, and 0.68 m is the hardest height.

The usable regions that follow are in section 1 of the [protocol](../protocols/height_planning_v2.md).

Command: `python -m vheight.hp.calibrate region --mount floor_cabinet [--ceiling-relaxed] --heights ...`, figure: `python -m vheight.hp.views`.
