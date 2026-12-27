---
name: dev-status
description: Inspect DevAgent Standalone progress and locate a task for resumption.
---

Read ~/.devagent/skills/dev/references/standalone.md first. Use only the shared
Standalone CLI. D means ~/.devagent/bin/devagent --root ABSOLUTE_PROJECT_ROOT.
Resolve the intended root explicitly in multi-root workspaces. If the guide or CLI is
missing, stop and report the installation problem. Never use MCP, commit, push, publish,
auto-format or bypass approvals. Keep project data local unless explicitly authorized.

Run D status with the selected ID or list runs using D status. For the requested ID
also check D history ID. Show the root, ID, version, blockers and next permitted action.
Do not start, resume or modify a run.
