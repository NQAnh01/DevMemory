---
name: implement-task
description: Implement one task from the approved plan, stay within scope, and leave changes uncommitted. Use when the user asks to implement a numbered task, start coding, or work on the next task.
---

# Implement one task

Step 5 of the workflow.

## Steps

1. **Choose the task.** Use the task the user specifies. For “next”, choose the lowest-numbered unstarted task whose prerequisites are complete. State the task name before starting.
2. **Read** the task file, `plan.md`, and the relevant code. For small tasks without a file, use the request in the conversation.
3. **Check the starting state.** Run `git status` and note the user's existing changes so you can leave them untouched.
4. **Implement in small increments.** Follow project patterns. After each increment, run the fastest available check, such as type checking, linting, or a build.
5. **Review** `git diff`. Remove unnecessary code, debug logging, and unrelated changes you introduced.
6. **Update** the task status to “Ready for testing”.
7. **Report** the changed files and proceed to `test-task`. The task is still pending verification.

## Limits

- Work on one task at a time. Leave subsequent tasks for later.
- Never commit or push.
- If the implementation differs slightly from the plan, choose the safer option and document it under “Notes”. If the approach, API, data, or scope must change, stop and ask.
- Leave schema changes on shared databases to the user. Prepare the migration file and let the user decide when to run it.

Based on Matt Pocock's `implement` (MIT).
