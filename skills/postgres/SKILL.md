---
name: postgres
description: Design, implement, and optimize PostgreSQL databases. Cover migrations, indexes, queries, transactions, locks, and differences from MySQL in Laravel. Use when creating or changing tables, writing queries, investigating slow queries, or porting MySQL code to PostgreSQL.
---

# PostgreSQL

## Safety first

- Identify the environment before running commands. Confirm whether the connection points to a local, test, or production database. Ask if unsure.
- Default to read-only operations. In `psql`, start the inspection with `BEGIN READ ONLY;` and finish with `ROLLBACK;`. Use `LIMIT` when inspecting data.
- Ask before running writes, schema changes, `VACUUM FULL`, `REINDEX`, or migrations.
- `EXPLAIN ANALYZE` executes the query. Use it only with `SELECT` and exercise caution with expensive queries.
- Use the project's existing connection. Never print passwords, put them on the command line, or copy customer data into reports.

## Steps

1. **Check the version and schema search path.** Run `SELECT version();` and `SHOW search_path;`.
2. **Inspect the actual schema** with `\d+ table_name` in `psql` or query `pg_indexes` and `information_schema.columns`.
3. **Read the relevant references** in the final table. Open only what you need.
4. **Propose the smallest change** and include supporting evidence and a rollback plan.
5. **Compare query plans before and after** using `EXPLAIN (ANALYZE, BUFFERS)` in a suitable environment.

## Migrations

- Most schema changes can run inside a transaction and roll back on failure.
- Use `CREATE INDEX CONCURRENTLY` for large tables. It must run outside a transaction, so set `public $withinTransaction = false;` in the Laravel migration. If the command fails, drop any invalid index before retrying.
- Set a short `lock_timeout` before altering a busy table.
- PostgreSQL does not automatically index referencing foreign key columns. Add indexes when needed for joins or parent row deletions.
- For large tables, add supported constraints with `NOT VALID` and then run `VALIDATE CONSTRAINT`.

## Differences from MySQL

| Topic | PostgreSQL behavior |
|---|---|
| Text search | `LIKE` is case-sensitive. Use `ILIKE` for case-insensitive matching |
| Vietnamese accents | Comparisons distinguish accents by default. The `unaccent` extension can remove them |
| Table and column names | PostgreSQL folds unquoted identifiers to lowercase. Prefer lowercase names |
| Quoting | Use `'...'` for strings and `"..."` for identifiers. Avoid backticks |
| `GROUP BY` | Include each nonaggregated column in `GROUP BY` unless it depends on a primary key already in the grouping |
| Boolean values | Use the dedicated `boolean` type. Avoid comparisons with `1` or `0` |
| Upserts | `INSERT ... ON CONFLICT` needs a matching uniqueness constraint for the conflict key |
| Auto-incrementing IDs | Reset the sequence after importing explicit `id` values |
| Transaction errors | After a statement fails, subsequent statements fail until rollback. Use a savepoint if work must continue |
| Result order | Only `ORDER BY` guarantees ordering. `NULL` sorts last by default in ascending order |

For Laravel code shared by both engines, use Eloquent whenever it can express the query. If `DB::raw` is necessary, test it on both engines.

## Queries and transactions

- Use `with()` to avoid repeated queries. Bind values as parameters and avoid string concatenation.
- Keep transactions short and external API calls outside them. Idle transactions can prevent cleanup of old row versions.
- For inventory, balances, and sequence numbers, use `lockForUpdate()` inside a transaction and lock rows in a consistent order.

## References

| Topic | Files in `references/` |
|---|---|
| Indexes and queries | `query-*.md`, `monitor-explain-analyze.md`, `monitor-pg-stat-statements.md` |
| Table design | `schema-*.md`, `advanced-jsonb-indexing.md` |
| Locks and transactions | `lock-*.md` |
| Reading and writing data | `data-*.md`, `advanced-full-text-search.md` |
| Connections | `conn-*.md` |
| Permissions | `security-*.md` |
| Maintenance and statistics | `monitor-vacuum-analyze.md` |

The files in `references/` come from [supabase/agent-skills](https://github.com/supabase/agent-skills) (MIT). Supabase-specific notes apply only to projects using that service.
