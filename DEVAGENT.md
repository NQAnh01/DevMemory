# DevAgent Standalone 3.10.5

DevAgent coordinates an IDE session, scoped proposals, isolated tests and manual review. The default Managed workflow keeps project edits separate from approval. Native mode lets the IDE write locally under a user-approved scope, with weaker enforcement. Neither requires a DevMemory server.

[Release history](docs/RELEASES.md) · [Source map](docs/PROJECT_STRUCTURE.md) · [CLI protocol](skills/dev/references/standalone.md) · [Synthetic plan and cases](skills/dev/references/isolation.md)

## Install or upgrade

Use Python 3.11 or newer on Linux or macOS with venv or uv. Stop older workers before upgrading. Preserve the entire user state and any private evidence. From the DevMemory checkout run the preview, check the managed destinations, then install.

~~~bash
bash devagent.sh install --dry-run
bash devagent.sh install
export PATH="$HOME/.devagent/bin:$PATH"
devagent --help
~~~

The installation is per user. The underlying installer is `python3.12 scripts/ai_hub.py install --agent standalone`. The wrapper does not pull source. Update the DevMemory checkout separately and review incoming changes before reinstalling. Restart VS Code or Antigravity. Claude Code picks up new skills in an open session; run `/reload-skills` or open a new session if `/dev` is missing. If a local workflow has been customized, inspect conflicts and backups rather than replacing it blindly.

Run the following from the application root. Alternatively put `--root /absolute/path` before the subcommand. Keep the root stable across turns.

~~~bash
devagent doctor
devagent menu --plain
devagent tasks
devagent continue
devagent budget
~~~

Use `$dev` in Codex, `/dev` in Antigravity or `/dev` in Claude Code (CLI or VS Code extension, from `~/.claude/skills`). The other installed entries cover planning, review, status and settings. In Claude Code, run `devagent approve`, `review` and the other confirming commands in your own terminal, because the Bash tool has no terminal to confirm in. The CLI owns run state. A chat summary or a Markdown note cannot grant approval. Only use a new run for a new task. For a previously approved task, inspect its version and next action first.

## Three phases

### 1. Discover and approve

~~~bash
devagent start guided "Fix duplicate inventory reservation"
devagent impact app/Order.php
devagent brief RUN --find reserve --profile balanced
devagent brief RUN --path app/Order.php --line 42 --profile deep
devagent gate-check RUN
devagent plan-check RUN --file /private/plan.json
devagent qa-check RUN
~~~

Replace uppercase placeholders with values from the CLI. The agent reads requirements, rules, relevant code, tests, contracts and side effects. Establish the existing behavior, even when it seems wrong. Locate real callers and reusable functions before suggesting new code. Use eco for narrow lookups and expand when evidence is missing. Static links can miss dynamic routes, jobs and dispatch through a container.

**Gate 1** records source facts, questions and decisions. Resolve facts locally. Group all ready questions and recommend an option for each. Dependent questions must be resolved during discovery. Submit context even if no questions remain.

**Gate 2** binds intent, non-goals, contracts, scope, dependencies, characterization tests, runner inputs and exception reasons to one package. Inspect PHASE.md and TASKS.md. Diagnostics never grant approval. The user runs `devagent approve RUN VERSION` and confirms the package at the terminal. Quick mode uses the same gates.

The agent sends versioned JSON through stdin or `devagent submit RUN --file /private/request.json`. External JSON must be outside the checkout, free of links and no larger than 16 MiB. A claim example follows. Use the live version.

~~~json
{"version":5,"action":"claim","summary":"Implement the approved reservation fix","task":"A","data":{}}
~~~

### 2. Implement within scope

Claim a ready task, retain its lease privately and supply edits, a map from approved path to the first line of each approved region to its replacement text, together with the exact cases. The CLI rebuilds the complete text and checks it. Complete texts under files are still accepted. Use one-based baseline line ranges. A new file uses [1,0]. Shared file edits must preserve earlier approved changes and follow explicit dependencies. Deletion, renaming, mode changes and automatic formatting are outside this workflow.

Use `devagent --compact submit RUN --auto-qa --file /private/candidate.json` to run QA once the final candidate is locked. Inspect QC_TEST_PLAN.md, changes.txt and LEGACY_IMPACT.md. Submission does not mean tests passed. If a new conflict requires a behavior change, stop the affected task and reopen only the affected decision with evidence. Keep unrelated defects separate.

### 3. Verify and review

If QA has not run, use `devagent qa RUN VERSION`. Read QA_REPORT.md, LEGACY_IMPACT.md, stdout.log and any visual artifacts. Inspect BLOCKED and FAIL cases. Never weaken assertions or edit code in QA. After a failed run, the user may authorize `devagent repair RUN VERSION TASK`. Run the full suite again on the repaired candidate.

Review with `devagent review RUN VERSION TASK accept` or `reject`. The terminal requires the QA receipt. Session review also requires an assessment bound to the candidate and receipt. Independent identity requirements block when suitable authentication is unavailable. Local confirmation alone cannot establish independent identity.

### Maintenance safety

Use option 7 in `devagent menu` or run `devagent inspect` to check open tasks. Use `devagent inspect --run ID` for one task. The panel groups controls by runtime gate, approval and review. Recorded signals are historical observations. A matching plan does not prove current QA or compliance. Native mode only observes edits. The standalone `devagent skills` command checks expected files against the local installation manifest. IDE loading requires separate verification.

Use `devagent rules R31` for one control or `devagent rules` for the complete R01–R36 registry. Keep the full list out of routine prompts. Read RULE_AUDIT.md beside the phase reports. It records the policy fingerprint, approved task-to-AC mapping, change metrics and available invariant results. A rule with no recorded signal still requires review. Native reports describe observed changes only.

Managed approvals bind the rule version and fingerprint. After upgrading, check `devagent doctor --run RUN` before resuming. A legacy plan needs new gates. With the original baseline intact and workers released, submit the following body from a private file using `devagent submit RUN --file FILE` with the actual current version. The user confirms at the terminal.

~~~json
{"version":7,"action":"reopen","summary":"Revalidate under current rules","data":{"upgrade_rules":"3.10.5"}}
~~~

This preserves previous report versions, context and decisions. It clears current permissions, proposals and approvals. Revalidate context and submit a new plan. Do not invent a business conflict to upgrade. Resolve baseline drift separately. Closed runs remain historical.

For a source with multiple external production callers, add an `alternatives` map keyed by approved file. Describe an isolated alternative, the tradeoffs and why the chosen change preserves other callers in at least 24 characters. Keep regression invariants for each affected caller. For existing files, split unrelated hunks into approved regions. A multi-line change within a region requires its exact replacement. Never split work to conceal an unrelated behavior change.

Use the nearest PHP method where recognizable, then the file, scoped module and project sample to assess data access style. Inventory same-name helpers before adding functions. The scanner cannot decide whether two functions implement equivalent business logic. If reuse risks breaking existing callers, ask for an isolated implementation in Phase 1. Inspect implicit migration fields such as id, created_at and updated_at in the same single header.


Use the [maintenance checklist](skills/dev/references/maintenance.md) for existing projects. Match the nearest comparable implementation, including Eloquent, Query Builder or SQL. Reuse compatible helpers. If changing a shared helper would affect unrelated callers, propose a separate implementation for the approved flow. A new project needs no existing precedent.

By default, add no comments or docblocks. If a complex function needs one, request permission during discovery. A new Laravel migration is the exception. Put one English block immediately above its class, or above the anonymous class return, explaining each field once. Existing migrations remain immutable. The checker recognizes common Laravel field declarations and an English-like header. Reviewers must verify the actual meanings and language.

An optional `maintenance` object belongs in the Phase 1 plan or Native scope. A change to this object requires a fresh approval. Example fragment for an intentional contract change with a separately approved comment:

~~~json
{
  "maintenance": {
    "app/Order.php": {
      "signature": "The approved API now takes an explicit warehouse ID.",
      "comments": "Document the approved cross-warehouse retry invariant."
    }
  }
}
~~~

For every grant except comments, pin the exact text of each affected region using the task's existing replacements map. For example, use `{"app/Order.php":{"12":"public function load($warehouseId)\n"}}` as the replacements value for a one-line region starting at line 12. Preserve the original line endings. For a new file pin the full text at key "1". Native scopes use the same map at the top level. The map and the task's AC IDs are part of Gate 2.

Each grant covers one category in one approved file, within the existing region limits. Reasons must contain 12–500 characters. Never add exceptions automatically to clear a failing check. Permission does not override region checks, exact replacements, baseline hashes or protected tests.

| Category | What to verify |
| --- | --- |
| comments, imports, dependencies | New code comments, changed imports and recognized dependency manifests or locks |
| signature, contract | Caller compatibility, argument defaults, return types, routes, response shape, messages and status |
| effects, database | Mail, logs, notifications, job order, duplicate execution, locking, transactions and schema |
| ui, values, fallback | UI behavior and copy, absent values, false, zero, empty data and error handling |
| naming, reuse, structure | Naming differences, possible duplicate helpers and structural changes |
| architecture, access | Additional abstraction layers and changes in the local data-access pattern |

The runtime compares scoped text, detects selected syntax patterns and records hunk ranges. Existing code has stricter checks than new files. Legacy Impact Report lists observed signals, permission categories, baseline references when available and regression evidence. Its ranges are old start, old count, new start and new count. Static matches may be incomplete or conservative. Review dynamic callers, side effects, SQL semantics, permissions and visual changes manually. An empty signal list is not proof of equivalence.

### Local work and recovery

~~~bash
devagent status RUN
devagent --compact status RUN
devagent history RUN
devagent dashboard RUN
devagent doctor --run RUN
devagent local status
devagent local diff
devagent local staged
devagent local history
~~~

After successful review, the user can explicitly request `devagent local apply RUN VERSION` and separately `devagent local stage RUN VERSION`. Preserve pre-existing changes and the index. After an interrupted write, inspect files and index before `devagent local reconcile-write RUN VERSION`. Acknowledgment does not restore files. Automation must never commit, push, publish, merge, change branches or run arbitrary model-proposed commands.

A paused run requires an explicit resume. Use `continue` to inspect, not resume. Use `release` only after checking ownership. Reconcile interrupted QA before another attempt. Historical protocols can be read without granting new execution rights.

## Native and paired projects

For two roots, recover notes from a private file. Review both projects separately. A shared intent does not merge their state or approve integration tests.

~~~bash
devagent --root /work/web recover "Review order flow" /private/context.md --peer /work/api
devagent --root /work/web pair WEB_ID
devagent --root /work/api gate-check API_ID
devagent --root /work/web link WEB_ID VERSION /work/api API_ID PEER_VERSION
~~~

For paired plans, use the same contract on both sides. JSON object key order is irrelevant. Duplicate keys, empty objects and malformed JSON containers are rejected. Each common AC must match given, when, then and coverage. Keep unrelated local criteria under separate IDs. A shared decision ID must have the same topic, question and answer.

For a PHPUnit and Vue pair observing one outcome in different ways, include an identical shared_business object in both plans. Each shared AC entry contains the common given, when, then and coverage plus phpunit and vue fields. Each field contains the exact corresponding technical AC including its coverage. Both plans must bind their test cases to the shared ID. Both observations and their mapping are frozen before approval. A successful pair check still reports integration as NOT RUN. This release has no cross-application runner.

Use link only for eligible existing runs that are not already paired. Both roots need current approval before implementation. If a root changes, inspect drift and use the appropriate refresh or reopen workflow. Never resume from a stale package.

Native requires a deliberate user choice and approved scope. A minimal external scope file can look like this.

~~~json
{"intent":"Fix the calculation","preserve":"Keep the existing label","regions":{"Panel.vue":[12,12]},"cases":{"TC-1":"Total is 5"}}
~~~

~~~bash
devagent native RUN VERSION --file /private/scope.json
devagent native-check RUN
devagent native-check RUN --file /private/evidence.json
devagent native-close RUN NEW_VERSION --file /private/evidence.json
~~~

Paired actions also require the peer version and appropriate peer input. Native checks compare the current files against stored originals after editing. They cannot prevent the IDE from writing. Supplied external evidence remains unverified. Native close cannot create a Managed approval or QA pass. A return to Managed requires a reconciled baseline and fresh decisions where needed.

## QA and evidence

`doctor` reports the manifest, profile and materialization limits. A large source tree can be hashed without copying it into each sandbox. Inspect skipped paths and reviewed generated-directory exclusions. Do not hide relevant public assets, migrations, seeds or documentation to bypass limits. Keep secrets and logs out of runner inputs. A suite payload is limited to 20,000 files and 64 MiB.

Use reviewed, immutable local Docker image IDs. The offline examples in [standalone/qa-images](standalone/qa-images) depend on specific Linux packages. Inspect each builder before use. The PHP builder takes an extracted PHP 7.4 usr tree and a reviewed vendor directory. The Vue builder takes offline node_modules. Use synthetic fixtures only. Never connect QA to an existing application database or service.

~~~bash
export DEVAGENT_QA_IMAGE=$(bash standalone/qa-images/image.sh)
export DEVAGENT_UI_IMAGE=$(bash standalone/qa-images/ui-image.sh)
export DEVAGENT_PHP_IMAGE=$(bash standalone/qa-images/php-image.sh /offline/php/usr /offline/app/vendor)
export DEVAGENT_VUE_IMAGE=$(bash standalone/qa-images/ui-image.sh /offline/vue/node_modules)
python -m pytest -q
~~~

The examples cover synthetic Python, static HTML, selected PHPUnit methods and isolated Vue components with Playwright. They do not supply a full application stack. For business suites, specify each suite's image, inputs, tests and atomic cases. Existing tests are read-only. Declare new PHPUnit files in new_tests. Baseline regression cases must predate the candidate. UI evidence needs both viewports. A successful component check alone cannot prove API integration.

Use one atomic AC per suite case. Match given, when and then to the exact input, action and expected output. For PHPUnit set given to the approved file::method and then to PASS. Set when to the exact direct assertion statements, one per line. The runner checks method text and the executed assertion count. Only normal and regression observations are supported by this adapter. Reject unrelated smoke checks during discovery. A matching observation alone does not establish business relevance. Concurrency stays blocked until an adapter can attest competing actors. The reserve adapter supports sequential retry with a repeated order.

QA exit codes are 2 for failure and 3 for blocked, missing or partial execution. Native scope violations return 5. Diagnostic blockers retain exit 2. Always inspect the JSON. A successful submit alone grants no QA verdict.

Old execution approvals require a new Phase 1 package. Keep the decision history. Older Native sessions without an integrity baseline require manual reconciliation before starting a fresh session. Native compares metadata of hidden entries and ordinary files under .github without collecting hidden contents. Excluded private/runtime trees and nested contents of other hidden directories are outside this check.

After a confirmed worker exit with a rejected proposal, inspect dispatch-status. Only retry the same lease with explicit confirmation using devagent dispatch-resume RUN JOB --retry-rejected. Uncertain attempts still require reconciliation.

Runner images must emit the expected result schema and evidence for each case. A missing case, skipped assertion, stale receipt, empty successful exit or unverified required audit cannot justify completion. Audit fields cover code, API, security, SAST and offload. Inspect actual cleanup scope before claiming zero leftovers.

### Project intelligence and failure learning

The first brief or memory read builds a local, project-scoped SQLite index. Subsequent reads reparse changed source files and resolve links again across the current file set. Entries store symbol names, import paths and route fingerprints. They do not contain source bodies. Snapshots still hash the project. Gate validation reads live sources independently of this cache. Dynamic references, generated code and conventions outside supported patterns require manual inspection.

Use brief RUN --find SYMBOL to retrieve a relevant neighborhood and up to three historical features during discovery. Adjacent matches share one excerpt. The hits array preserves their line numbers. Eco, balanced and deep target 900, 1800 and 4200 JSON tokens in discovery. Execution targets three quarters and verification two thirds of those amounts. Warnings and decision state can exceed the target. Repeat with --full for the complete page, then --page N to inspect later matches. Reuse --since CURSOR only while retaining the earlier response. A cursor never carries approval.

If an unrelated file changes, `reuse_from_since` lists identical fields to retain from the previous page. Apply the new drift warning and recheck the baseline before continuing. Drop the cursor when switching conversations or losing the prior result. The local receipt table keeps up to 128 fingerprints per project. Use `--full` without a cursor for a fresh page.

For partial updates, replace each `{"reuse_excerpt":N}` with the zero-based excerpt from the previous reconstructed page. Keep warnings and decisions from the current response. Request a fresh page when the prior page is unavailable. Receipts store fingerprints only. No cursor grants permission to edit. Reuse never crosses a project or run.

~~~bash
devagent project-map
devagent project-map --path app/Models/Order.php
devagent brief RUN --find reserve --target 900
devagent brief RUN --find reserve --target 900 --since CURSOR
devagent tokens RUN
~~~

The project map reports index reuse, changed entries, module counts and local signals. Every invocation still verifies the manifest. The optional target of 300–4200 tokens can lower the phase budget. Mandatory context and warnings can exceed it. The token report compares compact brief JSON with the same response without a cursor using the local cl100k tokenizer. It excludes reasoning, tool overhead and provider billing.

Static impact follows nested literal prefix groups, request objects, Vue component names, grouped PHP imports, controller strings, conventional resource routes, template URL parameters, fetch calls and external Vue scripts under common aliases. Confirm route prefixes, middleware, resource exceptions and dynamic bindings with source evidence. A possible match can still be unresolved. The scanner handles a subset of PHP and Vue syntax. Dynamic dispatch, aliases, conditional routes and SQL assembled at runtime require manual tracing. Verify candidate callers against the actual code.

Memory checks approved evidence and flags stale dependencies. Facts are historical hints. A previous run's decisions do not become decisions on the current run. The same run retains its own decision state. Recheck changed source and resolve conflicts before approval.

After a failed case passes on a different approved candidate in the same package, memory can show its case ID and evidence hash. The CLI never infers a root cause. An optional user annotation can be added locally after review.

~~~bash
devagent memory --learn RUN --case TC-1 --cause "Duplicate delivery after timeout" --prevent "Replay the same idempotency key"
~~~

Use short technical descriptions without customer data, secrets, code or logs. Annotations expire from suggestions after 90 days. Failed full retests remain warnings. Partial runs never clear them. Review original evidence before acting on historical suggestions.

### Replay and memory

~~~bash
devagent memory --feature inventory
devagent memory --path app/Order.php
devagent test RUN
devagent test RUN --original
devagent test RUN --failed
devagent test --affected --path app/Order.php
devagent test --all
devagent test history
devagent today
~~~

Use registered Managed runs for replay. Check the original and current baseline before interpreting a result. Partial reruns cannot clear a full failure. Project memory supplies leads only. Verify earlier findings in the current code. Usage counts for CLI JSON do not include the entire IDE conversation.

### Project rule sets

Shared rules R01–R36 live in the CLI and apply to every project, except R24 and R25 (Eloquent and SQL access), which a project enables. Rules for particular projects live in `rules/projects/NAME.yaml`. One rule set can serve many projects, and a project can use several.

~~~bash
devagent ruleset use ttd        # inside each TTD project folder
devagent ruleset list
devagent ruleset show --path app/Http/Requests/OrderRequest.php
devagent ruleset unuse ttd      # asks for confirmation in a terminal
~~~

You can also list folder names or absolute paths under `projects` in the file. After editing a file run `bash devagent.sh install`. Attachments made with `use` stay in `~/.devagent/data/rulesets.json` and survive installation. The tab Rules in `devagent ui` shows the same information.

A rule with `forbid`, or with `match` and `must`, is a regular expression checked against changed lines, so it costs no tokens and never reports old code. It sees text, not meaning: a wrapped component or a bound variable can escape it. A rule without a pattern is guidance that the agent reads only for files that match `paths`. An approved exception goes into `maintenance` under the rule ID. The rules that applied during planning are pinned in the plan.

### Token reports

~~~bash
devagent report
devagent report RUN
devagent report --days 7 --json
~~~

The report reads the usage counters that Codex and Claude Code already write on this computer and assigns each chat turn to the task whose run ID appears in it. It separates new input, cached input and output per phase, and shows the Codex quota percentages before and after a task. Quota is account-wide, so other work done at the same time is included. Turns in the same project without a run ID are listed separately, which lets you compare `/dev` with working directly.

Only counters, times, folders and IDs are kept in `~/.devagent/data/metering.db`. Prompts, code and messages are never stored. TOKENS.md beside the task reports is refreshed after build, automatic QA, qa, review and local apply. Run `devagent report RUN` once more after the last chat reply, because the IDE writes the final counters after the command ends. Antigravity is not measured. The same figures are in `devagent ui`, tab Token.

## Model Hub and CLI workers

Inspect `devagent settings`, `devagent hub config`, `devagent budget`, `devagent connections` and `devagent quota`. Run `devagent ui` for a local page with the next step of each task, a command lookup and provider setup. It only displays commands and never approves anything. A zero daily budget blocks every remote API, including free models, and allows only 127.0.0.1. Keep its private URL local. Analysis, planning, testing and review retain fixed roles. Hybrid and optional Jev apply to coding roles only. CLI dispatch uses its own approved routes. It does not call Jev.

Use `devagent connect codex`, `devagent connect antigravity` or `devagent connect opencode` for official CLI status. Only the user should supply --login. Login may contact the provider. Host credentials are not passed into worker containers. UNKNOWN quota is not free usage. The zero daily API policy blocks external inference even on a model labeled free. Do not use a local proxy that incurs charges.

### Delegate coding to a cheaper model

The lead model plans, an assigned model drafts code, the human approves the exact code and the CLI submits it. Set up a model with `devagent ui`, tab Provider. The agent writes a plan file with offload and dispatch, without replacements.

~~~bash
devagent draft RUN --file /tmp/devagent-RUN.json
devagent approve RUN VERSION
devagent build RUN
~~~

`draft` shows the exact prompt and destinations and asks for confirmation. It sends the approved regions with 60 lines around them, tries each assigned model at most twice, applies the region and maintenance checks to every answer and submits the plan. `build` makes no model call. It works for any plan that pins replacements for every region. Only models marked free are eligible. A remote model also needs a daily budget above zero.

A provider can be an OpenAI compatible API or an official CLI that you signed in to: `cli:codex`, `cli:opencode` or `cli:antigravity`. The CLI runs on this computer in an empty folder with tools denied, or read-only for Codex. This is weaker isolation than the container dispatch below.

### Isolated dispatch prerequisites

Enable Hybrid with daily set to zero. Use only explicitly permitted accounts with provider-enforced zero overage. No login, label or local ledger proves a bill. This repository does not provision gateways, credential brokers, account evidence collectors or production worker images. Unsupported accounts must remain disabled.

The administrator supplies /etc/devagent/workers.json. The file and parent directories must be root-owned, without symlinks or group/other write access. This example uses nonfunctional placeholders.

~~~json
{"profiles":{"c1":{"client":"codex","project":"<project-id>","model":"<model>","pool":"account-one","image":"sha256:<64-hex>","network":"<64-hex>","expires":0,"enforcement":"provider-hard-zero-no-overage"}}}
~~~

- Project ID is the SHA-256 of the absolute root as shown in the doctor profile path. Expires is a Unix timestamp with more than 180 seconds remaining. Use one pool for all profiles sharing quota across roots.
- Pin a reviewed image with label devagent.worker matching codex, antigravity or opencode and the appropriate executable under /usr/local/bin (codex, agy or opencode). No credentials, image volumes or health checks. The container has no checkout mount and receives a sanitized prompt over stdin.
- Pin an internal Docker bridge labeled devagent.pool. The trusted gateway must restrict traffic to the approved account, model and destinations and block tools, telemetry and paid overages. Do not expose unrelated services on this network.
- For Antigravity require independently refreshed /etc/devagent/overage/POOL.json. Its pool, image, network and client must match. The checked timestamp must be less than five minutes old and useG1Credits must be boolean false. Never fabricate evidence. OpenCode requires an authorized provider/model and a zero-cost completion. Do not repurpose chat-only access as an API.

### Dispatch and recovery

Phase 1 requires manual share permission, offload enabled, task-to-coding-role dispatch entries and an applicable offload audit. After approval and claim, prepare a private 0600 request outside the repository with brief, lease and cases. Include only authorized source needed to produce the replacement. Keep the lease out of the brief. Supply routes inline or in a separate file.

~~~json
{"backend.easy":["o1","c1","a1"],"backend.hard":["c1","a1"],"frontend.easy":["a1","o1"],"frontend.hard":["c1","a1"]}
~~~

~~~bash
devagent routes
devagent dispatch RUN VERSION TASK --file /private/request.json --routes-file /private/routes.json --auto-qa
devagent dispatch-status RUN
devagent dispatch-resume RUN JOB
~~~

The user confirms the exact prompt and destinations. Paired roots use hard routes. Up to two independent CLI workers can share one state directory. Use separate terminals and leases. Claim tasks in version order. Guided allows one task per run. Overlapping files, dependencies and shared quota pools constrain admission. Separate machines or HOME directories do not share locks.

Declare logical dependencies in each Phase 1 plan task, for example `"resources":{"orders:stock":"write","orders:rates":"read"}`. Use matching lowercase keys across projects under the same state directory. Shared reads can overlap. A writer requires explicit `needs` on conflicting earlier tasks in the same plan. Concurrent dispatch across runs waits on a shared resource until the active worker exits. These reservations cover declared worker activity only. Existing tasks without declarations keep the previous file and pool checks.

New plans infer conservative write reservations from literal table and queue names in touched PHP sources, their static dependencies and authorized replacements. Declare additional dynamic resources explicitly. Split oversized plans. Order linked tasks with `needs` before approval. Managed briefs suggest at most two eligible tasks, or one in guided mode. A suggestion still requires a fresh claim. QA releases the shared SQLite writer during execution and retains a per-run lock. Interrupted attempts require reconciliation.

Use `devagent routes` to inspect local pool eligibility and any known retry time. Live quota is unknown. Add `--adaptive` to dispatch to prefer available pools and then rank the latest eight outcomes per pool and model within the last 128 local project attempts in 24 hours. The estimate uses (successful responses + 1) / (observations + 2). Recent matching submissions break ties before configured order. This heuristic cannot predict account balances. A WAITING_QUOTA capacity notice includes the earliest known retry time when available. Unknown reset times require inspection. Check dispatch-status for overdue active workers and recovery instructions. Never launch a replacement while the previous owner is uncertain. Submission does not certify QA. Configured order breaks ties and remains the default without the flag. Check the proposed order before confirming. Resuming keeps the confirmed order. Billing and policy checks still apply to every configured destination.

A supported quota or login error can move to the next pool only after the previous worker is gone, no partial result exists and the grant still matches. Generic HTTP errors, unknown output, changed scope or uncertain billing stop execution. A WAITING job requires manual resume when capacity returns. After personally verifying quota or login, use `devagent pool-reset POOL` only when necessary. There is no background daemon.

Inspect dispatch_events in history and the dashboard. ACTIVE means a process still owns the lock. RECONCILE_REQUIRED means the lock was lost during execution. Inspect the container nonce before manually running `devagent dispatch-reconcile RUN JOB`. UNCERTAIN receives no retry or QA credit. A PROPOSED checkpoint can recover an accepted receipt without a second submission. Check QA separately. Protect the plaintext request and response files under ~/.devagent/data.

## Optional server workflow

For team memory and the server-backed transport, see [server setup](README.md#devmemory-server) and [AI Hub](docs/AI-HUB.md). Use `python scripts/ai_hub.py status --agent codex` to check that separate integration. Never switch transports mid-run. Live benchmarks may consume account quota. Run only when explicitly authorized.
