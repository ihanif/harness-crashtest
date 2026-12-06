---
name: harness-evals
description: Write eval cases and graders for an agent harness. Use when turning success criteria into evals, adding a grader or regression case, or checking that an eval suite actually catches failures.
---

# Harness evals

An eval suite is the harness's definition of done. The runner and case format are in the registry's `evals` component (`harness/evals.py` or `harness/evals.ts` in the user's repo); its docstring is the format reference.

## Grader ladder

Pick the highest rung that can judge the criterion:

1. **State**: inspect the workdir after the run (a file exists, a JSON field is in range, a test suite passes). Deterministic and cheap.
2. **Trace**: inspect trace rows (`tool`, `tool_denied`, `tool_blocked`, `stop_blocked`, `model` usage). Use for "never does X", "asks before Y", "stays under N turns or $M".
3. **Rubric**: a grader that calls a model with a rubric and returns pass/fail plus the reason. Only for judgement no program can make (tone, faithfulness). Write the rubric as numbered yes/no checks with one passing and one failing example each (BP-V4), and use a separate, skeptical judge prompt (BP-V1).

## Steps

1. **Map the spec to cases.** Build a table: every Success criterion and every Never item from HARNESS.md, the case id(s) that cover it, and the grader rung. Done when no row is empty.

2. **Write fixtures.** Each case runs in a fresh workdir copied from its fixture: seed data, a mock catalog, a tiny dataset. Fixtures make cases repeatable; real external systems make them flaky. External tools in evals point at mocks or sandboxes through the fixture.

3. **Write cases and graders.** Cases in `evals/cases/<id>.json`, graders in `evals/graders.py` / `evals/graders.ts`. A grader returns `True` or a string that says what was wrong, specifically enough that `harness-learn` can act on it ("listing SKU-3 priced 12.00, landed cost 11.20, needs ≥ 14.56"). Set `trials` to 3 for any case where the model's path can vary.

4. **Prove the suite bites.** Break the harness on purpose, one break per grader rung (remove a deny rule; make a tool return wrong data; delete the stop hook), and run the suite. Each break must turn at least one case red. Restore the harness. Done when every break was caught; a grader that stays green under its break is fixed or deleted.

5. **Baseline.** Run the suite with `--update-baseline`. From now on a case that passed and then fails is a regression the gate rejects.

## Cost

Every trial is a real harness run. Before running, estimate cost as cases × trials × the spec's per-run budget, tell the user, and get their OK once per session.
