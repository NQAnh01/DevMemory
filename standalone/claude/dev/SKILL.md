---
name: dev
description: Start or continue DevAgent Standalone for scoped development, fixes, recovery and verification.
disable-model-invocation: true
argument-hint: "[plan|review|status|doctor|recover|resume|test] [title or run ID]"
---

Read ~/.devagent/skills/dev/references/standalone.md first and follow it. If the guide or
CLI is missing, stop and report the installation problem. Resolve the intended root
explicitly in multi-root workspaces. Never commit, push, publish or bypass approvals.
Claude Code: the default root is ${CLAUDE_PROJECT_DIR}. Run D with the Bash tool.
Approve, review, repair, release, reconcile, local apply or stage, draft, dispatch and share
confirm in the user's own terminal: show the exact command and stop, never script it.

With no arguments or help, run D menu --plain, show the output in the user's language and stop.
Treat doctor, status, history, impact and usage as read-only. For recover, follow the
documented Markdown intake with explicit roots. For anything else pick the matching row of
the Entry table in the guide. Stop at both Phase 1 gates.
