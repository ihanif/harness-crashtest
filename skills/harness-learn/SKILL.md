---
name: harness-learn
description: Turn one real harness failure into an eval case, fix the harness, and keep the fix only if the full suite passes with no regressions.
disable-model-invocation: true
---

# Harness learn

The harness improves from its own failures, one per run of this skill: trace → red case → patch → gate. A fix the gate rejects is reverted, never kept "for now".

Needs `HARNESS.md`, traces under `.harness/traces/`, and an eval suite with a baseline (from `/harness-scaffold`). Get the user's OK for eval spend once per session (cases × trials × per-run budget).

## Steps

1. **Pick one failure.** Sources, in order: what the user reports; `evals/last.json` failures; traces. In traces, a failure is a run with no `done` row, a `refusal`, a budget stop, repeated `tool_denied` or `stop_blocked` rows, or a `done` whose output breaks a Success criterion. Pick the one with the highest cost to the user. Done when you can state it in one sentence with the run id ("run a1b2: published 3 listings priced below landed cost").

2. **Make it red.** Write a case that reproduces the failure: task and fixture rebuilt from the trace's first message and tool outputs, `"source": "trace:<run id>"`, and a grader that names the broken property. Run only that case (`--only <id>`). Done when it fails on the current harness for the stated reason. A case that passes has not captured the failure: sharpen the fixture or the grader, do not move on.

3. **Find the layer.** Read the trace around the failure and name the harness layer that owns it:
   - tool description or schema misled the model
   - tool returned too little, too much, or unparsed output
   - tier or policy allowed or blocked the wrong call
   - missing hook (no stop check, no guard)
   - context: compaction lost a fact, system prompt missing a rule
   - budget, effort or model choice
   Also ask whether a component is now in the way and removing it is the fix (BP-L4). Done when you have one hypothesis with the trace line that supports it.

4. **Patch the smallest thing in that layer.** One change, committed or stashed so it can be reverted cleanly.

5. **Gate.** Run the full suite with the baseline. Keep the patch only when the new case passes and the gate reports no regressions. Otherwise revert it and return to step 3 with the next hypothesis; after three rejected patches, stop and report what you tried.

6. **Record.** Run the suite with `--update-baseline`. Append to `.harness/LEARNINGS.md`: date, run id, failure, layer, change, case id. If the lesson is general (it would apply to other harnesses), say so to the user; it belongs in the spec's Never list or in the team's skill set.

## Report

One paragraph: the failure, the case that now guards it, the change, pass rate before and after, eval spend.
