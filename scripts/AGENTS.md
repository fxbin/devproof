# scripts/
> L2 | Parent: ../AGENTS.md

- `adaptive_verification_exchange.py` — 随包提供仓库 AV v1 校验器，独立运行无需父仓。
- `agent_notes.py` — 解析日期笔记和替代链，生成生效索引，界定本地目录。
- `artifact_boundary_guardrail.py` — 列出临时文件并拦截已接受决策的改写、删除和冲突。
- `check_artifact_boundary_regressions.py` — 临时仓库复核合并范围和本地文件边界。
- `check_field_trial_regressions.py` — 离线复现交付误判。
- `check_migrations.py` — 比较两份有序迁移 ID，不访问数据库。
- `compare_benchmark_results.py` — 比较基线与候选的正确性和量化结果。
- `delegate_review.py` — 核对指定差异的清单和规则。向更新器提供兼容性检查。
- `git_workflow_guardrail.py` — 检查 Git 阶段、进度与证据隔离、决策历史。失败只提示只读命令。
- `ocr_update.py` — 每日检查平台包，按权限与摘要核验缓存。禁更时只用原安装。
- `project_memory.py` — 拒绝已跟踪的本地记录，按任务比较工作树摘要，校验快照字段和修订号，预览并按授权追加决定。
- `register_benchmark_baseline.py` — 按明确指定的目录和标签保存本地基线。
- `repository_paths.py` — 从 Git 区分主工作树和当前工作树。
- `request_intents.py` — 请求范围、否定语义与发布核验提示。匹配不授予执行权限。
- `response_contract.py` — 校验证据与基准报告，保留证据的 Schema 异常类型。
- `route_request.py` — 按需返回三字段资料清单，区分禁用工具与取消审查。
- `run_benchmarks.py` — 复用隔离测试，汇总测试、结构与阅读建议。
- `run_release_gate.py` — 检查指定记录与当前基准，仅给出技能本地预检结论。
- `skill_snapshot.py` — 复制可分发内容，排除本地记忆和测试产物。
- `validate_devproof.py` — 默认检查结构、资料和隔离测试。为基准提供测试入口。
- `verify_action.py` — 检查单项契约、差异、决策记录、完成证据或发布评估请求。
- `verify_agent_notes.py` — 复用项目记忆入口，核验日期笔记、替代链与跟踪范围。
- `verify_completion_evidence.py` — 以记录所在目录解析全部相对引用，核验文件和 CI 身份。

[PROTOCOL]: Update this header on change, then check AGENTS.md
