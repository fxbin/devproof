# Measured optimization

Identify the bottleneck from evidence. When attribution across multiple changes is in scope, use the [ablation study](engineering-principles.md#ablation-study) to estimate each optional contribution. The pairwise comparator below cannot establish attribution on its own.

Freeze one user-visible outcome, metric, direction, unit, target, minimum meaningful delta, sample count and attempt budget. Keep fixture, device, environment, harness, cache state and aggregation comparable. Include a correctness check for the affected journey. Rebaseline if the setup changes.

1. Establish a measured baseline. Keep raw samples. Mark unstable or insufficient observations inconclusive. A proxy needs calibration against the user outcome.
2. Change one hypothesis per round. Re-run the same correctness checks and measurements. Stop at the requested target, budget limit or lack of meaningful progress. Report actual values and attempts.
3. Optionally fill two copies of [the report template](../assets/measured-benchmark-template.json) with real data. Replace example fields and use absolute paths to raw observations. From the skill directory run:

```sh
python scripts/compare_benchmark_results.py --baseline before.json --candidate after.json --pretty
```

Read the JSON decision. A successful process exit means the comparison ran. A correctness regression takes precedence over faster results. A local `keep` indicates a meaningful gain, not necessarily the requested target. `stop` indicates no useful change. `retry` needs better evidence within budget. `rollback` recommends discarding the regression within the authorized scope. Preserve unrelated edits. Never change a CI threshold from a local result alone.
