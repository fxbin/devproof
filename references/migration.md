<!--
[INPUT]: 两侧按应用顺序排列的迁移 ID 和目标环境。
[OUTPUT]: 区分待执行、分叉与一致，并界定检查范围。
[POS]: 仅使用本地导出的清单，不连接数据库。
[PROTOCOL]: Update this header on change, then check AGENTS.md
-->
# Data and schema migrations

Identify the actual database, environment, migration tool and source revision. Read the provider's history without writing. Check partial failures, checksum mismatches and unexpected remote-only entries before applying changes.

For a linear history, optionally run this from the skill directory with two ordered JSON arrays of unique migration IDs (strings, oldest first). Use an ID plus checksum on both sides if the provider exposes it.

```sh
python scripts/check_migrations.py --local local.json --remote remote.json
```

- Aligned IDs only prove sequence equality. Check schema shape, content and expected invariants separately.
- A strict remote prefix means pending work. Review the exact pending statements and a dry run. A gap, reorder or remote-only revision means drift. Stop and reconcile the authoritative history before writing. Use native history checks for branched migrations.
- Check backups and restore feasibility, lock duration, old/new client compatibility and recovery for partially applied operations. Prefer expand, backfill, verify and then contract. Dropping a column can require restoring data even if code rolls back cleanly.
- After an authorized migration, re-read history and verify affected rows, constraints and the application path. Never mark a missing migration as applied just to make the histories match.
