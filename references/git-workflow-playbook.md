<!--
[INPUT]: 授权范围、分支和差异。
[OUTPUT]: 核对暂存、合并范围与决策历史，限定失败后的只读检查。
[POS]: 由技能入口按需引用。仅约束当前动作。
[PROTOCOL]: Update this header on change, then check AGENTS.md
-->
# Git boundaries

Inspect the branch, worktree, staged and unstaged changes, untracked files and upstream. Preserve unrelated work. Inspecting, editing or testing gives no permission to commit, merge, push or tag.

- For an authorized commit, stage only reviewed paths or hunks. Recheck the index. Keep credentials, task progress, logs and local evidence private. Include durable decisions and the matching index only within scope.
- For a merge, compare the merge base and both tips. Check conflicts, mixed artifacts, competing decisions and stale approvals. Recheck after a revision change.
- Follow project branch and message conventions. Optional checks cover starting index (G0), staged scope (G1), message (G2), upstream (G3) and merge boundary (G4). If a stage fails, inspect the status and staged diff. Never infer authorization from command text. Follow the target repository’s message rules.
