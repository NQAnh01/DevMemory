---
name: make-plan
description: Turn the analysis and agreed decisions into an implementation plan covering scope, approach, acceptance criteria, and testing. Use after analyze-task or grill-me, or when the user asks for a plan.
---

# Plan the implementation

Step 3 of the workflow. Leave the code unchanged.

## Steps

1. **Gather the inputs.** Read `.scratch/<task-name>/analysis.md` if it exists and review the decisions already made in the conversation. Avoid reopening settled questions.
2. **Check the code.** Confirm that the approach fits the current code and follows the project's conventions.
3. **Choose an approach.** Pick the simplest option that meets the goal. If another option merits consideration, explain in one line why you passed it over.
4. **Write acceptance criteria.** Make each criterion verifiable through a test or direct observation.
5. **Save the plan** in `.scratch/<task-name>/plan.md`. If a plan exists, read it and update it while preserving the parts still in use.
6. **Stop and wait for approval.** Summarize the approach, key decisions, and risks. Wait for approval before writing code.

If a major decision remains open, stop and suggest running `grill-me`. Never assume the answer.

## Template for `plan.md`

```markdown
# Plan for <Task name>
**Status** — Awaiting approval / Approved

## Goal
## Agreed decisions
| Issue | Decision | Rationale |
|---|---|---|

## Approach
Describe changes to the UI, API, business logic, and data.

## Acceptance criteria
- [ ] TC1 — ...

## Test plan
Identify which checks to automate and which to perform manually.

## Out of scope
## Risks and rollback
```

Based on Matt Pocock's `to-spec` (MIT).
