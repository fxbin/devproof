<!--
[INPUT]: 目标、需求边界、授权顺序和可核实的工程约束。
[OUTPUT]: 给出可评审的方案、验证计划或工程取舍依据。
[POS]: 供设计、测量、排障与审查按需引用。无状态写入。
[PROTOCOL]: Update this header on change, then check AGENTS.md
-->
# Engineering principles

Check active decisions first. Apply only relevant methods, in the requested order. Separate quoted examples, exclusions and actual work. An empty reading list never waives checks.

## Requirements and solution design

1. Establish who needs what outcome, the current problem, constraints, exclusions and observable success. Use available project facts. Ask only about choices that change the solution. Respect requests to confirm requirements before designing.
2. Once the goal is clear, turn it into a proposal. Explain the recommended flow, affected components and data, what can be reused, and the main trade-off. Compare a viable alternative only when it changes the decision. Identify failure and recovery behavior where relevant.
3. Give the implementation sequence and concrete acceptance scenarios, including one failure path. Separate assumptions and unresolved decisions from agreed requirements. A short proposal in chat is sufficient unless the user asks for another format.
4. Stop at the requested checkpoint. A design-only request permits no implementation edits. Keep proposals out of confirmed decisions. If requirements change, revisit the affected design before coding. When execution is already authorized, show the proposal, implement within scope and report the actual checks.

Example: A teacher wants a second browser tab to preserve finalized comments. Clarify whether simultaneous editing is required. For a single editor, propose checking the saved revision before overwriting. Keep both drafts on conflict and offer export or reload. Test two tabs editing the same student, a different student and a failed save. If simultaneous edits must merge, revisit the design before implementation.

## First principles

Start with a user outcome and a test that could disprove success. Separate hard constraints from implementation assumptions. Resolve dependencies upstream first. Compare reuse with the smallest complete alternative. For slow search, trace a request and measure query cost before adding a cache. Preserve explicit technology choices. Execute only approved steps. For recurring failures, vary one condition at the first broken invariant.

## Ablation study

Freeze the metric, threshold, correctness checks, samples, budget, device, inputs, versions and initial state. Use the original baseline for total gain. For each optional factor, measure the full candidate without it, then restore it. Never remove safeguards. Use isolated, authorized trials. Respect requests to use existing data only.

For latency, subtract the full value from the value without the factor. Reverse for higher-is-better metrics. State units, conditions and uncertainty. Compare each factor with the other on and off to expose interaction. Conditional effects need not add to total gain. Avoid attribution without matched comparisons. Noise, changed conditions or correctness failures preclude adoption claims.

## Occam's razor

Trace callers. Compare behavior with and without the layer on identical success and failure cases. Preserve security, integrity, compatibility and recovery even for a single caller. Prefer the simpler proven equivalent. Separate unproven simplification ideas from reproducible defects.
