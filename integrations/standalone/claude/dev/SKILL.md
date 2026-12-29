---
name: dev
description: Start or continue DevAgent Standalone for scoped development, fixes, recovery and verification.
disable-model-invocation: true
argument-hint: "[plan|review|status|doctor|recover|resume|test] [title or run ID]"
---

Read ~/.devagent/skills/dev/references/standalone.md first. Use only the shared
Standalone CLI. D means ~/.devagent/bin/devagent --root ABSOLUTE_PROJECT_ROOT.
Resolve the intended root explicitly in multi-root workspaces. If the guide or CLI is
missing, stop and report the installation problem. Never use MCP, commit, push, publish,
auto-format or bypass approvals. Keep project data local unless explicitly authorized.
Claude Code: the default root is ${CLAUDE_PROJECT_DIR}. Run D with the Bash tool.
Approve, review, repair, release, reconcile, local apply or stage, dispatch and share
confirm in the user's own terminal: show the exact command and stop, never script it.

With no arguments or help, run D menu --plain, show the output in the user's language and stop.
Treat doctor, status, history, impact and usage as read-only. For recover, follow the
documented Markdown intake with explicit roots. For resume, find the existing ID first.
For plan or review use read-only modes. For new implementation use D start guided
with the supplied title. Never create a duplicate run. Stop at both Phase 1 gates.

Use D tasks then D brief ID to continue, D check ID for blockers. Only resume paused runs.
Follow the V3.5 profile, paired mode, approval and auto-QA rules in standalone.md.
