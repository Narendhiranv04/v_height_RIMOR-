# HV-6: independent validation of the analysis of `rimor-height-v1`

Written on 2026-12-22, while A1 was running blind. No A1 or A0 outcome was read. The evidence is synthetic studies and tier B smoke rows only. Analysis under test: `7e83b8e` (analysis hash `ba4ea268…`).

## Result

- **The recount agrees with the main analysis.** On eight synthetic studies every count, estimate, bound, crossover, confirmation and verdict is equal, except one secondary table (bug 1). Two single conditions differed because their limit was at 0 within seed noise. On tier B rows, everything is equal once both programs use the same scenes.
- **Safe to lock: yes, after bug 1 is fixed or its table is marked.** No bug found here changes a verdict. Bugs 2 to 5 are small, and are cheapest to fix now, because any change to a hashed file needs a new lock.
- **Name the new commit in the lock.** `HV4_analysis.md` line 3 still names `91d6020`. `jobs.py` changed after it, so that commit no longer gives the current analysis hash.
- **Use the launch manifests, not older copies.** Copies of A and C built before PA25 still exist beside the run. They hold the same jobs plus a `reuse` flag, do not match the freeze file, and the older of the two sets has no B list. `matches_freeze` must be 1 for every manifest.

## Method

`src/vheight/hv/validate.py` was written from the protocol and the row layout, and committed (`54986b3`) before `stats*.py`, `figures.py` or `HV4_analysis.md` was read. It imports only the config and JSONL readers. The comparison command was added afterwards.

Limits of the independence:

- While reading `jobs.py` for the job fields I also saw `success_table`, `rates`, `crossovers` and the start of `controls`. The crossover order is therefore not an independent reading. The protocol says only "ties by hash", and my hash formula follows `jobs.py`.
- After the comparison I added quantities and matched three conventions to the main code: verdicts must hold under every filling of unknown cells, a quantity is left out if its jobs were never planned, and a policy with a crashed attempt is undecided.
- Both programs read the same rows. An error in the planner, the evaluator or the row writer is invisible here.
- Experiment B tables, cost tables, seed diversity, the crossover null, and figures were not recounted.

## Comparison

About 18,000 shared numbers per two-tier study. "Differs" covers everything except interval ends.

| Data | Differs | Cause |
|---|---|---|
| syn1: no unknown cells | 0 | |
| syn2, syn3: 0.4% and 2% unknown | 21, 22 | all bug 1 |
| syn4: strong search effect, no unknown | 1 | one slab condition; its limit is 0 within seed noise |
| syn5: weak effects, 0.1% unknown | 13 | 12 bug 1; one condition with its limit at 0 within seed noise |
| Frozen manifests, synthetic outcomes, 2% unknown, second directory of reruns | 22 | all bug 1 |
| Same, plus conflicting rows, crashed policy attempts and wrong code hashes | 22 | all bug 1 |
| Tier B, the 6 scenes with policy runs | 0 | |
| Tier B, the 32 scenes with Experiment F | A and F: 1 | one 98.33% limit moves by one scene (3.1 pp) |

(The eighth synthetic study repeats the frozen-manifest one with different trial outcomes; it gave the same 22.)

On all 52 tier B scenes the F and D tables differ, because the smoke ran them on a part of the panel. The main code averages over the scenes that have such jobs; the recount keeps all scenes and marks the rest undecided. The frozen A1 and A0 lists cover every scene that the design names, so this cannot occur there.

**Intervals.** Two bootstraps with different seeds never agree exactly. I ran each program with nine seeds on syn4:

| Resampling | Ends compared | Welch t, standard deviation | Beyond ±4 | Reading |
|---|---|---|---|---|
| scenes | 1,673 | 1.07 | 0 | same distribution |
| layout clusters | 158 | 3.46 | 45 | the schemes differ; the main intervals are 0.23 pp narrower per end on average, 1.2 pp at most |

One seed moves a 95% end by about 0.1 to 0.3 pp for a primary contrast. **A condition whose limit is within about 0.5 pp of its threshold is decided by the seed.** This happened in syn4 and syn5. Report such a condition as borderline.

**Frozen inputs.** The A, C, D and F lists for both tiers equal my own rebuild from panel, bank and config, with no difference. A, C and B, rebuilt without outcomes, reproduce the frozen hashes byte for byte. Unique jobs: 13,862 (A1) and 6,108 (A0), as frozen.

## Bugs

None changes a verdict. Line numbers are those of `7e83b8e`.

1. **Medium. False certainty in `C_held_out_rates`.** `stats_plans.py:174–184`. Unknown cells are filled as failures before the scores are computed. The table then prints `unknown_cells = 0`, equal bounds and status OK. In syn3 the per-height score is printed as 68.4 to 68.4; the true bounds are 67.5 to 70.7. Only the extra column `unknown_filled_as_failure` gives a hint. *Fix:* compute the parts through `bounded(...)`, as the P2 contrasts do, or blank the bounds and set the status to `UNKNOWN_FILLED`.
2. **Low. Upper limit of a gap share is too low.** `stats_core.py:157–159`. Resamples in which the gap is not positive are dropped (up to 2.5% of them). These are the resamples with the largest or undefined share. In syn5 the 95% upper limit of the share left on route 2 is 132%, against 143% if they count as infinite. The share is quoted in the notes of "search explains most" and the slab verdict; no condition uses it. *Fix:* use `np.inf` instead of `np.nan`, and `np.percentile(share, q, method="higher")`; the default method gives NaN between two infinite values. Print an infinite limit as "no upper limit".
3. **Low. Writing a long table takes quadratic time.** `stats_data.py:546`. `columns(rows)` runs again for every row. With 56,000 flagged rows the program did not finish in 10 minutes. This happens when most rows are flagged, for example for one wrong provenance field. *Fix:* `cols = columns(rows)` once, before the loop.
4. **Low. An A1 analysis does not check that its code is committed.** `stats.py:341–343`. `run --unblind-a1` needs the freeze file but no commit or lock, although PA28 requires committed code. The hash is only recorded in `meta.json`. *Fix:* require `--commit` with `--unblind-a1` and compare `committed_hash(commit)` with `analysis_hash()`. Until then, run `lock` before `run`.
5. **Nit.** `stats_core.py:152–154` rounds the gap to six decimals before dividing, so shares are off by up to 0.01%.

## HV-5 findings

| Finding | State at `7e83b8e` |
|---|---|
| A1: P2-matched is no ranking test | Fixed as PA27 says. It is out of the common-plan verdict and stays in the signal verdict; the note says what it means |
| A2: each height against nominal | Fixed. Default, `ikB4`, `all_branches` and `ceiling_relaxed`, each against nominal under its own check. All values equal the recount |
| A4: Experiment B breaks the tools | Fixed. `summarise` skips and counts UNKNOWN rows (tried with a wall cap and a crash); 16 gain and loss totals on tier B equal my recount; the 1,550 B jobs load without a collision; `geometry.py` is in the analysis hash |
| A5: reruns and provenance | Fixed. `add_rows` and `jobs.success_table` follow PA30, and conflicting decided rows leave the cell unknown. Ten wrong code hashes and twelve conflicts were all found. One gap remains, see ambiguity 1 |
| A7: what is not independent | Fixed. Crossovers and confirmations are also given per tier. The overlap check of D against A and C passes on equal rows and fires on altered ones |

PA25, PA26 and PA29 concern the launch; the analysis handles their rows. The 77 existing statistics tests pass.

## Protocol ambiguities

Each needs one sentence in the protocol before A1 is read. The first is the only one that could need action during the run.

1. **Crashed attempt inside a policy run.** The row counts as decided (`NO_WITNESS_IN_BUDGET`), so PA30 forbids replacing it, and a differing rerun becomes a conflict. Both programs now call the cell unknown unless a witness came in time. Say whether such a row may be rerun and replaced. Watch `policy_attempts_crashed`.
2. **Verdicts with unknown cells.** The main code asks that a condition holds under every filling. This is the cautious reading, but the protocol does not state it.
3. **98.33% intervals.** Applied to every interval condition of the primary verdicts, not only to P1 to P3. The slab rule uses 95% only.
4. **Slab rule.** It needs a positive `ikB4` gap; PA3 does not say so.
5. **Same direction on A0.** Read as a point estimate above 0, with no interval.
6. **Cluster bootstrap.** The main code draws clusters within the stratum that most of their scenes belong to. The recount draws over all clusters. The protocol names neither. It is a sensitivity analysis only.
7. **Ties.** The hash for crossover ties and the tie rule of P2-matched are defined only in code.
8. **Crossover null.** The permutation scheme is not in the protocol. Report it as descriptive.

## Commands

With `PYTHONPATH=src`, `C` the config, `Z` the freeze file, `M` the directory of the launch manifests. `A1`, `A0` and `AFTER` are run directories; add rerun directories to `--rows`. Each run takes under a minute.

```
# A1 only
python -m vheight.hv.validate run --config C --panel M/panel.jsonl --bank M/bank.jsonl --freeze Z --tier A1 \
  --manifests M/{A,B,C,D,F}_A1.jsonl --rows A1/runs.jsonl --out recount_A1.csv
python -m vheight.hv.validate compare --mine recount_A1.csv --theirs STATS_A1/tables --out diff_A1.csv

# both tiers, after the confirmation runs
python -m vheight.hv.validate run --config C --panel M/panel.jsonl --bank M/bank.jsonl --freeze Z \
  --manifests M/{A,B,C,D,F}_A1.jsonl M/{A,C,D,F}_A0.jsonl CONFIRM.jsonl E.jsonl \
  --rows A1/runs.jsonl A0/runs.jsonl AFTER/runs.jsonl \
  --confirm CONFIRM.jsonl --a1-cell-keys A1_CELL_KEYS.txt --out recount.csv
python -m vheight.hv.validate compare --mine recount.csv --theirs STATS/tables --out diff.csv
```

`validate` has no blinding guard. Run it only after the lock exists.

Read the result in this order:

1. In the recount CSV: `matches_freeze` is 1 for the listed files, and `missing`, `differs_from_design`, `not_in_a_manifest`, `*_differs` and `decided_conflicts` are 0.
2. In the diff CSV: any `DIFFERS` needs an explanation. Bug 1 gives some if cells are unknown and it is not fixed.
3. `CHECK_INTERVAL` marks an interval end that moved by more than 6% of the width (8% at 98.33%). Repeat `run` with `--seed 1`, `--seed 2` and so on; the main value should fall inside that spread.
