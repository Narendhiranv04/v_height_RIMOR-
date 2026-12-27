# Agent operating contract

This file applies to all work in this repository. Read [plan.md](plan.md) and [instruction_prompt.md](instruction_prompt.md) before taking a task.

## Scientific scope

- Fixed robot per task, fixed base orientation and stand-off; only lateral and relative shelf-height offsets between tasks. Keep shelf-frame scene, object dimensions, shelf headroom, and target fixed in a paired sweep. Start configuration is not the same as base pose.
- No mobile manipulation, variable object heights, shelf-arrangement optimization, extra learning or hardware commands in the current study.
- P0–P2 were the initial scope (finished). **Since 2026-12-27 there are two independent projects**, 1A (height-conditioned RIMOR, branch `p1a-rimor-height`) and 1B (analytical planning, no learned part, branch `p1b-height-intervals`). Their rules are in [docs/projects/README.md](docs/projects/README.md). Work beyond an assignment needs the user's authorization.
- Do not assume the idea works or is novel. Report negative findings, and never tune scope to rescue a hypothesis. No heavy implementation before validating the problem.

## Routing and ownership

*The user names the models of each assignment. That choice replaces the defaults below (since 2026-12-22: Claude Opus 5.6 only, High for the lead, Medium for subagents).*

- Lead is **Opus 5.5 High**: research design, reasoning, code review, interpretation and integration.
- **Sol 6.2 Medium**: scoped implementation, tests, independent engineering review, bounded experiments and visualization.
- **Gemini 4 Hydrogen High**: short targeted read-only inspection, bibliography/evidence extraction and spot checks.
- Use exact installed T3 Code model IDs and reasoning levels; confirm actual routing. No model substitution without user approval, no pretend agent launches. Cross-provider T3 delegation if supported; separate threads/manual handoff otherwise.
- Every child receives a task ID, allowed file paths or read-only scope, pinned inputs, resource budget, output, acceptance tests and stop condition. No changes outside assigned scope. Separate worktree for each concurrent writer. Lead reviews and integrates only after tests; independent reviewer must not validate own work as independent.
- Limit concurrency; no overlapping memory-heavy jobs. Treat subagent conclusions as hypotheses until evidence is inspected.

## Integrity and verification

1. Preserve source commit/hash, configs, seeds, exact coordinate transforms, actual geometry and task semantics. Source repo is read-only; never edit upstream. Do not assume external assets exist.
2. Verify nominal parity. Require actual complete approach/grasp/transfer/release/retreat and target extraction witnesses for task-level positives; distinguish sampled vs continuously verified edges. A transit-only roadmap is not a complete manipulation planner. No silent collision-margin changes.
3. Classify outcomes exactly: VERIFIED; CERTIFIED_INFEASIBLE (scope/proof required); GRAPH_NO_PATH/DOMAIN_EXHAUSTED (relative only); UNKNOWN; INVALID_START/SCENE; NOT_RUN. Timeout, absent IK solutions from a nonexhaustive sampler and a roadmap miss are not infeasibility proof.
4. Report best-found relocation count as an upper bound unless optimality is established. Compare identical candidate domains, budget, reset convention and retrieval goal. A failed trajectory does not prove impossibility of the discrete plan.
5. Generate all applicable phase-specific visuals defined in plan.md from machine-readable run records, with provenance, honest legends and actual scene views/replay. No synthetic data portrayed as results; unknown is not infeasible.
6. Maintain small, testable modules and a simple CLI. No needless dependencies or architecture. Unit/property/integration tests and replay precede larger jobs. Cap jobs and keep at least 8 GB host RAM free; stop own processes cleanly. No large downloads, hardware use, sensitive remote execution or elevated permissions without approval.

## Git and publication

- User-authorized planning package only is public initially. This is a public GitHub repository. Keep raw data, credentials, private code/manuscripts, absolute paths, model weights, unreviewed outputs and private provenance out of commits (ignore local run data). Results and code of an assignment are published on its task branch under the rule below; anything that would expose unpublished private material still needs the user's approval of the actual diff.
- **Push at the end of every assignment** (user decision, 2026-12-26; it replaces earlier "local commits only" handoffs). Before the final report: commit the reviewed, public-safe work, review the whole outgoing history (every intermediate commit, messages, author and committer, file names, figures), push **only the branches of the assignment** (for the two projects: `p1a-rimor-height`, `p1b-height-intervals`, and `height-shared` if it has reviewed changes) to `origin`, and check with `git ls-remote` that the remote SHA equals the local `HEAD`. A local tracking ref is not proof. Give the user the verified SHA and links. If the push fails, report the exact blocker and the unsynced local SHA. Never push `private-*` branches, `main` or another branch, never merge, never open a pull request without a request.
- **Private RIMOR material** (user decision, 2026-12-27): no code, weights, training data, architecture details or private history of RIMOR in public commits, and none of it in outside searches. Public branches are never made from private history. More disclosure needs the user's approval of the actual diff.
- Use the public author identity of the repository owner for commits, not a machine address. Prompts, attachments, private scene IDs, paths, server names, raw runs and traces stay out of Git.
- Never force push, delete unrelated files, overwrite user changes, auto-merge or modify upstream. Pin source and task branches. Use clear commits, local report/manifest and handoff with exact command/validation status.
- At each gate: report completed work, observed evidence, unresolved limitations, deviations and proposed next stage. P2 is the hard stop for review. A rigorous STOP decision is a valid outcome.
