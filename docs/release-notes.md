<!--
[INPUT]: 项目记忆、任务快照与独立核验命令。
[OUTPUT]: 说明当前行为和本地检查入口。
[POS]: 文档站版本说明，历史记录见版本演进。
[PROTOCOL]: Update this header on change, then check AGENTS.md
-->
# DevProof v8.3.0

[项目记忆](agents.html#memory)用同一个搜索问题演示三次变化。第一次修复保存进度。改变决定后，查询提示复核。重新验证后，任务进度更新，两次决定仍可追溯。

## 记录规则

- Agent Notes 按主题记录决定和依据。新决定用 `Supersedes` 引用前一份笔记。
- Agent State 按工作树、分支和任务名区分进度。写入前核对修订号。快照必须包含工作树字段。
- 资料查询只给出 `view`、`advisory_only` 和 `next_read`。相对证据路径只从记录所在目录解析。

[操作示例](../assets/project-memory-example.md) · [快速上手](../README.md) · [版本演进](history.html)
