---
name: analyze-task
description: Analyze a task or request before starting work. Inspect the code, separate known facts from open questions, assess the scope, and choose a workflow. Use when the user submits a new request, describes a feature, pastes a ticket, or asks for a task analysis.
---

# Analyze a task

Step 1 of the workflow. Read and analyze the code without modifying it.

## Steps

1. **Read the request.** Review all supplied text, images, and documents. In one or two sentences, state who needs what and why.
2. **Inspect the relevant code.** Identify the affected screens, APIs, application classes, and database tables. Look for similar features and follow their patterns. For Laravel projects, use `api-standard` to find callers and list the files that need changes.
3. **Separate facts from open questions.** Find answers in the code whenever possible. Reserve “Open questions” for decisions the user needs to make.
4. **Choose a size** using the table below.
5. **Save the analysis** in `.scratch/<task-name>/analysis.md`. For a small task, include it in your reply without creating a file.
6. **Stop** unless you are running the `doing task` workflow. Report the goal, the chosen size, open questions, and the next step.

## Choose a size

| Size | Indicators | Next steps |
|---|---|---|
| Small | One change in one place with a clear outcome | `implement-task` → `test-task` → `review-changes` |
| Medium | A few files and an established pattern in the project | `make-plan` → `implement-task` → `test-task` → `review-changes` |
| Large | Multiple open decisions, changes to data or APIs, or work across several projects | `grill-me` (or `grilling`) → `make-plan` → `split-tasks` → repeat `implement-task` → `test-task` → `review-changes` for each task |

When in doubt, choose the larger size. The user may change it.

## The `.scratch` directory

- Use lowercase, unaccented words separated by hyphens for `<task-name>`, for example `qr-stock-receipt`.
- Keep temporary notes here and never commit them. If `git status` shows `.scratch/`, remind the user to add it to `.git/info/exclude`.
- For tasks spanning multiple repositories, save the notes in the repository where the session is open and identify which repository each part belongs to.

## Template for `analysis.md`

```markdown
# <Task name>
**Size** — Small / Medium / Large, because ...

## Goal
## Current behavior
Relevant code and file paths
## Impact
## Known facts
## Open questions
## Risks
```
