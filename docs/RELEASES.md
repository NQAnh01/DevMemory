# DevAgent release history

This file tracks the Standalone workflow on `feature/agents`. The version numbers describe product milestones. They do not imply published package versions, Git tags or deployments. DevMemory Server has a separate lifecycle.

## 3.9 — Project intelligence and failure learning (local candidate)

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
