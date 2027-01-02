# Hardware validation, protocol only (`p1b-hardware-v1`)

Written 2026-12-31. **Nothing here has been run, and nothing about the real rig has been measured.** Blank fields stay blank until somebody measures them. Model values are values of the simulation. Running this needs a separate decision and the lab's own safety approval.

**Aim.** Two questions that simulation cannot answer:

1. Do the plans work on the real arm: reach, no contact, objects stay where they were put?
2. Do plans chosen with the height of the real board come out better, *physically*, than plans of the same planner that reads another height?

**What about 20 pairs can show.** In simulation the fixed height was worse in 21% of the scenes and better in 2%. In 20 representative pairs that is about four differences. A sign test needs six of six to reach 5%. **So this is a check of validity with a paired description, not a new proof of the effect.** The rate of successful executions is known to about ± 20 points afterwards.

## 1. Measure first

Six lengths that are easy to mix up. The planner knows only the third one of the first three.

| | Quantity | From – to | Model (m) | Measured | By, date, tool |
|---|---|---|---|---|---|
| *H*_b | board to floor | room floor – top of the shelf board | 0.55 nominal | | |
| *H*_p | base plate to floor | room floor – mounting plate under the robot (origin of the base frame) | 0.12 | | |
| *z* | relative elevation | *H*_b − *H*_p, and measured directly as a check | 0.43 at 0.55 | | |
| *d* | stand-off | axis of joint 1 – front edge of the board, horizontal | 0.155 | | |
| *r* | roof | top of the board – lowest thing above it, front and back | 0.60 | | |
| *s* | sideways | axis of joint 1 – centre line of the shelf | 0 | | |

- **An earlier note says 43.4 cm. It does not say from where.** It is close to the model's *z* at 0.55 m. That is no evidence that it is *z*. It enters no field above until it has been measured again with both ends named.
- In simulation *h* is *H*_b with *H*_p = 0.12 m. For a real rig, plan at **h = z + 0.12 m**. The parts that stand on the floor (cabinet front, step) then sit at another height relative to the base. Measure them and put them into the model.
- The rest of the list (level, back wall, lip of the board, step, everything near the elbow, cell grid) is in [HP3_mounting](../reports/HP3_mounting.md). All rows of that list are needed.
- **Direct check of the geometry:** touch 12 marked points on board, front edge and back wall with a probe in the hand, arm slow. Compare with the model. Go on only if every point is within 3 mm. Otherwise correct the model, not the margin.
- Hand and objects: measure finger length, opening, pads and each object (3 widths, height, weight). The planner takes the real sizes.

**Which heights.** *z* must be adjustable for question 2: the shelf moves, the robot does not. If only one height exists, only question 1 can be answered well. Near the assumed height there is little to see: 1 better and 1 worse of 42 in one study, 2 and 0 of 32 in the next, within 8 cm. Three heights, one in each band 0.15–0.30, 0.30–0.47 and 0.63–0.68 m, each measured again after every change.

| Height setting | *H*_b | *H*_p | *z* | *h* = *z* + 0.12 |
|---|---|---|---|---|
| low | | | | |
| middle | | | | |
| high | | | | |

## 2. Cases

20 pairs. A pair is one layout at one real height with two plans.

- **12 representative:** new random layouts, 9 to 12 other objects, 4 per height, the first ones of a hash order. No look at any result. **Rates come only from these.**
- **8 difficult:** layouts where the two plans differ in simulation, the first ones of the same order, at most 3 per height. **Always reported apart**, because they are chosen by their result.
- Objects that can be built: 12 columns and 1 target from the size range of the generator, equal weight class, high-friction base. Print the 6 × 6 grid (7.5 cm) on the board.

**Methods.** The planner is JD8, frozen, 93.72 CPU s, plans made before the session and stored with their hashes.

- **A:** the search reads the measured height.
- **B:** the search reads 0.55 m. This is the *relevant* baseline: same planner, same time, same checks, only the number is different. A finer wrong height, the nearest of five, is the harder opponent, but it differs in about one scene of seven. 20 pairs would show about three. Both plans are **checked at the measured height** before they may move the arm.

The older rival planner JXC8 is not in the set. It answers another question and would double the time at the robot.

If both plans are the same, the pair is run once per letter all the same. This measures the repeatability of the rig.

## 3. Running a pair

1. Order of A and B by coin (seeded list, printed before the day). The operator sees "1" and "2" only.
2. **Reset:** objects by number on the printed cells with a template. Photo from above, compared with the reference photo of this layout: every object within 3 mm and 3°. Both runs of a pair start from the same reference.
3. Dry run of the first plan at each new height without objects, 10% speed. Then 25% speed for all runs, the same for A and B. Force limit and emergency stop held by a second person.
4. No replanning and no correction by hand during a run.
5. Record: joint states, commands, gripper width, two fixed cameras (above, side), time stamps, plan hash.

**Scored by somebody else**, from video and end photo, without the letter. *Success* needs all of: target in its goal cell and upright (within 1 cm), no object fallen, no object that was not to be moved displaced by more than 5 mm, no contact of arm or carried object with shelf or another object, no stop. Also: relocations carried out, time from first to last motion, smallest visible distance, displacement of each object. A second scorer does 10 runs. Disagreements are listed.

## 4. When something fails

| What happens | Counts as | Then |
|---|---|---|
| No plan within the time | failure of this method, nothing is run | the pair stays in |
| Contact, drop, wrong place | failure | stop, photo, next run after a new reset. No repeat |
| Emergency stop by the operator | failure, reason noted before the video is watched | as above |
| Fault of the rig (power, network, controller, wrong reset seen *before* the first motion) | no result | repeated once, both are reported |
| Two contacts with shelf or board in one session | – | session ends, probe check of section 1 again |
| More than 3 mm of drift in the probe check | all runs since the last good check are marked | measure again, new plans, earlier results stay in the table |

A failed run says that this trajectory failed on this rig. It does not say that the scene is infeasible.

## 5. What is reported

- All 40 runs in one table: planned or not, success, reason of failure, relocations, time. No averages without it.
- Representative pairs: success of A and B with exact intervals, 2 × 2 table, sign test named as weak. Difficult pairs apart.
- For each contact: distance in the plan at this point against distance seen. This tells whether the 10 mm margin (3 mm to the board while grasping) was enough.
- **Stop for the plan as a whole:** if fewer than 9 of the 12 representative A plans succeed, the simulation is not good enough to draw conclusions about real shelves. This is said first.

**Before the first motion:** measured table complete, probe check passed, list of pairs and plan hashes written down and dated, scorer named, approval of the lab. Expected time: about 1 day for measuring and building, 2 days for 40 runs. These are guesses without experience on this rig.
