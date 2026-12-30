# Standalone execution · apply all standalone.md rules

After both gates and current manual approvals, when authorized for implementation through QA,
continue without asking routine questions. Use D --compact submit ID for small receipts,
retain the lease privately, write the agreed tests and use D --compact submit ID --auto-qa
for action submit. The last submission runs QA through the normal runner. Inspect current
state on interruption. Do not rerun QA if it already ran. Report results then stop for review.
Stop on conflict, failed tests, missing evidence, permissions or changed scope.

## Phase 2

Claim using action claim and task ID, retain the returned lease privately. If interrupted
inspect status first. Lost leases may be released by the user with D release ID VERSION TASK.
Preserve every byte outside approved regions. Keep unrelated defects as separate notes.
Submit action submit with task and data containing lease, files (complete replacement texts
by approved path) and cases. Proposal submission keeps the project untouched. Inspect QC_TEST_PLAN.md
and changes.txt. Do not claim test success. Never alter expected outcomes or weaken tests.

For authorized Managed CLI offload only, check D budget and D routes. The human confirms
D dispatch ID VERSION TASK --file PRIVATE_JSON --routes-file ROUTES_JSON --auto-qa.
At most two disjoint tasks with separate leases and pools, one in guided. Claim sequentially,
dispatch at latest version. Check D history ID and D dispatch-status ID. Resume WAITING only
with valid grant and available capacity via D dispatch-resume ID JOB. Never retry uncertain
work, duplicate submit, reset billing, supply consent or invoke a direct CLI. Human recovery only.

## Phase 3

Use the managed QA runner via --auto-qa or D qa ID VERSION once. Check baseline_evidence, the candidate and every case. A blocked case cannot pass. Interrupted local writes require human inspection and D local reconcile-write ID VERSION. No agent edits. Inspect RULE_AUDIT.md, LEGACY_IMPACT.md, QA_REPORT.md and stdout.log from the
returned reports directory. Report each AC and TC in English, exact verdict, missing
evidence, leftovers, audits, scope and limitations. On failure stop and propose D repair
ID VERSION TASK to the user. No auto-repair. After a new candidate run the whole suite.
On a valid result the human reviewer inspects every change, regression and artifact and runs
D review ID VERSION TASK accept or reject for the entire candidate. Never attest on their behalf.
Confirm review using the QA receipt. Interrupted QA requires manual D reconcile ID VERSION after checking containers.
No publishing, installation, deployment or automatic application.
