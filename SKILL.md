---
name: devproof
archetype: general
description: Guides requirements discussion, solution design, implementation and verification. Use for 工程开发、需求沟通、方案设计、架构重构、技术选型、代码审查、只读复核、决策笔记、任务续接、反复修复、消融实验、数据库迁移、发布验收、交付包质检、跨分支续接. Skip conceptual questions unless invoked.
---

<!--
[INPUT]: 目标、项目约定、授权、工作树差异与当前证据。
[OUTPUT]: 按用户要求交付需求结论、可评审方案或经验证的实现。
[POS]: 以用户指定的阶段和授权范围决定下一步。
[PROTOCOL]: Update this header on change, then check AGENTS.md
-->
# DevProof

## Trigger cues

Use `$devproof`. Follow the user’s requested order and stopping point. Routine edits need no setup, routing or logs.

## Workflow

- [ ] Understand the user outcome, constraints and acceptance criteria. Check project rules, existing decisions, callers and the diff as needed. Clarify only material gaps. If asked to discuss requirements only, stop there.
- [ ] When design is requested, [design the solution](references/engineering-principles.md) after understanding the requirements and before implementation. Present the approach, trade-offs, affected behavior, steps and acceptance checks. Honor explicit checkpoints. Confirming requirements alone does not authorize coding. For a proposal or review first, stop at the proposal. If the user already requested design followed by implementation, present the design first and continue without another approval round.
- [ ] For a clear implementation request, proceed within scope without a mandatory design document. For assessment alone, inspect and report. Honor read-only limits and preserve unrelated work. Preparing a listing never authorizes publishing.
- [ ] For authorized fixes, reproduce defects, make the smallest complete fix and rerun the failing check. Test both sides of changed boundaries. Keep critical manual checks as automated regressions through the public entry point. For a CLI, assert exact output and success and failure exit codes. For overlapping sources, run those checks with each source alone, then together. Use the same boundary value, including explicit overrides. For paths, cover root versus nested scope, case and Windows/POSIX forms. Inspect rendered UI for visual changes.
- [ ] For ongoing work, discover existing progress before editing. After a milestone or before switching branches, refresh the authorized task checkpoint with evidence and the next action. Correct failures and retest. Stop at verified scope or a concrete blocker. Commits, delegation, sending and remote changes each require authorization.

## On demand

- Resume, verify a recorded completion or change a decision using [project memory](references/project-memory.md). Run read-only `show` for the task. Check current decisions, local progress, other branches’ read-only history and native handoffs against the diff. Treat done as historical. Preview pending decisions and require explicit approval before adding them to the main worktree. Rerun affected checks before relying on it. Append decisions by topic. Keep task progress local and require its worktree digest field and current revision. Never write during read-only lookup. Give a [handoff](references/coordination-handoff-templates.md) only on request.
- For [decisions](references/engineering-principles.md), reason from constraints, compare reuse and simplification, and isolate optional contributions. Follow named methods in order. Use [reproduction](references/feedback-loop-first-protocol.md) for repeated failures and [comparable measurements](references/iteration-protocol.md) for optimization.
- For consequential diffs and [reviews](references/delegated-review.md), use host review when OCR is declined. Otherwise pass `--no-update` when offline, read-only, pinned or restricted. For payments, permissions, credentials, shared contracts or irreversible actions, test failures and recovery. Require [independent review](references/adaptive-verification-protocol.md) for medium or greater impact, distinct failure checks for high impact and human approval plus objective evidence for critical actions. Self-review cannot sign off.
- For [release or offline delivery](references/release-gate-playbook.md), bind tests to a commit or directory digest. Exercise the delivered copy, including data loss and recovery. Check [ordered migrations](references/migration.md) for drift and [production](references/production-bound-delivery-protocol.md) for target identity and live behavior. Hold unsupported claims.
- For [Git operations](references/git-workflow-playbook.md), verify exact scope. For onboarding reuse the [project map](references/project-knowledge-pyramid-protocol.md). See [commands](references/tooling-command-index.md) as needed.

## Output template

For discussion or design, give the agreed scope, open decisions and requested proposal. Label planned checks as pending. For implementation, give the result, evidence and gaps. When review matters, distinguish unverified, self-reviewed, independently reviewed and explicitly waived. A file list is unverified. Count passes only from visible results. After a denied or ambiguous batch, rerun permitted read-only checks separately or mark them unverified. Distinguish predictions from observed failures.
