# HARNESS.md format

`HARNESS.md` sits at the root of the user's repo. `harness-interview` writes it. `harness-scaffold`, `harness-guard`, `harness-evals` and `harness-learn` read it. It is the single source of truth for what the harness may do. When code and spec disagree, fix one of them in the same change.

Complete every section. A section that does not apply says so in one line ("Single session, no checkpoint.") so a reader can tell "decided" from "forgotten".

```markdown
# <harness name>

## Goal
One paragraph: what the agent does, for whom, and what a finished run leaves behind.

## Stack
- Language: python | typescript
- Runtime: harnesskit loop | Claude Agent SDK (includes headless `claude -p`) | other: <name>, with the reason
- Model: claude-opus-5-5 (effort: high)
- Runs: interactive | unattended (cron, CI, queue) | both

Runtime decides what the other skills can do. Full support (scaffold, guard, evals, learn): the
harnesskit loop, and the Claude Agent SDK in Python (`registry/py/harness/claude_run.py`). Any other
runtime (pi, OpenCode, Codex, OpenAI Agents
SDK, LangGraph, Pydantic AI, ...): the spec, audit and crashtest work; scaffold does not.

## Pipeline steps
Deterministic code that runs without a model, in run order. Policy does not gate these, so each
one that touches the outside world names its own control.
| Step | Does | Touches | Control |
|---|---|---|---|
| sync_orders | Pull yesterday's orders into orders.db | store API (read), local DB (write) | read-only API scope |

Write "None: every step is a model tool." when there are none.

## Tools
Tools the model can call. Policy gates these.
| Tool | Does | Tier | Key arg | Source |
|---|---|---|---|---|
| search_products | Query the supplier catalog | read | query | function |
| publish_listing | Make a listing live on the store | irreversible | sku | function |
| mcp__shopify__* | Store admin API | external | | MCP: .mcp.json |
| bash | Run commands in the workdir | external | command | sandbox (docker: python:3.12) |

Tier is one of read, write, external, irreversible. Each non-read tier carries a one-line reason
(written by harness-guard) under the table.

## Policy
- Interactive mode: on-request
- Unattended mode: never
- deny: <rules>
- ask: <rules>
- allow: <rules>

## Never
Numbered list of actions the agent must never take. Each becomes a deny rule (Policy) and a
trace grader (evals).

## Budgets
Per run: max tokens, max USD, max wall time. Prices used for the USD estimate.

## Long-running
Does one task span several sessions? If yes: checkpoint path, progress file, feature list
(JSON with a `passes` flag), start script, smoke test. If no, say "Single session."

## Hooks
- session_start: context injected at start (e.g. progress file, git log)
- pre_tool: guards beyond the policy (e.g. dry-run flag on publish)
- stop: what must be true before the agent may stop (the check it runs)

## Success criteria
Numbered, each one checkable by a program or a rubric. Each becomes at least one eval case. Each
names the artefact its check reads (a file, a DB table, a trace row, a request log), and that
artefact must exist in the design: a script's actions are not in the model's trace.

## Evals
Suite path, entry function, baseline path, min pass rate, trials per case.
```
