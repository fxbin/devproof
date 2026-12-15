# v9.1.0 工程决策与效果验证

2026-12-15

设计和技术选型按[第一性原理与奥卡姆剃刀](../references/engineering-principles.md)比较必要性。效果归因从完整方案逐项消融，区分整体收益和条件贡献。[双因素演示](matrix.html#ablation)展示两项优化相互影响时为什么不能直接相加。

原有验证主题仍然优先。离线查询结果新增 `principles` 数组，`next_read` 按需附加原则指引。普通修改无需额外步骤。审查仍由宿主执行，调用名和依赖不变。

## v9.0.0 更名与代码审查

2026-12-15

Virtual Intelligent Dev Team 更名为 DevProof。旧调用名 `$virtual-intelligent-dev-team` 改为 `$devproof`。安装时保留完整的 devproof 目录。移除旧入口前先确认新入口可用。已有 .vidt 证据和旧 GitHub 仓库地址保持兼容。

对代码差异优先使用 [OpenCodeReview 委托审查](../references/review.md)。接收方需具备本地命令执行能力、Python 3.11+、Git 2.41+ 和支持委托 JSON 输出的 ocr CLI。未配置时可用宿主审查。委托模式不等于独立审核。

## v8.0.1 文档站改版

2026-12-15

[交互演示](index.html)新增三层验证图和五种场景。四个专题页提供可操作的本地实验。[版本演进](history.html)按阶段呈现设计变化，收录主仓版本、历史说明与本地变更。此次只更新演示和发布检查，技能执行边界保持不变。

## v8.0.0 升级说明

2026-12-15

保留安装名和调用名。日常工作不再要求选择专家、创建约束文件或维护状态机。生产发布、数据迁移、性能实验、反复失败、独立复核与会话交接各有一份短指引。

### 从 v7 迁移

| 旧接口 | v8 行为 |
| --- | --- |
| 专家评分、工作流分派、强制确认 | 交给宿主与项目约定。可选的 `route_request.py --text … --view summary --no-event-log` 只返回 `reading-hints/v2`，没有专家、执行计划或授权字段 |
| `/auto`、后台恢复、角色状态机、遥测 | 已移除。旧 `.vidt/` 保留在原处。续接任务先检查当前分支和远端状态，再提取仍有效的决策 |
| 工作单、响应包、跨技能验证交换、强制笔记 | 改为按需交接和明确证据范围。不再生成 v7 结构化载荷 |
| 迭代执行器、自动提升基线 | 使用项目测量命令。保留 `compare_benchmark_results.py` 的本机报告对比，结果不会改写基线 |
| Git 多阶段检查 | 按项目要求执行 Git 操作。可选用 `artifact_boundary_guardrail.py` 检查已提交的分支差异 |
| 技能发布门禁 | `validate_devproof.py --pretty` 执行本地回归。主仓 CI 另用 `verify_completion_evidence.py --evidence <file> --ci-version-file VERSION --ci-sha <sha>` 校验预检记录 |
| 产品定义、灰度组织、项目知识初始化 | 交给项目流程或专项技能 |

需要旧自动化的调用方应固定原有 v7 提交，迁移完成后再切换。不要把新版的阅读提示当作旧路由结果。旧协议、命令和版本变更记录保留在版本控制历史中。
