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
| P2-E1b | SOL_EXPERIMENTS | Sol 6.2 Medium | codex / gpt-6.2-sol / medium; same thread/worktree as P2-E1 | full 12-root × 9-pose pilot, seeds 0–2 per A4; gate statistics | agent **stopped: provider quota**; detached remote driver continues; code on main (bca169c, eee95e9, eceb913) | docs/reports/P2_E1_pilot.md on return |
| P2-E2 | SOL_EXPERIMENTS | Sol 6.2 Medium | codex / gpt-6.2-sol / medium; isolated worktree, separate remote dir | sealed RIMOR decisions under X/Y at 9 poses × 3 seeds; comparison | agent **stopped: provider quota** after nominal acceptance 9/9; detached sweep continues; code + draft on main (281d77b) | docs/reports/P2_E2_rimor.md on return |

User decision 2026-12-18: remaining Gemini roles (GEMINI_*_SCOUT) are routed to `codex / gpt-6.2-sol / reasoningEffort=low`.
User decision 2026-12-18: the remote server may be used for compute; laptop temperature must stay below 88 °C (no simulation runs on the laptop).
| P2-V1 | SOL_EXPERIMENTS | Sol 6.2 Medium | **claudeAgent / claude-sonnet-5-5 / medium** (quota fallback, user-authorised) ; isolated worktree, laptop-local, no MuJoCo | V03–V09 figure code + HTML index; rendered on calibration smoke fixture | **running** (launched 2026-12-18) | docs/reports/P2_V1_figures.md on return |

User decision 2026-12-18: on provider quota exhaustion, delegates automatically fall back between codex gpt-6.2-sol and Claude Sonnet (claude-sonnet-5-5) at the closest reasoning level; the substitution is logged here.
