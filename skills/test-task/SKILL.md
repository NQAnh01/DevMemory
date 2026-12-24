---
name: test-task
description: Verify a newly implemented task against each acceptance criterion. Write and run the necessary tests and report actual results. Use after implement-task or when the user asks to test the work.
---

# Test a task

Step 6 of the workflow.

## Steps

1. **Collect acceptance criteria** from the task file or `plan.md`. If neither provides them, derive them from the request and show them to the user.
2. **Check how the project runs tests.** Read its configuration, existing tests, and test commands. Ask before adding a new testing library.
3. **Build a table of test cases.** Cover normal behavior, invalid or empty data, boundary values, missing permissions, and repeated actions. Omit irrelevant cases.
4. **Write tests** for important logic. Check externally observable outcomes and avoid coupling tests to implementation details.
5. **Run** the new tests first, then related tests, then the full suite if time permits.
6. **Check manually** what you cannot automate. If you cannot perform a check yourself, give the user step-by-step instructions.
7. **Check off** each criterion that passes. When all pass, set the task status to “Ready for review”.

## Browser checks

Use `playwright-skill` when a criterion depends on a browser interaction, navigation, rendering, or a responsive layout. Include the user-visible risks identified by `impact-analysis`. Keep unit, API, transaction and data-integrity checks in the appropriate project test suite.

For `test web`, run only the relevant browser checks. Keep the app, task files and Git untouched. Report the target, viewport, expected and observed results, and any blockers. Stop after reporting, including on failure. Never mark a blocked or unexecuted check as passed.

## When tests fail

- If the code is wrong, return to `implement-task`. If the test is wrong, correct it and explain why.
- Never delete, disable, or weaken a test just to make it pass.
- Report pre-existing failures separately and leave them unchanged.
- If two approaches fail, stop and report what you have learned.

## Report template

```markdown
**Verdict** — Passed / Failed / Passed with manual checks pending

| Criterion | Check | Result |
|---|---|---|

**Commands run** — ...
**Unchecked items** — ... because ...
```

Mark a check as “Passed” only after running it or observing the result directly.

Based on Matt Pocock's `tdd` (MIT).
