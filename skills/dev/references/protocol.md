# MCP protocol

All workflow state is visible to project readers. Use sanitized technical summaries only.
Call workflow_start(project,title,mode) once. Modes dev, guided, quick, analyze, discover, plan, fix, refactor, audit, review, verify.
workflow_status(project,run,history=true) returns the last 100 events. Empty run lists runs.
workflow_submit(project,run,version,action,summary,task,data) uses the latest version. Always provide a summary. Omit task and data when unused. Returned step selects the next operation. Never send two writes using the same version. Do not repeat an operation after a timeout without checking status.

- advance submits the current step, except execute. Clarify requires all recorded questions answered.
- decision at clarify uses {"question":"...","answer":null}. Resubmit the same question with an answer string. Summarize decisions in the spec. If the approved scope changes, stop workers and use revise to reopen clarification and invalidate the old plan. For quick start a fresh full run with user agreement.
- advance at an executable plan takes {"risk":"low","independent":false,"tasks":[{"id":"T1","goal":"...","paths":["app/a.py"],"criteria":["..."],"needs":[]}]}. Up to 32 tasks, 12 criteria each. Use repo-relative file or folder names without globs. Risks low, architecture, migration, permissions, breaking, destructive, other. Independent or elevated risk requires a different authenticated project writer for review. Explain this before planning.
- awaiting_approval means the owner must approve the exact version on the DevAgent page in DevMemory. Never approve via tool or browser automation. Resume with status after approval.
- claim a ready task by ID. Read tasks[ID].lease and until (Unix seconds). renew with {"lease":"..."} before expiry. On expiry stop work and recheck assignment. Never use a prior lease after reassignment.
- submit a claimed task with {"lease":"...","evidence":{"revision":"<64 hex digest>","files":["app/a.py"],"command":"pytest","outcome":"passed","results":["AC1 verified by test_a"]}}. One result per criterion in order. Include all changed paths. Report failures with fail and lease, include cause in summary. Repair only after reclaim.
- review submitted work with {"revision":"...","decision":"accept"} or reject and a concrete explanation. Use a different reviewer when required. Label same-account review accurately. On rejection fix and resubmit. Do not retry blocked runs automatically.
- advance at verify uses the evidence object directly with one result per criterion across tasks in plan order. A failed integration check uses fail with the offending task ID. For standalone verify, report failed checks and stop without advancing.
- advance at report includes {"revision":"..."} if proof exists. Recheck the snapshot. If it changed use fail to return to verification.
- pause, cancel (stop), resume (paused only) are owner actions. Stop local workers as well. Before resuming any run recheck project, base, diff, lease and decisions. Never replay uncertain side effects. Implement resumes an executable approved plan. For a completed plan-only run, carry its spec into a new dev run and revalidate.

For multi-task plans include fingerprints from devagent.py snapshot/check in every evidence object, including final integration. Keep all per-path digests unchanged. The last reviewed writer of a path supplies its expected digest. Check the merged files against the original base. For task-local checks use an isolated clean baseline with prerequisites already present, and report only that task's delta. If integrated content differs, fail the relevant task and re-review downstream work. Use workflow.py only when explicitly configured for the same endpoint, never forward secrets from another process.
