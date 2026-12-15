<!--
[INPUT]: 项目约束、实现选项、可复现实验和现有保护措施。
[OUTPUT]: 给出方案依据、条件贡献或可安全简化的范围。
[POS]: 供设计、测量、排障与审查按需引用。无状态写入。
[PROTOCOL]: Update this header on change, then check AGENTS.md
-->
# Engineering principles

Use the relevant section only. Reason from project evidence even when the user never names a method. No mandatory questionnaire, file or extra phase.

## First principles

For a feature, technology choice or optimization, identify the user-visible result and a check that could disprove success. Separate measured facts and binding requirements from assumptions about the current implementation. Respect explicit technology choices. If starting fresh under the same constraints, what is the smallest complete solution? Compare it with reuse of what already exists.

For example, a slow search does not establish a need for Redis. Trace one slow request. If it waits on a database scan, compare a query change with the current path before accepting cache invalidation and operational costs. If Redis is required, test what can actually be cached and how fresh it must stay.

When a fix repeatedly fails, locate the first violated invariant. Vary one input or timing condition to distinguish competing explanations. Stop extrapolating when the trace is missing.

## Ablation study

Use ablation when the question is which optional factor contributes to an outcome. A single before/after comparison can measure the whole change. It cannot apportion a combined gain.

1. Fix the outcome, metric direction, meaningful threshold, sample plan, correctness checks and budget. Keep the original baseline for total gain and the full candidate as the reference for removals.
2. In an authorized, isolated setting, disable one optional factor from the full candidate. Restore it before testing the next. Hold all other factors, inputs, versions, device and initial state fixed. Repeat comparable runs and retain raw samples. Never disable required safeguards or experiment on live traffic without authorization.
3. For lower-is-better metrics, subtract the full value from the value without the factor. Reverse that subtraction for higher-is-better metrics. Report the sign, units, conditions and uncertainty. Treat effects within noise, changed conditions, missing comparisons or failing correctness checks as inconclusive for adoption.
4. If interaction matters and budget permits, measure both factors off as well. Compare the effect of one with the other on and off. Never add conditional effects to infer total gain. Stop at the agreed limit. If isolation is impossible, report the combined result only.

Illustrative cold-load LCP in seconds, with compression and priority enabled, is 2.6. Without compression it is 3.3. Without priority it is 2.9. With both off it is 3.5. Compression saves 0.7 with priority enabled and 0.6 with priority disabled. These simulated medians alone establish neither stability nor a production gain.

## Occam's razor

For design, implementation, refactoring or review, test whether an existing path can satisfy the same current requirements with fewer dependencies, states and failure modes. Trace callers and remove one abstraction mentally or in a reversible local trial. Compare both paths against the same acceptance and failure cases, including security, data integrity, compatibility and recovery.

Prefer the simpler equivalent. Keep a layer that enforces a real constraint, even if it has only one caller. If equivalence is unverified, name the missing check. In review, separate optional simplifications from reproducible defects. Do not change code in a read-only review.
