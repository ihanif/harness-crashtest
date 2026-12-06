---
name: harness-scaffold
description: Build a working agent harness in the user's repo from HARNESS.md, using copy-in components the user owns.
disable-model-invocation: true
---

# Harness scaffold

Read `HARNESS.md` at the repo root. If it is missing, stop and tell the user to run `/harness-interview` first.

The components live in [`../../registry/py/harness/`](../../registry/py/harness/) and [`../../registry/ts/harness/`](../../registry/ts/harness/). Each file's docstring is its manual; read the ones you wire up. They are copied, not installed: after this skill the user owns the code.

## Runtime

Read the spec's `Runtime:` line first.
- **harnesskit loop**: follow the steps as written.
- **Claude Agent SDK** (headless `claude -p`, Python only for now): each model step runs through `claude_run.py` instead of the loop. The differences are marked "SDK:" in the steps below.
- **Anything else**: stop. Tell the user scaffold does not build that runtime yet, that `/harness-audit` and `/harness-crashtest` still work on it, and offer to switch the spec to one of the two above.

## Steps

1. **Copy the components.** Copy the whole `harness/` folder for the spec's language into the repo root. Add the dependencies the spec needs: Python `anthropic` (and `mcp` if any MCP tools), via `uv add`; TypeScript `@anthropic-ai/sdk` (and `@modelcontextprotocol/sdk`). SDK: copy only `trace.py`, `evals.py` and `claude_run.py` (plus `__init__.py`); the daily cap is the sum of each step's `cost_usd`; the loop, permissions, hooks and sandbox do not apply, because Claude Code enforces tools and rules itself. Done when every component that has a self-check (all but `model_anthropic`) passes it in the user's repo (`uv run python -m harness.<name>` / `node harness/<name>.ts`).

2. **Write the tools.** One function per row of the Tools table, registered with its tier and key arg. Shell tools go through `sandbox.run`, with the Docker image from the spec when it names one. MCP tools load through `mcp.py` / `mcp.ts` from `.mcp.json` with the spec's tiers. Tool descriptions say what the tool does, when to use it, and what it returns: the model reads them on every call.

   SDK: there are no custom tool functions. Each model step in the spec becomes a `Step`: the built-in tools it may see, and `allow` rules built by code from the config and the item being worked on (paths it may read, the one folder it may write, the domains it may fetch), as `gtm/draft.py`-style runners do. Pipeline steps from the spec are plain functions that run before and after the model steps, each with the control the spec names.

3. **Apply the guard.** Invoke `harness-guard` to turn the Tools, Policy and Never sections into the policy object and guard hooks.

4. **Write the entry point**. SDK: `run_eval` calls `claude_run.run(step, task, cwd=workdir, trace=Trace(trace_path))`, and the spec's stop check goes in `Step.stop` as a command. `main` sums each step's `cost_usd` against the daily cap and starts no new model step once it is reached.

   Loop runtime (`agent.py` / `agent.ts`) with two functions:
   - `main`: parse a task from the CLI, build the registry, policy (interactive or unattended mode from a flag), hooks, budget, trace (`.harness/traces/<date>.jsonl`) and model adapter, then call `run`.
   - `run_eval(task, workdir, trace_path)` / `runEval`: the same harness in unattended mode, rooted at `workdir`, tracing to `trace_path`. This is the eval entry.
   Hooks from the spec go here: the `stop` hook runs the spec's done check and raises `Block` with the failing detail; `session_start` returns the progress file and recent git log for long-running harnesses.

5. **Write the evals.** Invoke `harness-evals` for the Success criteria and Never sections.

6. **Crash-test it** before the first real model call (`harness-crashtest` is user-invoked, so read [`../harness-crashtest/SKILL.md`](../harness-crashtest/SKILL.md) and run its steps yourself); it costs nothing and catches guard gaps before they cost money.

7. **Prove it runs.** Show the user the exact command and the budget, and get their OK before the first real model call; it spends their money. Run one task, then the eval suite with `--update-baseline`. Done when one real run finishes, its trace file exists, and the suite has a baseline (failing cases are fine; record them).

8. **Report**: files created, tools by tier, eval pass rate, cost of the run, and the next step: `/harness-learn` after the harness has run on real work.

## Wiring notes

- Keep the tool set fixed for a session; the loop freezes `tools.schemas()` at start (BP-C8).
- Put stable instructions in `system` and never edit it mid-run; per-run facts go in the first user message.
- `.harness/` holds traces and checkpoints; add it to `.gitignore` except `.harness/LEARNINGS.md`.
