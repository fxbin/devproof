<!--
[INPUT]: 可观察的失败和可重复输入。
[OUTPUT]: 建立复现、修复与公开入口的持久回归检查。
[POS]: 由技能入口按需引用。仅约束当前动作。
[PROTOCOL]: Update this header on change, then check AGENTS.md
-->
# Feedback Loop First Protocol

Use this protocol for bugs, regressions, performance issues, repeated
failures, and root-cause work.

## Goal

Build a fast enough pass/fail signal before diagnosis or patching. Use that signal to eliminate competing explanations.

## Required Loop Order

Try to establish the feedback loop in this order:

1. failing test at the seam that reaches the bug
2. HTTP or CLI script with fixture input and expected output
3. headless browser script with DOM, console, or network assertions
4. captured trace or real payload replay
5. throwaway harness around the smallest executable code path
6. stress, property, fuzz, bisection, or differential loop for flaky behavior
7. human-in-the-loop script only when no agent-runnable path exists

## Loop Quality

Before moving to hypotheses, check:

- the loop reproduces the user-described symptom, not a nearby failure
- the signal is deterministic enough to guide work
- the assertion targets the failure mode, not just "did not crash"
- the loop is reasonably fast for repeated runs
- original evidence is preserved so the final fix can be rechecked
- for numeric optimization, the metric tracks the user outcome; calibrate a
  proxy with comparable raw evidence before using it to decide improvement
- a passing generic score does not invalidate a concrete user symptom; measure
  the affected journey, region, and phase when the current signal misses it

## Hypothesis Discipline

After the loop exists:

1. list 3 to 5 ranked, falsifiable hypotheses when the cause is not obvious
2. state the prediction for each hypothesis
3. test one variable at a time
4. tag temporary instrumentation with a unique cleanup prefix
5. convert the minimized repro into a regression test when a correct seam exists

## Preserve the acceptance check

Keep a runnable regression in the project suite when edits are allowed. Exercise the public boundary that failed. For a CLI, invoke the real executable with a temporary fixture. Assert the exact list, a valid request, an invalid request, diagnostics and exit codes. Check each command separately so that a later success cannot hide a failure.

If two sources can supply the same value, use one fixture per source, then check precedence when both exist. Choose a value that exercises the changed rule. Run the saved tests against the old and corrected behavior. If tests cannot be saved, describe the gap.

## Stop Conditions

Stop and report a blocker when:

- no repro, trace, log, fixture, or executable signal is available
- the next step would be speculative patching
- the only available seam would create a misleading test
- production instrumentation or destructive access is needed

## Completion Evidence

When active, completion must name:

- feedback loop type
- repro command or evidence source
- observed failure before the fix
- verification after the fix
- regression test or reason a correct seam does not exist
- temporary instrumentation cleanup status
