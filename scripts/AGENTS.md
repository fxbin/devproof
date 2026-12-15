# scripts/
> L2 | Parent: ../AGENTS.md

ocr_update.py 按自然日验证 npm 平台包，保留原安装并回退。
delegate_review.py 读取目标差异清单和分组规则，留给宿主逐项审查。
route_request.py 按场景推荐验证资料与工程原则，不授权执行。
check_migrations.py 对照有序 ID，区分待执行和漂移。
compare_benchmark_results.py 以功能正确性约束性能结论。
response_contract.py 校验基准报告结构和结果一致性。
verify_completion_evidence.py 核验本地记录和 CI 身份。
artifact_boundary_guardrail.py 识别分支中的过程文件。
check_artifact_boundary_regressions.py 在临时仓库验证文件分类。
check_field_trial_regressions.py 重放交付案例，验证预期处置。
validate_devproof.py 检查入口、分发必需文件和相对链接，执行 unittest。

[PROTOCOL]: Update this header on change, then check AGENTS.md
