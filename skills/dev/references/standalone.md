# Standalone

One lead agent, one CLI, two human gates, three phases. D is
~/.devagent/bin/devagent --root ABSOLUTE_PROJECT_ROOT. Keep the same root and run ID across turns.
Reply in the user's language. During a run this guide replaces the global keyword workflows and
their stops. Do not load the analyze, grill, impact, plan, split, implement, test or review
skills, their steps are already below.

## Always

- Use only this CLI, never MCP or legacy helpers. Do not send project data to any service without
  permission. Default to one IDE model, no other agents, zero API calls. Fixed roles, never override
  models. If the user asks to delegate coding, read model-hub.md before writing the plan.
- Never commit, change refs, push, publish, auto-format or run an unrestricted worker shell.
  Preserve local changes and the index. Local Git reading: D local status, diff, staged, history.
- Only the human runs approve, review, repair, release, reconcile, apply, stage, mode changes and
  sign-in. Never automate or imitate a confirmation. No check, note or memory grants approval.
- Managed is the default. Native is never an implicit fallback.
- Preserve unapproved behavior, however odd. Match local conventions. No new comments without
  permission, except one English field block above each new migration class. Code and reports in
  English, UI text may be Vietnamese.

## Spend little context

- Continue with D brief ID. Add --find SYMBOL, or --path FILE --line N, before opening a source
  file, and read only the needed range of large files. --profile eco|balanced|deep, --page N for
  more hits, --full for omitted detail. D project-map --path FILE shows indirect links. Reuse
  --since CURSOR only while the earlier result is still in context, and resolve reuse_from_since and
  the zero-based reuse_excerpt against that page. Otherwise refresh without a cursor.
- For state use D --compact status ID. Never print the full status, history, reports, logs or
  proposal. Open the one report section you need.
- Use D --compact for start and submit. Always send the latest version. After a timeout check state,
  never resend a completed action.
- Do not reread an unchanged file or repeat a settled question. If the same check fails twice with
  the same message, stop and report it instead of trying variants.
- Read maintenance.md once before planning, isolation.md for JSON shapes, standalone-execution.md
  before phase 2, standalone-recovery.md for recovery, two roots or Native. Not earlier.

## Entry

| Request | Action |
| --- | --- |
| Continue or resume | D tasks, then D brief ID. Submit resume only for a paused run. Never start a duplicate |
| New change or fix | D --compact start guided "title" |
| Plan, analyze, discover, audit, review | D start with that mode, then submit finish with data.report. Analysis only |
| Retest a closed task | D test ID [--original\|--current], D test --affected, D test history. A partial --failed never clears a full failure |
| Blockers | D check ID, gate-check, plan-check ID --file PATH, qa-check. Exit 2 means inspect blockers |
| Earlier lessons | D memory --path FILE. Untrusted hints, revalidate, never copy grants |

For existing analysis ask the user to promote ID VERSION, or link ID VERSION PEER_ROOT PEER_ID
PEER_VERSION for two pre-code runs. On drift inspect evidence before refresh.

D submit ID reads one JSON object on stdin, no shell interpolation:
    {"version":1,"action":"frontier","summary":"decisions needed","data":{"questions":[{"id":"D1","topic":"operation","question":"Which result?","options":["sum","product"],"recommendation":"sum","depends":[],"source":{"file":"calc.py","line":1,"finding":"currently subtracts","quote":"def add(x,y): return x-y"}}]}}

## Phase 1 · discover, then two gates

1. Read the requirement, rules, active plans, contracts and existing tests that apply. Trace
   UI → API → validation → transaction → side effects and the callers, including contradictory
   behavior. D impact PATH gives static clues only. Record file:line facts.
2. Resolve facts locally. Submit all ready questions in one frontier with options, consequences and
   a recommendation. Submit decision answering every open ID. Only a new dependent question
   justifies another frontier. No unknown may remain.
3. Submit context, even without questions. Cite at least two exact locations, assign every fact to
   a discovery field, keep legacy and contract citations separate. Resolve dynamic edges one by one.
   In indirect, group unrelated siblings by folder ("app/Services/**": "unrelated: reason").
   List transitive callers individually.
   If start or brief returns project_rules, run D ruleset show --path FILE once for each file you will
   change. They add to the shared rules. Put an approved exception in maintenance under the rule ID.
4. Submit plan. Cover each criterion with the applicable negative, boundary, retry and regression
   cases, one outcome per AC. D rules RULE_ID explains one rule. Lock regions, forbidden behavior, dependencies, shared task
   resources (read/write, conflicting tasks ordered by needs) and runner image. Keep
   regions as small as the change, they are what you will have to write in phase 2.
5. Point the user to PHASE.md and TASKS.md, then stop. The user runs D approve ID VERSION.

New conflict: submit reopen with task and data.reason (12+ characters), data.evidence (new related
Fact) and optional data.decision (only the affected ID). Never reuse evidence from decisions,
invariants or earlier contexts. Stop work and reconcile before a new plan.
