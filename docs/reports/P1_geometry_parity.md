# P1 — pose scene adapter, nominal parity and geometry (gate report)

Lead: Opus 5.5 High. Implementation P1-G1: `gpt-6.2-sol`, medium, adapter commit `898e4e72`. Independent validation P1-G2: `gpt-6.2-sol`, medium, separate worktree and remote directory, report `docs/reports/P1_G2_validation.md`. All simulations ran on the remote host under the pinned MuJoCo 3.16.0 and NumPy 2.2.6. Run records are local and gitignored. Root identities appear only in the local manifest; here they are named by role (smoke, CAL-K1, CAL-K2, CAL-K3).

## What was built

`src/vheight/` translates every shelf-attached element of the pinned confined-shelf scene by Δ_world = (0, +u, +h). The robot, the pedestal, the floor and the start joint vector q_ref stay fixed. The base offset in the shelf frame is d = u·e_x − h·e_z.

- The adapter changes the source only through exact, count-asserted text substitutions: the static-checker and carry-bound centre Y, plus fixed q_ref at reset. Grid decals and the XML positions are translated outside the source.
- The upstream teacher, its planners and its collision margins are untouched.
- A disposition table in `P1_impl_notes.md` covers every absolute coordinate in the pinned source. P1-G2 re-audited it independently and found no missed teacher-path coordinate. The only unshifted shelf-centred value is the debug and viewer look-at.

## Evidence

| Check | Result | Assurance |
|---|---|---|
| Nominal parity (4 roots, K 1/1/2/3) | Source and adapter give byte-identical XML, compiled physics and static models, initial state, finger calibration and all teacher labels, witness ids included. Both also match the stored labels. | exact, re-run independently on 2 roots |
| Transform at 25 offsets, plus 3 independent offsets | max position error 2.6e-16 m; robot, base, floor and q_ref unchanged; static and object hit lists empty at q_ref | exact to float rounding |
| Witness semantics | The archived nominal sequence executes completely: approach, grasp, lift, carry, lower, release, retreat. It covers each relocation and the final `target_transfer_to_goal`. Teacher checks pass: end cell, \|Δz\| ≈ 0.108 mm, no displacement. At a +1/+1 cm pose, a fresh teacher query from q_ref executed completely. At +5/−5 cm the same query returned no plan after 32 grasps, so it is **UNKNOWN**, not infeasible. | discrete: teacher IK chain, sampled joint edges and physics execution; no continuous certificate |
| Blocked controls | Original arrangement: 48.378 mm gripper-to-object penetration in the archived direct carry. An inserted corridor obstacle at a non-zero pose was rejected by the source object checker. | detected |
| Range calibration (empty shelf, reference cylinder) | D = 5, 7.5 and 10 cm: valid q_ref at 9/9 poses and 36/36 reachable cells. The frozen rule selects **D = 0.10 m** (amendment A2). Validator spot checks at (±10, ±10) cm reproduced all 72 per-cell counts. | The measure saturated, so it did not discriminate between the candidate ranges. |

## Deviations and findings

1. **Inherited teacher clearance gap** (validator finding 1, high).
   - The source static arm checker sets only the arm joints and leaves the fingers at their default. Execution commands the pre-grasp opening before hover.
   - On one nominal root, a teacher-VERIFIED target action therefore penetrated the physical roof: 0.123 mm in sampled replay, 0.030 mm in dynamics. With the fingers set to the commanded preshape, the checker flags it.
   - This is the pinned teacher's behaviour at nominal, unchanged by the adapter. It applies equally at every pose.
   - Decision, amendment A3, frozen before any pilot outcome: the teacher stays unchanged and the primary class stays VERIFIED as specified. Every executed action now carries a read-only contact audit plus a `VERIFIED_CONTACT_FREE` / `VERIFIED_WITH_CONTACT` assurance field. The P2 gate is reported on both.
   - That trajectory is not used as clearance-verified evidence.
2. **Parity gate** (finding 2, medium). The parity CLI emitted stored-label differences but did not fail on them. Fixed on main (`checks.py`). All P1 runs had zero stored differences, so no result changes.
3. **Dense-replay coverage** (finding 3, medium). The P1 replay diagnostics exclude robot vs handled-object contact during post-release retreat. Its "clear" means sampled pairs only. It is a diagnostic, not part of the outcome class. In P2 the A3 dynamic contact audit covers this.
4. **Figures** (finding 4, low).
   - V02 cites the early nominal parity run rather than the final rerun. The two have equal hashes, labels and differences.
   - V01's blue object markers are correct but small.
5. **Task semantics.** The plan's "target extraction witness" is interpreted as the complete executed transfer of the target into its recorded in-shelf goal cell, named `target_transfer_to_goal`. The pinned teacher has no removal through the opening, and adding one would change the task. **Confirmed by the user 2026-12-18.**
6. **Process.**
   - P1-G1 calibration began from uncommitted code. The geometry modules are byte-identical to the commit.
   - The planned Gemini scout roles were routed to `gpt-6.2-sol` low by user decision, because the Gemini quota was exhausted.

## Gate decision

**P1 passes. Proceed to P2 within the frozen protocol:**
- D = 0.10 m;
- the 12 frozen roots;
- amendments A1–A3.

No continuous-collision certificate exists. Positive evidence remains discrete and execution-based, and absent plans are UNKNOWN.
