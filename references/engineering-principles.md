<!--
[INPUT]: 项目约束、实现选项、可复现实验和现有保护措施。
[OUTPUT]: 给出方案依据、条件贡献或可安全简化的范围。
[POS]: 供设计、测量、排障与审查按需引用。无状态写入。
[PROTOCOL]: Update this header on change, then check AGENTS.md
-->
# Engineering principles

Check active decisions first. Apply only relevant methods, in the requested order. Separate quoted examples, exclusions and actual work. An empty reading list never waives checks.

## First principles

Start with a user outcome and a test that could disprove success. Separate hard constraints from implementation assumptions. Resolve dependencies upstream first. Compare reuse with the smallest complete alternative. For slow search, trace a request and measure query cost before adding a cache. Preserve explicit technology choices. Execute only approved steps. For recurring failures, vary one condition at the first broken invariant.

## Ablation study

Freeze the metric, threshold, correctness checks, samples, budget, device, inputs, versions and initial state. Use the original baseline for total gain. For each optional factor, measure the full candidate without it, then restore it. Never remove safeguards. Use isolated, authorized trials. Respect requests to use existing data only.

For latency, subtract the full value from the value without the factor. Reverse for higher-is-better metrics. State units, conditions and uncertainty. Compare each factor with the other on and off to expose interaction. Conditional effects need not add to total gain. Avoid attribution without matched comparisons. Noise, changed conditions or correctness failures preclude adoption claims.

## Occam's razor

Trace callers. Compare behavior with and without the layer on identical success and failure cases. Preserve security, integrity, compatibility and recovery even for a single caller. Prefer the simpler proven equivalent. Separate unproven simplification ideas from reproducible defects.
