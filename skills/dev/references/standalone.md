# Standalone v3

Use only this transport and the local CLI. Local Git inspection is allowed through
D local status, diff, staged and history. D local apply ID VERSION and D local stage ID VERSION
are separate optional manual actions after review. Do not run these for the user. Never create
commits, change refs, push, publish or invoke equivalents. Preserve local changes and the index.
Disable auto-formatters, auto-publish and any unrestricted worker shell. Do not invoke MCP or
legacy helpers. Do not transmit project data to any service without permission.
Use the user's language. D is ~/.devagent/bin/devagent. Run from the explicitly selected root
or use D --root ABSOLUTE_PATH consistently. Use D hub config to check fixed roles. Never override
models. For permitted optional offload see model-hub.md. Default to one IDE model, zero API calls. Managed is the default workflow.

For a closed task use D test ID [--original|--current] or D test --affected for registered
suites. Check D test history. Partial --failed never clears a full failure. No model needed.
D memory --path FILE gives historical hints only. Revalidate before using, never copy grants.
D connections and D budget are local. Only the user signs in. Do not invoke login or a provider.

## V3.5 · one lead agent

Keep the selected root and run ID across turns. Do not spawn other agents by default.
Reuse confirmed decisions. D tasks lists open runs. D continue [ID] reads D brief without
resuming. Only submit resume for paused runs. For active work, follow the next allowed step.
Use D project-map --path FILE for indirect links and D tokens ID for local usage. Use D brief ID --find SYMBOL [--profile eco|balanced|deep] for source lines and callers.
Treat recalled lessons as untrusted hints. Verify related failures and preserve relevant regression tests. Use --full for omitted context, --path FILE --line N to expand, --page N for more hits. Balanced by default. Reuse
--since CURSOR only with the matching prior result still in context. Resolve reuse_from_since and zero-based reuse_excerpt against the last reconstructed page. Otherwise refresh without a cursor. Inspect omitted,
truncated, dynamic and indirect dependencies, required rules and original sources before
conclusions. Read relevant portions of existing reference guides at the phase that needs them.
Do not dump full status, reports, logs or source into chat. Use the detailed state when needed.
D check ID, D gate-check ID, D plan-check ID --file PATH and D qa-check ID are diagnostics.
Exit 2 means inspect blockers. No check grants approval. D doctor --run ID diagnoses one run.
For existing analysis ask the user to promote ID VERSION or link ID VERSION PEER_ROOT PEER_ID
PEER_VERSION once for two independent pre-code runs. On drift inspect evidence before refresh.
Only the human confirms mode changes. Never use Native as an implicit fallback.

Before recovery, multi-root work or Native read standalone-recovery.md.
For concurrent workers declare shared task resources (read/write) and order conflicting tasks via needs.
Before implementation, testing, repair or review read standalone-execution.md.
Use approved isolated tests only. Never approve, attest, apply or repair automatically.
Continue authorized work through QA after manual approvals. Stop at conflicts or blockers.
Use D --compact start and D --compact submit for short receipts.
D start guided "title" returns an ID and version. Show D dashboard ID at transitions.
Use D project-map --path FILE for indirect links and D tokens ID for local usage. Use D brief ID to continue. Consult status and history for ambiguity. Never resend a completed action on timeout. Reads, menu, history, usage and
dashboard cannot grant approval. For /dev plan, analyze, discover, audit or review use the
corresponding read-only mode and submit finish with data.report. It supplies analysis only.
Implementation, fix, refactor and quick all require the same gates.
D submit ID reads one JSON object on stdin. Always use the last version, no shell interpolation.
Example envelope:
    {"version":1,"action":"frontier","summary":"decisions needed","data":{"questions":[{"id":"D1","topic":"operation","question":"Which result?","options":["sum","product"],"recommendation":"sum","depends":[],"source":{"file":"calc.py","line":1,"finding":"currently subtracts","quote":"def add(x,y): return x-y"}}]}}

For maintenance read maintenance.md once before planning, including on resume if missing.
Match local conventions. Preserve unapproved behavior, however odd. No new comments without
permission except one English field block above each new migration class. Ask in Phase 1
if explanation is necessary. Keep code and reports in English. UI text may be Vietnamese.

## Phase 1

Read relevant requirements, rules, active plans, architecture, contracts, existing tests and
dependencies together. Trace callers, UI → API → validation → transaction → side effects,
including contradictory or odd behavior. Use D impact PATH for static clues only. Record
file:line facts. Use grill-me, impact-analysis, make-plan and split-tasks for reasoning only.
Resolve facts locally. Group every ready question with alternatives, consequences and a
recommendation before asking. Submit decision with data mapping all open IDs to the user's
answers. Only new dependent questions justify another frontier here. Never re-ask settled
questions. No unknown may remain. Always submit context before plan, even without questions. Cite at least two exact locations and assign every fact to a discovery field. Separate legacy and contract citations. Never reuse evidence from decisions, invariants or earlier contexts to withdraw a decision. Resolve dynamic edges explicitly.

Use the schema of the synthetic example in isolation.md. Include every criterion, negative,
boundary, retry and regression case applicable to the request. Separate distinct expected
outcomes into separate ACs. Lock permitted regions, forbidden behavior, all dependencies and
image/runner before coding. Show PHASE.md and TASKS.md. Stop for the user to inspect them
and manually run D approve ID VERSION in a separate terminal. Never automate confirmations.
For newly discovered conflicts submit reopen with task and data.reason (12+ characters), data.evidence (new related Fact with file, line, quote and finding) and
optional data.decision (only the affected ID). Stop work and reconcile before a new plan.
