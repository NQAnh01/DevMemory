---
name: dev-review
description: Review changes or evidence with DevAgent Standalone without editing.
disable-model-invocation: true
argument-hint: "[run ID or review target]"
---

Read ~/.devagent/skills/dev/references/standalone.md first and follow it. If the guide or
CLI is missing, stop and report the installation problem. Resolve the intended root
explicitly in multi-root workspaces. Never commit, push, publish or bypass approvals.
Claude Code: the default root is ${CLAUDE_PROJECT_DIR}. Run D with the Bash tool.
Approve, review, repair, release, reconcile, local apply or stage, draft, dispatch and share
confirm in the user's own terminal: show the exact command and stop, never script it.

For an existing ID inspect D --compact status ID, changes.txt, evidence, scope and regressions. For a new
read-only review use D start review with the supplied title. Ask for a target if absent.
Report findings and unverified cases. Never accept, reject or repair on the user's behalf.
