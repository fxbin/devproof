<!--
[INPUT]: 接口、权限和恢复成本。
[OUTPUT]: 区分宿主审查、独立核验和外部工具权限。
[POS]: 由技能入口按需引用。仅约束当前动作。
[PROTOCOL]: Update this header on change, then check AGENTS.md
-->
# Independent verification

If OCR is declined, skip all OCR calls, updates and delegation. Review the authorized diff directly. State which files and failure cases you checked and what remains uncovered. Preserve an explicit refusal of the review itself.

Inspect the real diff, callers and failure paths. Apply the strongest affected requirement even to a small mixed request. Unknown impact remains open until inspected. Framework names and proposed staffing have no bearing on risk.

| Consequence | Minimum evidence |
|---|---|
| Local and reversible, such as a label edit | Check the actual rendered state or behavior. |
| Shared behavior, such as a common filter | Reproduce the issue, exercise callers and obtain independent final review. |
| High impact, such as permissions | Add objective checks with distinct failure modes. Check success, denial, tenant isolation and recovery. Obtain independent review. |
| Critical, such as irreversible production deletion | Require explicit human approval, objective verification of identity and scope, tested recovery or acknowledged irreversibility, and independent scrutiny. |

Provide an authorized reviewer the acceptance criteria, exact artifact and constraints. Minimize persuasive context. Verify the reviewer examined the correct revision. Preserve disagreements, findings, evidence and residual risk. Another pass by the same model is self-review. Hold the affected claim when independence or other required evidence is missing.

Predict an observation that distinguishes competing explanations. Try a counterexample at a caller, boundary or failure path. Resolve disputes with reproducible evidence and the actual contract. Reviewer votes do not establish correctness. External AV v1 records can be checked with `validate_exchange` in `scripts/adaptive_verification_exchange.py`. Schema validity alone cannot establish independence.
