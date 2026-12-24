# HP-C: launch, tables, recount, figures and films

Date: 2026-12-24. Protocol `rimor-hp-v1` DRAFT 2, sections 4 and 7 to 11. All numbers here are development data. No evaluation scene was opened, solved, witnessed or drawn.

## Result

- **Cost: 139.5 CPU s per pair** for M1 to M4 at 93.72 CPU s each (24 pairs, 8 scenes). The runner itself adds 0.003 s per solve.
- **About 203 pairs fit into 8.0 CPU-hours and 242 into 9.5**, so the 180 planned pairs fit if the evaluation costs the same as this sample. That is uncertain: with the 95% interval of the mean cost (77 to 207 s, scenes resampled), 8.0 h holds 136 to 368 pairs. If no method solved anything it would hold 75.
- **Repeated solves gave the same plans, but not the same CPU times.** All 6 repeats had the same outcome and the same sequences in the same order, and where a plan was found the same motion. The four that found a plan took 7 to 11% more CPU.
- **M3 solved 23 of 24 pairs, M4 21, M2 17, M1 15.** Again no sign that planning at the given height beats planning at 0.55 m.
- Metrics and recount agree on all 3,444 numbers of the pilot.

## Before the evaluation: for the lead

1. **M4 cannot run outside the operating region.** `solve(allow_untested=True)` does not pass the option on to `Hypothetical`, so M4 is refused there. The runner's `--allow-untested` widens the region inside the child instead, for development scenes only. The evaluation heights lie inside the region, so it is not affected.
2. **Decide the witness and audit budgets.** They are not in the 139.5 s. At 300 s each, the constructive source alone could take 15 CPU-hours for 180 pairs.
3. **Resume needs the same code, input, method list, budget, seed and `--blind`.** Anything else is refused. The CPU cap, cores and `--limit` may change.
4. **The clock still moves by up to about 10%** between pinned runs. The methods of a pair share a core and run back to back, which limits this but does not remove it.
5. **Pinning does not reserve a core.** Another project's jobs share the host. In the pilot wall time was at most 1.8% above CPU time.

## Commands

Set `HP` to the study directory on the host, `SHA` to the exported commit (merged with the witness branch), `ROOTS` to the frozen roots and `SCENES` to the frozen set (`scenes.jsonl`, `bank.jsonl`, `decisions.jsonl`, `MANIFEST.json`). `env.sh` sets the teacher snapshot, `PYTHONPATH`, `MUJOCO_GL=egl` and one thread per library.

```bash
source env.sh $SHA
C="--scenes $SCENES --roots $ROOTS --witness $HP/run/witness --cores 4,5,6,7 --blind"
R="$PY -B -m vheight.hp.runner"

# methods: launch, and resume with the same line
nohup $R run $C --out $HP/run/methods --cpu-cap-h 8.0 >> methods.log 2>&1 &

# witness sources and audit; the budgets are the lead's decision
$R jobs constructive --scenes $SCENES --budget B1 --to constructive.jsonl
$R run $C --jobs constructive.jsonl --out $HP/run/witness/constructive --cpu-cap-h H1
$R jobs unguided --scenes $SCENES --budget B2 --to unguided.jsonl \
   --rows $HP/run/methods/rows.jsonl $HP/run/witness/constructive/rows.jsonl
$R run $C --jobs unguided.jsonl --out $HP/run/witness/unguided --cpu-cap-h H2
$R jobs audit --scenes $SCENES --budget 300 --count N --to audit.jsonl --rows \
   $HP/run/methods/rows.jsonl $HP/run/witness/constructive/rows.jsonl $HP/run/witness/unguided/rows.jsonl
$R run $C --jobs audit.jsonl --out $HP/run/audit --cpu-cap-h H3

# status; stop after the running pairs; stop at once (running solves are not recorded)
$R status --out $HP/run/methods
touch $HP/run/methods/STOP                      # remove it before resuming
kill $(cat $HP/run/methods/runner.pid)

# after unblinding: tables, recount, figures
ROWS="$HP/run/methods/rows.jsonl $HP/run/witness/constructive/rows.jsonl $HP/run/witness/unguided/rows.jsonl $HP/run/audit/rows.jsonl"
$PY -B -m vheight.hp.metrics --scenes $SCENES --rows $ROWS --out $HP/run/tables
$PY -B -m vheight.hp.recount --scenes $SCENES --rows $ROWS --tables $HP/run/tables/tables.json
$PY -B -m vheight.hp.figures --tables $HP/run/tables/tables.json --out $HP/run/figures

# film of a plan; film of a failed solve
$PY -B -m vheight.hp.film show --root ROOT.json --trace $HP/run/methods/traces/HASH.json.gz --out film
$PY -B -m vheight.hp.film furthest --root ROOT.json --height H --method M1 --bank $SCENES/bank.jsonl --out prefix.json
$PY -B -m vheight.hp.film show --root ROOT.json --trace prefix.json --failure "TEXT" --out film_failed
```

`rows.jsonl` holds outcomes. During a blind run only `status` and the log may be read.

The host commands ran on development scenes, except these: four cores at once, `--blind` for the methods, resume, and the STOP file. The last three are covered by tests with fake jobs; four cores are untested. `kill` was used once on the host.

## How the runner works

- **Order.** Pairs are hashed within each stratum and height third, and the lists are merged in proportion. In a test with 60 scenes every checked prefix is within about one pair of the exact share.
- **CPU cap.** A pair starts only if it still fits when every open solve uses its whole budget. The cap therefore holds, up to 434 s stay unused, and started pairs are always finished.
- **What a method gets.** The output of `witness.query` and, for M1 and M2, their own frozen record. Before the solve the child closes the witness, roots and frozen directories and the runner's own rows and traces to itself. This stops Python file access, not C code.
- **Blind mode.** Log and status show finished jobs, total CPU, whether the run is complete and the number of crashed jobs. The crash count goes beyond the specification: without it a broken run would look healthy. The number of unguided and audit jobs stays hidden, because it is an outcome. Evaluation strata are refused without `--blind`.
- **Limits.** Wall limit per solve 3 × budget + 60 s, giving `UNKNOWN` / `ADMIN_WALL`. New jobs wait below 8 GB of free RAM; no new pairs start below 20 GB of free disk.

## Reading the tables

- A plan counts as evidence for W whenever it was confirmed, also after 93.72 s. A solve counts only if its first confirmation came in time.
- Pairs with an invalid start, or for which not all four methods ran, are left out of every rate and counted in the flow table.
- Crashed and wall-stopped solves count as unsolved and are listed in the flow table.
- "Guidance removed" subtracts guidance CPU from the confirmation time. It cannot add plans a method might have found with that CPU.
- Rescue classes compare M4's best plan with the original sequence, for M2 too. An extra column says whether that plan was already in the bank.
- The recount shares no function with the metrics. It uses the same random generator, seed and scene order, since intervals could not be compared otherwise.

## Pilot

Eight scenes of the A1 panel by hash, none used by HP-B: two of original length 1, three of length 2, three of length 3. Budget 93.72 CPU s, seed 0, cores 4 and 5, nice 10. Nothing was tuned on these results. Only figure and film labels changed in the code afterwards.

| CPU s per pair | Mean | Quartiles (25, 50, 75%) | 90% | Maximum |
|---|---|---|---|---|
| All 24 | 139.5 | 48, 98, 249 | 297 | 375 |

Mean by height: 171.6 s at 0.30 m, 124.9 s at 0.47 m, 122.1 s at 0.70 m. Four of the eight scenes cost more than 120 s per pair, the others at most 82 s, so the scene mix decides the total.

| Method | Solved of 24 | 0.30 | 0.47 | 0.70 | By 23.43 / 46.86 s | Mean CPU s | Peak memory, MB |
|---|---|---|---|---|---|---|---|
| M1 original sequence | 15 | 4 | 6 | 5 | 15 / 15 | 41.2 | 365 |
| M2 six-plan bank | 17 | 5 | 7 | 5 | 15 / 17 | 38.4 | 437 |
| M3 planned at 0.55 m | 23 | 8 | 8 | 7 | 16 / 20 | 29.9 | 554 |
| M4 planned at h | 21 | 7 | 7 | 7 | 17 / 20 | 29.9 | 514 |

M4 against M3 at the full budget: no win, 2 losses, both in one scene (95% interval −25 to 0 points). Against M2: 5 and 1. Against M1: 7 and 1 (0 to +54 points). With 8 scenes these intervals are rough.

`relocations / CPU s until confirmed`; `-` = no plan found (unknown, not infeasible).

| Scene | L | Objects | h | M1 | M2 | M3 | M4 | CPU s |
|---|---|---|---|---|---|---|---|---|
| 0 | 1 | 3 | 0.30 | - | 0/5 | 0/4 | 0/4 | 107 |
| 0 | 1 | 3 | 0.47 | 1/11 | 0/11 | 0/3 | 0/3 | 29 |
| 0 | 1 | 3 | 0.70 | 1/3 | 0/3 | 0/3 | 0/3 | 14 |
| 1 | 1 | 3 | 0.30 | 1/8 | 1/16 | 1/17 | 1/16 | 59 |
| 1 | 1 | 3 | 0.47 | 1/8 | 1/19 | 1/8 | 1/7 | 48 |
| 1 | 1 | 3 | 0.70 | 1/2 | 1/2 | 1/5 | 1/3 | 16 |
| 2 | 2 | 5 | 0.30 | 2/12 | 1/15 | 1/47 | 1/43 | 141 |
| 2 | 2 | 5 | 0.47 | 2/4 | 1/4 | 1/17 | 1/18 | 63 |
| 2 | 2 | 5 | 0.70 | 2/4 | 2/4 | 1/11 | 1/7 | 42 |
| 3 | 2 | 6 | 0.30 | - | - | 2/32 | 2/83 | 309 |
| 3 | 2 | 6 | 0.47 | 2/12 | 2/31 | 2/19 | 2/18 | 89 |
| 3 | 2 | 6 | 0.70 | - | - | 2/14 | 2/9 | 213 |
| 4 | 3 | 5 | 0.30 | - | - | 3/27 | 3/30 | 257 |
| 4 | 3 | 5 | 0.47 | - | - | 3/29 | 3/21 | 255 |
| 4 | 3 | 5 | 0.70 | - | - | 3/18 | 2/17 | 243 |
| 5 | 3 | 6 | 0.30 | - | - | 2/14 | - | 297 |
| 5 | 3 | 6 | 0.47 | 3/22 | 3/41 | 1/84 | - | 249 |
| 5 | 3 | 6 | 0.70 | - | - | - | - | 375 |
| 6 | 3 | 4 | 0.30 | 3/17 | 3/11 | 3/85 | 2/24 | 151 |
| 6 | 3 | 4 | 0.47 | - | 3/23 | 3/46 | 3/18 | 188 |
| 6 | 3 | 4 | 0.70 | 3/9 | 3/9 | 3/14 | 3/11 | 46 |
| 7 | 2 | 3 | 0.30 | 2/11 | 2/13 | 2/14 | 2/9 | 52 |
| 7 | 2 | 3 | 0.47 | 2/17 | 2/16 | 2/20 | 2/18 | 77 |
| 7 | 2 | 3 | 0.70 | 2/5 | 2/5 | 2/7 | 2/6 | 28 |

The relocation count is that of the best plan, the time that of the first. L is the original plan length; objects count the target. 0.30 and 0.70 m lie just outside the region of 0.305 to 0.68 m; every start was valid.

**Pairs that fit** (first number: with the reserve of the cap; second: plain division)

| Cost per pair | 8.0 CPU-h | 9.5 CPU-h |
|---|---|---|
| 139.5 s, pilot mean | 203 / 206 | 242 / 245 |
| 153.5 s, clock 10% slower | 184 / 187 | 220 / 222 |
| 207.4 s, upper end of the interval | 136 / 138 | 162 / 164 |
| 374.9 s, nothing solved | 75 / 76 | 90 / 91 |

**Repeats.** M1 and M4 on the first three pairs, same cores. First confirmed plan: 17.2 to 18.8 s, 18.0 to 19.9, 24.3 to 26.7 and 17.3 to 18.6 s (ratios 1.07 to 1.11). The two unsolved M1 solves stayed unsolved, with 69 instead of 74 and 54 instead of 59 attempts in the same CPU time.

**Timing against the earlier study.** Eight default-search trials, one pinned core. Outcomes and search counters were identical. CPU now divided by CPU then: 1.02, 1.00, 0.83, 0.61, 0.82, 0.82, 0.76, 0.93 (median 0.83). A pinned performance core is as fast as before or faster; the earlier runs were not pinned.

**M3 = M4 at 0.55 m.** The pilot has no pair at 0.55 m, so this was checked on the rows of HP-B: 12 pairs in each of its two runs, 15 shared sequences each, no difference.

**Witness and audit path.** Checked with short budgets, in blind mode: 4 constructive, 2 unguided and 1 audit job ran, and tables and recount then agreed. The audit found a plan for the pair that no method had solved.

## Films

Two films of HP-B's scene 11 at 0.425 m, as GIF because the host has no video encoder, each with a sheet of key frames. They stay private.

- M4's plan with two relocations. The run was executed again from the stored paths: deviation 0, contact-free.
- M1's failure after two relocations; no plan was found for carrying the third object. **A failed solve stores no trace**, so `furthest` repeats it and keeps the longest prefix it executed. Here the repeat stopped at the same step and with the same failure record as the stored solve. The move that failed was never executed and is not shown.

## Tests

33 tests, all pass on the host and on the laptop. They cover the tables with known answers, the recount on synthetic studies and planted errors, scheduling, resume after a cut-off line, the blind log, the wall and CPU limits, and closed directories. On the laptop the older study's test files that need `yaml` could not be loaded in the Python used; the `hp` tests of the merged tree pass or skip.

## Compute

4,161 CPU s (1.16 of 1.5 CPU-hours), at most two processes. The pilot took 3,354 s. A first start was stopped after 75 s because it ran at nice 19 instead of 10; its 155 s in the ledger are an estimate.
