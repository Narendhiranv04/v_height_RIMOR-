# P1-G2 independent validation

Audited adapter `898e4e72118db65c94a76171942c94ee4d481740` against the read-only teacher export from `8fe96075` (`shelf_scene.py` source ID `440ac53766f8`, protocol `XARM7_SHELF66_LEVELGRASP_V1:cd7f78f44022`). Role was SOL_VALIDATOR, running as `gpt-6.2-sol` at medium reasoning in the Codex harness. Simulations ran only on the remote host under MuJoCo 3.16.0 and NumPy 2.2.6. `PASS` means the requested check reproduced within its stated scope. For check 6, it means the audit reproduced and explained the defect.

| Check | Verdict | Evidence |
| --- | --- | --- |
| 1. Source transform | PASS | Compared dedented method text directly to the pinned source. `__init__` had no textual change, the checker had one Y substitution, carry bounds had two Y substitutions and reset had one two-line replacement. The adapter asserts these counts. No omitted teacher-path shelf coordinate found. See source disposition below and `logs/source.log`. |
| 2. Nominal parity | PASS | Smoke and `3ds66-lap-w0021-s012`. Byte-identical generated XML and serialized physics/static models for each source–adapter pair, with exactly equal initial qpos and ready vector. Both roots reproduced all decoded stored labels and witness IDs with zero mismatches and best-found K = 1 each. Generated XML SHA-256 prefixes were `9246483dcd93` and `8cef222ed0cc`. See `logs/parity{0,1}_retry.log` and `bd_3dt.py:239–296`. |
| 3. World transform and fixed start | PASS | At (−0.10, +0.10), (+0.07, −0.04), (0, −0.10) m, maximum positional error was 1.39 × 10⁻¹⁶ m. Body and geom positions, both ceilings, grid, no-overpass columns, lighting, cells, goal and grasp ports matched the independently applied (0, u, h). Grasp rotations matched exactly. Robot base, floor and pedestal matched nominal, and both hit lists were empty at fixed q_ref in all three. The full-precision float64 little-endian q_ref hash was `07dcd830e295bea03461be9c045e3baa678c8cf8da9815dbc9e4c3b5a494015c`. A virtual slab half-size changed by at most 1.11 × 10⁻¹⁶ m through floating-point subtraction. See `logs/transform_retry.log`. |
| 4. Complete witness and teacher checks | PASS | Both smoke archive actions contain all nine phase labels. The legacy NPZ stores joint waypoints for six motion phases and records open, close and release as phase labels. Source execution supplied those grip actions and finished both retreats. `o00 → (1,2)` had Δz = −0.107755 mm and `target_transfer_to_goal → (3,3)` had Δz = −0.108450 mm. No other object changed cell, no push was recorded and there was no grasp failure. At (+0.05, −0.05) m, the original and parked arrangements each returned no plan after 32 grasps. At (+0.01, +0.01) m the original also returned no plan after 32, while the parked arrangement executed from exact q_ref via grasp 3 (157.5°, 4 tried), finished in (3,3) with Δz = −0.108397 mm and recorded no pushes, displacement or ceiling contact. Treat failed finite queries as UNKNOWN. See `bd_3dt.py:96–107,138–142,265–296` and `logs/{nominal,witnesses,posed_control}.log`. |
| 5. Blocked controls | PASS | Restoring o00 to its original cell produced −48.378271 mm gripper-base geom 41 vs o00 during the archived direct carry. At (+0.01, +0.01) m, adding a shelf-supported reference obstacle to the middle of the carry corridor gave source object hits `["extra", "extra"]` at waypoint 8/16 after the same waypoint passed with the extra object parked outside the corridor. Its center was (0.492478, 0.082561, 0.630384) m. Physical robot–obstacle separation was +1.448 mm, inside the 5 mm source object margin. The obstacle was the previous tallest object's height, preserving the virtual ceiling. The rejection applies to that waypoint in that arrangement. See `logs/{nominal,posed_control}.log`. |
| 6. Ceiling discrepancy | PASS | Chained target `to_hover`: independently sampled −0.123378 mm between `left_finger_pad_2` and `ceiling`, confirmed by MuJoCo contact at the same state. Dynamics logged three contacts with deepest −0.030180 mm. Both nominal source and adapter reproduced these values. The separate static checker returned no hits with its default fingers and returned `["ceiling"]` with the reconstructed preshape. The margin was 3 mm in both tests. See details below and `logs/nominal.log`. |
| 7. Calibration | PASS | At (−0.10, −0.10) and (+0.10, +0.10) m each rerun had 36/36 reachable cells and empty static and object start-hit lists. All 72 per-cell counts exactly matched `calibration.jsonl`, with ranges 4–18 and 2–20 respectively. The source measures approach reachability with other-object checking disabled (`shelf_scene.py:1635–1670`). The early prefixes have matching `checks.py`, `frames.py`, `scene_adapter.py` and `source.py` hashes. The full early package differs in `cli.py`, `replay.py` and `visuals.py`. All eight recorded module hashes match in the committed suffix jobs. See `calibration_manifest.json`, `calibration.csv` and `logs/calib_{low,high}.log`. |
| 8. Figures | PASS | Inspected both V01 PNGs, V02 and the replay grid. Red is the physical o00 cylinder. The tiny cyan sphere on top is its blue marker, and the target sphere is green. Caption describes the markers correctly, though they are easy to miss. V01/V02 use actual posed models and measurements emitted in the render run, and replay panels load archived sampled states from the replay records. Figure stamp matches render run `a7b4a10f4d11`, the pinned render commit and MuJoCo EGL. Record hashes match the stated early parity and final replay inputs. See `visuals.py:49–56,108–131,135–180` and provenance below. |
| 9. Archive unit tests | PASS | Four tests passed in 0.022 s under the pinned remote Python. See `logs/tests.log`. |

## Source disposition

| Pinned source | Audit result |
| --- | --- |
| `shelf_scene.py:319–336,437–461` | The slab and LED XML positions move through `scene_at`. The board dimensions, headroom, and LED direction stay fixed. Compiled row/column grid count is 14 in each model, matching the adapter's assertion. Grid Y moves in the XML wrapper and Z follows the level. The free bodies and columns inherit translated cell XY and level Z. `scene_adapter.py:26–60`. |
| `shelf_scene.py:500–501,524–529,582–588,631–637,680–690,733–734,841–854` | Floor, pedestal and attached arm stay world-fixed. Forward and inverse cell conversions include lateral offset. The virtual ceiling shifts in both Y and Z. Object checker copies current object XY into columns. Goal and teleport use cell conversion. |
| `shelf_scene.py:224–254,799–816,860,892,918,976–1039,1635–1670` | Grasp translation follows object XY and support height. Default `robot_xy=(0,0)` and IK posture angles are robot-relative. RRT carry sampling bounds take `self.y0` twice. Joint-space sampling stays in the source joint limits. The reference map calls pose-specific `cell_xy` and `_plan_approach`. `x0` remains fixed because stand-off is fixed. Reset sets the nominal q_ref and preserves the teacher's settling steps. |
| `shelf_scene.py:342,1737,1755–1766` | Nominal camera look-at stays fixed and source debug export still omits lateral centre metadata. These are display/debug coordinates, outside the teacher and P1 recorded render paths. This is the sole unshifted shelf-centred display position found. |

## Severity-ranked findings

1. **High · inherited teacher property.** The nominal chained target action has a measured robot–shelf collision despite satisfying the teacher endpoint test. The source explicitly calls its static state the “arm / open hand” (`shelf_scene.py:708–712`). The checker writes only “`d.qpos[self.qadr] = q`” (`rrt_star.py:106–111`). The object checker applies “`d.qpos[self.grip_qadr] = self._finger_q(self._check_width)`” (`shelf_scene.py:729–732`), and the execution plan commands preshape before hover (`shelf_scene.py:1126–1132,1266–1277`). At the same archived arm joints, the default pad clearances were +4.766263 mm to the physical roof and +3.182556 mm to the virtual slab. With the finger joints set to the commanded preshape, they were −0.123378 mm and +8.552033 mm respectively. The physical roof occupies z = 1.15–1.18 m, and the virtual slab spans 0.790768–1.15 m (`shelf_scene.py:332,679–687`). Both were present in the static model, the pad had robot role 1, and the 3 mm cutoff stayed fixed (`shelf_scene.py:262,708–712`, `rrt_star.py:121–130`). The preshape alone changed the checker verdict. The source's sampled 0.02 rad free-move test and simulated servo control provide different assurance (`shelf_scene.py:1074–1099,1232–1244`). The second nominal root's archived G1 sequence had no flagged dense penetration. This finding is specific to the smoke trajectory and rules it out as clearance-verified evidence.
2. **Medium · adapter evidence gate.** The parity CLI computes and emits `stored_differences`, but raises only for source–adapter differences (`checks.py:79–87`, lines in the audited commit). A future stored-label mismatch alone can therefore leave a nominal run marked completed. The independent audit required all three label objects to match. The renderer likewise only checks source–adapter and compiled-model equality before printing the parity caption (`visuals.py:140–144,201–207`).
3. **Medium · adapter replay coverage.** `replay.py:14–16,88–115` reports sampled robot/structure, robot/other-object and carried payload checks. Robot to handled-object distance is excluded even during the post-release retreat, and grip-only phases use calibrated states from commands absent from the archive. The frame grid's “Clear in dense replay” denotes the sampled pairs shown. It does not establish all-pair or continuous clearance. Source endpoint `VERIFIED` is a separate field and can coexist with the observed penetration.
4. **Low · provenance and readability.** V02 references `parity_0` (early base stamp `feda39c`, no adapter module hashes) through input digest `2e9d64520216…`. The final parity rerun is in `final_parity` (digest `cfc597821aed…`). The early and final rows have equal XML hash, compiled-model flag, labels and difference lists. Final replay hash `529938f1b670…` matches the figure input. V01's blue spheres are correctly colored but much smaller than the red cylinders. No synthetic outcome was used.

No adapter geometry or collision-margin regression was detected in the audited nominal teacher paths and three transformed scenes. The inherited finger-state discrepancy needs an explicit clearance criterion at the P1 gate before the smoke path is used as positive clearance evidence. No P2 work was run.

## Reproduction and resource use

Remote output paths here are relative to `~/vheight/p1g2`. Only `archive/`, `logs/`, task-owned parity stores and the posed witness NPZ were written on the remote host. The implementation checkout, read-only teacher and original P1 records were used as inputs. `REMOTE_HOST` designates the provided remote host alias or SSH destination.

Local checkout and read-only setup:

```bash
git status --short --branch
git worktree list --porcelain
git show 898e4e72:docs/reports/P1_impl_notes.md
git ls-tree -r --name-only 898e4e72 src tests
ssh -o BatchMode=yes "$REMOTE_HOST" 'free -g; df -h ~/vheight'
ssh -o BatchMode=yes "$REMOTE_HOST" 'mkdir -p ~/vheight/p1g2/{archive,logs}'
git archive 898e4e72 src tests | ssh -o BatchMode=yes "$REMOTE_HOST" 'tar -x -C ~/vheight/p1g2/archive'
scp -q validation/p1g2/{geometry_teacher,witnesses}.py "$REMOTE_HOST:vheight/p1g2/"
E=$(git worktree list --porcelain | head -1 | cut -c10-)/experiments/p1
python3 -B validation/p1g2/evidence.py "$E"
sha256sum "$E"/{parity_0,final_parity,final_replay}/records.jsonl
diff -u   <(jq -c 'select(.range_m==0.1 and (.pose==[-0.1,-0.1] or .pose==[0.1,0.1]))|[.pose,.grasp_counts]' "$E/calibration.jsonl")   <(ssh -o BatchMode=yes "$REMOTE_HOST" 'head -q -n 1 ~/vheight/p1g2/logs/calib_{low,high}.log' | jq -c '[.pose,.counts]')
```

Remote job shell and invocations (the calibration and parity jobs were run concurrently, while the shorter jobs reused available slots):

```bash
cd ~/vheight/p1g2/archive
free -g
export RIMOR_TEACHER_SNAPSHOT="$HOME/vheight/src_8fe96075/shelf_6x6_open_sides/dataset_bd_classquota_without_home_position_no_overpass"
export PYTHONPATH=src MUJOCO_GL=egl OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
nice -n 10 timeout 120 "$HOME/yadu_bd/venv/bin/python" -B -m unittest discover -s tests -v > ../logs/tests.log 2>&1
run() {
    limit=$1
    log=$2
    shift 2
    nice -n 10 timeout "$limit" /usr/bin/time -v "$HOME/yadu_bd/venv/bin/python" -B "$@" > "../logs/$log.log" 2>&1
}
run 1800 calib_low ../geometry_teacher.py calibrate -0.10 -0.10
run 1800 calib_high ../geometry_teacher.py calibrate 0.10 0.10
run 1800 parity0_retry ../geometry_teacher.py parity 0
run 1800 parity1_retry ../geometry_teacher.py parity 1
run 120 source ../geometry_teacher.py source
run 1800 transform_retry ../geometry_teacher.py transform
run 1800 nominal ../witnesses.py
run 300 posed_control ../witnesses.py --pose 0.01 0.01
```

The initial parity runs (`run 1800 parity0 ../geometry_teacher.py parity 0` and the corresponding `parity1` invocation) compared JSON serialization as text and failed on a representation difference. The retry compares decoded values and logs every differing key or value. The first transform assertion (`run 120 transform ../geometry_teacher.py transform`) compared derived dimensions bitwise and tripped on 1.11 × 10⁻¹⁶ m roundoff. The retry used the same 10⁻⁹ m tolerance as the position checks. The initial combined witness invocation (`run 300 witnesses ../witnesses.py`, before splitting modes) used (+0.05, −0.05) m and completed the two nominal replays and both nonzero queries. Its obstacle subcheck stopped for lack of a successful baseline there. The later (+0.01, +0.01) m run supplied a baseline and a blocked waypoint. The phase-specific late nominal and posed jobs are reproducible from the committed validation scripts.

The remote jobs spanned about 6 min 37 s from the unit-test log to the last calibration log. Timed jobs used about 1,028 CPU seconds in aggregate including retries. The largest observed per-process peak RSS was 560,392 KiB. Calibration elapsed times were 335.12 and 318.90 s, and successful parity runs took 29.19 and 122.47 s. At most four simulator processes ran concurrently, with BLAS/OMP set to one thread per process. Recorded available host RAM was 120–121 GiB. The final targeted process check showed no running validation scripts. The host showed 32 GB free disk at startup.
