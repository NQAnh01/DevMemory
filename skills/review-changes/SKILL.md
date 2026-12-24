---
name: review-changes
description: Review code changes against the plan and project rules before a commit. Report what needs fixing. Use after test-task or when the user requests a review or a pre-commit check.
---

# Review code changes

Step 7 of the workflow. Read and report only. Make code changes only if the user asks afterward.

## Steps

1. **Collect the changes.** By default, run `git status` and `git diff HEAD` and read new untracked files. If the user specifies a base branch, use `git diff <base-branch>...HEAD`. Never open `.env` or key files.
2. **Establish the review criteria.** Read the task file, `plan.md`, and the rules in `AGENTS.md` or `CLAUDE.md`. If there is no plan, use the request in the conversation.
3. **Understand the changes.** Read the callers and callees as well as the changed lines.
4. **Review** in the order below.
5. **Verify each finding.** Identify a concrete scenario that would produce incorrect behavior. If you cannot find one, omit the finding or raise it as a question.
6. **Report** using the template below. If no “Must fix” items remain, set the task status to “Done”.

## Review order

1. **Plan coverage.** Identify unmet criteria and work outside the agreed scope.
2. **Business logic.** Look for incorrect conditions, missing cases, empty values, repeated actions, and concurrency issues.
3. **Security.** Check server-side authorization, input validation, SQL, and secrets in code.
4. **Impact on other code.** Check that callers reflect changes to APIs, data structures, and shared functions, including callers in other repositories.
5. **Tests.** Check whether tests cover the important changes.
6. **Maintainability.** Look for duplication, dead code, unclear names, and leftover debug logging.

Skip formatting comments when the project's tools already handle formatting.

## Report template

```markdown
**Verdict** — Ready to commit / Fixes required before committing

### Must fix
- `file:line` — issue → failing scenario → suggested fix

### Should fix
### Questions
### Checks performed
Commands run and results
```

Omit empty sections. If you find no issues, say so directly. Never commit on the user's behalf.
