# Session handoff

Use a short message by default. Write a file only when requested or required by the project. Do not send it to anyone without permission.

- Goal and current decision, including explicit limits on edits, release or external actions.
- Working branch, revision, changed paths and unrelated edits to preserve.
- Last command, observed result, environment and uncovered behavior. Reference durable logs without credentials or personal data.
- Blocker or unresolved decision, then the smallest useful next check and when to stop.

On resumption, inspect the current diff, branch, target and live state first. Reconcile any mismatch with the checkpoint. Never replay a previous write or a stale automation instruction blindly.
