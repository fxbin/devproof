# devproof/
> L2 | Parent: ../AGENTS.md

SKILL.md 定义工程决策和按风险取证的入口。普通开发遵循项目约定。
VERSION 是主仓、技能和文档站的版本来源。
README.md 说明调用场景和本地验证。
LICENSE 声明 MIT 许可。
requirements.txt 列出证据校验和开发测试依赖。
agents/openai.yaml 定义宿主提示词和触发短语。
assets/ 提供量化报告模板。
references/ 按验证主题提供指引、格式与历史案例。
scripts/ 提供证据校验和委托审查辅助，不调用额外模型。
tests/ 通过 unittest 验证证据和工具行为。
evals/evals.json 记录提示请求和预期阅读范围。
evals/eval-meta.json 把资料查询命令交给主仓评测器。
docs/ 提供六个静态页面、版本记录和升级说明。
.github/ 为独立仓提供 CI 和文档发布。

[PROTOCOL]: Update this header on change, then check AGENTS.md
