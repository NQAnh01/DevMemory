---
description: Run DevAgent Standalone in the current project with local checkpoints and verification.
---

Use the text after /dev as the request. If empty, show help and ask for the task.
Read ~/.devagent/skills/dev/SKILL.md and its references. Follow the Standalone transport throughout this run even if MCP is available. Use the current workspace root as working directory. Resolve other skills under ~/.devagent/skills/. Do not start a server or use remote memory.

For /dev status [ID] or /dev dashboard [ID], run ~/.devagent/bin/devagent dashboard [ID] and show its exact output in a text block. Omit brackets and omit ID for latest. Do not start a new run.
For new tasks, start the CLI run BEFORE project analysis. Immediately display the dashboard for the returned ID in chat, then refresh it at each phase change, pause, approval gate and completion. Never invent progress. Follow references/standalone.md.
