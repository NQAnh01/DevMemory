---
name: dev-review
description: Review changes or evidence with DevAgent Standalone without editing.
---

Read ~/.devagent/skills/dev/references/standalone.md first. Use only the shared
Standalone CLI. D means ~/.devagent/bin/devagent --root ABSOLUTE_PROJECT_ROOT.
Resolve the intended root explicitly in multi-root workspaces. If the guide or CLI is
missing, stop and report the installation problem. Never use MCP, commit, push, publish,
auto-format or bypass approvals. Keep project data local unless explicitly authorized.

For an existing ID inspect D status ID, evidence, scope and regressions. For a new
read-only review use D start review with the supplied title. Ask for a target if absent.
Report findings and unverified cases. Never accept, reject or repair on the user's behalf.
