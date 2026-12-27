# tests/
> L2 | Parent: ../AGENTS.md

- `test_delegation.py` — 检验待审清单、范围一致性、完整性与回退。
- `test_direct_entry.py` — 验证三字段查询、参数拒绝和无隐式写入。
- `test_field_use.py` — 回放工程文件例外、跨分支任务、交接发现与离线交付。
- `test_field_trial_regressions.py` — 覆盖线上交付误判案例。
- `test_git_boundaries.py` — 校验 Git 阶段、决策索引、本地证据隔离和暂存区保护。
- `test_measured_iteration.py` — 验证正确性与量化比较的边界。
- `test_migrations.py` — 在临时目录验证迁移历史及 CLI 退出码。
- `test_ocr_update.py` — 用临时缓存和模拟包验证更新、禁更、缓存完整性与回退。
- `test_project_memory.py` — 验证本地证据保护、任务过期、关联决定只读预览、显式追加与冲突拒绝。
- `test_reading_hints.py` — 区分工具限制、审查取消、独立验证和任务名。
- `test_release_gate.py` — 检查复核声明、引用根目录、CI 身份和各入口的无效证据拦截。
- `test_skill_snapshot.py` — 验证发布报告与普通评测目录的快照边界。
- `test_text_encoding_contract.py` — Contract guard: text file I/O must never rely on the platform default encoding.
- `test_yagni_advisory.py` — 核验复杂度提示、真实路径及模拟文件异常。

[PROTOCOL]: Update this header on change, then check AGENTS.md
