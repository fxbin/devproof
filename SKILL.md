---
name: devproof
archetype: general
description: Reviews code changes and verifies engineering evidence. Uses OpenCodeReview delegation for Git diffs, PR/MR reviews and high-impact changes. Checks production rollouts, database migrations, performance experiments, recurring failures, independent review and handoffs. Use for 代码审查、上线验收、数据库迁移核对、量化优化、反复修复失败、独立复核、会话交接. Skip routine edits and conceptual explanations.
---

# DevProof

## When to use

Use the project's instructions and tools first. For an ordinary change, work directly and run the smallest meaningful check. A framework name, number of files or request for tests alone adds no process. If explicitly invoked for a simple task, keep it simple.

## Workflow

- [ ] Inspect the request, current diff and actual environment. Preserve prior authorization, read-only limits and unrelated changes. Ask only when a missing fact changes the safe action and cannot be discovered locally.
- [ ] Choose checks by consequence. Read only the matching notes below. Combine them when risks overlap. Skip the table for routine work. No role selection, planning files or routing command is required.
- [ ] Within scope, reproduce or measure, make the smallest coherent change if requested, then repeat the relevant check. If evidence conflicts, resolve it or narrow the claim. Stop before an unauthorized action.

| Situation | Check |
|---|---|
| Release readiness, live configuration or deployed behavior | [Production](references/production.md) |
| Data or schema change, divergent history or rollback | [Migration](references/migration.md) |
| Numeric optimization, baseline comparison or bounded trials | [Measurement](references/measurement.md) |
| Same failure recurs after a fix | [Debugging](references/debugging.md) |
| Code review, PR/MR, independent assessment or high-impact code change | [Review](references/review.md) |
| Requested transfer or interrupted work to resume | [Handoff](references/handoff.md) |

## Code review default

For an authorized Git diff, follow the review guide and run [the delegated review helper](scripts/delegate_review.py) with the confirmed scope. It asks OpenCodeReview for paths and rules. The host must inspect the diff and report coverage. Respect opt-outs. When unavailable, disclose the gap and review within scope using host tools. Never switch to native OCR automatically.

## Output

Lead with the result, the check actually run and any material gap. For a release decision, state what can proceed and what remains on hold. A local test cannot establish live behavior. Never imply that self-review was independent. No approval, deployment, commit, message or other external action follows from a check alone.
