<!--
[INPUT]: 目标、限制和当前证据。
[OUTPUT]: 生成可携带的交接摘要。
[POS]: 由技能入口按需引用。仅约束当前动作。
[PROTOCOL]: Update this header on change, then check AGENTS.md
-->
# Session transfer

Return concise Markdown in chat by default. Write a document only at an authorized destination. Exclude credentials, private logs and speculative approvals.

- **Goal and limits**. State the outcome, exclusions and actions requiring permission.
- **Current facts**. Give the worktree, branch, revision and relevant uncommitted changes. Link the active decision and rationale.
- **Evidence**. List commands, observations, outcomes and gaps. Separate local, independent and production checks.
- **Resume**. Give the task ID, blocker and next safe action. Recheck the actual diff and decision before editing. Another checkout does not inherit local progress.

Example — Clearing search now restores all results in the regression test. Browser navigation remains untested. Reopen search and try the back button. Deployment is outside the request.
