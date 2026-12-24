---
name: fix-bug
description: Reproduce a bug, identify its root cause, apply a minimal fix, and verify the result. Use when the user reports a bug, shares an error message, or asks to correct a feature that behaves incorrectly.
---

# Fix a bug

Use this standalone skill when investigating a bug.

## Steps

1. **Clarify the symptoms.** Identify actual behavior, expected behavior, and the steps that trigger the bug. Inspect the code first and ask only about details you cannot find.
2. **Check the history.** Use `git log` and `git blame` on the affected code to identify the change that introduced the bug.
3. **Reproduce the bug.** Write a test that fails for this specific reason. If that is impractical, document the manual reproduction steps.
4. **Find the root cause.** Cite the file and line that establish the cause. If the evidence is missing, keep investigating. Wait until you can establish the cause before changing the code.
5. **Make the smallest fix** at the source of the problem. Look for the same faulty pattern elsewhere and report any other occurrences.
6. **Test the fix.** Run the regression test, then related tests. If two approaches fail, stop, report what you know, and ask how to proceed.
7. **Report the results** using the template below.

Never commit or push. If the fix requires changes to an API, data, or multiple areas, stop and switch to `make-plan`.

## Report template

```markdown
**Root cause** — ... (`file:line`)
**Fix** — ...
**Changed files** — ...
**Tests** — Commands run and results
**Remaining risks** — ...
```
