# P0 audit — contract, sources, teacher, model input, literature

**Date:** 2026-12-18 · **Lead:** Opus 5.5 (High) · **Status:** P0 gate **PASSED** (with limitations below). Proceeding to P1 under the existing P0–P2 authorization.
**Frozen protocol:** [`configs/p1_p2_protocol.yaml`](../../configs/p1_p2_protocol.yaml) · **Literature:** [`docs/literature/novelty_matrix.md`](../literature/novelty_matrix.md)

No pose-varied experiment has been run. Every number below is a measured nominal fact or a source citation.

## 1. Pinned sources (read only; nothing upstream was edited)

| Item | Identity | Access |
|---|---|---|
| 3D teacher, scene and generator | `rss-ebm-infeasibility` @ `yadu/dataset-3d` `8fe96075…` (private), as a local read-only export; tree sha256 `f9882f1b…` is identical on the laptop and the remote copy | present |
| Source hashes recorded in every root | `shelf_scene.py 440ac53766f8`, `rrt_connect.py 01972f63842d`, `rrt_star.py bc46b48d5e68`; protocol `XARM7_SHELF66_LEVELGRASP_V1:cd7f78f44022`; config hash `8d521b1f6d23db23` | match (the loader recomputes these on import) |
| RIMOR V3.4 benchmark code | `latent-causal-tamp` @ `naren/approach-b-v3-4-final-benchmark` `c72eb1ef…` (clean worktree) | present |
| RIMOR 3D checkpoints | sampler `6a0e26c4…`, scorers s0/s1/s2 `c02afcbc…`/`88f49a60…`/`948ac820…`, scalers `36a94926…`; all equal to the frozen protocol | present (private data root) |
| Sealed RIMOR 3D decisions | 395 BENCH_SHORT_3D roots: decision, sequence and outcome; sha256 `1db48df7…` | present (private) |
| Benchmark X/Y teacher | `fin3d.py` (`29eb0b29…`, 3 identical copies), `bwlphys.py` (`259652f1…`, CONNECTOR_TO_QREADY_V1), `perm3d.py` (`3879b41e…`) | present |
| Prior transit roadmap | `latent-causal-tamp` @ `cspace-connectivity` `6bef9d84…` | present; **transit-only, not an oracle** |
| RIMOR execution branch named by user | `approach-d-v1` `daf8a046…` (main checkout, dirty with untracked files) | read via `git show` only |

Local checkouts equal `origin` for all three named branches. The upstream main checkout has 222 untracked or deleted entries. They are not ours, and they were left untouched.

## 2. Nominal geometry contract (measured from the compiled model; V00)

Source of truth: `shelf_scene.py` (`SHELF66`, `scene_confined`, `_build_static_ck`), compiled under mujoco 3.16.0. V00 was regenerated from the compiled geoms. Local outputs: `experiments/p0/v00/V00_rig_orthographic.{png,svg}` (sha256 `ccc375b7…`) and `V00_geometry.json` (`995d1f87…`).

| Quantity | Value | Note |
|---|---|---|
| World frame | robot base axis at the origin; +x into the shelf (depth); y along the opening (col 0 at −y); +z up | `shelf_scene.py:19-20, 582-588` |
| Robot base | `link_base` z = 0.12 m on a 0.06 m radius pedestal; yaw 0 | `xarm7.xml:74`, `shelf_scene.py:501` |
| Shelf | 6 × 6 cells, pitch 0.075 m, grid centre x0 = 0.42 m, y = 0 | `SHELF66` l.306 |
| Support (shelf floor top) | z = 0.55 m; clear height 0.60 m (ceiling 1.15–1.18 m) | l.320-333 |
| Opening / stand-off | front edge x_f = 0.155 m; inner back wall x_b = 0.685 m; inner half-width 0.365 m; **no side walls** | l.321-329 |
| Other attached solids | cabinet `base` z 0–0.52; `front_step` x 0.10–0.155, z 0–0.08 | l.325, 333 |
| Virtual constraints (planner only) | `arm_ceiling` = floor + tallest object + 0.10 m up to the real ceiling (0.79 m in the V00 root); per-object no-overpass columns of 1.2 m | l.680-687, 455-457 |
| Margins | static 3 mm, object 5 mm, free-move mid-path 20 mm (ramped) | l.262-264 |
| Objects | per-root cylinders/boxes; target r 0.016–0.020 m, h 0.12–0.16 m; obstacles h 0.06–0.18 m; fixed within a root | root JSON `objects` |
| Grasps | 16 azimuths × level tilt × {middle, top} = 32; order sorted by angle to the robot origin | l.230-255 |
| Start | `q_ready` = IK of the hover point (x_f − 0.05, 0, floor + 0.20), hand down, **outside** the shelf | l.340, 804-816 |
| Task goal | the **target object moves to a goal cell inside the shelf** (not extraction out of the shelf) | `bd_3dt.teach`, `fin3d.run_y` |
| Lead decision (P1) | the plan's "target extraction witness" = the complete executed final target action into the recorded goal cell (approach, grasp, lift, carry, lower, release, retreat; teacher end-cell / z / no-displacement checks), named `target_transfer_to_goal`; removal through the opening is not added (no teacher; would change the task). **Confirmed by the user 2026-12-18.** | plan §1, §2.1 |

### Two reset protocols exist and must not be mixed

- **Legacy dataset label** (`bd_3dt.teach` / `seq`): relocations chained with the carried arm state, then the target from the achieved configuration. There is no return to ready.
- **RIMOR V3.4 benchmark** (`fin3d` mode `xy`): X = relocations, then a connector back to `q_ref`. Y = the endpoint scene settled at `q_ref`, then the target query.

P2 keeps the two protocols in separate columns (T4/T5 legacy, T6 X/Y).

## 3. Pose parameterization chosen (P1 implements and tests it)

Shelf frame: x_S = −y_world (the robot's right), y_S = +x_world, z_S = +z_world. Base translation relative to the shelf: d(p) = u·e_x − h·e_z (plan §2.1).

Implementation: the robot stays at the world origin. Every shelf-attached element is translated by Δ_world = (0, +u, +h). That covers the shelf boards, the cabinet body, the front step, objects, cell centres, the goal cell, the arm ceiling and the no-overpass columns. The world floor and pedestal stay with the robot.

Translating the shelf, not the base, keeps the source's robot-centred heuristics correct at every pose: grasp ordering by angle to the robot origin, the IK seed `atan2(p_y, p_x)`, and the `q_rest` pull. A base-moving implementation would silently degrade the planner at off-nominal poses.

The source code has these y = 0 / absolute-z assumptions, which P1 must override without editing upstream:
- `cell_xy` / `cell_at`;
- `arm_ceiling` y;
- the `plan_carry_xy` workspace bounds;
- the slab and step z ranges;
- the static-checker model compiled once per env (rebuild it at each pose).

The start configuration is held fixed as a joint vector, `q_ref` = nominal `q_ready` = `[-1.345029, -0.632166, 0.221281, 2.024222, 0.267756, 2.629261, 2.210774]`. It is not re-solved by IK per pose. A start that fails at a pose is INVALID_START.

Known physical-interpretation choice: under h ≠ 0 the cabinet body and front step translate rigidly. That leaves a gap of up to |h| to the floor, or an overlap with the floor plane, which is a static–static pair and never checked. Both are ≥ 0.4 m from any reachable workspace and are reported, not hidden.

## 4. Teacher, parity and evidence semantics

- **Nominal parity smoke (remote host, mujoco 3.16.0 / numpy 2.2.6).** `q_ready` equals the audited `q_ref` to 1e-6. On root 3ds66-srv-w0024-s000 the stored labels reproduce exactly:
  - original arrangement: y = 0, 32 grasps tried;
  - edit o00 → (1,2): y = 1, grasp 3, azimuth 157.5°, 4 tried.
- **Parity failure found on the laptop (mujoco 4.1.0 / numpy 1.26).** The ready-pose IK converges to the **mirror branch** (j1, j3, j5, j7 sign-flipped). The same two labels happened to agree, but the start configuration differs. **All P1/P2 simulation therefore runs on the remote host's 3.16.0 environment.** The laptop env is not used for results.
- **Cost (from the stored teacher wall times).** Median 19 / 70 / 139 / 221 / 317 s for K0 / K1 / K2 / K3 / NONE; maximum 1,360 s.
- **The teacher's `CERTIFIED` negative is not sound.** `kind()` (`bd_3dt.py:124-128`) counts any grasp whose reason contains "would hit". The IK-exhaustion message "grasp pose … is out of reach (or the arm would hit the structure there)" (`shelf_scene.py:1123`) contains that substring. The IK sampler is not exhaustive: 17 seeds, ≤ 4 branches. The root used in the smoke test has exactly such reasons.
  - Consequence: legacy `CERTIFIED` labels are re-classified per grasp reason. Deterministic overlap/hit reasons → DOMAIN_EXHAUSTED (finite grasp set). IK exhaustion and RRT failure → UNKNOWN.
  - No CERTIFIED_INFEASIBLE will be issued in P2.
- **NONE labels** rely on randomized single-blocker tests (README "limit of the proof"). P2 treats NONE as "no plan found within the teacher's domain and budget", never as proved infeasible.
- **Finger pre-shape.** `_static_hits` checks with fingers as compiled (open). `_object_hits` uses the pre-shaped width. This is conservative for structure contact. It is recorded, not changed.

## 5. RIMOR model input under pose change (answers plan P0-2)

`contracts.view3d` (`c72eb1ef`, `approach_b_final/contracts.py:84-91`) builds the 3D learner view from:
- object positions `cell3(r, c) = (0.42 + (r − 2.5)·0.075, (c − 2.5)·0.075)`;
- object shape, size and height, and the target flag;
- the goal cell, again through `cell3`;
- a **constant** `base = [0, 0]`;
- a context of sin/cos of the **constant** `QREF3` plus goal and target dimensions.

`XYNet.numeric` uses `xy − base` (distance and angle to the base). Shelf-relative cells, a constant base and no z term mean that **every (u, h) pose produces a byte-identical model input**. RIMOR 3D is pose-blind by construction. Therefore:
- (i) running inference per pose is unnecessary (P2 will still hash the views per pose to confirm);
- (ii) its sealed nominal decision is the decision at every pose;
- (iii) P2-T6 measures whether that fixed decision remains executable.

Feeding offset coordinates into the model would be out-of-distribution and is not done.

## 6. Prior transit roadmap (cspace-connectivity)

It covers open-hand transit only, with envelope objects, `H_MIN_SCENE` ceiling lowering, zero margins and no columns. Its nodes were filtered at nominal placement. It is **not used** in P1/P2 for any task-level claim. It could seed a later reuse study (P4), which is not authorized.

## 7. Resources and safety

- **Laptop:** 32 threads, 30 GB RAM (≈14 GB available), RTX 5060 8 GB, 37 GB disk free, CPU at 58 °C idle. No simulation will run here; the user's 88 °C cap is respected by placement.
- **Remote host:** 24 cores, 125 GB RAM (≈89 GB available), shared GPU, 32 GB disk free, ~40 logged-in users. Planned: ≤ 12 workers at nice 10, a 3,600 s per-run wall cap, and a check before each launch that RAM stays ≥ 8 GB above our use.
- Snapshot copy: 218 MB, made read-only (`chmod a-w`).
- No downloads, sudo or hardware.

## 8. Smallest controlled experiment (frozen; details in the config)

- **Roots.** 12 BENCH_SHORT_3D pilot roots (K0 2, K1 3, K2 3, K3 2, NONE 2), selected in sha256 order by a scene-only rule. All carry sealed RIMOR decisions. Amendment A1, made before any pose outcome: the NONE object cap was raised 6 → 8, because no NONE root has ≤ 6 objects. 3 VAL calibration roots are used only for the range rule and the cost smoke.
- **Pose grid.** 3 × 3, {−D, 0, +D}². D is the largest value in {5, 7.5, 10} cm that passes a pre-declared **empty-shelf-only** rule: q_ref valid at all 9 poses, and ≥ 30/36 cells pickable.
- **Tests.** T0 start; T1 target on the empty shelf; T2 static reach map; T3 direct; T4 the unchanged teacher; T5 a frozen candidate-sequence matrix (≤ 40 per root); T6 RIMOR's sealed sequence under the X/Y protocol.
- **Gate criteria.** GO / REFORMULATE / STOP are pre-declared in the config. Material effects count only where the target is feasible on the empty shelf at both poses, and only after seed reruns.

## 9. Literature (summary; matrix in `docs/literature/novelty_matrix.md`)

**Placement-dependent relocation planning is not new.**
- Kim, Nam, Kim & Lee (URAI 2019, doi:10.1109/URAI.2019.8768576) choose a mobile-base pose together with the relocation plan for target retrieval.
- Base placement from (inverse) reachability is mature: Zacharias et al. IROS 2007; Vahrenkamp et al. ICRA 2013; MoMa-Pos 2024; Saini et al. 2024; B* RA-L 2025.
- Roadmap reuse with per-edge obstacle annotations is established: Leven & Hutchinson 2002; Krontiris & Bekris 2015; Wang, Miao & Bekris ICRA 2022, in essentially this confined-shelf setting.

**The candidate open question is narrow.** For a fixed-base arm, how often does a small fixed placement change the *verified* minimal relocation plan in a confined shelf (beyond endpoint reachability)? And is there reusable structure across nearby placements? This is an empirical characterization, not a method claim. No novelty is claimed.

## 10. Gate P0 — evidence vs exit criteria

| Exit criterion | Status |
|---|---|
| Known nominal geometry | ✅ measured from the compiled model (V00) |
| Accessible teacher/replay | ✅ unchanged teacher runs; nominal labels reproduce under 3.16.0 |
| Start/goal semantics | ✅ q_ref is a fixed joint vector; the goal is a shelf cell (shelf-relative); both reset protocols identified |
| Source hashes | ✅ recorded above and in the config |
| Paired-measurement plan | ✅ frozen config + local root manifest (sha256 `c579c67d…`) |
| No unexplained model dependencies | ✅ RIMOR input is pose-invariant by construction (§5) |

**Unresolved limitations.**
1. Only one root was parity-checked so far. P1 runs the frozen parity set.
2. The teacher's negatives are budgeted and non-exhaustive (§4).
3. Physics execution is discrete-time. No continuous collision certificate exists.
4. The fin3d X/Y teacher was published at commit fb1120a30, whose code is not mirrored locally. Only its data and its `fin3d`/`bwlphys`/`perm3d` files are. The roots it scored carry the same source hashes as our snapshot, and P1 will check that `fin3d` reproduces a sealed RIMOR outcome at nominal.

## 11. Deviations and routing

- **Gemini 4 Hydrogen (High)** ran P0-S1 (geometry extraction, completed). P0-S2 failed because the Antigravity quota was exhausted (resets in ~161 h).
- The lead did the P0-S2 source location and the P0-L1 literature check itself, read-only, before the user instructed the substitution. No model was substituted silently.
- **User instruction (2026-12-18):** remaining Gemini roles move to `gpt-6.2-sol`, reasoning `low`.
- Sol 6.2 Medium is confirmed available as `codex/gpt-6.2-sol` with `reasoningEffort=medium`.
- The task routing log is in `docs/tasks/task_log.md`.
