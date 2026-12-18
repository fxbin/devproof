# DevProof

[![Version](https://img.shields.io/badge/version-v9.2.0-8b5cf6)](./VERSION) · [MIT](LICENSE) · [本地演示](docs/index.html) · [版本演进](docs/history.html) · [升级说明](docs/release-notes.md)

日常开发直接遵循项目约定。设计功能时先弄清约束，验证效果时区分各项改动的贡献，审查代码时检查复杂度是否必要。

[三项工程原则](references/engineering-principles.md)按需使用。无需指定方法，也无需创建过程文件。

## 什么时候用

| 任务 | 处理方式 |
| --- | --- |
| 搜索变慢，是否要引入 Redis | 用第一性原理区分目标和假设，先定位耗时，再比较现有查询和缓存方案 |
| 压缩和预加载一起上线，各自贡献多少 | 用消融实验从完整方案逐项关闭，每轮恢复，固定条件复测 |
| 新加的适配层能不能去掉 | 用奥卡姆剃刀判断简化后能否保留权限、兼容性与恢复能力 |
| 登录按钮圆角从 8px 调到 12px | 直接改样式并检查显示效果，无需启动本技能 |
| 搜索框清空后没有恢复列表 | 先复现，修复并补回归测试。反复失败再查[排障方法](references/debugging.md) |
| 上线前确认数据库迁移 | 只读核对[迁移历史](references/migration.md)、恢复方案和[目标环境](references/production.md) |
| 把 LCP 降到 2.5 秒，最多三轮 | [固定测量条件](references/measurement.md)，同时检查功能回归 |
| 独立复核或转给下一位开发者 | 区分[独立复核](references/review.md)与自检，按需写[交接摘要](references/handoff.md) |

## 代码审查与分发

将完整的 `devproof/` 安装到宿主技能目录，只复制 SKILL.md 会丢失审查脚本。原调用名 `$virtual-intelligent-dev-team` 已改为 `$devproof`。独立仓已更名为 [fxbin/devproof](https://github.com/fxbin/devproof)，旧 GitHub 地址由 GitHub 自动重定向。

在支持本地命令的宿主上准备 Python 3.11+、Git 2.41+ 和 [OpenCodeReview](https://github.com/alibaba/open-code-review) CLI。以下为可选依赖的安装和检查命令，已在 macOS arm64 实测 1.14.13。

```sh
npm install -g @alibaba-group/open-code-review@1.14.13
ocr --version
ocr delegate preview --help
```

```text
$devproof 请审查当前分支相对 main 的提交，只读检查，列出可复现的问题、跳过的文件和实际覆盖率。
```

DevProof 在审查 PR、明确要求审查代码或改动涉及支付、权限等高风险逻辑时，优先用 [委托模式](references/review.md)。本机 CLI 负责文件筛选与规则解析。当前编程助手负责读代码、定位问题和输出结论，沿用宿主的身份、额度与数据策略。无需为 OCR 另配模型密钥或安装第二个技能。没有 CLI 或无法限定范围时，明确报告并回退到宿主检查，不会补装缺失的 CLI 或切换到原生审查。

分发包不内置 OCR 二进制。目标仓库的 `.opencodereview/rule.json` 决定额外的文件范围。Markdown 与部分测试默认会被排除。需要检查技能文档时，按项目约定合并[示例规则](assets/skill-review.json)，保留已有排除项。DevProof 不改写目标仓库配置。比较提交时也要核对工作区当前规则。工作区模式显示相对 HEAD 的净改动。检查暂存区时应单独看暂存差异。

### OCR 每日更新

已有 OCR 时，每个本地自然日第一次允许联网和写缓存的委托审查会查询 npm 官方稳定版。发现更高版本时，助手从官方 npm 平台包读取二进制，核对 SHA-512 和版本，再用临时 Git 仓库检查文件清单与规则覆盖。当前比较也成功后，才把新版保存在 `~/.cache/devproof/ocr/`。该目录由本机用户共享给自己的各个项目。全局安装与目标仓库保持原样。

同日不重复查询。断网、下载失败或不兼容时沿用可用版本，下一自然日再试。更新只向 npm 请求公开包信息和平台文件，不上传仓库内容。首次下载需要额外时间。更新检查依赖本机已有的 Python 和 Git，无需额外定时任务。

只读、离线、固定版本或禁止自动更新时，追加 `--no-update`，或设置 `OCR_NO_UPDATE=1`。此时直接使用 PATH 中的 OCR，跳过 DevProof 的更新缓存和版本探测。禁止使用 OCR 时，完全跳过委托脚本。

```sh
python3 -B scripts/delegate_review.py --repo /path/to/repo --from main --to HEAD --no-update
```

结果中的 `ocr.version` 表示实际选择的版本，禁更时为 null。`ocr.source` 区分 path 和 cache。`ocr.update` 标明更新成功、已检查、禁更或回退。直接运行 `ocr --version` 只反映 PATH 中的版本。

## 使用

将整个目录放入宿主支持的技能目录，保留名称 `devproof`。入口是 [SKILL.md](SKILL.md)。阅读指引无需安装 Python 包。

```text
$devproof 只读核对本次迁移能否上线。检查本地和远端历史、恢复方案与当前部署版本，列出缺失的证据。
```

例如，两端最新迁移都为 004，本地中间版本为 002，远端却是 003。即使 CI 通过，也应暂缓迁移，查明分叉原因。不要为了让列表一致而直接改写历史。

## 可选工具

以下命令从技能目录运行。使用 Python 3.11+。迁移检查和资料查询仅需标准库。其他工具的依赖见 [requirements.txt](requirements.txt)。

```sh
python3 scripts/delegate_review.py --repo /path/to/repo --from main --to HEAD
python scripts/check_migrations.py --local local.json --remote remote.json
python scripts/compare_benchmark_results.py --baseline before.json --candidate after.json --pretty
python scripts/artifact_boundary_guardrail.py --repo /path/to/repo --base-ref origin/main --pretty
```

- 委托助手只生成待审清单和规则。成功退出也不表示代码已通过审查。
- 迁移输入为按应用顺序排列的 JSON 字符串数组，例如 `["001","002","004"]`。退出码 0 表示序列相同，1 表示有待执行项或分叉，2 表示输入无效。工具不连接数据库。
- 性能输入见[量化报告模板](assets/measured-benchmark-template.json)。填写真实正确性用例与样本路径。依据返回的 `decision` 判断结果，进程正常退出仅表示完成对比。
- Git 工具检查合并基点至指定提交之间的文件。它会标记可疑临时产物，不自动删文件。
- `scripts/route_request.py --text "…"` 仅供离线查找参考资料。词语匹配会误判，不能判断授权、独立性或能否发布。

## 维护者验证

```sh
python -m pip install -r requirements.txt
python scripts/validate_devproof.py --pretty
python scripts/check_field_trial_regressions.py --pretty
python scripts/check_artifact_boundary_regressions.py
```

主仓和独立仓共用测试。主仓额外核对版本、提交和 CI 预检记录。离线案例、文档演示和脚本检查都不能证明线上发布成功。
