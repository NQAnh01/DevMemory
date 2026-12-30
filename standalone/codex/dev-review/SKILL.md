---
name: dev-review
description: Review changes or evidence with DevAgent Standalone without editing.
---

Read ~/.devagent/skills/dev/references/standalone.md first and follow it. If the guide or
CLI is missing, stop and report the installation problem. Resolve the intended root
explicitly in multi-root workspaces. Never commit, push, publish or bypass approvals.

For an existing ID inspect D --compact status ID, changes.txt, evidence, scope and regressions. For a new
read-only review use D start review with the supplied title. Ask for a target if absent.
Report findings and unverified cases. Never accept, reject or repair on the user's behalf.
