# Task routing log (public-safe; host paths and private identifiers redacted)

| Task | Role | Requested model | Actual provider / model / reasoning | Scope | Status | Output |
|---|---|---|---|---|---|---|
| P0-S1 | GEMINI_SOURCE_SCOUT | Gemini 4 Hydrogen High | antigravity / gemini-4-hydrogen (executed `gemini-4-hydrogen-high`) / high | read-only geometry & roadmap extraction | first run interrupted (network); retry **completed** | findings folded into P0_audit §2–4, §6 (independently re-checked by lead: `kind()` CERTIFIED defect, arm_ceiling y=0, robot attach frame) |
| P0-S2 | GEMINI_SOURCE_SCOUT | Gemini 4 Hydrogen High | antigravity / gemini-4-hydrogen / high | read-only RIMOR 3D model / benchmark location | first run interrupted; retry **failed: provider quota exhausted** | performed by LEAD (Opus 5.5 High) read-only → P0_audit §1, §5 |
| P0-L1 | GEMINI_LIT_SCOUT | Gemini 4 Hydrogen High | not launched (quota) | literature | performed by LEAD (Opus 5.5 High) | docs/literature/novelty_matrix.md |
| P0-R1 | LEAD_OPUS | Opus 5.5 High | claudeAgent / claude-opus-5-5 / high | P0 audit, config, gate | **done** | docs/reports/P0_audit.md, configs/p1_p2_protocol.yaml |
| P1-G1 | SOL_GEOMETRY | Sol 6.2 Medium | codex / gpt-6.2-sol / medium; isolated worktree | pose scene adapter, transform tests, nominal parity, calibration table, V01/V02 | **done** (one scope stop resolved by lead: target_transfer_to_goal) | branch t3/pose-scene-adapter @ 898e4e72; run evidence local-only |
| P1-G2 | SOL_VALIDATOR | Sol 6.2 Medium | codex / gpt-6.2-sol / medium; isolated worktree, separate remote dir | independent audit of 898e4e72 | **done**: 9/9 PASS; inherited finger-preshape checker gap; 2 adapter evidence-gate limitations | docs/reports/P1_G2_validation.md (commit 77bd07b, cherry-picked) |
| P1-R1 | LEAD_OPUS | Opus 5.5 High | claudeAgent / claude-opus-5-5 / high | P1 review, amendments A2/A3, parity-gate fix, gate report | **done**: P1 PASS | docs/reports/P1_geometry_parity.md |
| P2-E1 | SOL_EXPERIMENTS | Sol 6.2 Medium | codex / gpt-6.2-sol / medium; isolated worktree, separate remote dir | P2 harness (T0–T5), reason-template classifier, A3 contact audit, 2-root calibration smoke, cost estimate | **done**; acceptance (a)–(d) pass; reason table signed off by lead | commits a94dcae, f816e21, e01f4f1 on main; docs/reports/P2_E1_harness.md |
| P2-E1b | SOL_EXPERIMENTS | Sol 6.2 Medium | codex / gpt-6.2-sol / medium; same thread/worktree as P2-E1 | full 12-root × 9-pose pilot, seeds 0–2 per A4; gate statistics | **done** (driver completed 23:1x: 7506/7506 rows, 43.4 CPU h, 4.4 h wall, no stop rule hit); code on main (bca169c, eee95e9, eceb913) | docs/reports/P2_E1_pilot.md on return |
| P2-E2 | SOL_EXPERIMENTS | Sol 6.2 Medium | codex / gpt-6.2-sol / medium; isolated worktree, separate remote dir | sealed RIMOR decisions under X/Y at 9 poses × 3 seeds; comparison | agent **stopped: provider quota** after nominal acceptance 9/9; detached sweep continues; code + draft on main (281d77b) | docs/reports/P2_E2_rimor.md on return |
| P2-V1 | SOL_EXPERIMENTS | Sol 6.2 Medium | **claudeAgent / claude-sonnet-5-5 / medium** (quota fallback, user-authorised) ; isolated worktree, laptop-local, no MuJoCo | V03–V09 figure code + HTML index; rendered on calibration smoke fixture | **done**: V03–V07, V09 + index rendered on smoke fixture; V08 synthetic-tested only; laptop peaked 84 °C during tests → final renders on remote | docs/reports/P2_V1_figures.md (da3fea3 → main dbf3bca) |
| P2-E2b | SOL_EXPERIMENTS | Sol 6.2 Medium | **claudeAgent / claude-opus-5-5 / medium** (user routing 2026-12-18); isolated worktree | validate 270 RIMOR X/Y rows, per-pose results, finish report (comparison after pilot) | **done**: 270/270 rows validated (193 VERIFIED, 77 UNKNOWN, 0 DOMAIN_EXHAUSTED); comparison pending pilot | docs/reports/P2_E2_rimor.md (ac495d5 → main 2d70672) |
| P2-E1c | SOL_EXPERIMENTS | Sol 6.2 Medium | claudeAgent / claude-opus-5-5 / medium; isolated worktree | pilot evidence copy, gate-stat recomputation, RIMOR comparison, post-hoc diagnostic D1 (single-action isolation; declared after gate stats seen, does not change gate) | **done**: gate stats recomputed (match); RIMOR comparison; D1 relocation ISOLATED_OK 21/34 actions (193/316 instances), ISOLATED_FAIL upper bound 13/34 (ceiling confound) | docs/reports/P2_E1_pilot.md (2816fd2 → main 5e328c8) |
| P2-V1b | SOL_EXPERIMENTS | Sol 6.2 Medium | claudeAgent / claude-opus-5-5 / medium; isolated worktree; renders on remote only | final V03–V09 on pilot + RIMOR records, V06 MuJoCo witness frames, fixes | **done**: 59 PNGs rendered on host from pilot + RIMOR records; 14/14 spot checks; V06 frames (kinematic replay of stored witnesses) | experiments/p2/figures/ (local); 29ff045 → main 3617622 |
| P2-A1 | SOL_VALIDATOR | Sol 6.2 Medium | claudeAgent / claude-opus-5-5 / medium; separate instance and worktree | independent provenance, replay, alternative-seed falsification (seeds 3–7), T1-confound sensitivity, D1/RIMOR audit | **done**: 7/7 checks PASS (IK seeding UNRESOLVED: fixed in source); 0/60 seed flips, 0/12 at 4× RRT; no falsifying example | docs/reports/P2_A1_validation.md (9a189f1 → main da3e0ad) |
| P2-EV | GEMINI_EVIDENCE_SCOUT | Gemini 4 Hydrogen High | not run separately; spot checks folded into P2-V1b (14 cells) and P2-A1 (12 replays, counts, wording) | — | **subsumed** | — |
| P2-R1 | LEAD_OPUS | Opus 5.5 High | claudeAgent / claude-opus-5-5 / high | P2 synthesis and decision | **done**: GO (qualified) under frozen A4 gate; next = IK-sampler falsification; STOP for user | docs/reports/P2_feasibility_report.md |
| P3-I1 | SOL_EXPERIMENTS (inventory) | Opus 5.5 medium | claudeAgent / claude-opus-5-5 / medium; isolated worktree, separate remote dir | read-only inventory of all 3D RIMOR datasets (splits, categories, K), decision coverage, inference reproduction, X/Y cost estimate | **done**: 3,620 unique scenes (3,489 compatible); GPU inference reproduces sealed decisions 10/10; nominal X/Y parity 17/18 extra (1 unexplained NONE root); A+B cost 592 CPU-h central | docs/reports/P3_I1_inventory.md |
| P3-K1 | SOL_EXPERIMENTS | Opus 5.5 medium | claudeAgent / claude-opus-5-5 / medium; isolated worktree, separate remote dir | logged IK-seed parameter (default = source), parity, IK-seed falsification on P2 failing instances + controls | **done**: default-seed parity exact (350/350 reruns, 4/4 parity roots); failing→VERIFIED 6/179 any-of-4 seeds (3.4%), 9/179 at 4× IK budget; all flips at h=−10; gate (c) 8–9 roots under every variant; recommendation: keep IK seed 7 + low-height 4× budget re-check | docs/reports/P3_K1_ik_seed.md |
| P3-E1 | SOL_EXPERIMENTS | Opus 5.5 medium | claudeAgent / claude-opus-5-5 / medium; isolated worktree, separate remote dir | sweep preparation only: inference for undecided scenes (CUDA), 21-placement T0/T2 calibration, nominal-mismatch diagnosis, resumable runner, ≤200-job smoke, measured runtime | **done**: 3,094 decisions inferred (CUDA; sealed 395/395 re-reproduce); calibration 0 INVALID_START at 21 placements; nominal mismatch = V3.4 FAIL_Y-first labelling (parity 27/27 with V3.4 rule); runner 74 tests; 171-job smoke incl. kill/resume; measured A+B 509.5 CPU-h; **Part A+B launched** (seed 0 / IK seed 7) | docs/reports/P3_E1_prep.md |
| P3-SW | sweep (detached, P3-E1 runner) | — | host runner, code f1b203c, IK seed 7 | Part A+B, 91,623 jobs | **done** 2026-12-20 (≈29 h wall, 452.8 CPU-h): ABSTAIN 10,668; VERIFIED_CONTACT_FREE 47,217; VERIFIED_WITH_CONTACT 4,321; X_FAIL 19,355; Y_FAIL 10,062; 0 UNKNOWN | host sweep dir (runs sha c5f338c4…) |
| P3-E2 | SOL_EXPERIMENTS | Opus 5.5 medium | claudeAgent / claude-opus-5-5 / medium; isolated worktree, separate remote dir | pre-declared IK robustness pass (h ≤ −7.5, u=0; nominal Part-B reference) + tier-separated analysis, paired stats, CIs | **done**: 9,634 IK jobs, 24/24 controls reproduced; paired tables and report verified | docs/reports/P3_E2_sweep_results.md |
| P3-V1 | SOL_EXPERIMENTS | Opus 5.5 medium | claudeAgent / claude-opus-5-5 / medium; isolated worktree; host rendering only | F1–F10 sweep figures + offline index | **done**: F1–F10, including F9b, rendered on the server | docs/reports/P3_V1_figures.md |

User decision 2026-12-18: remaining Gemini roles (GEMINI_*_SCOUT) are routed to `codex / gpt-6.2-sol / reasoningEffort=low`.
User decision 2026-12-18: the remote server may be used for compute; laptop temperature must stay below 88 °C (no simulation runs on the laptop).

User decision 2026-12-18: on provider quota exhaustion, delegates automatically fall back between codex gpt-6.2-sol and Claude Sonnet (claude-sonnet-5-5) at the closest reasoning level; the substitution is logged here.
User decision 2026-12-18 (later, supersedes the line above for model choice): Opus 5.5 medium (claudeAgent claude-opus-5-5, effort medium) for all delegated work; Sonnet only for minute tasks; Opus 5.5 high only for lead thinking/planning. Quota fallback between providers remains automatic.
User decision 2026-12-18: the task-level positive witness is `target_transfer_to_goal` (complete executed transfer of the target into its recorded in-shelf goal cell, through retreat); no removal through the opening is added.

User decision 2026-12-19: P3 authorized — full-inventory placement-sensitivity study of RIMOR V3.4 original decisions (h and u each −12.5..+12.5 cm step 2.5; 1D sweeps first, 11×11 subject to compute review), X/Y protocol × 3 seeds, inference with existing checkpoints where decisions are missing, no retraining/new planner; IK seeding to be resolved first; code and reports to be pushed to GitHub; stop for discussion after experimentation.
User decision 2026-12-19 (supersedes the 11×11 part above): the full 11×11 factorial sweep is removed. Evaluate only the 21 unique placements of the two axial sweeps (h at u=0; u at h=0; nominal shared) across all available compatible scenes, with one validated seed per placement; additional seeds (1, 2) only on a stratified robustness subset. Revised runtime to be estimated before launch.
User decision 2026-12-19: launch the full 21-placement study (Part A, then Part B) without a further review stop once P3-E1 prep passes acceptance; no active monitoring (completion-driven only).
Lead decision 2026-12-19 (pre-declared, before any sweep row was analysed): the main sweep keeps the default IK sampler (seed 7). After Part A+B, an **IK robustness pass** runs on every row at h ≤ −7.5 cm (u = 0): non-VERIFIED rows are re-evaluated with the 4× IK budget, and VERIFIED rows are re-run under one alternative IK seed (11). These are reported as separate columns: VERIFIED (default), VERIFIED (4× IK only), and VERIFIED-unstable. The main-protocol numbers are never replaced, and the pose effect at h ≤ −7.5 cm carries the IK caveat.

## Height verification (`rimor-height-v1`), from 2026-12-22

User decision 2026-12-22: execute the height-only verification from the attached prompt, end to end, on local branch `height-verification`; no push. Routing: **Claude Opus 5.6 only**, High for lead, science and independent validation, Medium for implementation, experiments and analysis, for every task and subtask, with **no automatic fallback**. The attachment names Opus 5.5; the user's message names 5.6 and governs. This supersedes the AGENTS.md roster and all earlier fallback decisions.

| Task | Requested | Actual (verified in T3) | Scope | Status |
|---|---|---|---|---|
| HV-0 | Opus 5.6 High | claudeAgent / claude-opus-5-6 / high (lead thread) | protocol, integration, interpretation | **done** |
| HV-1 | Opus 5.6 Medium | claudeAgent / claude-opus-5-6 / medium (executedModel confirmed) | P3 provenance, recount, early-exit audit (no simulation) | **done**: hashes and reference counts match; ±12.5 cm CF gap +28.4 pp on A1, also in L0 and Y alone; branch-stop rule and planner slab flagged | 
| HV-2 | Opus 5.6 Medium | claudeAgent / claude-opus-5-6 / medium (executedModel confirmed) | panel, bank, evaluator wrapper, policies, continuity, runner, timing pilot | **done**: parity 88/88 exact; B = 23.43 s; A, C, D, F after reuse 16,625 jobs, about 156 CPU h; amendments PA7–PA13 |
| HV-3 | Opus 5.6 Medium | claudeAgent / claude-opus-5-6 / medium (executedModel confirmed) | reference grasp map, per-stage grasp probes, modified checks | **done**: map reproduces P3 at all 11 heights; low loss mostly planner slab, high loss structure; 3,520 grasp comparisons without mismatch; job keys unified by lead |
| HV-4 | Opus 5.6 Medium | claudeAgent / claude-opus-5-6 / medium | statistics, verdict and figure code before any A1 outcome (PA13) | **done**: 51 new tests; found biased reading rules, fixed as PA14–PA19; PA14–PA19 implemented, 107 host tests pass |
| HV-5 | Opus 5.6 High | claudeAgent / claude-opus-5-6 / high | independent pre-launch review of ecd7718 | **GO AFTER FIXES**: 3 launch blockers, 7 analysis findings; lead fixed L1–L3 and A3 (PA25–PA30), HV-4 fixes the rest |
| HV-6 | Opus 5.6 High | claudeAgent / claude-opus-5-6 / high requested | independent recount code written blind from the protocol; re-check of the analysis fixes; later recount of A1 and A0 | **done**: recount written before reading the analysis; about 18,000 shared numbers per study agree; 5 minor bugs fixed by lead (PA31, PA32); real-data recount pending |
| – | – | – | analysis commit for A1: `ce7c032883c2c46c80979e15a29c7b875737e3b9` | committed before any A1 row was read |
| – | – | – | A1 run: 13,862 jobs, 0 UNKNOWN, 1,214 of 1,214 P3 rows exact; lock file sha256 `06683ec3267c72037e28203eaa38b9bb013e7992594fa40b6d9073b39572970f`, strongest R schedule R1_seeds | locked 2026-12-23 before any A0 row was read; A0 running blind |
| – | – | – | A0 run 6,108 jobs (rows sha256 `7f33680652a650caef1951cccfa394097c4b0e67a711646dc5ced3fc3b6e92c7`), 582 of 582 P3 rows exact; retest 132 and continuity 99 jobs (rows sha256 `8649702df41d196b51d5d3826cf334554f8e94905b3757dcd8aae1fb05a70f74`) | done, 0 unknown; A0 opened with the lock |
| – | – | – | final two-tier analysis and recount: 0 differences; report draft `height_verification_v1_report.md` | reviewed by HV-7 |
| HV-7 | Opus 5.6 High | claudeAgent / claude-opus-5-6 / high (executedModel confirmed) | independent final review of the report at `076ae2c`; own recount from raw rows; no simulation | **ACCEPT AFTER FIXES**: numbers match; 5 must-fix and 10 should-fix wording findings, all applied by the lead |

## Height planning (`rimor-hp-v1`), from 2026-12-24

User decision 2026-12-24: execute the height-planning assignment end to end on a new local branch from `9617b3c`; routing Claude Opus 5.6 only, High for lead, specialist and reviewer, Medium for workers A, B and C; no push, no hardware, no new learning. This replaces the P2 stopping point and the older model roster. Limits: 4 single-thread workers, 24 CPU-hours and 8 hours elapsed for pilot and evaluation.

| Task | Requested | Actual | Scope | Status |
|---|---|---|---|---|
| HP-0 | Opus 5.6 High | claudeAgent / claude-opus-5-6 / high (lead thread) | decision sheet, planner architecture, integration, evaluation run and report | evaluation done at `f526702`: 720 solves, 0 crashes, recount 0 of 4,034 numbers differ; two post hoc checks run |
| HP-1 | Opus 5.6 High | claudeAgent / claude-opus-5-6 / high (executedModel confirmed) | one challenge to the method, prior work | **done** (`4b14fe3`): adopted subset sweep as the core planner, sequences as the only interface, hard and soft conflicts, cheap checks first. Not adopted: all-comers as primary set (the assignment fixes the witnessed set; both are reported) |
| HP-A | Opus 5.6 Medium | claudeAgent / claude-opus-5-6 / medium | motion layer, execution and replay, height calibration, new scenes, witnesses | **done** (`23a8223`), 15,799 CPU s; region 0.305–0.680 m; 60 scenes and 180 pairs frozen unsolved; lead keeps the region below 0.47 m and splits results there |
| HP-B | Opus 5.6 Medium | claudeAgent / claude-opus-5-6 / medium | hypothetical scene, sequence streams M1–M5, executor loop, one-query CLI, tests | **done** (`eed4736`), 9,080 CPU s; M4 34, M3 33, M2 30, M1 27, M5 18 of 36 development pairs; merged with one lead correction (three passes over shorter sequences) |
| HP-C | Opus 5.6 Medium | claudeAgent / claude-opus-5-6 / medium | pinned runner, metrics, figures, independent recount, replays, cost pilot on development scenes | **done** (`e42b0bf`), 4,161 CPU s; 139.5 CPU s per pair; second development sample M3 23, M4 21, M2 17, M1 15 of 24 |
| HP-R | Opus 5.6 High | claudeAgent / claude-opus-5-6 / high requested; the reviewer confirms the model, effort not visible to it | fresh independent review of the report at `62bbed1`: own recount, 8 replays, fairness and leakage check; about 45 CPU s | **ACCEPT AFTER FIXES** (`HP_R_review.md`): counts match, replays exact, no leak; 4 must-fix and 6 should-fix findings, all applied by the lead in one pass |

## Height planning, second study (`rimor-hp-v2`), 2026-12-26

User decision 2026-12-26: continue on `hp-v2-reach-and-repair`; Claude Opus 5.6 only, one High lead, Medium for bounded help; new ceiling of 36 CPU-hours, 4 workers, 12 hours elapsed; local commits only, no push.

| Task | Requested | Actual | Scope | Status |
|---|---|---|---|---|
| HP2-0 | Opus 5.6 High | claudeAgent / claude-opus-5-6 / high requested (lead thread) | geometry, M3-R, M6, protocol, evaluation, report; no worker was used | evaluation at `4e3ee47`: 2,076 solves on the main track, 428 on the arm-ceiling track, 0 crashes; two post hoc controls (M4H, M3H) |
| HP2-R | Opus 5.6 Medium | claudeAgent / claude-opus-5-6 / medium requested | fresh read-only review at `ce829c6` | **ACCEPT AFTER FIXES** ([review](../reports/HP2_R_review.md)): numbers and replays hold; one mechanism claim withdrawn and replaced after a further control (M3H); all points applied in one pass |

## Height planning, third study (`rimor-hp-v3`), 2026-12-26

User decision 2026-12-26: continue from `hp-v2-reach-and-repair`; Claude Opus 5.6 only, High as lead, Medium for scoped help, no nested delegation; ceiling 48 CPU-hours, 6 workers, 16 hours elapsed; local commits only, no push.

| Task | Requested | Actual | Scope | Status |
|---|---|---|---|---|
| HP3-0 | Opus 5.6 High | claudeAgent / claude-opus-5-6 / high requested (lead thread) | method M7, protocol, evaluation, report | formal tracks at `79927a3`: 2,163 solves, 0 crashes; ablation 300 solves; three logged follow-ups (M7X, M6G and the clean 2 × 2 study with M3X/M4X); 47.4 of 48 CPU-h in all |
| HP3-L | Opus 5.6 Medium | claudeAgent / claude-opus-5-6 / medium | literature check of the candidate method | **done** ([report](../reports/HP3_literature.md)): no single part is new; closest work REAP |
| HP3-G | Opus 5.6 Medium | claudeAgent / claude-opus-5-6 / medium | rig checklist, schematic, mounting variants | **done** ([report](../reports/HP3_mounting.md)), 0.86 CPU-h |
| HP3-A | Opus 5.6 Medium | claudeAgent / claude-opus-5-6 / medium | ablation of M6 | **done** ([report](../reports/HP3_ablation.md)), 2.83 CPU-h; reuse explains 83% of M6's gain |
| HP3-R | Opus 5.6 Medium | claudeAgent / claude-opus-5-6 / medium | independent review of `1d1f744` | **ACCEPT AFTER FIXES** ([report](../reports/HP3_R_review.md)): numbers agree, several explanations too strong. Text corrected in one pass by the lead, clean 2 × 2 study added; the corrections were not reviewed again |

## Height planning, fourth study (`rimor-hp-v4`) and first RIMOR study (`rimor-hr-v1`), 2026-12-26 to 27

Branch `hp-v4-matched-search`, from `hp-v3-obstruction`. 72 CPU-hours granted.

| Task | Requested | Actual | Scope | Status |
|---|---|---|---|---|
| HP4-0 | Opus 5.6 High | claudeAgent / claude-opus-5-6 / high requested (lead thread) | matched kernels, protocol, evaluation, mechanism, report. Project 1B | code `1c91401`, protocol `6c19190`; five tracks, 0 crashes |
| HR-0 | Opus 5.6 High | same thread | RIMOR at a changing height: methods, retraining, controls, report. Project 1A | protocol, amendment and learned code private; public version of the protocol; 2,808 runs, 0 crashes |
| HP4-S | – | same thread | split into Projects 1A and 1B on the owner's decision of 2026-12-27 | documents in `docs/projects` |
| HP4-R | Opus 5.6 Medium | claudeAgent / claude-opus-5-6 / medium requested (delegated thread) | independent review of the whole, read-only | ACCEPT AFTER FIXES; 20 findings, all handled: [review](../reports/HP4_R_review.md) |

| Task | Requested | Actual | Scope | Status |
|---|---|---|---|---|
| P1B-0 | Opus 5.6 High | claudeAgent / claude-opus-5-6 / high requested (lead thread) | motion table, diary of the search, height error, theory, long runs. Project 1B | `p1b-table-v1`: stop. `p1b-margin-v1`: trajectories go on, sequences dropped |
| P1-R | Opus 5.6 Medium | claudeAgent / claude-opus-5-6 / medium requested (delegated thread) | independent review of 1A and 1B, read-only | findings handled, four small checks added: [review](../reports/P1_R_review.md) |
| P1B-1 | Opus 5.6 High | claudeAgent / claude-opus-5-6 / high requested (lead thread) | relaxations, search over arrangements, clearance against check. Project 1B, 2026-12-28 | `p1b-joint-v1`: four planned tests passed. `p1b-clearance-v1`: check dropped |
| P1B-R | Opus 5.6 Medium | claudeAgent / claude-opus-5-6 / medium requested (delegated thread) | independent review of P1B-1, read-only | findings handled, two controls added: [review](../reports/P1B_R_review.md) |
| P1B-2 | Opus 5.6 High | claudeAgent / claude-opus-5-6 / high requested (lead thread) | diagnosis, restart and cut steps, PDDLStream, second arm, final study. Project 1B, 2026-12-29 to 30 | `p1b-final-v1`: four planned tests passed, default JD8 |
| P1B-FR | Opus 5.6 Medium | claudeAgent / claude-opus-5-6 / medium requested (delegated thread) | independent review of `p1b-final-v1`, read-only | ACCEPT AFTER FIXES; 13 findings handled, equal-time rivals added: [review](../reports/P1B_FR_review.md) |
| P1B-FR2 | Opus 5.6 Medium | claudeAgent / claude-opus-5-6 / medium requested (delegated thread) | runs after the first review, wording, 12 difficult replays with negative controls; read-only, own server directory | ACCEPT AFTER FIXES; 7 findings handled, stronger rivals added: [review](../reports/P1B_FR2_review.md) |
| P1B-3 | Opus 5.6 High | claudeAgent / claude-opus-5-6 / high requested (lead thread) | audit of `p1b-final-v1`, test of history-dependent placements, next study. Project 1B, 2026-12-30 | stage 1: [audit](../reports/p1b_audit_v1_report.md) |
| P1B-HC | Opus 5.6 Medium | claudeAgent / claude-opus-5-6 / medium requested (delegated thread) | critic of the draft of `p1b-history-v1`, read-only, before any run | RUN AFTER FIXES; 12 objections, all used |
