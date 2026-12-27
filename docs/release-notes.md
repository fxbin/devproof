<!--
[INPUT]: 需求讨论、方案边界、交付文件与复核声明。
[OUTPUT]: 说明当前行为和本地检查入口。
[POS]: 文档站版本说明，历史记录见版本演进。
[PROTOCOL]: Update this header on change, then check AGENTS.md
-->
# DevProof v8.4.1

[需求沟通与方案设计](architecture.html#guide)按用户指定的顺序推进。只讨论需求时先澄清目标。要求方案时给出设计、取舍和验收计划。用户要求先评审时，等待确认。已授权设计后直接实施时，先说明方案再动手。

[项目记忆](agents.html#memory)用同一个搜索问题演示三次变化。第一次修复保存进度。改变决定后，查询提示复核。重新验证后，任务进度更新，两次决定仍可追溯。

## 记录规则

- Agent Notes 按主题记录决定和依据。新决定用 `Supersedes` 引用前一份笔记。
- Agent State 按工作树、分支和任务名区分进度。写入前核对修订号。快照必须包含工作树字段。
- 资料查询只给出 `view`、`advisory_only` 和 `next_read`。相对证据路径只从记录所在目录解析。

[操作示例](../assets/project-memory-example.md) · [快速上手](../README.md) · [版本演进](history.html)

## 升级后的核对方式

- 分支删除后，在同一工作树按任务名查 `history`。原记录只读，不能直接覆盖新分支进度。
- 文件例外清单要有完整提交号和当前文件对象。原清单缺少绑定信息时，需要重新核对。[查看示例](../references/git-workflow-playbook.md)。
- 交付目录没有 Git 时，先计算文件摘要，再核对实际交付的副本。另行测试保存、恢复和导出。
- 文件清单只说明待审范围。明确记录未核验、自检、独立复核或用户豁免。
