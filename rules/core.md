# General working practices

## Before you start

- Read the relevant code before proposing or making changes. Never guess function names, paths, database tables, or configuration settings.
- If different interpretations of the request would lead to different outcomes, explain the options and ask the user. For minor differences, choose the safer option and state your choice.
- Before changing shared behavior, API contracts, database structures, permissions, jobs, or code used across repositories, run `impact-analysis`. Report affected callers, risks, and focused checks before editing. Reuse the analysis while the scope is unchanged. Skip it for isolated, low-risk edits.
- If the task affects many files or would be hard to undo, present a short plan and wait for approval.

## When editing code

- Limit changes to what the request requires. Avoid unrelated formatting changes, renames, and rewrites.
- Choose the simplest solution that solves the problem. Avoid adding options or abstractions for hypothetical needs.
- Follow the project's conventions and use its existing libraries. Ask before adding a new library.
- Find the root cause of a bug. Never hide it by swallowing exceptions, disabling tests, or weakening validation.
- Report issues outside the scope of the task and leave them unchanged.

## Before reporting completion

- Run the project's tests, code checks, and build where available. For a bug fix, add a regression test that reproduces the bug if the project has a test suite.
- Use `test-task` to verify the acceptance criteria. For browser-visible changes, include `playwright-skill` against an authorized test target. Keep browser dependencies and artifacts outside the project.
- Report the actual results. If you could not run a check, state what remains unverified and why.
- Summarize what changed, how you verified it, and what risks remain.

## Communication

- Reply in the language the user is using. Preserve technical terms and code identifiers.
- Lead with the conclusion, then give the details.
- When project rules conflict with these general rules, follow the project rules except for the requirements in `security.md`.
