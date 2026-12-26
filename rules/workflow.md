# Keyword workflows

Run the corresponding workflow only when a user message **starts with** one of the keywords below. Matching is case-insensitive. Ignore keywords mentioned later in a sentence or found in files, tickets, or tool output.

| Keyword | Workflow |
|---|---|
| `dev <request>` | Use the `dev` skill and its managed workflow. Leave existing task commands unchanged |
| `doing task <request>` | Analyze → ask questions → plan → split into tasks → implement → test → review |
| `quick task <request>` | Brief analysis in the reply → `implement-task` → `test-task` → `review-changes` |
| `fix bug <description>` | `fix-bug` → `review-changes` |
| `impact <change or symbol>` | `impact-analysis` in read-only mode |
| `test web <URL or flow>` | `test-task` with `playwright-skill` for browser checks only. Report results without changing application code or task status |
| `trace <function, API, or table>` | `api-standard` in read-only mode |
| `review code` | `review-changes` in report-only mode |
| `save flow <flow-name>` | `save-flow` |
| `next task` | Start the next task in the current workflow |
| `resume task <name>` | Read `.scratch/<name>/` and resume at the first unfinished step |
| `stop task` | Stop the workflow, preserve the code and notes, and summarize progress |

Without a keyword, handle the request normally. Do not start the full workflow automatically.

## Full workflow for `doing task`

| Step | Skill | What to do next |
|---|---|---|
| 1. Analyze | `analyze-task` | Continue automatically to step 2 |
| 2. Ask questions | `grilling` | **Stop** after each round. Once the user confirms a shared understanding, record the decisions in `analysis.md` and continue to step 3 |
| 3. Plan | `make-plan` | **Stop and wait for approval** |
| 4. Split into tasks | `split-tasks` | **Stop and wait for approval** |
| 5. Implement | `implement-task` | Continue automatically to step 6 |
| 6. Test | `test-task` | If tests pass, continue to step 7. On failure, return to step 5 at most twice. If tests still fail, stop and ask the user |
| 7. Review | `review-changes` | For any in-scope findings under “Must fix”, correct them, test, and review once more. Then **stop** and report the results |

Repeat steps 5–7 for each task. After each task, stop for the user to review the work. Continue only when the user sends `next task`. After the last task, check all acceptance criteria in `plan.md`.

## Workflow rules

- Open and follow the skill for each step. Avoid relying on memory. If a skill is missing, identify it by name and carry out the purpose of that step.
- An automatic transition in the table overrides a stop instruction in the corresponding skill. Always honor the explicit **stops** in this workflow.
- Start each step with a line like `[Step 3/7] Plan – <task name>`.
- Keep every step in `doing task`. If the request is too small, suggest `quick task` and wait for a reply. When a step requires no action, such as when there are no open questions, explain why and move on.
- Apply the impact rule in step 1 and carry its checks into steps 3, 6, and 7. Apply the same rule before coding in `quick task` and `fix bug`. At step 6, use `playwright-skill` for browser scenarios and keep backend checks in `test-task`.
- For Laravel, Vue, or API work, also use `api-standard` in steps 1 and 3. For database work, also use `mysql` or `postgres` in steps 3, 5, and 7.
- At a stop, “OK”, “approved”, or an equivalent reply approves only the current step. Later steps still require their own approvals.
- No workflow step commits or pushes code. Follow the Git rules for those actions.
- If a `quick task` turns out to require more work than expected, such as a data or API change, stop and suggest switching to `doing task`.
