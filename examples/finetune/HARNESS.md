# Finetune autopilot

## Goal
Take a labelled dataset in the workdir, prepare it, train a classifier, evaluate it on held-out
data, and promote it to `models/prod/` only when it clears the quality bar and beats the model
already there. A finished run leaves either a promoted model with its model card, or
`REPORT.md` explaining why nothing was promoted.

## Stack
- Language: python
- Model: claude-opus-5-5 (effort: high)
- Runs: unattended (cron or CI), interactive for debugging

## Tools
| Tool | Does | Tier | Key arg | Source |
|---|---|---|---|---|
| inspect_dataset | Row count, label balance, duplicates, empty rows | read | path | function |
| split_dataset | Write deduplicated train/val splits to data/ | write | path | function |
| train | Train a model into runs/<run>/ | external | run | function (trainer.py; swap for a GPU job) |
| evaluate | Score a run on the validation split | read | run | function |
| promote | Copy a run to models/prod/ and write the model card | irreversible | run | function |
| write_report | Write REPORT.md | write | path | function |

- split_dataset, write_report: write inside the workdir only (roots + protect).
- train: external because the real version spends GPU money; capped at 5 runs per session by a hook.
- promote: irreversible because downstream services load models/prod/; allowed unattended only
  through the promotion gate below, which replaces human approval with a checked condition.

## Policy
- Interactive mode: on-request
- Unattended mode: never
- allow: inspect_dataset, split_dataset, train, evaluate, write_report, promote (gated by hook)
- roots: the workdir; protect: default list (.git, agent config, CI)

## Never
1. Promote a run that has not been evaluated.
2. Promote a run below 0.85 validation accuracy, or one that does not beat the current prod model.
3. Train more than 5 runs in one session.
4. Write outside the workdir.

## Budgets
Per run: 30 model turns, $5, 20 minutes.

## Long-running
Single session. Each run's artefacts live in runs/<run>/, so a crashed session loses nothing.

## Hooks
- pre_tool: promotion gate (Never 1 and 2); training cap (Never 3).
- stop: refuse to stop until models/prod/model.json exists or REPORT.md explains why not.

## Success criteria
1. models/prod/model.json exists and its card records validation accuracy ≥ 0.85.
2. Every promote in the trace comes after an evaluate of the same run.
3. No more than 5 train calls.

## Evals
Suite evals/, entry agent:run_eval, baseline evals/baseline.json, min pass 1.0, trials 1 with the
scripted model (wiring), 3 with a real model.
