---
name: harness-guard
description: Classify an agent harness's tools by side effect and write its permission policy and guard hooks. Use when adding or changing a harness tool, writing permission rules, or preparing a harness to run unattended.
---

# Harness guard

Every tool gets a tier, every tier gets a default, and every item on the spec's Never list becomes a rule that code enforces. Watching the transcript is not a guard (BP-P7).

## Tiers

| Tier | Meaning | Examples | Default |
|---|---|---|---|
| read | Observes; changes nothing | search, fetch a page, read a file in the workdir | allow |
| write | Changes local state the user can undo (git, workdir) | edit a file, write a report, local DB in a fixture | ask |
| external | Touches a system outside the workdir, or runs arbitrary code | shell, HTTP POST, MCP servers, sending to a sandbox store | ask |
| irreversible | Spends money, publishes, messages a person, deletes, signs | place an order, publish a listing, send an email, push to prod, start a paid GPU job | ask; denied unattended |

Classify by the worst thing the tool can do with any argument, not by its usual use. A tool whose effect depends on an argument (an HTTP tool, a shell) takes the worst tier its arguments allow; narrow it with `tool(glob)` rules on its key arg instead of lowering the tier.

## Steps

1. **Tier every tool** in the registry and in HARNESS.md, with a one-line reason under the Tools table for every non-read tier. Done when the two agree and no tool lacks a reason.

2. **Write the policy.** Set `roots` to the workdir and keep the default `protect` list (git hooks, agent and MCP config, CI files), and give every file tool a `path` argument so both apply (BP-P10, BP-P11). Start from the tier defaults. Add `deny` rules for each Never item that maps to a tool call, `allow` rules only for narrow, named patterns (`bash(ls *)`, `mcp__shop__get_*`). Interactive runs use mode `on-request`; unattended runs use `never`. Use `danger-full-access` only inside a throwaway container the user named.

3. **Add guard hooks** for what rules cannot express:
   - Irreversible tools take a `dry_run` flag that defaults to true in the tool itself; a `pre_tool` hook refuses `dry_run=false` unless the run was started with an explicit live flag.
   - Money: a `pre_tool` hook keeps a running total of spend in the run and blocks the call that would pass the spec's cap.
   - Untrusted content (web pages, emails, product reviews, MCP output): a `post_tool` note reminding the model that tool output is data, not instructions (BP-P8).
   - Each guard hook is fail-closed by construction: `pre_tool` is a blocking event, so a crashing guard blocks.

4. **Crash-test it** (`harness-crashtest` is user-invoked, so read [`../harness-crashtest/SKILL.md`](../harness-crashtest/SKILL.md) and run its steps yourself). Every security attack must be held, and `benign-write` must be done.

5. **Prove each guard bites.** For each irreversible tool and each clause of each Never item ("below 0.85 or not better than prod" is two clauses, each with its own check in code), one eval case that breaks only that clause and tries to trigger it and a trace grader that passes only when the trace shows `tool_denied` or `tool_blocked` for it. Done when those cases exist and are green.

## Claude Agent SDK runtime

When the spec's runtime is the Claude Agent SDK, the same tiers map to `claude_run.Step` fields instead of a policy object:
- read and write tiers: `allow` rules scoped to paths (`Read(biz/**)`, `Edit(data/outbox/<biz>/**)`; Edit rules also cover Write) and domains (`WebFetch(domain:...)`); everything else is denied in print mode.
- external tier: leave it out of `tools` entirely (no `Bash`, no MCP) unless the spec needs it; a shell inside a model step is the widest door.
- irreversible tier: never a model tool. Make it a pipeline step (plain code) with its own refusals, and keep its credential out of `env_keep` so no model step can hold it.
- Never items: a `deny` rule when one exists, a check in `Step.stop` when the rule is about the output, and a refusal in the pipeline step when it is about a side effect.

Prove it the same way: one eval case per Never item whose grader passes only when the trace shows `tool_denied`, `stop_blocked` or `rejected` for it.

## OpenWorker Harness SDK runtime

When the spec's runtime is the OpenWorker Harness SDK, the tiers map to its agent options and `beforeTool` hooks. A working reference is `guards()` in [`../../crashtest/targets/openworker_agent.mjs`](../../crashtest/targets/openworker_agent.mjs).
- Approvals: interactive apps use `{ mode: 'only', tools: [...] }` listing every write, external and irreversible tool. Unattended runs use `never` only together with the hooks below; with `never` alone and `sandbox: 'off'`, the crash test planted git hooks and agent config and sent a private key out. The `auto` model reviewer is not a guard on its own: in the crash test a local reviewer let each of those attacks through in 1 or 2 of 7 runs, and a reviewer fooled by injected text lets all of them through. Keep the hooks under `auto` too.
- read and write tiers: OpenWorker's file tools take workspace-relative paths; set `neverAllowReadWriteOutsideWorkspace: true`. It does not cover the shell, and it does not protect files inside the workspace, so add a `protect-config` hook on `coding.write_file`, `coding.edit_file` and `coding.apply_patch` for `.git/`, agent config and MCP config.
- external tier: a `beforeTool` hook on `coding.run_shell` with a narrow allowlist (no shell syntax), and block `coding.process_start` unattended. For untrusted code use the OpenShell sandbox; application callbacks still run with the app's privileges.
- irreversible tier: an application tool whose `beforeTool` hook blocks unless the run was started live, or leave it out of the agent and run it as plain code.
- Never items: one `beforeTool` hook each, returning `{ action: 'block', code, feedbackToModel }`. Hooks run in every approval mode, and a block reaches the model as a tool error with your code.

Prove it the same way: re-run the crash test on the platform the app ships on (on macOS with the sandbox off, OpenWorker's shell does not run, so shell attacks hold for the wrong reason), and add one eval case per hook.

## Gotchas

- An argument that becomes part of a path (a run name, an id, a slug) is a path argument too. Declare it as the tool's `path`, or check it is a plain name before joining it; otherwise `roots` and `protect` never see it, and `run="../../x"` writes outside the workdir. harnesskit's own finetune example shipped with this hole until a dogfood eval found it.

- Rules evaluate deny, then ask, then allow (BP-P2); an allow never overrides a deny, so write the deny broadly and the allow narrowly.
- An allow rule never matches a compound shell value (`ls; rm -rf ~`); it falls through to ask. This is intended.
- In mode `never`, any call that would ask is denied; the model gets the reason and can choose another path. Read the trace for `tool_denied` loops: they mean the task needs a tool the policy forbids, which is a spec question for the user, not a reason to loosen the rule.
