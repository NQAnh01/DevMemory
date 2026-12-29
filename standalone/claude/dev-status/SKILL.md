---
name: dev-status
description: Inspect DevAgent Standalone progress and locate a task for resumption.
disable-model-invocation: true
argument-hint: "[run ID]"
---

Read ~/.devagent/skills/dev/references/standalone.md first. Use only the shared
Standalone CLI. D means ~/.devagent/bin/devagent --root ABSOLUTE_PROJECT_ROOT.
Resolve the intended root explicitly in multi-root workspaces. If the guide or CLI is
missing, stop and report the installation problem. Never use MCP, commit, push, publish,
auto-format or bypass approvals. Keep project data local unless explicitly authorized.
Claude Code: the default root is ${CLAUDE_PROJECT_DIR}. Run D with the Bash tool.
Approve, review, repair, release, reconcile, local apply or stage, dispatch and share
confirm in the user's own terminal: show the exact command and stop, never script it.

Use D tasks, D brief ID and D check ID. Retrieve D history ID only for history or conflicts. Show the root, ID, version, blockers and next permitted action.
Do not start, resume or modify a run.
