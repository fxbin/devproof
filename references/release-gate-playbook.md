<!--
[INPUT]: 版本、检查记录和外部依赖。
[OUTPUT]: 区分证据检查、技能预检和上线判断。
[POS]: 由技能入口按需引用。仅约束当前动作。
[PROTOCOL]: Update this header on change, then check AGENTS.md
-->
# Release readiness

An assessment permits inspection only. Bind project tests, diff, approvals, recovery and residual risk to the candidate revision. Hold affected claims on missing, stale or conflicting evidence. Verify production separately.

- `python scripts/verify_completion_evidence.py --evidence FILE` checks record consistency. Resolve artifacts beside FILE. For an explicitly supplied v9.3 record in `.vidt/evidence/release/`, use the project root instead. Inspect `artifact_base`. Never search a second directory or implicitly select old evidence. Confirm execution, scope and freshness independently.
- `validate_devproof.py` runs isolated tests by default. `--structure-only` skips them and cannot support a release decision. The publisher checks version sync and requires a passing `run_benchmarks.py` before export.
- For DevProof itself, `python scripts/run_release_gate.py --completion-evidence FILE` also runs the isolated package benchmark. Pair trusted `--ci-version-file VERSION` and `--ci-sha "$GITHUB_SHA"` in CI. Mismatches block the gate. Only `--output-dir` saves a report. Neither decision triggers deployment or remediation.
