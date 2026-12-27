<!--
[INPUT]: 一个已确认的搜索缓存决策和跨会话任务示例。
[OUTPUT]: 演示进度更新、分支历史、决定对齐与复核。
[POS]: 项目记忆示例。只在获准的目标仓库中调用。
[PROTOCOL]: Update this header on change, then check AGENTS.md
-->
# Agent Notes 与 Agent State 示例

假设目标项目已确认先优化查询。示例在技能目录运行。此例在同一个主工作树中读写。关联工作树只保存自身的进度。写决策时显式指定已获授权的主工作树。不要直接把示例决定写入真实项目。

```sh
repo=/path/to/repo
# 仅查询资料。随后用目标工作树的实际记录核对任务。
python3 -B scripts/route_request.py --text "只读接续 search，给下个会话写交接消息"
python3 -B scripts/project_memory.py --repo "$repo" show --topic search-cache
python3 -B scripts/project_memory.py --repo "$repo" note --topic search-cache \
  --title "搜索先优化查询" --decision "先修复全表扫描" \
  --why "慢请求跟踪显示耗时集中在查询" --alternatives "暂不引入 Redis" \
  --impact "减少缓存失效风险。索引优化后仍超预算时重评。"
python3 -B scripts/project_memory.py --repo "$repo" state --task search --expect new \
  --topic search-cache --goal "缩短搜索延迟" --status active --done "完成索引调整" \
  --evidence "功能回归通过，峰值负载待测" --next "复测高峰请求"
python3 -B scripts/project_memory.py --repo "$repo" show --task search
```

即使上次标记为 `done`，也要复查当前差异。若 HEAD 未变但修改了查询，`state.stale_reasons` 会包含 `worktree`。出现冲突、无法计算工作树摘要时会提示 `worktree_unknown`。只读复核保留原文。

例如，搜索命令从索引和目录读取同名条目。先用仅有索引的样本，再用仅有目录的样本。将两组验收写入自动测试。逐组断言完整列表，合法查询返回 0，无效查询按命令约定报错退出。

再次写入前，完成修改和验证，再运行上方的 `show --task search`。核对最新实际结果和并发改动。将 REVISION 换成刚读取的 state.revision。阻塞时写明原因。更新会保留已关联的主题。

```sh
python3 -B scripts/project_memory.py --repo "$repo" state --task search --expect REVISION \
  --status blocked --goal "缩短搜索延迟" --done "完成本地验证" \
  --evidence "缺峰值负载数据" --blocker "测试集尚未就绪" --next "获取脱敏样本"
```

假设新证据改变了决定，项目已确认采用短时缓存。用当前生效文件名替换 FILENAME，保留旧笔记。再读任务，核实 stale 提示。

```sh
python3 -B scripts/project_memory.py --repo "$repo" note --topic search-cache --supersedes FILENAME \
  --title "热门查询加短时缓存" --decision "限定缓存范围和过期时间" \
  --why "峰值复测确认重复查询仍超预算" --alternatives "只依赖索引" \
  --impact "监控过期数据，超出新鲜度要求时撤销缓存"
python3 -B scripts/project_memory.py --repo "$repo" show --task search
python3 -B scripts/project_memory.py --repo "$repo" check
```

## 关联工作树已有本地决定

先运行 `show --task search`。若出现 `reconciliation`，检查清单中的每条记录。`decision` 仍表示主工作树的生效决定。`pending_decision` 只供核对。未经授权，停在只读预览。

获得对整份清单的追加授权后，把 REVISION 换成 `reconciliation.revision`。WORKTREE 指向关联工作树。

```sh
python3 -B scripts/project_memory.py --repo WORKTREE reconcile --expect REVISION
python3 -B scripts/project_memory.py --repo WORKTREE show --task search
```

复核代码和测试后再写进度。写进度用新查询的 `state.revision`。原始决定保留在原位置。冲突时停止，禁止覆盖或删除历史。

项目需要跨助手接续且已允许修改项目说明时，可在其 AGENTS.md 中加入以下提示。

> 接手长期任务或改变既有约束时，先查 .agents/notes/ 的索引和对应决定，再核对 .agents/state/ 下本任务的最新进度。以当前代码和实际验证为准。决策变更另写笔记并引用前一条。任务状态只留本机。将原始证据放入已忽略的 `.agents/evidence/`。

## 原分支删除后

在原工作树执行 `python3 -B scripts/project_memory.py --repo WORKTREE show --task search`。若返回 `history_only`，检查 `history` 中的来源分支、提交和证据。多条同名记录分别展示。确认要在当前分支继续并获准记录后，再用 `--expect new` 保存本次核验结果。
