# Standalone execution · apply all standalone.md rules

After both gates and the current manual approval, continue through QA without routine questions.
Stop on conflict, failed tests, missing evidence, permissions or changed scope.

## Phase 2

If the plan already pins replacements for every region, run D --compact build ID and skip steps 1 and 2.
It submits the approved text and runs QA without resending code.

1. Submit claim with the task ID. Keep the returned lease private. If interrupted check
   D --compact status ID first. The user may free a lost lease with D release ID VERSION TASK.
2. Submit with D --compact submit ID --auto-qa. Data holds lease, cases and edits. In edits, key each
   approved path, then the first line of each approved region, to the replacement text of that region:
       {"lease":"...","edits":{"app/A.php":{"120":"        $limit = 20;\n"}},"cases":[...]}
   Never resend a whole existing file. Regions you leave out stay unchanged. For a new file use key
   "1" with the full text. The CLI rebuilds the file and applies every scope check to it.
3. The project stays untouched. Inspect changes.txt and QC_TEST_PLAN.md. Submitted does not mean
   tested. Never alter expected outcomes or weaken tests. Note unrelated defects separately.

For authorized Managed offload only, check D budget and D routes. The human confirms
D dispatch ID VERSION TASK --file PRIVATE_JSON --routes-file ROUTES_JSON --auto-qa.
At most two disjoint tasks with separate leases and pools, one in guided. Claim sequentially,
dispatch at the latest version. Check D dispatch-status ID. Resume WAITING only with a valid grant
and capacity via D dispatch-resume ID JOB. Never retry uncertain work, duplicate a submit, reset
billing, supply consent or invoke a direct CLI.

## Phase 3

--auto-qa on the last submission runs QA, otherwise run D qa ID VERSION once. Do not rerun it.
From the returned reports directory read RULE_AUDIT.md, LEGACY_IMPACT.md and the case lines at the top of
QA_REPORT.md. Open stdout.log only for a case that did not pass. Check baseline_evidence, the
candidate and every case. A blocked case cannot pass.

Report each AC and TC in English with exact verdict, missing evidence, leftovers, audits, scope and
limitations. No agent edits. On failure stop and propose D repair ID VERSION TASK to the user.
After a new candidate run the whole suite.

On a valid result stop. The human inspects changes, regressions and artifacts and runs
D review ID VERSION TASK accept or reject for the entire candidate. Interrupted QA needs manual
D reconcile ID VERSION, interrupted local writes D local reconcile-write ID VERSION.
No publishing, installation, deployment or automatic application.
