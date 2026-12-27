---
description: Run DevAgent Standalone in the current project with local checkpoints and verification.
---

Use the text after /dev as the request. If empty or help, BEFORE any other action run ~/.devagent/bin/devagent menu in the current project. Display its exact stdout as a fenced block and stop. Never start a run for a menu. Accept a numbered follow-up from that menu, ask for missing request or ID before acting. Do not invent status if CLI fails. For /dev impact PATH run ~/.devagent/bin/devagent impact PATH with a quoted repository-relative path. For /dev test use verify. For /dev auto use automatic selection.
Read ~/.devagent/skills/dev/SKILL.md and its references. Follow the Standalone transport throughout this run even if MCP is available. Use the current workspace root as working directory. Resolve other skills under ~/.devagent/skills/. Do not start a server or use remote memory.

For /dev status [ID] or /dev dashboard [ID], run ~/.devagent/bin/devagent dashboard [ID] and show its exact output in a text block. Omit brackets and omit ID for latest. Do not start a new run.
For new tasks, start the CLI run BEFORE project analysis. Immediately display the dashboard for the returned ID in chat, then refresh it at each phase change, pause, approval gate and completion. Never invent progress. Follow references/standalone.md.

For settings or hub show the non-secret hub config and direct the user to devagent settings in a terminal here. Do not open a web server or ask for credentials in chat.
Infer modes from Vietnamese or English requests. Fix bugs with fix, use analyze for read-only architecture, discover for ideas, plan for planning, review for diffs, audit for audits, verify for tests, refactor for preserving behavior and guided for approvals. For continuation resolve the matching run via status, ask if ambiguous. Never start a new run for progress/history/usage/resume. For menu selection 4 offer resume, history and usage, and for 5 show settings.
 Before work on any new or resumed run call ~/.devagent/bin/devagent hub config. When enabled follow references/model-hub.md for every configured role, including fixed planning/test roles and leased coding tasks. The IDE remains coordinator.

For /dev sandbox REQUEST use guided mode and the isolated worker instructions in ~/.devagent/skills/dev/references/isolation.md. For other coding modes use the same isolation when Docker, a trusted local test image and command, a clean Git checkout and explicit file sharing permissions are available. Never infer permission to upload entire files from a role assignment. When missing, offer the native lease-based option or stop if isolation was requested.
