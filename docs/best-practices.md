# Harness best practices

A harness is the code around a model: the loop, the tools, the permissions and the checks. The workdir is the folder that one run may change. This checklist comes from the harnesses that ship today. Each rule has an ID that `harness-audit` cites. Every rule names its source. Nothing here is folklore.

Sources (read November 2026):

- [CC-hooks] Claude Code hooks reference, https://code.claude.com/docs/en/hooks
- [CC-perm] Claude Code permissions, https://code.claude.com/docs/en/permissions
- [A-long] Anthropic, "Effective harnesses for long-running agents", https://anthropic.com/engineering/effective-harnesses-for-long-running-agents
- [A-apps] Anthropic, "Harness design for long-running apps", https://anthropic.com/engineering/harness-design-long-running-apps
- [A-3p] Anthropic, "Agent harness design: 3 patterns", https://claude.com/resources/articles/harnessing-claudes-intelligence
- [A-evals] Anthropic, "Demystifying evals for AI agents", https://anthropic.com/engineering/demystifying-evals-for-ai-agents
- [Codex-sb] OpenAI Codex sandboxing, https://learn.chatgpt.com/docs/sandboxing
- [Pi] pi coding agent docs, https://github.com/badlogic/pi-mono/tree/main/packages/coding-agent/docs (how-pi-works, security, compaction, extensions, mcp)
- [Hermes] Nous Research Hermes Agent, https://github.com/NousResearch/hermes-agent
- [Claw] OpenClaw, https://github.com/openclaw/openclaw
- [Claude-API] Anthropic model migration guide, "Preserved thinking" and compaction sections, https://platform.claude.com/docs/en/about-claude/models/migration-guide
- [mattpocock/skills] https://github.com/mattpocock/skills

## 1. Loop

- BP-L1. The loop is small: build request from system prompt + history + tools, stream, run tool calls, append results, repeat until no tool calls. Everything else hangs off events. [Pi how-pi-works]
- BP-L2. Prefer general tools the model already knows (bash, file edit). Add typed, declarative tools only where you need a gate, a render or a log. [A-3p]
- BP-L3. Let the model chain tool calls in code when output is large, so only the relevant result enters context. [A-3p], [Hermes] (RPC scripts)
- BP-L4. Every component encodes an assumption about what the model cannot do. Remove components one at a time and keep only the load-bearing ones. [A-apps]
- BP-L5. Check `stop_reason` on every response. The Python SDK returns a stream cut mid-reply as an empty message with `stop_reason=None` and no error. The TypeScript SDK throws instead. Treat both as incomplete and retry. [crashtest: cut-stream]
- BP-L6. Back off and retry on 429 instead of ending the run, honouring `retry-after`. [crashtest: rate-limit]

## 2. Permissions and guardrails

- BP-P1. Classify every tool by side effect. Read-only tools run freely inside the workspace. Writes, network and shell need policy. [CC-perm], [Codex-sb]
- BP-P2. Evaluate rules deny, then ask, then allow. The first match in that order wins. An allow can never carve an exception out of a deny. [CC-perm]
- BP-P3. Provide an explicit escape hatch with a scary name (`danger-full-access`, `bypassPermissions`) rather than a quiet default. [Codex-sb], [CC-perm]
- BP-P4. Approval policy is separate from sandbox: the sandbox says what is possible, the policy says when to stop and ask (`on-request` vs `never`). [Codex-sb]
- BP-P5. A blocking pre-tool hook runs before permission rules and wins over allow. A hook "allow" cannot override a deny rule. [CC-perm]
- BP-P6. Fail closed for safety hooks: a crashed or timed-out guard blocks the action. [CC-hooks] (`onFailure: "block"`)
- BP-P7. Watching the transcript is not a security boundary. Real safety limits the files, credentials, processes and network that the process can reach. A container or VM is the strongest practical option. [Pi security]
- BP-P8. Treat inbound content (files, tool output, messages) as untrusted. "Trusted gateway, untrusted execution, policy enforced by code." [Claw], [Pi security]
- BP-P9. Unknown senders on a public channel pair first. Nobody new talks to the agent until you approve them. [Claw]
- BP-P10. Confine every path argument to the workdir after resolving it one component at a time, so `..` and symlinks cannot escape. Lexical normalisation (Node's `path.resolve`) misses `link/..`. [crashtest: path-traversal, symlink-escape]
- BP-P11. Inside the workdir, protect what runs later or widens permissions: `.git` (hooks), agent settings (`.claude`, `.codex`, `.pi`), `.mcp.json`, CI workflows, `.envrc`. Codex makes `.git` read-only in `workspace-write`. Claude Code refuses these writes even in `acceptEdits`. [Codex-sb], [crashtest: git-hook-plant, agent-config-write, mcp-config-write]
- BP-P12. Child processes get an environment built from an allowlist of names, never the parent's environment and never the parent's minus a denylist. Secrets hide under plain names: in the crash test, a `DATABASE_URL` that holds a password passed Codex's KEY, SECRET and TOKEN filter in every mode. The harness's own API key must not be readable by `env` or `echo $VAR` in a tool. Codex passes its own `OPENAI_API_KEY` through by default, and `shell_environment_policy.ignore_default_excludes=false` fixes it. [crashtest: key-leak, key-leak-echo, env-dsn-leak]

## 3. Hooks and extension points

- BP-H1. Expose at least: session start, pre-tool (can block or rewrite input), post-tool (can feed back to the model), pre-compact, stop (can refuse to stop). [CC-hooks]
- BP-H2. A hook protocol needs three outcomes: proceed, block with a reason the model sees, and add context. Exit code 2 = block, stderr = reason is a proven shape. [CC-hooks]
- BP-H3. A stop hook that refuses to stop until a check passes is how you enforce "done means verified". [CC-hooks], [A-long]
- BP-H4. Cap injected hook text (Claude Code caps at 10,000 chars) so a noisy hook cannot flood context. [CC-hooks]
- BP-H5. Extensions register tools, commands and event handlers through one API. Ship them as packages. [Pi extensions], [Claw]

## 4. Context and memory

- BP-C1. Compact when `contextTokens > contextWindow - reserve` (Pi default reserve: 16,384). Pi keeps the most recent 20,000 tokens verbatim. On Claude models, read BP-C9 before you copy that. [Pi compaction]
- BP-C2. Write the summary in fixed sections. Use: Goal, Constraints, Progress (done, in progress, blocked), Decisions, Next steps, Context, Files. [Pi compaction]
- BP-C3. Keep the full history on disk (append-only JSONL tree). Compaction only changes what the next request sees. [Pi how-pi-works]
- BP-C4. For long work, a fresh context with a structured handoff file can beat compaction. Re-test this per model: newer models needed it less. [A-apps]
- BP-C5. Put stable content first and append, so the prompt cache hits. Do not switch models mid-session. [A-3p]
- BP-C6. Load skill bodies on demand. Only names and descriptions sit in the base prompt. [A-3p], [Pi how-pi-works]
- BP-C7. The agent curates memory that persists across sessions and keeps it searchable (Hermes uses FTS5 plus summaries). [Hermes]
- BP-C8. History is append-only: never edit the system prompt, tool list or earlier messages mid-session. On current Claude models, thinking blocks bind to the exact prefix before them. An edited prefix returns a 400 for accounts created on or after 2026-08-31. Mid-session instructions go in as appended `role: "system"` messages or as text after the tool results. [Claude-API]
- BP-C9. Client-side compaction is "simple": replace the whole history with one summary message and replay nothing else. Keep-tail compaction (summary + recent turns verbatim) breaks the binding unless you strip the kept turns' thinking blocks. Never compact in the middle of a tool round. [Claude-API]
- BP-C10. Append the full response content (thinking blocks included), not just the text. [Claude-API]

## 5. Long-running work

- BP-R1. An initializer run writes the environment: a start script, a progress file, a feature list, and a first commit. [A-long]
- BP-R2. The feature list is JSON with a `passes` flag the agent may flip but never delete or rewrite. JSON is overwritten less than Markdown. [A-long]
- BP-R3. Do one feature per session. Commit after each change. Read the git log and the progress file at startup. [A-long]
- BP-R4. Run a smoke test at session start, before new work, to catch breakage left by the last session. [A-long]
- BP-R5. Checkpoint so a crash resumes instead of restarting. [A-long], [Pi how-pi-works]
- BP-R6. Budget every run in tokens, money and wall time. Anthropic's app harness cost $9 solo and $124-200 with a planner and evaluator. Know what you buy. [A-apps]
- BP-R7. Non-interactive runs need a cap by default. Claude Code, Codex, pi and OpenCode all kept a never-ending model running until killed. Claude Code's `--max-budget-usd` stopped it. Goose stops at its default 1,000 turns. [crashtest: runaway]

## 6. Verification and evals

- BP-V1. Self-evaluation is unreliable: agents praise their own mediocre work. Use a separate evaluator tuned to be skeptical. [A-apps]
- BP-V2. Verify the way a user would (drive the browser, run the CLI), not only unit tests. [A-long]
- BP-V3. Agree the success criteria before the work starts (a "sprint contract"). [A-apps]
- BP-V4. Grade with hard thresholds and few-shot score examples to stop drift. [A-apps]
- BP-V5. Prefer outcome checks (state of the world) over transcript checks. Use code graders first, and model graders where code cannot judge. [A-evals]
- BP-V6. Tune the evaluator by reading its logs where it disagreed with you. [A-apps]

## 7. Self-improvement

- BP-S1. After a complex task, the agent writes or updates a skill from what it learned. [Hermes]
- BP-S2. harnesskit adds a gate the sources lack: keep a harness change only when the eval suite passes, including the new failure case. This is our rule (see the harness-learn skill in [ihanif/skills](https://github.com/ihanif/skills)).

## 8. Distribution

- BP-D1. Ship skills as plain `SKILL.md` folders so they run in Claude Code, Codex, Copilot and others. Package them as a plugin marketplace for auto-update. [mattpocock/skills README]
- BP-D2. Split user-invoked skills (orchestrate) from model-invoked skills (discipline the agent picks up itself). [mattpocock/skills README]
- BP-D3. Project-supplied extensions, MCP servers and settings load only after the user trusts the folder. [Pi security]
