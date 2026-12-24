---
name: split-tasks
description: Break an approved plan into small tasks that can run and be tested independently. Define acceptance criteria and dependencies for each task. Use after make-plan or when the user asks to break down the work.
---

# Split a plan into tasks

Step 4 of the workflow. Leave the code unchanged.

## Steps

1. **Read** `.scratch/<task-name>/plan.md`. If the plan still needs approval, ask for it before splitting the work.
2. **Split the work into vertical slices.** Each task should cover every layer needed to deliver a usable result.
3. **Order the tasks.** Record prerequisites and schedule high-risk work early.
4. **Check coverage.** Assign every acceptance criterion in the plan to at least one task.
5. **Present the list and wait for approval.** Ask whether any tasks should be combined or split further.
6. **Save each task** in `.scratch/<task-name>/tasks/<number>-<name>.md`. Start numbering at `01`.

## Guidelines

- A good task is “The user scans a QR code and sees the product details.” It covers the UI, API, and query.
- Avoid splitting the work into “Build the entire API” followed by “Build the entire UI.”
- Keep each task small enough for one session, with at most five acceptance criteria. An “and” in the task name often signals that it needs splitting.
- When the UI and API live in separate repositories, keep them in one task and specify the work for each repository. Agree on the data contract before writing code.
- For widely used names or structures, introduce the replacement, migrate callers in batches, then remove the old version.

## Task file template

```markdown
# 01 — <Task name>
**Status** — Not started / In progress / Ready for testing / Ready for review / Done
**Dependencies** — None / 02, 03
**Repository** — ...

## Expected outcome
What the user can do after this task

## Acceptance criteria
- [ ] ...

## Notes
```

Based on Matt Pocock's `to-tickets` (MIT).
