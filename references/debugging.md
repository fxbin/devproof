# Recurring failures

Use [first principles](engineering-principles.md#first-principles) to separate the required behavior from assumptions behind earlier patches.

1. Reproduce the smallest failing user action or use a trace from the affected version. Check the environment, inputs and revision before comparing runs. If reproduction is impossible, say which observation is missing.
2. List what the last fix predicted and what actually happened. Find the first point where the observed state diverges from the expected one. Change one variable to distinguish plausible explanations.
3. Fix the cause within scope. Run the original reproducer, a nearby success case and a regression check that would have failed before the fix.
4. If the same failure returns, stop repeating the patch. Revisit the assumption contradicted by the trace. Keep useful evidence, redact secrets and preserve the user's changes.

Example: if clearing a filter works until an earlier request completes, force the responses to arrive out of order. Verify both the restored list and the selected filter after the late response.
