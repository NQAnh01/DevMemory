# DevAgent release history

This file tracks the Standalone workflow on `feature/agents`. The version numbers describe product milestones. They do not imply published package versions, Git tags or deployments. DevMemory Server has a separate lifecycle.

## 3.12.0 — Project rule sets (candidate)

- Add `rules/projects/*.yaml`, `devagent ruleset` and the tab Rules. The first set is TTD.
- R24 and R25 now apply only to projects that enable `access`. Every other shared rule is unchanged. **Attach TTD projects once after installing, otherwise these two checks are off there.**
- Show the agent only the project rules that fit a file. Check patterns on changed lines only.
- Plans approved earlier keep the strict behavior.

## 3.11.0 — Smaller payloads, delegated coding and token reports (candidate)

- Submit approved regions with `edits` instead of whole files. `devagent build` submits text that Gate 2 already approved and runs QA without a model call. Group unrelated discovery files by folder. Add `--compact status`.
- Shorten the Standalone guide. It replaces the global keyword workflows during a run.
- `devagent ui` shows the next step of each task, a command lookup, provider setup and token usage.
- `devagent draft` lets an assigned free model write exact replacements before approval. Providers can be compatible APIs or signed-in Codex, OpenCode and Antigravity CLIs.
- `devagent report` measures real Codex and Claude Code usage per task and phase.
- The offload audit accepts refused or lost free calls. Accepted text still needs its own matching receipt.
- The rule set stays at 3.10.5, so plans approved under it remain valid. Not yet verified with live external providers or a complete Docker QA run.

## 3.10.5 — Maintenance rule regression coverage

- Exercise R01–R36, including stale policies and confirmed revalidation. No automatic project writes or provider calls are introduced.

## 3.10.4 — Change audit

- Extend checks for UI markup and styles, API signatures, imports, comments, queues and transaction boundaries. Report changed hunks by task.

## 3.10.3 — Legacy preservation

- Verify cited baseline statements and require actual case evidence, logged observations, zero leftovers and baseline regression results.

## 3.10.2 — Minimal changes and reuse

- Detect multi-hunk edits within broad grants. Record reuse candidates and require a scoped alternative analysis on shared production paths.

## 3.10.1 — Local conventions

- Compare local data access, naming and field descriptions in Laravel migrations. Detect implicit timestamp columns.

## 3.10.0 — Rule registry

- Bind the current rules to Managed approval. Inspect individual rules on demand and review RULE_AUDIT.md locally.

## 3.9.5 — Local validation

- Report local brief token counts per phase, include a no-cursor comparison and exercise incremental context, resource conflicts, routing and stale leases in regression tests.
- Provider usage and real account quota remain unverified.

## 3.9.4 — Resource scheduling and quota recovery

- Infer PHP table and queue reservations, require ordering of related tasks and offer lease-aware managed task suggestions.
- Rank authorized routes using bounded local history when explicitly requested. Expose cooldown times and overdue worker diagnostics.

## 3.9.3 — PHP and Vue impact

- Trace nested literal route prefixes, object-style requests, Vue component references and transitive links. Preserve uncertainty for dynamic code.
- Surface transaction, relationship, queue, component, router and state-management signals.

## 3.9.2 — Incremental context

- Add project-map and reuse individual unchanged excerpts across compatible task updates. Retain mandatory warnings and decisions under lower token targets.

## 3.9.1 — Context and worker coordination

- Reuse unchanged fields from a matching brief page while preserving drift warnings.
- Follow additional Laravel and Vue links in both the live graph and local index.
- Reserve declared read and write resources during dispatch. Inspect local route availability and opt into adaptive ordering under the approved zero-cost policy.

## 3.9 — Project intelligence and failure learning

- Index changed source files locally, resolve Laravel and Vue relationships, and recall project-specific feature and regression history.
- Group overlapping excerpts, adjust response size by phase and return minimal unchanged responses. Retain full-page access and all approval checks.
- Bind shared business criteria and each technical observation on both projects. Pair validation does not execute integration tests.
- Link failed and subsequently approved cases with optional user annotations. Preserve the 3.8.1 maintenance checks and zero-cost policy.

## 3.8.1 — Maintenance verification

- Bind behavioral grants to exact regions and check contracts, writes, comparison semantics, UI, imports and migration field descriptions. Record local data access patterns and caller coverage.
- Require a frozen invariant for external static callers. Block unresolved high-risk links and unsupported QA categories. Match approved observations to cases and surface unsuccessful verdicts to shells.
- Track hidden configuration metadata during Native work. Require explicit retry of rejected worker output after confirmed teardown. Reapprove older execution plans before applying changes. See the [upgrade and evidence guide](../DEVAGENT.md).

## 3.8 — Maintenance safety

This delivery includes the previously local 3.7 and 3.7.1 changes. Upgrade directly from 3.6. Do not apply those patches on top of this revision.

- **Planning.** Follow the closest existing conventions. Record callers, legacy behavior, reuse choices, risks and explicit exceptions before implementation. Preserve unrelated local work and existing migrations.
- **Implementation.** Check changed regions for comment additions, manifest changes and selected contract, side-effect, data-access, UI and compatibility risks. A grant is scoped to a category and approved file. The previous byte, region, invariant and test checks still apply.
- **Verification.** Read LEGACY_IMPACT.md alongside QA_REPORT.md. Inspect baseline and candidate regression evidence and manually review dynamic effects. Native evidence remains separate from Managed QA.
- **Context cost.** The detailed policy is a reference for maintenance. Diff inspection and report generation run locally. Coding workers receive a short reminder. No extra provider call is required for these checks.
- **Compatibility.** Existing plans have no implicit permissions. If a candidate needs a new exception, return to planning and obtain approval. A historical approval does not grant new scope. Report labels are English. Existing user-entered content is preserved.

### Upgrade checklist

1. Stop old workers and inspect any interrupted container, unsubmitted proposal or local write. Preserve ~/.devagent and private QA evidence.
2. Update the DevMemory checkout on the intended branch, inspect `bash devagent.sh install --dry-run`, then run `bash devagent.sh install`. Restart the IDE.
3. From each target root, run `devagent doctor`, `devagent tasks` and `devagent status RUN`. Confirm the right root and current version. Do not start a duplicate.
4. Check `devagent budget` and any required images before execution. Leave dispatch disabled if billing, data authorization or worker isolation is uncertain.
5. For rollback, stop workers, preserve current state separately and reinstall a reviewed earlier checkout. Do not assume an older binary can safely write a newer checkpoint. Never remove user state to repair an upgrade.

## Earlier milestones

| Version | Delivery | Main changes |
| --- | --- | --- |
| 3.7.1 | Included in 3.8 | Two independent CLI workers per state directory, pool and path reservations, dispatch history, recovery and receipt reconciliation |
| 3.7 | Included in 3.8 | Opt-in isolated coding routes for Codex, Antigravity and OpenCode, consent-bound failover and per-task checkpoints |
| 3.6 | [d15f4d4](https://github.com/NQAnh01/DevMemory/commit/d15f4d4f29b921c757f0b7038a7a0769bc32a7e8) | Local replay, project memory, official CLI connection checks and zero-budget controls |
| 3.5 | [af32d1c](https://github.com/NQAnh01/DevMemory/commit/af32d1c) | Bounded context, paired mode reconciliation and streamlined diagnostics |
| 3.4.1 | [c19ed46](https://github.com/NQAnh01/DevMemory/commit/c19ed46) | Native and Managed workflows, paired recovery and scoped test suites |
| 3.4 | [41a50f7](https://github.com/NQAnh01/DevMemory/commit/41a50f7) | VS Code Codex skills, streaming snapshots, two-root recovery and PHP/Vue QA adapters |
| 3.3 | [58f287b](https://github.com/NQAnh01/DevMemory/commit/58f287b) | Three-phase workflow with scoped approvals and evidence-based QA |
| Earlier workflow | [bc749be](https://github.com/NQAnh01/DevMemory/commit/bc749be) | Five IDE entry points, installation wrapper and terminal settings |

## Verification boundaries

Synthetic test images verify specific runner behavior. They do not establish compatibility with every application, live model, account or billing plan. The operator must provide trusted images and enforce provider restrictions. CLI execution remains optional. See [the operator guide](../DEVAGENT.md) for supported commands and limitations.
