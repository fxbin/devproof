# Production checks

Start with the claim. A readiness review permits inspection within scope. Changing a deployment, sending a message, creating a real transaction or writing production data requires authority for that action.

- Identify the exact account, environment, resource and intended revision using current read-only evidence. Resolve stale IDs before diagnosing access. Never copy secrets into the report.
- Before rollout, check the actual diff, relevant tests, compatibility, rollback owner, recovery procedure and stop signals. Identify the last known good version. For staged rollout, check the exposed cohort and error budget before expanding.
- After deployment, confirm the active revision, configuration and required migrations on the target. Exercise the affected path through the live entry point using a safe probe. A passing health check alone cannot verify a callback, write or background job.
- Separate what passed locally, what is active remotely and what a real request proved. Hold the affected claim for missing evidence, wrong identity, drift or regression. Report which observation would resolve the gap. Only perform an authorized recovery.

Example: a signed test callback verifies handler logic. Without a matching live provider event and resulting state transition, keep live payment confirmation open.
