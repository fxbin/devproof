<!--
[INPUT]: 授权范围、分支和差异。
[OUTPUT]: 核对暂存、提交范围、文件对象和决定变更。
[POS]: 由技能入口按需引用。仅约束当前动作。
[PROTOCOL]: Update this header on change, then check AGENTS.md
-->
# Git boundaries

Inspect the branch, worktree, staged and unstaged changes, untracked files and upstream. Preserve unrelated work. Inspecting, editing or testing gives no permission to commit, merge, push or tag.

- For an authorized commit, stage only reviewed paths or hunks. Recheck the index. Keep credentials, task progress, logs and local evidence private. Include durable decisions and the matching index only within scope.
- For a merge, compare the merge base and both tips. Check conflicts, mixed artifacts, competing decisions and stale approvals. Recheck after a revision change.
- Follow project branch and message conventions. Optional checks cover starting index (G0), staged scope (G1), message (G2), upstream (G3) and merge boundary (G4). If a stage fails, inspect the status and staged diff. Never infer authorization from command text. Follow the target repository’s message rules.

## File exceptions

Run `python -B scripts/artifact_boundary_guardrail.py --repo REPO --base-ref BASE --head-ref HEAD`. Read the actual diff. The check uses committed guide entries, static JSON reads in Node package scripts and file modes. Keep private records out. A hold on ambiguous material requires inspection.

Only for a durable file you reviewed, pass `--promotion-file FILE` (G4 uses `--artifact-promotion-file FILE`). Use the report’s full `revision` and the exact `path` and Git `blob` from its changed files.

```json
{"revision":"<full commit>","promotions":[
  {"path":"docs/format.md","blob":"<Git object ID>","rationale":"Published file format","verifier":"Local source review"}
]}
```

An ancestor’s exception applies only at the same path with the same content and mode. Recheck changed files. Replace unbound lists after inspection. This is a file classification, never an independent approval or permission to merge.
