---
name: devproof
archetype: general
description: Evaluates engineering designs, reviews code changes and verifies evidence. Applies first principles to feature design and technology choices, ablation studies to effect attribution and Occam's razor to overengineering. Uses OpenCodeReview delegation for Git diffs, PR/MR reviews and high-impact changes. Checks production rollouts, database migrations, performance experiments, recurring failures, independent review and handoffs. Use for 功能设计、技术选型、第一性原理、消融实验、奥卡姆剃刀、过度设计、代码审查、上线验收、数据库迁移核对、量化优化、反复修复失败、独立复核、会话交接. Skip routine edits and conceptual explanations.
---

<!--
[INPUT]: 用户目标、项目约束和可验证证据。
[OUTPUT]: 提供方案依据、核查结果和未验证范围。
[POS]: 技能入口。按任务选择工程原则与验证指引。
[PROTOCOL]: Update this header on change, then check AGENTS.md
-->
# DevProof

## When to use

Use the project's instructions and tools first. For an ordinary change, work directly and run the smallest meaningful check. A framework name, number of files or request for tests alone adds no process. If explicitly invoked for a simple task, keep it simple.

## Workflow

- [ ] Inspect the request, current diff and actual environment. Preserve prior authorization, read-only limits and unrelated changes. Ask only when a missing fact changes the safe action and cannot be discovered locally.
- [ ] Choose checks by consequence. Read only the matching notes below. Combine them when risks overlap. Skip the table for routine work. No role selection, planning files or routing command is required.
- [ ] Within scope, reproduce or measure, make the smallest coherent change if requested, then repeat the relevant check. If evidence conflicts, resolve it or narrow the claim. Stop before an unauthorized action.

## Engineering decisions

Use [engineering principles](references/engineering-principles.md) when a decision depends on assumptions, attribution or complexity. Apply the relevant method without asking the user to name it.

- For feature design and technology choices, start from first principles and use Occam's razor to choose the simplest complete option.
- For optimization, locate the bottleneck first. Use an ablation study to isolate optional contributions only when attribution is requested or necessary and within scope. Honor opt-outs. For recurring failures, test the underlying assumption by varying one condition.
- For refactoring and code review, test whether removing a layer preserves required behavior and safeguards. Keep the review scope and evidence checks below.

## Verification

| Situation | Check |
|---|---|
| Release readiness, live configuration or deployed behavior | [Production](references/production.md) |
| Data or schema change, divergent history or rollback | [Migration](references/migration.md) |
| Numeric optimization, baseline comparison or bounded trials | [Measurement](references/measurement.md) |
| Same failure recurs after a fix | [Debugging](references/debugging.md) |
| Code review, PR/MR, independent assessment or high-impact code change | [Review](references/review.md) |
| Requested transfer or interrupted work to resume | [Handoff](references/handoff.md) |

## Code review default

For an authorized Git diff, follow the review guide and run [the delegated review helper](scripts/delegate_review.py) with the confirmed scope. OpenCodeReview supplies paths and rules. The host inspects the diff and reports coverage.

- Skip the helper if the user declines OCR. If it is unavailable, disclose the gap and review within scope using host tools. Never switch to native OCR automatically.
- Pass `--no-update` for read-only work, offline use, pinned versions or restrictions on updates, network or cache writes.
- Otherwise, the first eligible review each local day checks npm for a newer OCR release. Only a verified copy enters the private cache. The original installation remains available.

## Output

For a design choice, give the deciding constraint and how to test it. For verification, lead with the result, the check actually run and any material gap. For a release decision, state what can proceed and what remains on hold. A local test cannot establish live behavior. Never imply that self-review was independent. No approval, deployment, commit, message or other external action follows from a check alone.
