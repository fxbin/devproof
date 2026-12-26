---
name: devproof
archetype: general
description: Guides development, engineering decisions, task resumption and verification. Use for 工程开发、架构重构、技术选型、代码审查、只读复核、决策笔记、任务续接、反复修复、消融实验、数据库迁移、发布验收. Skip conceptual questions unless invoked.
---

<!--
[INPUT]: 目标、项目约定、授权、工作树差异与当前证据。
[OUTPUT]: 落实请求，说明已验证范围和缺口。
[POS]: 宿主直接执行。仅按实际后果查阅资料。
[PROTOCOL]: Update this header on change, then check AGENTS.md
-->
# DevProof

## Trigger cues

Use `$devproof`. Answer explanations directly. Routine edits need no setup, routing or logs.

## Workflow

- [ ] Check the diff, callers and project rules. Respect planning-only requests. Preserve unrelated work. Honor read-only and other limits per action. Ask about consequential facts unavailable locally.
- [ ] Reproduce defects, make the smallest complete fix and rerun the failing check. Test both sides of changed boundaries. Keep critical manual checks as automated regressions through the public entry point. For a CLI, assert exact output and success and failure exit codes. For overlapping sources, run those checks with each source alone, then together. Use the same boundary value, including explicit overrides. For paths, cover root versus nested scope, case and Windows/POSIX forms. Inspect rendered UI for visual changes.
- [ ] Apply each relevant check below. Correct failures and retest. Stop at verified scope or a concrete blocker. Commits, delegation, sending and remote changes each require authorization.

## On demand

- Resume, verify a recorded completion or change a decision using [project memory](references/project-memory.md). Check the main worktree’s current decision against this worktree’s task and diff. Treat done as historical. Preview pending decisions and require explicit approval before adding them to the main worktree. Rerun affected checks before relying on it. Append decisions by topic. Keep task progress local and require its worktree digest field and current revision. Never write during read-only lookup. Give a [handoff](references/coordination-handoff-templates.md) only on request.
- For [decisions](references/engineering-principles.md), reason from constraints, compare reuse and simplification, and isolate optional contributions. Follow named methods in order. Use [reproduction](references/feedback-loop-first-protocol.md) for repeated failures and [comparable measurements](references/iteration-protocol.md) for optimization.
- For consequential diffs and [reviews](references/delegated-review.md), use host review when OCR is declined. Otherwise pass `--no-update` when offline, read-only, pinned or restricted. For payments, permissions, credentials, shared contracts or irreversible actions, test failures and recovery. Require [independent review](references/adaptive-verification-protocol.md) for medium or greater impact, distinct failure checks for high impact and human approval plus objective evidence for critical actions. Self-review cannot sign off.
- For [release](references/release-gate-playbook.md), verify revision and recovery. Check [ordered migrations](references/migration.md) for drift and [production](references/production-bound-delivery-protocol.md) for target identity and live behavior. Hold unsupported claims.
- For [Git operations](references/git-workflow-playbook.md), verify exact scope. For onboarding reuse the [project map](references/project-knowledge-pyramid-protocol.md). See [commands](references/tooling-command-index.md) as needed.

## Output template

Give the result, evidence and gaps. Count passes only from visible results. After a denied or ambiguous batch, rerun permitted read-only checks separately or mark them unverified. Distinguish predictions from observed failures.
