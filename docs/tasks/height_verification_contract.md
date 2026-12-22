# Module and record contract for `src/vheight/hv/` (protocol `rimor-height-v1`)

Existing modules (`vheight.p2.*`, `vheight.p3.*`, `vheight.ik`, `scene_adapter`) are **not edited**: evidence reuse depends on their behaviour. New code wraps them.

| Owner | Files |
|---|---|
| HV-1 | `hv/recount.py`, `tests/test_hv_recount.py`, `docs/reports/HV1_p3_recount.md` |
| HV-2 | `hv/{__init__,config,panel,bank,jobs,runner,trial,policies,continuity,parity}.py`, `tests/test_hv_{panel,bank,runner,policies,continuity}.py`, `docs/reports/HV2_harness.md` |
| HV-3 | `hv/{geometry,refmap}.py`, `tests/test_hv_geometry.py`, `docs/reports/HV3_geometry.md` |
| later | `hv/{stats,figures}.py` |

**Job** (JSON, one per line in a manifest): `key`, `kind` (`trial`, `policy`, `continuity`, `probe`, `refmap`), `exp` (`A`, `B`, `C`, `D`, `E`, `F`, `CONFIRM`, `PARITY`, `PILOT`), `scene_hash`, `h_cm`, and kind-specific fields. Trials: `plan_hash`, `slot`, `sequence` (`[[object_id, [row, col]], …]`), `ik` (all four sampler parameters), `rrt_seed`, `grasp_order` (null = source order, else an integer seed), `modified` (null, a modified-check name, or names joined by `+` in alphabetical order; applied through `hv.geometry.modified(name)`). Keys are canonical and contain every field that can change an outcome.

**Handler** (runs inside a freshly forked child): `run(job, root, ctx) -> dict`, found through `runner.HANDLERS[kind]`. `probe` and `refmap` map lazily to `hv.geometry.run` and `hv.refmap.run`. `ctx` has `out` (Path), `store` (witness store path) and `config`.

**Row** = job fields + scene metadata (`root_id`, `root_sha256`, `tier`, `L`, `n_objects`) + handler result + `cpu_s` (user + system, child processes included), `wall_s`, `peak_rss_kib`, `reused_from` (null or source log + key) + `provenance` hashes. Trial results carry `outcome`, `x_bit`, `y_bit`, `x_fail`/`y_fail`, `max_penetration_mm`, `start` and the full raw `xy` record.

`plan_hash` = SHA-256 of the canonical JSON sequence; `[]` is the direct plan. `bank.jsonl`, `panel.jsonl` and all manifests are private (git-ignored) and SHA-256 pinned.

Amendments PA1–PA6 (protocol §7) add Experiment F, the `all_branches` check, the evaluator-file reuse rule and `at_ready` logging in trials and continuity.
