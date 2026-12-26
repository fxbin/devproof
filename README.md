<!--
[INPUT]: 用户需求与当前项目事实。
[OUTPUT]: 说明直接使用方式、升级影响和核验入口。
[POS]: 独立包首页。执行规则见 SKILL.md。
[PROTOCOL]: Update this header on change, then check AGENTS.md
-->
# DevProof

[![Version](https://img.shields.io/badge/version-v8.2.4-8b5cf6?style=flat-square)](./VERSION)

DevProof 帮助编程助手把问题复现、代码修复和回归测试连在一起。换会话后，先查当时的决定，再核对今天的代码。

[在线演示](https://fxbin.github.io/devproof/) · [离线演示](docs/index.html) · [只读接续任务](docs/agents.html) · [升级说明](docs/release-notes.md)

把完整的 `devproof/` 放入宿主技能目录，使用 `$devproof`。同一宿主只启用一个同名版本。日常修改无需初始化、选角色或创建工作目录。

- **修复**　`$devproof 清空搜索框后列表没有恢复。先复现，再修复并补回归测试。`
- **决策**　`$devproof 搜索变慢，需要引入 Redis 吗？先看慢查询和已有决定。`
- **续接**　`$devproof 只读查看搜索任务进度和已否决方案，不更新文件。`
- **验收**　`$devproof 核对迁移和发布证据，指出还缺什么。不要上线。`

## 从修复到续接

第一次会话可以这样说。

> $devproof 清空搜索框后，迟到的请求又把旧结果写回了。用同一条回归测试验证修复前后的行为。记录 search-fix 的进度，不提交。

下次打开项目时，按任务名接续。

> $devproof 只读接续 search-fix。对照生效决定和当前差异，复查慢网络测试。告诉我哪些结论仍有证据，哪些要重测。不要更新记录。

## 升级影响

v8.2.4 将现行 v8 作为主仓入口，沿用 v8.2.3 的运行逻辑。已有项目保留原决策和进度，无需重建记录。

v8.2.3 移除了旧工作流的笔记路径推导、Git 命令授权猜测和通用模板。Git 检查失败时只提示查看状态与暂存差异。

v8.2.2 在发布前执行完整测试。禁用 OCR 时仍按请求审查代码。关联工作树独有的决定可以只读预览，获准后再追加到主工作树。

暂存、未暂存和未忽略的新文件都纳入任务复核。旧记录仍可读，缺少工作树摘要时提示重新验证。完成状态只反映上次记录。关键手工验收应保留为自动回归。只读接续指定任务时，先核对主工作树的决定，再看本地进度。任务名即使与部署命令相同，也不授予执行权限。

从旧编排版本升级时请注意，v8.1 已移除旧专家评分、角色调度、自动运行、迭代循环、遥测和运行时日志。旧计划、恢复命令与工作流 JSON 不再受支持。不会用旧记录恢复执行，也不会删除或迁移已有项目文件。旧临时文件继续受防误提交与导出排除规则保护。

长期决定保存在主工作树的 `.agents/notes/`，修改决定时追加替代记录。任务进度保存在各工作树的 `.agents/state/`。只读查询不写进度。已有项目优先沿用自己的记录方式。详见[项目记忆](references/project-memory.md)和[示例](assets/project-memory-example.md)。

## 可选检查

安装 Python 3.11+ 和 Git 后，在技能目录执行需要的命令。交付核验显式传入证据文件。相对引用从记录所在目录解析。显式指定的 `.vidt/evidence/release/` 记录沿用项目根目录。量化基线登记须显式提供输出位置。

```sh
python -m pip install -r requirements.txt pytest
python -B scripts/route_request.py --text "只读接续 search，给下个会话写交接消息"
python -B scripts/validate_devproof.py --pretty
python -B scripts/run_benchmarks.py --pretty
```

资料查询默认只返回 `view`、`advisory_only` 和 `next_read`。依赖扩展字段的脚本可加 `--view full`。按 `next_read` 返回的当前路径查阅资料。校验和基准均在临时副本执行测试，任选一个。`--structure-only` 仅检查结构与资料。真实模型交付、独立审查和生产验收都需要另外验证。

[工具索引](references/tooling-command-index.md) · [独立核验](references/adaptive-verification-protocol.md) · [发布检查](references/release-gate-playbook.md) · [文档站](docs/index.html)
