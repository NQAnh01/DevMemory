---
name: save-flow
description: Trace a business workflow from the UI to the database, verify each step against the code, and document it in Markdown. Use when the user wants to understand, document, or update a workflow such as login or receiving stock.
---

# Document a business workflow

Use this standalone skill to understand or document a workflow. Leave the source code unchanged.

## Steps

1. **Define the scope.** State where the workflow begins and ends. Ask for clarification only if several workflows share the same name.
2. **Find existing documentation** in the project's documentation directory. If a document exists, update it and preserve the user's manual edits.
3. **Trace the code.** Follow the screen, API call, server route, application logic, and database tables. Open each file to verify the path. Record branching conditions, permissions, and error cases.
4. **Distinguish verified steps from assumptions.** List any step you cannot confirm in the code under “Unverified”.
5. **Save** the document where the user requests. Otherwise, use `.scratch/flows/<flow-name>.md`.
6. **Report** a summary of the workflow, the document path, and any unverified points.

## Document template

```markdown
# Workflow — <name>
**Verified at** — <commit hash for each repository>

## Purpose
## Steps
Cite `file:line` for each step.
## APIs and database tables
## Conditions and permissions
## Error cases
## Unverified
```

Keep long verbatim code excerpts, secrets, and customer data out of the document.
