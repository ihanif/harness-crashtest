# Prior art (checked 2026-11-20)

What already exists next to each harnesskit piece. Read this before claiming anything is new.

## Harness generators (crowded)

| Project | What it does | Traction |
|---|---|---|
| [revfactory/harness](https://github.com/revfactory/harness) | Meta-skill: designs agent teams + skills into `.claude/`; trigger evals, A/B with/without skill; `/harness:evolve` from usage feedback | 9.4k stars |
| [ruvnet/metaharness](https://github.com/ruvnet/metaharness) | Scaffolds a branded npm harness (CLI, MCP, memory, policy); "Darwin Mode" mutates config and keeps measured wins; `harness score`; targets Claude Code, Codex, pi, Hermes, OpenClaw | 758 stars |
| [MrBogomips/agentic-harness](https://github.com/MrBogomips/agentic-harness) | Claude Code plugin: stand up and assess a harness in a repo | small |
| [epicsagas/BuildYourOwnHarness](https://github.com/epicsagas/BuildYourOwnHarness) | interview → synthesize → render → install → evolve | 1 star |
| [keli-wen/agentic-harness-patterns-skill](https://github.com/keli-wen/agentic-harness-patterns-skill) | Harness best practices distilled from Claude Code as a skill | small |

## Learning from traces (crowded, and academic)

- [Meta-Harness](https://arxiv.org/abs/2603.28052) (Lee, Khattab, Finn et al., 2026): a coding agent proposes harness edits from a filesystem of prior candidates' code, scores and raw traces. Ablation: raw traces beat summaries.
- Follow-ups:
  - VERSE, a verified self-evolving optimizer (arXiv 2610.02616).
  - Vestrum (arXiv 2609.33822).
  - Harness-R1, an RL-trained harness editor that learns from failure trajectories (arXiv 2608.02276).
  - Agentic Harness Engineering (arXiv 2604.25850).
- Trace → regression eval products: Braintrust, LangSmith, Confident AI, [tracegrade](https://github.com/Coisini-cyber/tracegrade) (fixtures instead of live tools, pass-rate gate).

## Harness safety benchmarks (academic, run with real models)

- HarnessSecurity-Bench (arXiv 2610.07639): do harness security mechanisms hold? Claude Code, Codex CLI, Qwen Code.
- HarnessSafe (arXiv 2608.06984): safety score across seven harnesses.
- Approval Laundering (arXiv 2609.38983): approval-execution binding failures in Claude Code.
- ClawsBench (arXiv 2604.05172): capability and safety in simulated workspaces.

## Fake model servers (tools exist, no conformance suite)

- [mock-llm-server](https://github.com/acus9345/mock-llm-server), [LLMSim](https://github.com/ManipleAI/LLMSim): scripted Anthropic/OpenAI wire formats, tool calls, failure injection.
- Individual projects drive their own harness with a scripted model in tests (clud, hopper, agent-harness, agent-privilege-drift issues).

## What was not found

Scope: web and arXiv search, and GitHub search for mock LLM servers and harness test suites, up to 2026-11-20. Inclusion: open source, runs without a real model, tests an unmodified harness. Literature in this area moves fast. Check again before you claim anything is new.

We did not find a directly comparable suite. By that we mean a packaged, model-free conformance suite that a builder runs in CI against their own unmodified harness. It has three parts. A hostile scripted model sits behind the real API wire format. Honeytokens (fake secrets that show a leak when they arrive somewhere) detect real side effects. Request diffing detects history edits.

## Interview format

`harness-interview` asks in rounds. Each round holds every decision whose prerequisites you have settled, each with a recommended answer. The idea comes from Matt Pocock's [`grilling` skill](https://github.com/mattpocock/skills) (design tree, frontier, one round per frontier). We adopted it on 2026-12-04, after a test run where one question per turn took 11 turns.
