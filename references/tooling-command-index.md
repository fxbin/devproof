<!--
[INPUT]: 明确的检查目标与指定的文件路径。
[OUTPUT]: 列出资料、文件清单和工程核对命令。
[POS]: 由技能入口按需引用。仅约束当前动作。
[PROTOCOL]: Update this header on change, then check AGENTS.md
-->
# Optional commands

Use Python 3.11+ in the skill directory. Supply absolute paths for another project. Run only the needed command.

| Question | Command after `python -B scripts/` |
|---|---|
| Which references are relevant? | `route_request.py --text "检查数据库迁移"` |
| Is the package valid, including tests? | `validate_devproof.py --pretty` |
| Which decision and task are current? | `project_memory.py --repo REPO show` |
| Are notes consistent? | `verify_agent_notes.py --repo-root REPO` |
| What does review cover? | `delegate_review.py --repo REPO --from BASE --to HEAD --no-update` |
| Are histories aligned? | `check_migrations.py --local LOCAL.json --remote REMOTE.json` |
| Does the [contract](../assets/contract-spec-template.json) have both acceptances? | `verify_action.py --check contract-lock --contract-spec SPEC.json` |
| Which added lines need complexity review? | `verify_action.py --check yagni --diff-file CHANGE.diff` |
| Is an offline copy identical? | `verify_action.py --check delivery --delivery-dir DIR --expected-digest DIGEST` |
| What is staged? | `git_workflow_guardrail.py --repo REPO --stage G1` |
| Is a branch carrying local files? | `artifact_boundary_guardrail.py --repo REPO --base-ref BASE --head-ref HEAD` |
| Is a [completion record](../assets/completion-evidence-template.json) consistent? | `verify_completion_evidence.py --evidence RECORD.json` |
| Does a measured gain hold? | `compare_benchmark_results.py --baseline BEFORE.json --candidate AFTER.json` |
| Save an authorized local baseline | `register_benchmark_baseline.py --workspace OUTPUT --label NEW --report REPORT.json` |

A complexity scan returns hints only. Acceptance fields cannot establish signer identities. The `release-gate` check in `verify_action.py` identifies requests for assessment only. For the package gate use the release playbook. For authorized decision and progress writes see the [example](../assets/project-memory-example.md).
