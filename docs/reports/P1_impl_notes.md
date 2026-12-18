# P1 geometry adapter implementation

The pinned task ends when the final target action transfers `t0` to its recorded shelf cell and the arm retreats. The sequence carries the resulting robot state between actions. The final action is labeled `target_transfer_to_goal`. This interpretation of the P1 witness requirement was confirmed by the lead before implementation.

## Absolute-coordinate audit

Line numbers refer to the pinned `shelf_scene.py` (source identifier `440ac53766f8`). The audit covers the confined shelf and identifies other source uses that do not enter the teacher.

| Lines | Expression or use | Shelf-attached | Disposition |
| --- | --- | --- | --- |
| 127, 292–303, 345–402 | Open table, multilevel shelf and factory-workbench dimensions | Outside scope | The adapter constructs only `scene_confined()`. |
| 224–252 | Grasp axes, default `robot_xy=(0,0)`, azimuth ordering from the robot, and height above `table_z` | Position only | Leave robot-relative ordering and grasp axes in the source. Feed translated object XY and table height. |
| 268–283, 319–334 | Slab/cylinder positions and confined shelf bounds, including the lower faces of cabinet and step at world Z = 0 | Yes | Translate each already-formatted XML position. Preserve sizes, clearances, orientation, friction and rounding at nominal. At nonzero height the cabinet and step can overlap or lift off the fixed floor. |
| 335–342 | LED, level Z, ready point and viewer look-at | LED, level and ready point | Translate the positions; keep LED direction and relative headroom. Visual comparisons use a single world-fixed camera. The ready Cartesian point is metadata for reset and is separate from the actual start joints. |
| 420–435, 487–501 | Room and lighting, world floor at Z = 0, base pedestal | No | Keep fixed. The plots hide the non-colliding room walls and make the roof translucent only in the top camera. |
| 442–450 | Generated grid row/column markers at Y = 0 or column-index Y | Yes | Shift Y in the generated grid XML. Existing level translation places Z. No generated marker text changes at nominal. |
| 452–462, 630–637 | Object bodies and no-overpass columns at object XY and level-derived Z | Yes | Use translated cell and level. The columns are compiled in the physics model and reused by the object checker. The separate structure-only static checker has no object columns. |
| 519–529, 689–690 | `x0`, `table_z`, grasp site on the hand, arm attachment at world origin | Mixed | Preserve fixed stand-off and robot attachment. The grasp site stays in hand coordinates, and `table_z` comes from the shifted level. |
| 543, 799–816 | Joint-space home seed, reset object pose, ready IK | Reset object position | Keep the home seed. Restore prepared object positions and inject the same audited full-precision ready joint vector at every reset. Keep the original settling steps. |
| 582–588 | Grid-centre Y = 0 in `cell_xy` and `cell_at` | Yes | Add/subtract the offset and retain source indexing and rounding. The goal uses the same cell conversion. |
| 590–608, 850 | Support-level detection and teleport placement | Yes | Both flow through the shifted level/cell positions. |
| 680–707 | Virtual `arm_ceiling` at Y = 0, absolute-looking Z limits and hard-wired arm attachment | Ceiling only | Compile with translated Y and use the shifted level as before. Keep the same height rule, checker construction, exclusions and margin. |
| 724–745 | Object checker copies object world XY to no-overpass columns | Yes | The computed XY is already translated. The compiled column Z is shelf-relative. |
| 766–789 | Finger calibration at ready joints | No | Source calibration uses the fixed nominal ready vector. |
| 860, 892, 918 | `atan2(p_y,p_x)` for IK posture and seeds | No | The angles are robot-relative and use the translated world targets. |
| 976–1032 | Carry start and destination XY, height bands relative to support, RRT bounds around Y = 0 | Yes | Translate the two carry-bound centre terms. All point comparisons already use the translated centres and support height. |
| 1048–1060, 1110–1187 | Clearance and the approach/carry/retreat chains | Derived | Source geometry computes endpoints and relative displacements from the poses and shifted support. Open-scene fallback height thresholds are support-relative. |
| 1279–1282, 1404, 1463–1492 | Lift success, gripper height and placement/trim offsets | Derived | All use `table_z` or relative displacements. Preserve teacher execution and endpoint checks. |
| 1617, 1635–1667 | Far-away debug parking and reference reachability | Reach cells only | Debug parking is outside the teacher path. Reachability uses the source empty-shelf routine at the translated cells with the single reference cylinder. |
| 1737, 1756–1766 | Debug capture metadata and viewer camera | Display only | Use P1 run records and explicit camera parameters for figures. Source debug capture is outside the teacher path. |

## Reproduction and assurance

- `frames.py` defines the shelf-to-world rotation. The adapter translates the shelf by the inverse of the base displacement expressed in that rotation.
- The source text substitutions have exact occurrence counts. Nominal checks reverse each substitution and compare the resulting text, XML, compiled models, initial states, finger calibration and teacher outputs. The upstream files and planner are used read-only.
- The replay uses the stored joint arrays for both dense interpolation and physics execution. Since the legacy NPZ omits finger trajectories and the hover timing kind, dense replay models pre-shape, closure and a rigidly attached payload. The physics path obtains the timing kind via the source query and executes the original stored joint waypoints. Report clearance from this sampled model separately from the teacher's test of end cell, final height, object displacement and grasp success. Small support penetration at grasp or release can come from settled physics contact.
- Calibration runs the unchanged `reach_map()` with a single reference cylinder for the ceiling calculation. The source disables object checks in that routine. The count measures pick approach reachability and is independent of a full place or cluttered sequence. The start check is recorded alongside the count.
- Use `PYTHONPATH=src python3 -B -m unittest discover -s tests -v` for the frame tests. Run simulator commands only with the pinned runtime, an absolute `RIMOR_TEACHER_SNAPSHOT`, and a new untracked `--out` directory. Invoke `python -B -m vheight --help` for subcommands. Run evidence and figures stay outside version control.
