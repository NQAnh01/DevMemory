# Git

- Only commit or push when the user asks. Push directly to the main branch only when the user explicitly requests it.
- Run `git status` before starting. Preserve the user's uncommitted changes.
- Keep each commit focused on one complete change. Follow the project's commit message style and explain what changed and why.
- Review `git diff --staged` before committing. Exclude temporary files, debug logs, and secrets.
- Ask before using `push --force`, `reset --hard`, or `clean -fd`, deleting a branch, or rewriting published history.
- In a pull request, describe the problem, the solution, how you verified it, and the impact on deployment.

## Exception for TTD Client and TTD API

- **Never commit or push in either project under any circumstances.** This overrides the commit and push rules above.
- Leave changes in the working tree. When finished, list the changed files so the user can review and commit them personally.
