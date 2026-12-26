<!--
[INPUT]: 项目既有决策目录和 Git 基线。
[OUTPUT]: 格式选择、归档规则与历史保护边界。
[POS]: 区分历史分层笔记、任务进度和 Git 检查。
[PROTOCOL]: Update this header on change, then check AGENTS.md
-->
# DevProof Agent Notes 契约

把「为什么选这条路 / 放弃了什么 / 边界」写成可检索笔记，避免只活在对话或被覆写的 临时进度 里。

[选择格式](#选择格式) · [目录](#1-根目录) · [状态边界](#2-状态边界) · [分类](#3-目录与分类) · [生命周期](#4-生命周期与格式) · [交付](#5-何时写--worktree-交付) · [校验](#6-校验)

## 选择格式

先核对项目约定和现有记录。已有分层目录沿用第 3 至 5 节。新项目没有既有决定来源时，按[项目记忆](project-memory.md)创建扁平记录。只读任务和普通修改不建目录。不要自动迁移、混用两种格式或强制改用 ADR。

扁平格式在 `.agents/notes/` 下放置索引和日期开头的 Markdown。修改决定时用相同主题和 `--supersedes` 追加新文件。只更新索引。分层路径提示只适用于分层项目。任何路径提示都不授予写入或提交权限。

## 1. 根目录

```text
<state-root>/.agents/notes/
```

- 主工作树是唯一决策写入位置。关联工作树可保留 Git 检出的相同或落后的只读副本。
- 经授权后，将 `.agents/notes/` 纳入版本控制。

## 2. 状态边界

| 路径 | 存什么 | 是否提交 |
|---|---|---|
| `.agents/state/` | 当前工作树的任务进度、阻塞、证据和下一步 | 否 |
| `.agents/notes/` | 决策 why / 放弃项 / 边界 | 是 |

Notes 不承载 ship/hold 真源，不写瞬时进度，不改生产语义。

## 3. 目录与分类

```text
<state-root>/.agents/notes/
  README.md
  proposed|implemented|rejected|archived/
    <class>/yyyy-mm-dd-slug.md
  archived/manifest.json
```

| class | 含义 |
|---|---|
| architecture | 结构、真源、依赖 |
| process | 流程、门禁、状态根、角色 |
| scope | 做/不做、slice 边界 |
| verification | 证据标准、为何 hold |
| risk | 接受的风险、禁止路径 |
| feature | 新能力语义 |
| bug-fix | 根因与修法取舍 |
| simplification | 删除/收敛 |

封闭集；不设 INDEX.md；根下不放游离目录/文件。

## 4. 生命周期与格式

```text
proposed → implemented → archived
proposed → rejected
implemented 或 rejected → 新建关联的替代记录，保留原文
```

- 根目录 lifecycle 必须与 `Status:` 前缀一致：`proposed/`→proposed，`implemented/`→implemented，`rejected/`→rejected，`archived/`→implemented|rejected + `Archived: YYYY-MM-DD`。
- 归档冻结：manifest 双向核对（多列/删文件都失败），哈希不漂移。

```markdown
# Agent Note: <标题>

Status: proposed | implemented | rejected — <一句状态>
Archived: <仅 archived 填 YYYY-MM-DD>

## Problem
## Decision    (rejected 用 Proposal)
## Alternatives considered
## Consequences   (代价、再议条件)
## Verification   (可选)
```

推翻决策时新建记录，从新记录链接旧记录。保留旧正文。

## 5. 何时写 / Worktree 交付

经授权后，按以下事件选择长期记录。

| 事件 | class | 路径前缀 |
|---|---|---|
| release gate hold / 完成证据不足 | verification | `proposed/verification/<date>-release-hold-…` |
| 砍范围 / 明确不做 | scope | `implemented/scope/<date>-cut-…` |
| 否决方案（防再犯） | process/architecture | `rejected/<class>/<date>-reject-…` |
| 接受残余风险 | risk | `implemented/risk/<date>-accept-…` |
| 迭代结束仍有长期结论 | 按主题 | `implemented/…` |

**不写**：机械改动、瞬时进度、已有相同结论时。只允许修订未定提案。

**存量项目**：不为 openspec/ADR/旧文档批量重写笔记；权威仍在原文。需要纳入时用一篇薄指针 note 链过去并写明「权威在该文档」。自本契约起的新决策才进 notes。

**Worktree**：笔记只写 state-root。落在主 worktree 时必须显式纳入版本控制或交付说明；禁止默认「已随代码提交」。`status: implemented` 须能指出 commit 或未提交工单。

## 6. 校验

`scripts/verify_agent_notes.py --repo-root <目标项目>`（必须显式传目标；路径须存在）：

1. 根为 `<state-root>/.agents/notes/`，非 symlink；树内无 symlink。
2. 分层根只含四类生命周期和 README.md。扁平根检查索引和替代链。
3. 路径 / Status / Archived 规则（§3–4）。
4. 历史本地状态链接缺失时警告。其他本地断链阻止通过。
5. 主工作树和执行工作树均不得跟踪进度或旧版私有文件。
6. archived manifest 双向冻结。归档时只添加 Archived 行，不改原文。
7. 对比 HEAD、暂存和工作区。合并检查另比共同祖先与两端。不能据此证明从未纳入基线的旧内容未被改写。

CLI 无 `--repo-root`/`--state-root` 时退出码 1。
