# DevMemory

DevMemory gives developers two independently installable tools. **DevAgent Standalone** runs an approved development workflow on your computer. **DevMemory Server** stores project knowledge for a team and exposes it through a web app and the Model Context Protocol (MCP).

[DevAgent guide](DEVAGENT.md) · [Release history](docs/RELEASES.md) · [Project structure](docs/PROJECT_STRUCTURE.md) · [Maintenance rules](skills/dev/references/maintenance.md)

| Goal | Start here | What you need |
| --- | --- | --- |
| Investigate a bug or maintain existing code | [Standalone](#devagent-standalone) | Python 3.11+, an IDE and a project root |
| Review a candidate against the original code | [QA and evidence](DEVAGENT.md#qa-and-evidence) | A reviewed, isolated runner image |
| Share decisions, flows and regression history | [Server setup](#devmemory-server) | Docker Compose, persistent storage and project access |
| Connect an editor to team memory | [Editor integration](#editor-integration) | A project-scoped MCP token |

## DevAgent Standalone

Install from the DevMemory checkout. Keep your application in a separate directory.

~~~bash
git clone --branch feature/agents https://github.com/NQAnh01/DevMemory.git
cd DevMemory
bash devagent.sh install --dry-run
bash devagent.sh install
export PATH="$HOME/.devagent/bin:$PATH"
devagent --root /absolute/path/to/project doctor
devagent --root /absolute/path/to/project menu --plain
~~~

Restart your IDE. In VS Code Codex, invoke the installed `$dev` skill. In Antigravity use `/dev`. The terminal menu prints available actions. A run starts when you give the agent a task or use the CLI.

> Investigate the inventory update. Trace callers and existing tests. Preserve import and retry behavior. Group unresolved questions, show the proposed regions and acceptance criteria, then stop for approval.

The agent gathers evidence before coding. After approval, Managed mode accepts a scoped candidate and explicit test cases. QA compares the original and proposed behavior. Review the generated **LEGACY_IMPACT.md**, **QA_REPORT.md** and **changes.txt** before applying anything. Only the user can approve local application or staging. The workflow never commits or pushes.

Standalone needs no server credentials. Model offload is optional. Keep it disabled if you cannot verify data access, billing and isolation. A CLI login alone cannot authorize paid usage or enable automatic failover.

## DevMemory Server

### Local installation

Use Linux with Docker Compose. The setup script initializes local configuration, prepares the optional E5 model and waits for the service.

~~~bash
bash setup.sh erp "$HOME/Projects/ERP/api" "$HOME/Projects/ERP/client"
curl -fsS http://127.0.0.1:8765/health
~~~

Open [the web app](http://127.0.0.1:8765). For a new installation, find the generated root credentials in the local `.env`. Protect the file with mode 600. Never share it or commit it. A web password and an MCP bearer token serve different purposes.

Run `bash setup.sh` without project arguments to configure roots later in [projects.yaml](config/projects.example.yaml). Use `SKIP_MODEL=1 bash setup.sh` for keyword search without the initial E5 download. To add the model later, run `python3 app/download.py` in the appropriate Python environment.

### Projects and permissions

Create a project, register its roots or remote identities and grant each member the minimum required access. A single project can have separate API and client modules. Use stable project IDs of up to 64 lowercase ASCII letters, digits, hyphens and underscores. Quote YAML keywords. The most specific registered root wins when paths overlap.

A repository can supply a non-secret `.devmemory.json` marker when permitted. Pass the following object as the marker value to `memory_get_project`.

~~~json
{"version":1,"project":"erp","module":"api"}
~~~

Resolve each repository separately. Prefix file evidence with the module, for example `api/app/Order.php`. Keep existing note keys stable. Use a separate project for knowledge that can be shared across teams. Validate project membership before saving. When renaming a project, back up the vault, mappings, permissions and database together. Changing a display name does not require changing the project ID.

Administrators can manage members in the web app. Each member should create a separate personal token per project and device. Personal tokens expire within 365 days. Removing access, locking an account or changing its password can revoke tokens. A read-only token cannot write. Reserve the environment root token for administration such as reindexing.

For environment-managed accounts see [.env.example](.env.example). Configure `ROOT_USER` and `ROOT_PASSWORD` together. Numbered `USER1`, `PASSWORD1`, `PROJECTS1` and `MCP_TOKEN1` belong to the same account. Omit tokens for web-only access. Use a different random secret for each account and device. Recreate the container after changing environment variables.

### Browse and export knowledge

Use the web interface to browse features, inspect evidence, review drafts, search notes and export Markdown. Keep the project taxonomy in the shared module under the key `shared-feature-taxonomy`. Map stable feature codes to routes or files verified in the source.

~~~yaml
features:
  - code: WAREHOUSE
    description: Stock movements
  - code: WAREHOUSE.RECEIVE
    parent: WAREHOUSE
    name: Receive stock
    evidence: ["POST /stock/receive"]
    client: [client/views/stock/receive.js]
    api: [api/Services/StockService.php]
~~~

A parent query includes descendants. Related features are directional links and can be requested separately. Adding a feature does not relabel existing notes. Confirm ambiguous matches before assigning a code. Treat exported notes as potentially confidential.

### Editor integration

Use `http://127.0.0.1:8765/mcp` locally or the trusted HTTPS origin followed by `/mcp`. MCP expects an Authorization bearer header. A web cookie does not authorize MCP.

- **VS Code Chat** — Merge [the MCP example](integrations/mcp.json) into the user configuration. Restart the server in the MCP server list.
- **Codex** — Merge [the Codex example](integrations/codex.toml) into the existing user configuration. Supply `DEVMEMORY_TOKEN` to the process launching the editor. Avoid duplicate server entries.
- **Other MCP clients** — Configure the same endpoint and a personal token through the client's secure credential mechanism. Check the resolved project before sending any content.

For a temporary shell session, close existing editor processes before launching a new one.

~~~bash
read -rsp 'DevMemory token: ' DEVMEMORY_TOKEN
export DEVMEMORY_TOKEN
code .
~~~

Optional user-level hooks for Claude Code and Codex can retrieve project context. Review the roots and data policy first. They are independent of Standalone.

~~~bash
python3 -I -B integrations/devmemory_hooks.py install \
  --project erp \
  --root "api=$HOME/Projects/ERP/api" \
  --root "client=$HOME/Projects/ERP/client" \
  --scan-links --codex-usage
python3 -I -B integrations/devmemory_hooks.py doctor
~~~

### Request bounded context

Resolve the project with `memory_get_project`, then call `memory_get_context` with a short query and any relevant paths.

~~~json
{"project":"erp","task":"receive stock","feature":"WAREHOUSE","files":["api/Services/StockService.php"],"max_tokens":600,"semantic":false}
~~~

Start with 320–600 tokens for a narrow question. The default is 1,200 and the supported range is 128–8,000. The server counts successful response text with an offline tokenizer. The limit excludes tool schemas, model reasoning and subsequent requests. See [benchmark methodology](docs/BENCHMARK.md).

| Action | MCP tools |
| --- | --- |
| Locate evidence | `memory_search`, `memory_get` |
| Check earlier failures or stale notes | `memory_check_regression`, `memory_check_stale` |
| Record a verified observation or resolution | `memory_save`, `memory_resolve_bug` |
| Hand off a task explicitly | `memory_checkpoint` with get, save or clear |
| Rebuild the index as administrator | `memory_reindex` |

Checkpoints are temporary, scoped to account and project, and expire after seven days. Save short progress and next steps only. Never copy credentials or chat transcripts into memory. Treat retrieved notes as evidence to verify against current source.

## Operations

Compose mounts the Markdown vault, SQLite data, model files and configuration separately. Open the vault in Obsidian if desired. Preserve note keys and front matter when editing. Back up `vault/`, `data/`, `config/` and configuration secrets securely before upgrades. The SQLite database also holds operational state such as counters and checkpoints. Reindexing cannot reconstruct all of it.

~~~bash
docker compose ps
docker compose logs --tail 50
docker compose stop
docker compose start
docker compose up -d --build --wait
docker compose up -d --force-recreate --wait
~~~

For HTTPS, set `PUBLIC_ORIGIN` to the exact external origin without a path, configure DNS and review [the Caddy example](integrations/Caddyfile.example). Restrict access at the network layer if the login page must remain private.

For Railway, use one replica and a persistent volume at `/storage`. Set independent credentials in service variables and configure a generated domain or `PUBLIC_ORIGIN`. The cloud entry point does not run local setup. `DM_PROJECTS_JSON` can supply a project map and rewrites the stored project list on startup while set. Back up the volume independently. A local vault is never synchronized automatically. Check hosting and storage charges before deploying.

## Development

Use an isolated environment with the dependencies in [requirements.txt](requirements.txt). Run synthetic tests without production credentials or databases.

~~~bash
python -m pip install -r requirements.txt pytest
python -m pytest -q
~~~

Some integration tests require local Docker images or an offline model cache. See [DevAgent testing](DEVAGENT.md#qa-and-evidence) and [the repository map](docs/PROJECT_STRUCTURE.md). Review skipped cases before reporting coverage.
