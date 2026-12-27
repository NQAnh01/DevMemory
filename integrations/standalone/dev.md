---
description: Run DevAgent Standalone in the current project with local checkpoints and verification.
---

Use the text after /dev as the request. If empty or help, BEFORE any other action run ~/.devagent/bin/devagent menu in the current project. Display its exact stdout as a fenced block and stop. Never start a run for a menu. Accept a numbered follow-up from that menu, ask for missing request or ID before acting. Do not invent status if CLI fails. For /dev impact PATH run ~/.devagent/bin/devagent impact PATH with a quoted repository-relative path. For /dev test use verify. For /dev auto use automatic selection.
Read ~/.devagent/skills/dev/SKILL.md and its references. Follow the Standalone transport throughout this run even if MCP is available. Use the current workspace root as working directory. Resolve other skills under ~/.devagent/skills/. Do not start a server or use remote memory.

For /dev status [ID] or /dev dashboard [ID], run ~/.devagent/bin/devagent dashboard [ID] and show its exact output in a text block. Omit brackets and omit ID for latest. Do not start a new run.
For new tasks, start the CLI run BEFORE project analysis. Immediately display the dashboard for the returned ID in chat, then refresh it at each phase change, pause, approval gate and completion. Never invent progress. Follow references/standalone.md.

For /dev hub explain how to open ~/.devagent/bin/devagent hub ui from a terminal in this project. Do not capture its private URL or keys. Before work on any new or resumed run call ~/.devagent/bin/devagent hub config. When enabled follow references/model-hub.md for every configured role, including fixed planning/test roles and leased coding tasks. The IDE remains coordinator.

For /dev sandbox REQUEST use guided mode and the isolated worker instructions in ~/.devagent/skills/dev/references/isolation.md. For other coding modes use the same isolation when Docker, a trusted local test image and command, a clean Git checkout and explicit file sharing permissions are available. Never infer permission to upload entire files from a role assignment. When missing, offer the native lease-based option or stop if isolation was requested.
