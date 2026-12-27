---
name: dev-plan
description: Analyze requirements and prepare a read-only DevAgent Standalone plan.
---

Read ~/.devagent/skills/dev/references/standalone.md first. Use only the shared
Standalone CLI. D means ~/.devagent/bin/devagent --root ABSOLUTE_PROJECT_ROOT.
Resolve the intended root explicitly in multi-root workspaces. If the guide or CLI is
missing, stop and report the installation problem. Never use MCP, commit, push, publish,
auto-format or bypass approvals. Keep project data local unless explicitly authorized.

Ask for the goal if absent. Use D start plan with the supplied title for new analysis.
Read rules, source, dependencies and legacy flows. Batch unresolved questions in Phase 1.
Report citations, boundaries, acceptance and test plan. No implementation or approval.
