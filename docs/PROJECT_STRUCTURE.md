# Project structure

Start with the entry point used by the person reporting the issue. The local workflow and server share some Python utilities but have different state, permissions and deployment paths.

## Standalone request path

1. [Antigravity](../standalone/dev.md), [VS Code Codex](../standalone/codex/dev/SKILL.md) and [Claude Code](../standalone/claude/dev/SKILL.md) load the [shared Standalone instructions](../skills/dev/references/standalone.md).
2. [The launcher](../standalone/devagent) starts the installed Python environment. [run.py](../standalone/run.py) resolves the project root and dispatches CLI commands.
3. [Factory](../standalone/hub/factory.py) validates discovery, approval, tasks, proposals and receipts using the shared [workflow engine](../app/workflow/engine.py). The local path does not require MCP.
4. Approved candidates use isolated QA. The user reviews evidence before any optional local apply or stage.

## Standalone source map

All paths in this table are relative to [standalone/hub](../standalone/hub).

| Files | Responsibility |
| --- | --- |
| intelligence.py | Project-scoped incremental symbol and route index, failure evidence and expiring lessons |
| navigation.py, brief.py | Menu, source graph, excerpts, active tasks and bounded context |
| snapshot.py, scope.py | Baseline manifest, materialization, file modes, line regions and cumulative replacements |
| maintenance.py | Scoped exception validation, static change signals and Legacy Impact Report |
| factory.py, lifecycle.py, recovery.py | Managed transition rules, manual approvals, Native checks, diagnosis, linked roots and resume |
| sandbox.py, suites.py | Container validation, runner evidence and multi-suite aggregation |
| regression.py | Local test replay, past evidence and project memory |
| local.py | Finite local Git reads, separately approved application and staging, interrupted-write journal |
| core.py, gateway.py, __init__.py | Model registry, role policy, API request checks, usage and proposal records |
| ruleset.py, rules/projects | Rule sets for particular projects and which projects use them |
| metering.py | Measured Codex and Claude Code token usage per task, quota before and after |
| delegate.py | Drafting by an assigned model before approval, local submission of approved text |
| connections.py, workers.py | Host CLI connection commands and separately controlled isolated CLI invocation |
| orchestrator.py, scheduler.py | Dispatch grants, pool cooldowns, two-worker admission, job locks, history and reconciliation |
| terminal.py, web.py, guide.py, index.html | Terminal settings, local UI with next steps, command lookup and Model Hub |
| exchange.py | Usage exchange and import helpers |

## Other repository paths

| Path | Purpose |
| --- | --- |
| [standalone](../standalone) | DevAgent Standalone bundle: CLI launcher, run.py, hub package, IDE skills and workflows for Codex, Claude Code and Antigravity |
| [standalone/qa-images](../standalone/qa-images) | Offline QA runner image builders and synthetic fixtures |
| [devagent.sh](../devagent.sh), [scripts](../scripts) | Standalone reinstall, shared installer, optional live diagnostic tools |
| [skills](../skills), [rules](../rules), [templates](../templates) | IDE guidance, reusable procedures and client templates. Edit source here rather than modifying installed copies |
| [app/main.py](../app/main.py), [app/workflow](../app/workflow) | Server web and MCP entry points, workflow API and shared engine |
| [app/store.py](../app/store.py), [app/context.py](../app/context.py), [app/features.py](../app/features.py) | Markdown notes, indexing, context selection and feature taxonomy |
| [app/auth.py](../app/auth.py), [app/team.py](../app/team.py), [app/safety.py](../app/safety.py) | Accounts, permissions and shared input checks |
| [app/embedding.py](../app/embedding.py), [app/tokens.py](../app/tokens.py) | Local embeddings and offline token accounting |
| [app/templates](../app/templates), [app/static](../app/static), [app/locales](../app/locales) | Server UI, assets and localization |
| [integrations](../integrations) | Server editor configuration, optional user hooks and proxy example |
| [config](../config), [compose.yaml](../compose.yaml), [Dockerfile](../Dockerfile) | Example project mappings and local server container setup |
| [railway.toml](../railway.toml), [app/cloud.py](../app/cloud.py) | Optional hosted server startup and storage configuration |
| [tests](../tests) | Test suites |
| [docs](.) | Release history, this map, the AI Hub guide and benchmark methodology |

## State boundaries

| Location | Contents |
| --- | --- |
| ~/.devagent/bin, runtime, venv, skills | User installation. Update from the source checkout |
| ~/.devagent/projects | Root-specific snapshot profiles |
| ~/.devagent/data | Workflow and hub databases, locks and sensitive worker checkpoints |
| ~/.devagent/reports | Versioned proposals, evidence, audit reports and Native originals |
| Application checkout | User-owned source and local work. Managed proposals remain external until separately applied |
| Server vault, data, config and models | Team memory, SQLite state, mappings and local embeddings. Hosted deployments use persistent storage |

Do not commit installed state, application data, credentials, worker prompts or reports from real projects. For failures, inspect the exact root, run version, dashboard and history before deciding whether to resume or reconcile.
