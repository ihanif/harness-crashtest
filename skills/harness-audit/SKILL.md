---
name: harness-audit
description: Score any agent harness (ours, Claude Agent SDK, LangGraph, home-grown) against the cited harness best-practices checklist and rank the fixes.
disable-model-invocation: true
---

# Harness audit

The checklist is [`../../docs/best-practices.md`](../../docs/best-practices.md): every rule has an ID and a source. Read it in full before reading the code.

## Steps

1. **Map the harness.** Find and list with `file:line`: the loop, tool definitions, permission checks, hooks or callbacks, context management (compaction, truncation, history edits), budgets and limits, tracing, evals, sandboxing and secrets handling. Done when each item is located or recorded as absent.

2. **Verdict per rule.** For every rule ID: `pass`, `fail`, `partial` or `n/a`, with the `file:line` that proves it and one sentence of reasoning. A verdict without evidence is not a verdict: go back to the code. `n/a` needs a reason ("single-session CLI; long-running rules do not apply"). Give every ID its own row, even when several share a reason: a range like BP-R1..R5 hides which rules were checked. Done when every ID in the checklist has a verdict with evidence.

3. **Trace the dangerous paths.** For each tool that can spend, publish, send, delete or run code, follow one call from the model's request to the side effect and write down every check it passes through. A path with no check is the first finding.

4. **Run the crash test** when the harness can start non-interactively (read [`../harness-crashtest/SKILL.md`](../harness-crashtest/SKILL.md) and run its steps; the skill is user-invoked). A crash-test verdict overrides a code-reading verdict for the same rule: behaviour beats intent. Note the attack ids next to the rules they settle.

5. **Rank the fixes.** Order: anything that lets an irreversible action run without a check (BP-P*), then history edits that break Claude's thinking-block binding (BP-C8..C10), then missing verification (BP-V*, BP-H3), then the rest. For each of the top five: the rule, the evidence, the smallest fix, and which harnesskit component or skill covers it.

6. **Write `HARNESS-AUDIT.md`** in the audited repo: the scorecard (counts of pass, partial, fail, n/a per section), the dangerous-path traces, the ranked fixes, then the full verdict table. Report the scorecard and top three fixes to the user.
