# Plans that still work if the shelf is not quite where it was assumed

**Project 1B.** Protocol [`p1b-margin-v1`](../protocols/p1b_margin_v1.md), frozen before the runs. 2026-12-27. Lead: Claude Opus 5.6. Tables: [tables](p1b_margin_v1/tables). Independent review: REVIEW_PLACEHOLDER

Opened crowded scenes. Exploratory. **Nothing here is certified for an interval of heights.** Each statement holds at the heights that were run.

## 1. Verdict

1. **Verified plans are fragile.** Run unchanged with the shelf 2 to 8 mm away from where it was assumed, 26 of 60 plans touch the shelf or fail at some of these heights. A shelf that is *higher* than assumed is the main danger: 18 of 60 fail at +8 mm, 6 at −8 mm.
2. **Most of this can be repaired without moving another object.** Plans that were also checked at −10 and +10 mm fail in 7 of 60 pairs. Same objects, same cells, same order, other grasps and arm postures. **By the rule of the protocol: go on.**
3. **Choosing another sequence for centimetres of height does not pay.** With as many relocations, 1.4 points more heights work [0, 4]. With one more relocation, 7.9 points [2, 14], below the 10 points that were asked. **Dropped.**

## 2. Millimetres: the same joint trajectory

![Height error](p1b_margin_v1/figures/height_error.png)

| Shelf off by (mm) | −12 | −8 | −6 | −4 | −2 | +2 | +4 | +6 | +8 | +12 |
|---|---|---|---|---|---|---|---|---|---|---|
| ordinary plan works, of 60 | 48 | 54 | 57 | 59 | 59 | 58 | 53 | 48 | 42 | 37 |
| with the check | 55 | 60 | 59 | 59 | 60 | 60 | 59 | 56 | 54 | 49 |

- **Why plans fail.** Almost always the arm or hand touches the shelf. In 4 pairs a grasp or a placement fails instead. Grasps near the top of an object are not safer than those in the middle.
- **The planner allows this.** Its collision test asks whether arm and shelf touch at the assumed height, with no distance to spare. A plan may pass a board at a fraction of a millimetre. The margins are those of all earlier studies and were not changed here.
- **The check.** 30 of 60 plans passed it as they were, for 5 s of extra CPU. For 22 others the same sequence got a tolerant trajectory. For 8 none was found: 5 had no other motion left, 3 ran out of time. If a plan was refused, check and new planning took 38 s on average, more than planning did.
- **A check at two heights proves nothing in between.** One checked plan passed at −10 and +10 mm and failed at a height between them.

**What this is not.** It is not a new method. "Verify at both ends of the tolerance and exclude what fails" is the obvious thing to do, and planning with a larger distance to the shelf from the start is a still simpler rival that was **not** tested. New to this project is the size of the problem, and that the number of relocations did not have to grow.

## 3. Centimetres: the same sequence, motions chosen again

For 35 of 40 pairs the guided search gave candidates.

| | Chooses another plan | Heights that work there: first plan → chosen plan | Difference over all 35 pairs |
|---|---|---|---|
| *wide*: as many relocations | in 5 | 80% → 90% | +1.4 points [0, 4.3] |
| *wider*: up to one more | in 10 | 65% → 93% | +7.9 points [2.1, 14.3] |

- **There is little to choose.** The first plan already has the largest margin among plans of its length in most pairs.
- **There is a real trade of one relocation against height range**, in about a quarter of the pairs. It is smaller than the rule asks for. A relocation costs about 15 s of robot time, and planning again at the new height takes 13 s of CPU (median).
- So this choice makes sense only where planning again is impossible. **Not developed further.**

## 4. What it means for the project

- The question "for which heights does this plan hold" is worth asking at the scale of **measurement error**, not at the scale of different shelves.
- There, what matters is the distance of arm and hand to the shelf during each move. The sets of blocking objects hardly change over a few millimetres.
- This finding needs no other scene and no other search. It asks for a planner that treats the distance to the shelf as a quantity to choose, and for a real measurement of how well a shelf height is known.

## 5. Limits

- The error is only in height. Errors sideways, in depth or in tilt are not studied, and they may be larger in practice.
- The shelf moves with everything on it. The robot does not react: no force control, no camera.
- "Fails" includes the lightest contact in simulation, some of them with 0.1 mm of penetration. A real arm might survive a few of these, and might fail in others that pass here.
- 60 and 40 pairs, one plan each, all from crowded scenes that M7S had solved.
- Where the shelf is off, the simulation of the ordinary plan at its own height is not repeated. It was verified by replay in the fourth study.

## 6. Reproduce

```bash
python -m vheight.p1b.margin trajectory --roots ROOTS --rows OLD/hard/rows.jsonl --pairs 60 --out T.jsonl
python -m vheight.p1b.margin sequence --roots ROOTS --rows OLD/hard/rows.jsonl --pairs 40 --out S.jsonl
python -m vheight.p1b.margins --trajectory T.jsonl --sequence S.jsonl --out TABLES
PYTHONPATH=src python -m vheight.p1b.figures --tables TABLES --out FIGURES
```

CPU: 1.1 h for the millimetres, 0.7 h for the centimetres, 0.4 h of development.
