---
name: dev-review
description: Review changes or evidence with DevAgent Standalone without editing.
disable-model-invocation: true
argument-hint: "[run ID or review target]"
---

Read ~/.devagent/skills/dev/references/standalone.md first. Use only the shared
Standalone CLI. D means ~/.devagent/bin/devagent --root ABSOLUTE_PROJECT_ROOT.
Resolve the intended root explicitly in multi-root workspaces. If the guide or CLI is
missing, stop and report the installation problem. Never use MCP, commit, push, publish,
auto-format or bypass approvals. Keep project data local unless explicitly authorized.
Claude Code: the default root is ${CLAUDE_PROJECT_DIR}. Run D with the Bash tool.
Approve, review, repair, release, reconcile, local apply or stage, dispatch and share
confirm in the user's own terminal: show the exact command and stop, never script it.

For an existing ID inspect D status ID, evidence, scope and regressions. For a new
read-only review use D start review with the supplied title. Ask for a target if absent.
Report findings and unverified cases. Never accept, reject or repair on the user's behalf.
