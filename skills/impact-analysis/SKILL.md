---
name: impact-analysis
description: Assess the effects of a proposed change or diff before editing shared logic, API contracts, data, permissions, jobs, or cross-repository workflows. Trace callers, identify regression risks, and prioritize verification. Use for impact questions and the impact keyword.
---

# Assess change impact

Work read-only. Return findings in the conversation. Never create scratch files, change Git settings, commit, push, or perform live writes as part of this skill. Match the user's language.

## Start with the change

1. State the current behavior, proposed behavior, and the business invariant that must still hold. Identify the affected operation and its inputs, outputs and side effects. If the request is ambiguous, inspect the code first and ask only about decisions that would change the scope.
2. For a diff, include staged, unstaged and relevant untracked files. For a proposed change, start from its symbol, endpoint, field or table. Use the user's specified base if provided.
3. Reuse existing hook context and trace results. When DevMemory is connected, follow its project scope and use `memory_get_context` or `memory_check_regression` only for missing evidence. Never send a raw prompt, secrets or source files. Treat past notes as leads until verified in current code. Continue with local evidence if memory is unavailable.

## Trace the affected paths

- For Laravel and Vue, use `api-standard` to locate the entry point and callers. Verify each link in source, including indirect calls. Follow the path in both directions until the changed value is consumed or a boundary cannot be inspected.
- Check relevant consumers across the available repositories. Include request validation, authorization, serializers, frontend state, imports, exports, reports, queued jobs, scheduled commands and external clients only when the change can reach them.
- For data changes, check existing rows, nulls, uniqueness, transaction boundaries, concurrent updates, retries, rollback and deployment order. Use `mysql` or `postgres` as appropriate. Compare both engines only when both are supported.
- Separate confirmed effects from hypotheses. Cite `repo/path:line` or a symbol and show the dependency chain. Mark unavailable repositories, dynamic calls and untested assumptions as unknown. Never infer a dependency from a filename alone.

## Rank risks and choose tests

| Risk | When to use it | Minimum verification |
|---|---|---|
| High | Data loss or corruption, permission changes, double processing, broken external contracts or irreversible changes | Reproduce the failure, check the invariant and its negative case, verify rollback or compatibility where applicable |
| Medium | Shared behavior or multiple consumers with a reversible change | Exercise affected callers and an adjacent unchanged workflow |
| Low | Isolated, reversible behavior with known consumers | Run a focused check of the visible result |

For example, when changing how quantities are allocated, check two detail rows for the same item, partial receipts, and a retried operation. Confirm both the per-row amounts and the overall total. Derive expected values from the actual business rules.

## Report

Lead with the highest risk and the reason. For a small scope, one sentence and a focused check suffice. Otherwise, use a short table sorted by risk.

| Risk | Workflow and evidence | Possible failure | Required change or check |
|---|---|---|---|

List unresolved dependencies, deployment constraints and any decision needed before coding. Distinguish proposed checks from executed checks. Pass these findings to planning and `test-task`. Use `playwright-skill` for user-visible outcomes and backend tests for data invariants.

For a standalone impact request, stop after the report. In a larger workflow, continue under its existing approval rules. Revisit the analysis only when the scope or evidence changes.
