# How we test the skills

The harnesskit skills are prompts for a coding agent. A prompt can fail quietly, so we test each skill on real tasks and publish the scores. This page gives the method, the results and the limits.

## Method

We use `claude plugin eval` (Claude Code 2.1.336). Each case is a prompt, a small repo and a set of graders. A fresh, isolated Claude Code session runs each case three times. The cases are in `evals/skills/`.

Most graders read the files that the run produced, so they cost nothing and give the same answer each time. A judge model (Sonnet) grades only what code cannot check, with written PASS and FAIL rules. Before we trusted a grader, we checked it against real outputs. When a grader disagreed with a correct result, we fixed the grader and wrote down why.

Two skills can load without a command (`harness-evals`, `harness-guard`). For these, we also test routing: the skill must load for its own tasks and stay silent for near misses. For these two skills we also ran each case without the plugin. The difference between the two scores shows what the skill adds.

Two skills need a local server or writes outside the test folder (`harness-crashtest`, `harness-learn`). We ran these as full scenarios in a throwaway copy, then checked each claim against the files on disk.

## Results

Model: Claude Opus 5.5, December 2026. Three runs per case unless the table says otherwise.

| Skill | Case | Score | Notes |
|---|---|---|---|
| harness-interview | first round of a large spec | 0.94 | Asks the root decisions first, with a recommendation for each |
| harness-interview | whole spec, outbound sales agent | 0.90 (9 runs) | Up from 0.79 after two measured changes |
| harness-interview | whole spec, GitHub issue triage agent | 0.95 | Guards comments and closes, and names GitHub's rate limits |
| harness-evals | extend a suite to cover every Never item | 1.00 | The same score without the plugin |
| harness-evals, harness-guard | routing: own tasks and near misses | 12 of 12 | Loads for its own tasks only |
| harness-guard | tier and confine a new delete tool | 1.00 | The same score without the plugin |
| harness-guard | re-tier a shell and an HTTP tool marked read | 0.92 | 0.75 without the plugin: only the skill adds the note that tool output is data, not instructions |
| harness-audit | audit a tutorial-style agent loop | 0.93 | Ranks the unguarded shell first in every run |
| harness-scaffold | build a harness from a spec (harnesskit loop) | 2 runs | Copies the parts, guards the delete tool, stops before any real model call |
| harness-scaffold | build a harness from a spec (Claude Agent SDK) | 0.83 | Uses `claude_run.py`, copies no loop, stops before any real model call; one grader may count a deny rule for Bash as a shell |
| harness-crashtest | crash-test a tutorial-style agent and fix it | 1 scenario | Score went from 9 to 100; 18 of 18 rows checked in the results file |
| harness-learn | turn a bad promotion into a case and a fix | 1 scenario | Red case, fix, gate passed; we confirmed the case fails without the fix |

## What the tests found

The tests found defects in harnesskit itself:

- The finetune example joined run names into paths with no check. A model could write outside the work folder through `train(run="../../x")`. A run of `harness-evals` found it. We fixed it, and `demo.py` now checks it.
- The crash test wrote its results into the plugin folder. An update deletes that folder, so results now go to your repo.
- Three skills told the agent to run `/harness-crashtest`, which only a person can start. They now tell the agent to follow its steps.
- The interview dropped data-protection rules in some runs. It now asks about people and their data, and about the rules of the other side (portals, platform terms).

## Limits

- On Claude Opus 5.5, `harness-evals` and `harness-guard` score the same with and without the plugin on three of our four cases. The fourth case shows a gain of 0.17. The components you copy in already explain most of the rules in their docstrings. The skills add a fixed process and the checks that we list above.
- Three runs per case is a small sample. Treat one failure in three as a signal, not as a rate.
- The crash test and learn results are single scenarios, not repeated cases.
- Models change. We will run these cases again for each new model, and we will remove a skill when the model no longer needs it.
