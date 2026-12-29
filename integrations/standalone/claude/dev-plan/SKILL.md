---
name: dev-plan
description: Analyze requirements and prepare a read-only DevAgent Standalone plan.
disable-model-invocation: true
argument-hint: "[goal or title]"
---

Read ~/.devagent/skills/dev/references/standalone.md first. Use only the shared
Standalone CLI. D means ~/.devagent/bin/devagent --root ABSOLUTE_PROJECT_ROOT.
Resolve the intended root explicitly in multi-root workspaces. If the guide or CLI is
missing, stop and report the installation problem. Never use MCP, commit, push, publish,
auto-format or bypass approvals. Keep project data local unless explicitly authorized.
Claude Code: the default root is ${CLAUDE_PROJECT_DIR}. Run D with the Bash tool.
Approve, review, repair, release, reconcile, local apply or stage, dispatch and share
confirm in the user's own terminal: show the exact command and stop, never script it.

Ask for the goal if absent. Use D start plan with the supplied title for new analysis.
Read rules, source, dependencies and legacy flows. Batch unresolved questions in Phase 1.
Report citations, boundaries, acceptance and test plan. No implementation or approval.
