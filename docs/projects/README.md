# Two projects on variable shelf height

Decision of the project owner, 2026-12-27. One repository, two independent lines of research:

| | [1A: height-conditioned RIMOR](1A_height_conditioned_rimor.md) | [1B: analytical planning](1B_analytical_height_planning.md) |
|---|---|---|
| Question | How does a *learned* rearrangement system generalise to any usable shelf height? | What does shelf height do to the *combinatorial* problem, and which algorithm uses that? |
| Learned parts | yes, RIMOR's | **none**, and no dependence on them |
| Main methods | R0 to R4 | M6G, M7S, M7X |
| Protocols | [`rimor-hr-v1`](../protocols/rimor_height_v1.md) | [`rimor-hp-v1`](../protocols/height_planning_v1.md) to [`v4`](../protocols/height_planning_v4.md) |
| Reports | [RIMOR study](../reports/rimor_height_v1_report.md) | [fourth study](../reports/height_planning_v4_report.md), and v1 to v3 |
| Log | [docs/p1a/LOG.md](../p1a/LOG.md) on its branch | [docs/p1b/LOG.md](../p1b/LOG.md) on its branch |

Neither is subordinate to the other. The common history up to the split is in the [research log](../RESEARCH_LOG.md).

## Who may claim what

- **1B owns** the blocking sets per motion, the search over them, the bound that holds at every height, and the finding that postures switch with the height.
- **1A owns** the questions about learning: where the height enters a trained system, what its networks lose away from their training height, what learned guidance adds to geometry.
- R4 of 1A *uses* the search of 1B. In a paper on 1A it is a cited component and M7X a baseline. It is not a second contribution.
- **Shared evidence counts once.** 1A and 1B ran on the same new scenes (`rimor-hp-v4`). A result of one does not confirm a result of the other. The scenes are now opened for both. The next planned test of either needs new ones.
- A win of R4 over frozen RIMOR is mostly a win of 1B's geometry, unless a control shows otherwise. Such a control belongs in every test of 1A.

## Shared code

Arm and shelf model, motions, IK, collision checks, executor, replay, scene generators, runner, clock, base metrics: `src/vheight/hp` and below. It is frozen as it stands. A change needs a check that old runs give the same plans.

| | Modules of its own today |
|---|---|
| 1A | the learned part (`rimor.py`, `teach.py`) is private and ignored by Git; public: tables of `trajectory.py` for R methods |
| 1B | `obstruct.py`, `shadow.py`, `planar.py`, `critical.py`, `tracks.py`, `mechanism.py`, `intervals.py` |

`tests/test_hp_projects.py` fails if a module of 1B loads learned code. RIMOR's networks and code are private. Pages of 1A keep to results and leave out how the system works inside. The full versions are kept privately.

## Branches and worktrees

Created on 2026-12-27. Work on both projects continues here.

```
main                                 untouched
└─ hp-v4-matched-search              end of the common history, kept as it is
   └─ height-shared                  fixes to shared code and rules only; small, tested, merged into both
      ├─ p1a-rimor-height            worktree ../v_height_1A   code in src/vheight/p1a
      └─ p1b-height-intervals        worktree ../v_height_1B   code in src/vheight/p1b
```

- One session per worktree. 1A and 1B never merge into each other. A component moves from 1B to 1A by a pinned commit, named in the protocol of 1A.
- Each project has its own protocols (`p1a-…`, `p1b-…`), research log (`docs/p1a/LOG.md`, `docs/p1b/LOG.md`), scene salts, development scenes and server directory.
- The two projects share one limit of workers on the server. Whoever starts a campaign writes cores and end time into the task log. The processor has two types of core: **all runs whose seconds are compared use the same type** (cores 0 to 7 are the fast ones).
- The worktree of 1A holds private modules. They are listed in `.gitignore`. Check with `git check-ignore` before copying a new one.
- Moving old files into new folders is not worth it: the frozen protocols name paths and commits.
- At the end of an assignment both project branches are pushed and checked, `height-shared` if it has reviewed changes. `private-*` branches are never pushed.

To open a session: `cd ../v_height_1A` or `cd ../v_height_1B`, start Claude there, and let it read `AGENTS.md`, this page, the document of its project and the log of its project.
