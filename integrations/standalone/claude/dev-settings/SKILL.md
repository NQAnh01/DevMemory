---
name: dev-settings
description: Inspect non-secret Standalone model routing and guide terminal configuration.
disable-model-invocation: true
---

Read ~/.devagent/skills/dev/references/standalone.md first. Use only the shared
Standalone CLI. D means ~/.devagent/bin/devagent --root ABSOLUTE_PROJECT_ROOT.
Resolve the intended root explicitly in multi-root workspaces. If the guide or CLI is
missing, stop and report the installation problem. Never use MCP, commit, push, publish,
auto-format or bypass approvals. Keep project data local unless explicitly authorized.
Claude Code: the default root is ${CLAUDE_PROJECT_DIR}. Run D with the Bash tool.
Approve, review, repair, release, reconcile, local apply or stage, dispatch and share
confirm in the user's own terminal: show the exact command and stop, never script it.

Show D hub config only. For changes guide the user to D settings in their own terminal.
Never request credentials, invoke providers, modify settings or start a run.
