<!--
[INPUT]: 用户需求与当前项目事实。
[OUTPUT]: 说明需求沟通、方案设计、跨分支续接和交付核验。
[POS]: 独立包首页。执行规则见 SKILL.md。
[PROTOCOL]: Update this header on change, then check AGENTS.md
-->
# DevProof

[![Version](https://img.shields.io/badge/version-v8.4.1-8b5cf6?style=flat-square)](./VERSION)

DevProof 帮助编程助手把问题复现、代码修复和回归测试连在一起。换会话后，先查当时的决定，再核对今天的代码。

[在线演示](https://fxbin.github.io/devproof/) · [离线演示](docs/index.html) · [项目记忆演示](docs/agents.html#memory) · [升级说明](docs/release-notes.md)

把完整的 `devproof/` 放入宿主技能目录，使用 `$devproof`。同一宿主只启用一个同名版本。直接描述目标即可。日常修改无需初始化或填写流程表。

- **修复**　`$devproof 清空搜索框后列表没有恢复。先复现，再修复并补回归测试。`
- **决策**　`$devproof 搜索变慢，需要引入 Redis 吗？先看慢查询和已有决定。`
- **续接**　`$devproof 只读查看搜索任务进度和已否决方案，不更新文件。`
- **验收**　`$devproof 核对迁移和发布证据，指出还缺什么。不要上线。`

## 先讨论需求，再设计方案

例如，老师在两个窗口里修改同一名学生的评语，担心旧窗口覆盖已定稿内容。

- **只讨论需求**　先弄清是否需要多人同时编辑，以及发生冲突时哪些内容必须保留。用户要求先确认需求时，停在这里。
- **先看方案**　如果只需保护定稿，可以在保存前比对版本。冲突时保留两份草稿，让老师选择导出或重新载入。说明影响范围、取舍和实施顺序，列出双窗口冲突、切换学生、保存失败三项验收场景。方案交给用户评审，暂不改代码。
- **设计后直接实现**　如果用户已明确授权，先说明方案，随后实现并实测。用户已有确认过的方案时，按原方案推进。

日常小改动可以直接执行，无需额外的设计文档。

## 从修复到续接

[Agent Notes](docs/agents.html#notes) 追加决策并保留旧理由。[Agent State](docs/agents.html#state) 按任务更新进度。个人进度不随 Git 传递。

第一次会话可以这样说。

> $devproof 清空搜索框后，迟到的请求又把旧结果写回了。用同一条回归测试验证修复前后的行为。记录 search-fix 的进度，不提交。

下次打开项目时，按任务名接续。

> $devproof 只读接续 search-fix。对照生效决定和当前差异，复查慢网络测试。告诉我哪些结论仍有证据，哪些要重测。不要更新记录。

## 项目记录

长期决定放在主工作树的 `.agents/notes/`。每个主题只有一条生效决定。改变决定时，追加一份引用原文的笔记，保留当时的依据和放弃的方案。经授权后可提交给团队。

进度由所在工作树的 `.agents/state/` 保存。每次写入带上读取时的修订号。接续指定任务时，先核对分支、当前提交、决定和工作树摘要，再重跑受影响的测试。确认后用新修订号更新同一份进度。只读查询不建目录。原始证据留在 Git 忽略的 `.agents/evidence/`，不得提交。

切回主分支后，`show --task search-fix` 仍能找到同一工作树里的原分支记录。历史只读。即使原提交已合入，也要核对当前代码和测试。项目已有交接文件时，先看路径，按需查阅。

没有 Git 的离线交付包也能核对。用 `python -B scripts/verify_action.py --check delivery --delivery-dir DIR` 记录文件清单和摘要。复测实际交付副本时加 `--expected-digest DIGEST`。文件一致不能证明功能正确。

[文件例外](references/git-workflow-playbook.md) · [决策格式](references/agent-notes-contract.md) · [操作示例](assets/project-memory-example.md)

## 可选检查

安装 Python 3.11+ 和 Git 后，在技能目录执行需要的命令。交付核验显式传入证据文件。相对引用从记录所在目录解析。量化基线登记须显式提供输出位置。

```sh
python -m pip install -r requirements.txt pytest
python -B scripts/route_request.py --text "只读接续 search，给下个会话写交接消息"
python -B scripts/validate_devproof.py --pretty
python -B scripts/run_benchmarks.py --pretty
```

资料查询只返回 `view`、`advisory_only` 和 `next_read`。按 `next_read` 返回的当前路径查阅资料。校验和基准均在临时副本执行测试，任选一个。`--structure-only` 仅检查结构与资料。真实模型交付、独立审查和生产验收都需要另外验证。

[工具索引](references/tooling-command-index.md) · [独立核验](references/adaptive-verification-protocol.md) · [发布检查](references/release-gate-playbook.md) · [文档站](docs/index.html)
