<!--
[INPUT]: 实验条件、正确性用例和实际观测。
[OUTPUT]: 比较效果并判断是否继续。
[POS]: 由技能入口按需引用。仅约束当前动作。
[PROTOCOL]: Update this header on change, then check AGENTS.md
-->
# Measured optimization

Freeze a user outcome, metric, unit, direction, target, minimum effect, sample size and attempt budget. Hold fixture, environment, hardware, aggregation, cache state and harness constant. Keep raw observations and matching correctness cases.

Change one hypothesis at a time. For attribution, apply the ablation procedure in the engineering principles. Never disable safeguards. A pairwise speedup alone cannot establish attribution.

Fill two copies of the [measurement template](../assets/measured-benchmark-template.json) with real observations and absolute evidence paths. Run `python scripts/compare_benchmark_results.py --baseline before.json --candidate after.json --pretty`.

Read the decision. Correctness regression takes priority over speed. Rebaseline if conditions change. Inadequate samples, unresolved manual checks or an uncalibrated proxy leave the effect open. A local `keep` means meaningful improvement within scope. Check the target separately. Stop at target, budget exhaustion or lack of progress. A rollback suggestion never authorizes destructive changes.

When explicitly saving a baseline, choose a new label and location. Never promote a local result to a CI threshold automatically.
