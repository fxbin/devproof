<!--
[INPUT]: 代码、目标资源和线上行为。
[OUTPUT]: 逐项核验真实交付依据。
[POS]: 由技能入口按需引用。仅约束当前动作。
[PROTOCOL]: Update this header on change, then check AGENTS.md
-->
# Production verification

Separate local checks, provider state and live behavior. Report each required result with its target, revision and evidence. Hold when a required result is unknown.

1. Resolve account, environment and canonical resource ID from a current provider read before diagnosing access. Check the required action across host permissions, API scopes, organization role and resource policy. Keep secrets local.
2. Confirm authorization, candidate diff, recovery owner, rollback and stop conditions. Compare migration histories and actual schema separately. Stop on unexpected remote entries, conflicting identities or extra pending changes. Never repair history merely to match names.
3. Preview the exact change when available. Only apply the authorized scope. Read back the active revision, configuration and applied migrations. Exercise the affected path safely and verify the resulting event, row or response. A stub or health check cannot establish a real callback. Use stable status codes or event identifiers for decisions, independent of translated labels.
4. If a connection fails after sending a change, mark the outcome unknown. Reconcile current state before retrying. For an operator handoff, provide directory, target, exact commands starting with read or preview, expected output, stop conditions and the nonsecret evidence needed to resume verification. Never ask for credentials in chat.
