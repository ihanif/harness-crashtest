---
name: harness-interview
description: Interview the user about the agent they want, in rounds of questions with recommended answers, recommend a runtime (harnesskit loop, Claude Agent SDK or another), and write HARNESS.md, the spec every other harness skill builds from.
disable-model-invocation: true
---

# Harness interview

Turn a vague "I want an agent that does X" into a `HARNESS.md` a stranger could build from. The format is [`../../docs/harness-spec.md`](../../docs/harness-spec.md); read it first.

## Steps

1. **Explore before asking.** Read the repo (README, existing scripts, `.mcp.json`, API clients, `.env.example` names, never values). Every fact you can find there is a question you do not ask. Done when you can list what the repo already tells you about goal, stack and tools.

2. **Grill in rounds.** List the open decisions from the spec's sections. A decision is ready when everything it depends on is settled (the runtime depends on language and providers; tool tiers depend on the tool list). Ask every ready decision in one round, numbered, each with your recommended answer and the reason, worded so accepting the recommendation is one click or "yes". Present a round with the AskUserQuestion tool when the host has it: up to 4 questions per call, 2 to 4 options each, your recommendation first with "(Recommended)" at the end of its label so it is pre-selected, and the reason in its description. A round with more than 4 questions uses consecutive calls. Put open-ended asks (the Never brainstorm) in a multi-select of your candidates, since the tool adds "Other" for anything you missed. Without the tool, write the round as a numbered list, each question followed by its recommendation on its own line, so the user can answer "yes to all" or by number. Wait for the answers, recompute what is ready, and ask the next round. Never put a question in a round when its answer depends on another question in the same round. Round 1 holds only the root decisions: scope, runtime, how the agent's actions reach the outside world (send, publish, buy), and where state lives. Tools and tiers, budgets, follow-ups, the Never list and success criteria depend on those, so they wait for round 2 or later. Facts are your job, not the user's: look them up instead of asking. In each round, put any decision that is legal or irreversible in its own question marked "needs your judgement", outside "yes to all", so the user cannot accept it without reading it. Push hardest on six places, because they decide whether the harness is safe, testable and buildable:
   - **Runtime.** Recommend one from the table below with the reason, and say what that choice means for the other skills.
   - **Side effects.** For every tool: what changes in the world when it runs, can it be undone, does it cost money, does it talk to a person? Anything that spends, publishes, sends, deletes or signs is irreversible until the user shows you an undo. Steps that run as plain code with no model go under Pipeline steps, each with its own control, because Policy does not gate them.
   - **Never.** Ask "what would get you fired / sued / banned if the agent did it at 3am?" until the user runs out of answers.
   - **People and their data.** When the agent contacts people or stores anything about them, ask a round on the rules where the user operates: registration or fees with the data regulator, what every first message must state (who is writing, where the contact's details came from, how to opt out), consent rules for individuals against companies, how many follow-ups are allowed and when they stop, and suppression after an opt-out, bounce or reply. Each answer becomes a Never item, a code gate in the step that acts, or a check. A rule that only appears as a to-do for the user is not enforced.
   - **The other side's rules.** Ask what the people and systems the agent deals with impose: platform terms, tender and procurement portal rules, API terms, marketplace policies. A rule that limits a contact route or bans automation becomes a Never item.
   - **Done.** Each success criterion must be checkable: a file exists with property P, a number is within range R, a tool was or was not called. Rewrite "good listings" until it is "every listing has a title under 80 characters, a price above landed cost + 30%, and three images". Name the artefact each check reads, and make sure the design produces it.

   Done when every section of the spec is filled or explicitly marked not applicable, every tool has a tier, every pipeline step has a control, and every success criterion names how a program would check it and what it reads.

3. **Write `HARNESS.md`** at the repo root. Read it back to the user as a short summary (goal, tools by tier, never list, criteria count) and apply corrections.

4. **Hand off.** Tell the user the next step is `/harness-scaffold`.

## Runtime

| The harness needs | Recommend | Support |
|---|---|---|
| Full control, few dependencies, custom tools, code the user owns | harnesskit loop (copy-in) | full |
| Claude only; work is mostly files, shell and code; built-in tools, subagents and Claude Code hooks wanted | Claude Agent SDK (headless `claude -p` is the same engine) | full, Python only (new in 0.1.2) |
| A TypeScript or Rust app (desktop, web, service) that wants a managed loop with approvals, durable sessions and an optional sandbox | OpenWorker Harness SDK | spec, guard (as OpenWorker hooks), audit, crashtest |
| Several model providers or local models | pi, or Pydantic AI | spec, audit, crashtest |
| Durable workflows that pause for approval across days | LangGraph | spec, audit, crashtest |
| Already built on another runtime | keep it | spec, audit, crashtest |

When the user picks a runtime without full support, say so in the round: scaffold will not build it, and audit and crashtest will still test it. For OpenWorker, also say that its `never` approval mode with the sandbox off scored 50 on security in the crash test and 100 once harnesskit's guard rules were added as its hooks (`crashtest/SCORECARD.md`).

## Defaults to recommend

- Model `claude-opus-5-5`, effort `high`; unattended runs use policy mode `never`.
- Budgets: start at $5 and 30 minutes per run; the user raises them after the first real run shows the actual cost.
- Long-running work (more than one context window, or resumable): progress file + JSON feature list + checkpoint (BP-R1..R5 in [`../../docs/best-practices.md`](../../docs/best-practices.md)).
- MCP servers default to tier external; relax individual tools to read only when the user confirms they are read-only.
