---
name: api-standard
description: Trace functions, API routes, and database tables across a Laravel API and Vue frontend to identify affected files. Use when the user asks where something is called, what a change affects, or which files need edits. Also use before changing a route, controller, service, model, or response payload.
---

# Trace API calls and assess the impact of a change

Read the code and report findings only. Use the results as input for `analyze-task`, `make-plan`, or `implement-task`.

## 1. Find a starting point

Run `scripts/trace.py` from this skill's directory. Supply one `--root` per repository because the API and UI may live in separate repositories.

```bash
python3 <skill-directory>/scripts/trace.py 'StockService::addStock' --root ../api --root ../client
```

| What to find | Search term |
|---|---|
| Callers of a PHP method | `StockService::addStock` |
| Screens that call an API | `/api/stock/{id}/cancel` |
| References to a table or column | `stock_items`, `expired_at` |
| Vue functions, route names, events, configuration keys | The name to look up |

Always include the class name for common method names such as `store` or `index`. If Python is unavailable, use `rg` with the same search term.

## 2. Follow the call chain

Each result identifies the enclosing function when available. Search for that function next and repeat until you reach an entry point.

```text
table → Model → Service → Controller → Route → Vue API call → screen
```

Entry points include screens, scheduled commands, jobs, webhooks, and external systems.

## 3. Verify the results

- For `definition` and `confirmed` matches, open the file to understand how the code works.
- For `likely` and `needs verification` matches, open the file to confirm the reference. Discard matches for the wrong class.
- Routes in `routes/` often use `prefix`, `group`, or `resource` to compose paths. Run `php artisan route:list` for the full paths when the environment supports it.

Name searches can miss indirect Laravel calls. Check these mechanisms manually.

| Mechanism | Where to look |
|---|---|
| Interface bindings | `app/Providers`, look for `bind(` and `singleton(` |
| Events, listeners, observers | `EventServiceProvider`, `::observe(`, `$dispatchesEvents` |
| Jobs and scheduled commands | `dispatch(`, `app/Console/Kernel.php`, `routes/console.php` |
| Named routes | `route('...')` |
| Model relationships and virtual attributes | `with('...')`, `load('...')`, `$appends`, `$casts` |
| Authorization | `middleware(`, `authorize(`, `can(`, `Policy` |
| Raw queries | `DB::table`, `DB::raw`, `DB::select`, stored procedures, and database triggers |
| Vue API calls | `axios` wrappers, Vuex stores, mixins, and path constants |

## 4. Identify files that need changes

| Change | Inspect |
|---|---|
| Function parameters or return type | All callers, subclasses, and interfaces |
| Request payload | Request validation, Vue forms, and tests |
| Response payload | Resources, every screen using the field, Excel or PDF exports, and external systems |
| API path | Routes, Vue calls, tests, and webhooks |
| Column or table | Migrations, `$fillable`, `$casts`, raw queries, reports, and seeders |

For Laravel Mix, edit source files in `resources/`. Leave the compiled assets in `public/js` and `public/css` and the generated `mix-manifest.json` unchanged.

## 5. Follow the project's API conventions

Inspect two or three similar APIs in the same module. Match their naming, validation, authorization, response format, error codes, and pagination. Follow the project's conventions even when they differ from standard Laravel practice.

Prefer adding a field over changing or removing an existing one. If a breaking change is unavoidable, list all affected callers and specify the deployment order for the API and UI.

## Report template

```markdown
**Target** — ...
**Call chain** — screen → API → controller → service → table

### Must change
| Repository | File:line | Reason |
|---|---|---|

### Needs verification
| Repository | File:line | What to verify |
|---|---|---|

### No change needed
List unaffected callers and briefly explain why.

### Unresolved
Dynamic calls, external systems, or unavailable repositories
```

Only claim a complete list of callers after checking indirect calls and all relevant repositories.
