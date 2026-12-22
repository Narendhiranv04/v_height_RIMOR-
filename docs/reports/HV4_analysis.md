# HV-4: analysis and figure code for `rimor-height-v1`

Written on 2026-12-22, before any evaluation run (PA13). Reading rules: PA14–PA19. **Analysis commit to lock: `9303193a44751fefc62714271c911d6a89fc03a6`.**

**Status.** The code for groups A, C, D, E and F, the reconciliation, the new verdict table and seven figures is written and tested. It has run on tier B pilot rows and on synthetic studies only. No A1 or A0 rate was computed.

**Main finding.** In simulation the new rules mostly follow the planted truth, and no two verdicts of the table contradict each other. Three weak spots remain (section 4): a moderate height effect usually gets neither the "common plan" nor the "signal" verdict, "search closes the gap" is reached in at most 40% of studies even when it is true, and the search verdict and the planner-slab verdict can both claim to be the main cause.

## 1. What the code does

| File in `src/vheight/hv/` | Content |
|---|---|
| `stats.py` | command line: `run`, `lock`, `cells` |
| `stats_data.py` | row loading, A0 sealing, reconciliation, table output, leak check |
| `stats_core.py` | bounds for unknown cells, stratified scene bootstrap |
| `stats_motion.py` | A (default against ikB4) and F (modified checks), both search routes |
| `stats_plans.py` | C (held-out plan choice, P2 family, crossovers, null) and the confirmation rules |
| `stats_policy.py` | D (retry policies) and E (continuity) |
| `stats_verdict.py` | the table of protocol §6 and PA3 for the planner slab |
| `stats_rules.py` | simulation of how often each verdict is reached |
| `stats_synth.py` | synthetic studies in the real row layout |
| `figures.py` | seven figures, each as PNG, SVG and CSV, with captions |
| `jobs.py` (selection only) | crossover selection by job identity (PA19) |

Choices the protocol leaves open:

- **Unknown cells.** Each estimate is given with unknown cells filled in the least and in the most favourable way. A condition passes only if it passes under every filling.
- **"P2-matched not above 0".** Always read on the 95% interval, also in the 98.33% column. A wider interval would make this one condition easier, not stricter.
- **98.33% (PA18).** The same rules are repeated with 98.33% intervals in the column `state_98`. A verdict cannot hold at 98.33% without holding at 95%.
- **Search routes.** All conditions must hold on the same route; half on each does not count. The note names the route, and warns if the remaining gap is reversed.
- **Reverses again (PA16).** Unknown cells are bounded both ways. The strict and directional counts have their own null. The third counts both tiers together. An empty confirmation manifest means "no confirmed scene", so the condition fails; no manifest means pending.
- **Step beyond ikB4.** `A_F_search_routes` lists it beside the two routes. It enters no verdict.
- **Missing P2-matched.** "A better common plan suffices" is then pending, even if another condition already fails.
- **Plan choice.** Three folds, each holding out one seed pair. The choice sees training trials only.
- **Sensitivities.** VERIFIED endpoint, resampling by layout cluster, cell-layout-clean subset, and A0 without any A1-tier layout. The 3-of-3 rule is applied to coverage and crossovers only.

**Sealing.** `run` refuses tier A0 data without `--unblind-a0`, `--lock` and `--a1-cell-keys`. The lock names the commit, the analysis file hash, the config hash and the strongest R schedule from A1. The key file must contain every A1 panel layout.

## 2. Commands

With `PYTHONPATH=src` and one thread per process:

```bash
# tests
python -m unittest tests.test_hv_stats tests.test_hv_figures tests.test_hv_bank tests.test_hv_policies tests.test_hv_panel

# A1 analysis
python -m vheight.hv.stats run --config C --panel P --bank B --manifests frozen/{A,C,D,F}_A1.jsonl \
  --rows a1/runs.jsonl --reused frozen/{A,C}_A1.reused.jsonl --out OUT

# lock, before A0 is opened (needs a git checkout)
python -m vheight.hv.stats lock --config C --panel P --bank B --manifests frozen/{A,C,D,F}_A1.jsonl \
  --rows a1/runs.jsonl --reused frozen/{A,C}_A1.reused.jsonl --commit SHA --out lock.json

# layout keys of the whole A1 tier (private file, no outcome is read)
python -m vheight.hv.stats cells --scenes $P1/scenes.jsonl --flags inputs/manifest_slim.jsonl --out a1_cell_keys.txt

# both tiers, after the confirmation and continuity runs
python -m vheight.hv.stats run --config C --panel P --bank B \
  --manifests frozen/{A,C,D,F}_{A1,A0}.jsonl frozen/CONFIRM.jsonl frozen/E.jsonl \
  --rows a1/runs.jsonl a0/runs.jsonl AFTER/runs.jsonl --reused frozen/{A,C}_{A1,A0}.reused.jsonl \
  --unblind-a0 --lock lock.json --a1-cell-keys a1_cell_keys.txt --out OUT

# figures, and the simulation of section 4
python -m vheight.hv.figures --tables OUT --out DIR [--refmap refmap_identities.csv]
python -m vheight.hv.stats_rules --config C --out DIR --reps 1000
```

Use the repository config for `lock` and every `run`. The older copy used for the harness tests has another hash, and the lock would refuse it. `OUT/private/` and the key file must not be published.

## 3. Tests and checks

| Check | Result |
|---|---|
| Statistics, figure, bank, policy and panel tests on the compute host | 107 of 107 pass |
| Full suite on a machine without matplotlib or the simulator | 250 run, no failure, 22 skipped |
| Manifests rebuilt with the changed `jobs.py` | all 12 manifest and reuse files and the manifest report are byte-identical to `frozen/` |
| Selection against analysis | same crossovers for both tiers when A logged the shared cells, and with unknown and conflicting rows |
| Whole-tier layout keys | 419 layouts of 470 A1-tier roots; 29 also occur in A0, as PA6 says; 13 of 60 A0 panel scenes are excluded (7 if only the A1 panel were used) |
| Cell-layout-clean subset | 84 of 120 A1 panel scenes |
| Tier B rows | reconciliation OK |
| Two-tier synthetic study | refused without the flag and without the key file; runs with a valid lock |
| Figures | twelve drawn from the synthetic study; the two that show changed tables were looked at again |

New tests cover each condition of each verdict, on both routes; a gap that shrinks because the higher shelf gets worse; bounds of the confirmation rules against every completion; the 10% chance rate of PA16; and 400 random fact sets checked for contradictions.

**Not tested:**

- real A1 or A0 rows, and real confirmation or E evaluation rows;
- route 2, P2 and crossover tables on complete real rows, because tier B has one seed pair and few scenes;
- HV-3's diagnostic tables. Only the reference map's identity CSV is read;
- the simulation's assumptions against real data. It draws A, C, D and F independently.

## 4. How often each verdict is reached

**Synthetic numbers from stated assumptions, not robot results.** 1,000 studies per row with the real panel sizes, so the sampling error is at most 1.6 percentage points. Bootstrap: 1,000 resamples. ikB4 and ikB4 with `all_branches` get the same true effect.

### Height interaction

True default gap 20 pp, search closes none of it. Interaction is the standard deviation of the plan × height effect on the logit scale.

| Interaction | True gain of an ideal height-specific choice (pp) | Common plan suffices | Signal | Benefit | Switching | Unresolved |
|---|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 0.96 | 0.00 | 0.00 | 0.46 | 0.02 |
| 0.5 | 1.2 | 0.72 | 0.01 | 0.00 | 0.56 | 0.11 |
| 1 | 3.8 | 0.01 | 0.23 | 0.00 | 0.80 | 0.14 |
| 2 | 8.6 | 0.00 | 0.90 | 0.38 | 1.00 | 0.00 |
| 3 | 11.2 | 0.00 | 0.99 | 0.94 | 1.00 | 0.00 |
| 0, original plan already strong | 0 | 0.44 | 0.00 | 0.00 | 0.00 | 0.55 |
| 1, original plan already strong | 2.9 | 0.07 | 0.21 | 0.00 | 0.00 | 0.71 |
| 3, original plan already strong | 9.8 | 0.00 | 0.99 | 0.76 | 0.96 | 0.00 |
| 0, and all plans equal | 0 | 0.03 | 0.00 | 0.00 | 0.01 | 0.95 |

### Share of the gap closed by search

No height interaction. "Most" and "closes" are the two search verdicts.

| True share closed | Gap 20 pp: most | Gap 20 pp: closes | Gap 10 pp: most | Gap 10 pp: closes |
|---|---:|---:|---:|---:|
| 0% | 0.01 | 0.00 | 0.02 | 0.00 |
| 25% | 0.12 | 0.00 | 0.07 | 0.00 |
| 50% | 0.57 | 0.00 | 0.19 | 0.02 |
| 75% | 0.92 | 0.05 | 0.38 | 0.09 |
| 100% | 0.99 | 0.40 | 0.59 | 0.23 |

In all ten rows, the common plan verdict is at 0.95 to 0.97, signal and benefit at 0.00, switching at 0.44 to 0.48, and unresolved at 0.00 to 0.03. In the 20 pp rows, route 1 alone gives 0.00, 0.07, 0.46, 0.86, 0.99 for "most" and route 2 alone gives 0.01, 0.07, 0.26, 0.61, 0.83.

### Control cases for the search and slab verdicts (gap 20 pp)

| Truth | Search explains most | Search closes | Planner slab (PA3) | Most and slab together |
|---|---:|---:|---:|---:|
| no gap at all | 0.01 | 0.00 | 0.01 | 0.00 |
| 75% closed because the higher shelf gets worse | 0.04 | 0.01 | 0.01 | 0.00 |
| 100% closed because the higher shelf gets worse | 0.04 | 0.02 | 0.01 | 0.00 |
| search helps both shelves by 0.7 logit | 0.05 | 0.00 | 0.01 | 0.00 |
| search helps both shelves by 1.5 logit | 0.10 | 0.00 | 0.01 | 0.00 |
| slab closes 25% / 50% / 75% / 100%, search nothing | 0.01 each | 0.00 each | 0.07 / 0.28 / 0.59 / 0.84 | at most 0.01 |
| search closes 75%, slab the rest | 0.91 | 0.07 | 0.07 | 0.06 |
| search closes 50%, slab the rest | 0.54 | 0.00 | 0.30 | 0.12 |

### At 98.33% intervals

| Case | Verdict | 95% | 98.33% |
|---|---|---:|---:|
| Interaction 0 | common plan / switching | 0.96 / 0.46 | 0.96 / 0.30 |
| Interaction 2 | signal / benefit | 0.90 / 0.38 | 0.90 / 0.38 |
| Gap 20 pp, 75% closed | most / closes | 0.92 / 0.05 | 0.84 / 0.02 |
| Gap 20 pp, 100% closed | most / closes | 0.99 / 0.40 | 0.98 / 0.24 |

## 5. Rules that still need attention

No rule was changed here. Most important first.

1. **A moderate interaction gets no plan verdict.** At interaction 1, P2-matched is above 0 in 99% of studies, but the reversal rule is met in only 23%. "Common plan suffices" is then at 0.01 and "signal" at 0.23, so about three studies in four support neither. The code prints NOT_SUPPORTED for the signal, although the interaction itself was detected. The report must then say "interaction detected, not confirmed by the retest", not "no interaction". The true gain there is 3.8 pp, below the 5 pp that counts as relevant, yet the common plan verdict is blocked.
2. **"Search closes the gap" is hard to reach.** Even if search closes all of the gap, it is supported in 40% (20 pp gap) or 23% (10 pp gap) of studies. Its absence is not evidence that a gap remains.
3. **"Explains most" and the slab verdict can both hold.** With half of the gap due to search and half to the slab, this happens in 12% of studies. It is not a logical contradiction: "most" is relative to the default gap, the slab share is relative to the gap that ikB4 leaves. But "most of the gap" and "mainly a planner-rule effect" read as two main causes. The slab sentence should say "of the gap that remains under ikB4".
4. **"Explains most" is a point rule, so it is a coin flip at 50%.** Two routes raise the chance: 0.57 against 0.46 for route 1 alone. It is also reached in 5 to 10% of studies when search simply helps both shelves. Give the interval of the margin beside the verdict (`P1_margin`, `R2_margin`).
5. **Switching does not need height.** It holds in 46% of studies without any interaction, together with "a common plan suffices" in 44%. §6 already says P3 can be positive without height mattering; the verdict sentence should repeat it.
6. **"Common plan suffices" is near-automatic (0.96) only when plans differ and height does not matter,** which is what it should detect. It falls to 0.03 when all plans are equal and to 0.44 when the original plan is already strong.

**Contradictions.** "Common plan" and "signal" exclude each other by construction. "Closes" implies "most", and "benefit" implies "signal". 400 random fact sets confirm this in the tests.
