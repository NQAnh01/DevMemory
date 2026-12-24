---
name: mysql
description: Design, implement, and optimize MySQL databases in Laravel projects. Cover migrations, indexes, Eloquent queries, slow queries, transactions, and locks. Use when creating or changing tables, writing queries, or investigating slow queries, deadlocks, or incorrect data in MySQL.
---

# MySQL with Laravel

## Safety first

- Identify the environment before running commands. Confirm whether the connection points to a local, test, or production database. Ask if unsure.
- Default to read-only commands such as `SELECT`, `SHOW`, and `EXPLAIN`. Use `LIMIT` when inspecting data.
- Ask before running `INSERT`, `UPDATE`, `DELETE`, `ALTER`, `DROP`, `TRUNCATE`, or `php artisan migrate`. Run `migrate:fresh`, `migrate:refresh`, or `db:wipe` only when explicitly requested.
- `EXPLAIN ANALYZE` executes the query. Use it only with `SELECT` and exercise caution with expensive queries.
- Use the project's existing connection. Never print passwords, put them on the command line, or copy customer data into reports.

## Steps

1. **Check versions.** Run `SELECT VERSION();` and check the Laravel version in `composer.lock`. MySQL 5.7, MySQL 8, and MariaDB differ significantly.
2. **Inspect the live schema** with `SHOW CREATE TABLE` and `SHOW INDEX`. The deployed database may differ from the migrations.
3. **Read the relevant references** in the final table. Open only what you need.
4. **Propose the smallest change** and include supporting evidence and a rollback plan.
5. **Compare query plans before and after** using `EXPLAIN` on a sufficiently large dataset.

## Migrations

- Create a new migration. Leave migrations that have already run in another environment unchanged. Implement `down()` or explain why rollback is impossible.
- MySQL implicitly commits schema changes. If a migration fails partway through, earlier changes can persist. Keep each migration focused on one change.
- For large tables, check whether the operation locks the table before running it in production.
- To replace or remove a column still in use, add the new column, migrate the data and code, then drop the old column in a later deployment.
- Laravel versions before 11 may require `doctrine/dbal` for column type changes. Check before using `change()` and restate all modifiers you want to retain, including `nullable` and `default`.

## Laravel queries

- Use `with()` to avoid per-row queries. Select only the columns you need.
- Avoid wrapping indexed columns in functions. On large tables, replace `whereDate('created_at', $d)` with a time range using `>=` and `<`.
- For composite indexes, put equality columns first, followed by range or sort columns.
- Process large batches with `chunkById()`. Avoid `chunk()` when modifying the column used to filter rows.
- Bind values as parameters. Never concatenate variables into `DB::raw`, `whereRaw`, or `orderByRaw`. Check user-selected column names against an allowlist.
- Query-level `update()` and `delete()` operations bypass model events.

## Transactions and locks

- Wrap changes that must succeed together in `DB::transaction()`. Keep external API calls and email delivery outside the transaction.
- For inventory, balances, or sequence numbers, use `lockForUpdate()` inside a transaction or a conditional update such as `where('qty', '>=', $n)->decrement('qty', $n)` and check the affected row count.
- Lock rows in a consistent order to reduce deadlocks. `DB::transaction($fn, 3)` retries on deadlock.
- Dispatch jobs after the transaction commits. Use `afterCommit` when the Laravel version supports it.

## Vietnamese text

- Use `utf8mb4` for the database, tables, and connection.
- Collations ending in `_ai_ci` treat “ban” and “bàn” as equal. This helps with search but can cause duplicate-key errors on unique indexes. Test with representative data before choosing a collation.
- `utf8mb4_0900_*` collations require MySQL 8 or later. Use consistent collations for columns joined across tables.

## References

| Topic | Files in `references/` |
|---|---|
| Primary keys, data types, character sets, JSON | `primary-keys.md`, `data-types.md`, `character-sets.md`, `json-column-patterns.md` |
| Indexes | `composite-indexes.md`, `covering-indexes.md`, `fulltext-indexes.md`, `index-maintenance.md` |
| Slow queries | `explain-analysis.md`, `query-optimization-pitfalls.md`, `n-plus-one.md` |
| Transactions and locks | `isolation-levels.md`, `deadlocks.md`, `row-locking-gotchas.md` |
| Operations | `online-ddl.md`, `connection-management.md`, `replication-lag.md`, `partitioning.md` |

The files in `references/` come from [planetscale/database-skills](https://github.com/planetscale/database-skills) (MIT), with PlanetScale-specific guidance removed.
