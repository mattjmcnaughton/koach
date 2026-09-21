---
name: deliver-feature
description: Coordinate a feature across one or more repositories as resumable, dependency-aware work items. Runs each item through `/prep`, `/build`, `/review-suite`, review remediation, and `/prove`; integrates approved work locally or through GitHub PRs / GitLab MRs; and records feature-level progress in `delivery.md`. Use when a feature is larger than one task or PR, when several repositories must move together, or when the user asks to deliver, orchestrate, or resume a feature.
---

`/deliver-feature` is the supervisor for work larger than one task. It owns decomposition, scheduling, review remediation, proof state, and integration. It delegates task implementation and focused review to existing skills rather than reproducing them.

The unit of implementation remains a small, independently reviewable work item:

`/prep` → `/build` → `/review-suite` → remediation → `/prove` → integration

## Inputs

Accept a feature description, issue or epic, existing feature file, and optional repository paths. A feature may span one or more repositories, but every repository must already exist locally and have a configured Git remote.

Use the current repository as the **control repository** unless the user names another one. Feature-level artifacts live only there:

```
.agentic/features/<feature-slug>/
  feature.md
  delivery.md
  evidence/<repo>/     # assembled-feature proof, when captured
```

Task-level `plan.md`, `diary.md`, and evidence remain in each work item's worktree. Do not copy their full contents into the feature workspace.

Before writing feature artifacts, confirm the selected `.agentic/features/<feature-slug>/` path is ignored with `git check-ignore`. If it is not, ask whether to add `.agentic` to the control repository's ignore file or use another already-ignored control path. Do not create trackable delivery state containing local paths and operational notes.

If `delivery.md` already exists, resume it; do not initialize a second delivery. See [Resume](#resume).

## Initialize the feature

If `feature.md` does not exist, interview the user just enough to write it:

```markdown
# Feature: <name>

**Slug**: <slug>
**Goal**: <outcome, not implementation>
**Optimization target**: <what matters and what does not>

## Repositories
| Repository | Path | Default branch | Feature branch | Forge |
|---|---|---|---|---|

## Acceptance criteria
1. <feature-level, falsifiable criterion> — verified by <method>

## Work items
### W1: <small deliverable>
- Repository: <name>
- Depends on: none | W<n>, ...
- Done when: <observable result>
- Likely surface: <paths or subsystem, if known>

## Cross-repository verification
- <command or scenario, or "none">

## Out of scope
- <explicit exclusion>
```

Work items are planning units, not immutable tickets. Add, split, reorder, or remove them when implementation evidence requires it. Ask before a change that alters feature scope, acceptance criteria, repository boundaries, or externally visible behavior. Record approved changes in both `feature.md` and `delivery.md`.

Fetch each remote, then detect and record its default branch, baseline SHA, and forge; do not assume `main` or GitHub. Use one feature branch and integration worktree per repository, normally `feature/<feature-slug>`, created from the recorded default-branch baseline. If a proposed branch or worktree already exists, reconcile or ask rather than overwrite it.

Before creating branches, ask the user to choose:

1. **Integration mode**: `local` or `remote`.
   - `local`: merge reviewed work-item branches into local feature branches; open only final PRs/MRs.
   - `remote`: open one PR/MR per work item targeting its feature branch, then final PRs/MRs from feature branches to default branches.
2. **Task defaults**: checkpoint commits on/off and red/green TDD on/off. A work item may override either when its risk warrants it.
3. **Completion condition**: feature branches ready locally, final PRs/MRs opened, or final PRs/MRs merged.

Choosing remote mode is not approval to push, open, or merge every change request. Confirm each shared-state action immediately before performing it unless the user's current request explicitly authorizes that exact action.

## delivery.md

Create `delivery.md` before starting work. It contains mutable current-state tables followed by an append-only event log. The orchestrator is its only writer; subagents return summaries to the orchestrator.

```markdown
# Delivery: <feature name>

**Slug**: <slug>
**Started**: <ISO date>
**Updated**: <ISO date>
**Status**: planning|in_progress|blocked|verifying|ready|complete
**Current wave**: <N>
**Integration mode**: local|remote
**Task defaults**: checkpoints=<yes|no>, TDD=<yes|no>
**Completion condition**: branches-ready|requests-opened|requests-merged
**Model policy**: adaptive within approved modes

## Repositories
| Repo | Path | Default | Feature branch | Feature worktree | Forge | Head | Gate | Final PR/MR |
|---|---|---|---|---|---|---|---|---|

## Work items
| ID | Repo | Depends on | Branch | Worktree | Phase | Agent | Review | Proof | Integration |
|---|---|---|---|---|---|---|---|---|---|

## Review findings
| ID | Work item | Severity | Source | Finding | Disposition |
|---|---|---|---|---|---|

## Feature acceptance
- [ ] <criterion>

## Exceptions and waivers
- <none, or finding/claim + user-approved rationale>

## Event log
### <ISO timestamp> — <event>
- <facts, decisions, commands and decisive results>
```

Allowed work-item phases are `pending`, `preparing`, `building`, `reviewing`, `remediating`, `proving`, `ready`, `integrating`, `integrated`, and `blocked`.

Update the row and append an event **before and after** every phase transition. Record commit SHAs, diff base, gate result, review round, proof verdict counts, evidence path, PR/MR URL, and blockers when applicable. Never store credentials, tokens, or secret environment values.

## Model routing

Inspect the subagent modes/models the harness actually exposes. Route by capability; do not assume a provider-specific model exists. Record the chosen class and actual mode in the work item's `Agent` cell.

| Work | Model class |
|---|---|
| Documentation, fixtures, mechanical edits, bounded lookup | fast |
| Ordinary scoped implementation and remediation | balanced |
| Architecture, concurrency, migrations, security-sensitive logic, cross-repository contracts | high reasoning within the approved budget |
| A second failed implementation/remediation attempt | escalate one class |

Use fresh, independent contexts for review. Do not let an implementation agent review its own work. `/review-suite` owns model routing among its lenses. Mechanical shell checks should run directly rather than consume a reasoning-model subagent.

If explicit model selection is unavailable, use the harness default and record `default (selection unavailable)`. Do not select premium, ultra, plugin, or other opt-in modes unless the user has explicitly authorized them. Model selection must never block delivery.

## Schedule work

Build a dependency graph from `feature.md`. A work item is ready when every dependency is `integrated` and its repository's feature branch is available.

Run ready work items concurrently only when they are independently specifiable and unlikely to edit the same files or contracts. Different worktrees prevent filesystem collision, not semantic or merge conflicts. Serialize work that shares a migration sequence, public contract, generated artifact, or likely file surface.

For each ready item:

1. Create a branch from the work item's repository feature branch and a dedicated worktree. Include the work-item ID in both names.
2. Create `.agentic/<work-item-slug>/` in that worktree. Write `ticket.json` only when there is an actual source ticket and preserve its existing schema; pass feature context directly to `/prep`.
3. Spawn one implementation agent with direct ownership of that item. Give it the goal, done condition, repository, worktree, dependency outputs, optimization target, and task defaults. Tell it to run `/prep` and then `/build` itself and to return rather than spawn another implementation agent.
4. If `/prep` discovers a question that changes scope or a shared contract, mark the item blocked and bring the question to the user. Do not guess across a feature boundary.

When subagents cannot be spawned, execute ready items sequentially in the current conversation with the same phase boundaries.

## Review and remediation

After `/build` succeeds, synchronize the item with the latest feature branch before final review. Rebase an unpushed local branch when safe. Never rewrite a pushed branch without explicit approval; merge the feature branch into it or ask how the user wants to update it. Re-run its gate after synchronization.

Run `/review-suite --against <feature-branch> --json` from the orchestrator; the suite runs each judgment lens in a fresh review context. Convert each deduplicated finding into a stable delivery ID such as `W2-R1-F3` and add it to `Review findings`.

Every finding needs one disposition:

- `fixed` — remediate it and cite the resulting commit or diff.
- `rejected` — record a concrete technical reason.
- `deferred` — record follow-up work; never defer a critical finding without explicit user approval.

Do not blindly implement reviewer suggestions. Check each finding against the code and intended behavior first. Give mechanical fixes to a fast agent, ordinary fixes to a balanced agent, and structural, correctness, or security fixes to the high-reasoning class. Provide only the accepted findings and relevant task artifacts.

After remediation, run the task gate, then rerun the affected review lenses with `/review-suite --only <lenses> --against <feature-branch> --json`. When all findings have dispositions, run one final normally-triaged `/review-suite --against <feature-branch> --json` so interactions between fixes are covered. Repeat until there are no unresolved critical findings. After two unsuccessful rounds on the same root cause, mark the item blocked and escalate to the user rather than looping indefinitely.

Record findings and dispositions in `delivery.md`; `/review-suite` remains read-only and need not own feature artifacts.

## Prove the work item

Run `/prove --against <feature-branch>` only after review findings are resolved. Its proposal/approval boundary still applies. Claims and capture plans may be prepared while review runs, but evidence capture waits until the final reviewed diff.

Record each claim's verdict and `EVIDENCE.md` path. Treat proof as follows:

- `PROVEN`: ready for integration.
- `VACUOUS`: return to remediation; the artifact did not distinguish the change.
- `UNPROVEN` or `ASSERTED`: return to remediation when affordable evidence is missing, otherwise ask the user to waive the gap and record why.
- No behavioral claim: record `not_applicable` with the reason.

`/prove` reports rather than gates; `/deliver-feature` turns unresolved proof gaps into an explicit delivery decision. Never silently convert them to success.

Record the base SHA and a candidate content fingerprint covering committed and uncommitted source, tests, fixtures, and relevant configuration. Any later content change makes that proof stale. A metadata-only commit of byte-identical proven content does not; verify the fingerprint after committing. Mark changed proof `stale` and rerun `/prove` before integration.

## Integrate a work item

Before integration, require a passing gate, no unresolved critical review findings, dispositions for all other findings, and current proof or an explicit waiver. Commit all reviewed source changes with `/create-commit`, verify the committed tree matches the proven content fingerprint, and require a clean worktree apart from ignored evidence. Never integrate only the earlier commits while leaving remediation uncommitted.

### Local mode

Merge the work-item branch into its repository's feature branch using the repository's established history convention. If none is documented, use a non-fast-forward merge so the work-item boundary remains visible. Resolve conflicts in the work-item branch, rerun review and proof when behavior changed, and then retry; do not resolve substantial conflicts directly on the feature branch.

### Remote mode

Detect the forge from the remote:

- GitHub: use `gh` to push and open a PR with the feature branch as `--base`.
- GitLab: use `glab` to push and open an MR with the feature branch as `--target-branch`.

Before the first work-item request in a repository, ensure its feature branch exists remotely; confirm immediately before the push that creates it. Build each title and body from the work item's `plan.md`, `diary.md`, review dispositions, and `EVIDENCE.md`. Confirm before pushing or opening the PR/MR. Wait for required checks using the forge CLI's authenticated read commands; do not bypass protection. Immediately before merging, show the target, strategy, checks, approvals, and branches, then ask for confirmation. Never use admin overrides unless the user explicitly requests one.

If CI fails or review feedback requires code changes, return the item to `remediating`, diagnose the actual failure, and rerun the affected gate, review, and proof stages. Use `/sync-remote` where its forge contract applies; otherwise update the request without rewriting remote history unless explicitly approved. Merge only the revision whose checks, review state, and proof are recorded as current.

After integration, update the repository feature branch, record its new head and the PR/MR URL when present, mark the item `integrated`, and unlock newly ready dependents.

Keep work-item worktrees until the feature is complete so their ignored plans, diaries, and evidence remain available for resume and final reporting. After completion, offer cleanup; never delete a worktree with uncommitted changes.

## Verify the assembled feature

When all planned items are integrated:

1. Run each repository's full gate on its feature branch.
2. Run `/review-suite --against <default-branch> --json` on each assembled feature branch. Any fix becomes a new work item and follows the normal loop; do not patch around the process on the integration branch.
3. Run the cross-repository verification from `feature.md` against the coordinated feature branches.
4. Run `/prove --against <default-branch> --claims <path-to-feature.md> --output <feature-dir>/evidence/<repo>` in each repository for the feature claims that repository can establish, keeping repository evidence separate.
5. Mark a cross-repository claim `PROVEN` only if one frozen harness was run against coordinated candidate and counterfactual stacks. Until `/prove` supports that setup directly, report ordinary cross-repository verification honestly as verified, `UNPROVEN`, or `ASSERTED` rather than overstating it.
6. Check every feature acceptance criterion and record the decisive evidence in `delivery.md`.

Any feature-level remediation invalidates affected review/proof evidence. Create a work item, run the loop, and repeat the relevant assembled-feature checks.

When all criteria are satisfied, set status to `ready`. In local mode, offer one final PR/MR per repository from feature branch to default branch. In remote mode, do the same after all work-item PRs/MRs are integrated. Do not merge final PRs/MRs without explicit approval.

Set status to `complete` only after the user-selected completion condition is true: local feature branches ready, final PRs/MRs opened, or final PRs/MRs merged. Record which condition was chosen.

## Resume

On every invocation with an existing `delivery.md`:

1. Read `feature.md`, `delivery.md`, and the `plan.md` / `diary.md` for every non-pending work item.
2. Reconcile the journal with `git worktree list`, branch heads, working-tree state, commits, and remote PR/MR/check state when present.
3. If an agent/thread ID is recorded, inspect it before launching replacement work. Never duplicate work merely because the journal says `building`.
4. Re-run the last claimed gate when its tree or head changed. Mark proof stale when its recorded candidate no longer matches.
5. Append a reconciliation event listing every discrepancy and correction.
6. Present a compact summary: integrated/total items, active or blocked work, open findings, stale proof, repository heads, and next action. Then continue unless user input or approval is required.

Trust `delivery.md` for intent and Git/forge state for facts. If an interrupted action has an unknown outcome, inspect before retrying, especially for pushes, PR/MR creation, and merges.

## Guidelines

- The orchestrator coordinates; task agents implement; independent agents review; `/prove` establishes evidence.
- Keep work items PR-sized. Split an item that no longer has one coherent done condition.
- Keep `delivery.md` concise but sufficient to resume. Link to task artifacts instead of copying them.
- Never hide blocked, rejected, deferred, stale, `VACUOUS`, `UNPROVEN`, or `ASSERTED` state.
- Do not push, open PRs/MRs, merge, deploy, or change issue state without the approval required for that specific shared-state action.
- Plain text only. No emojis in code, comments, commits, feature artifacts, or reports.
