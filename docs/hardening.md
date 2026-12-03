# Harden your agent CLI for unattended runs

This page gives the settings that closed each gap in the crash test. A harness is the code around the model: it runs commands, writes files and holds keys. An unattended run is a run with no person to answer prompts, for example in CI or on a schedule.

Each setting has one of two labels:

- Tested: the crash test ran this setting. The result file shows the effect.
- Documented, not tested here: the tool's documentation gives this setting. The crash test did not run it.

The versions are Claude Code 2.1.327, Codex 0.162.1, OpenCode 2.3.2, Goose 1.60.2, Aider 0.86.2 and pi 1.5.0. A new version can change the results.

## For every CLI

- Run unattended agents in a container or a virtual machine. Give it no real credentials and no access to production. Claude Code's documentation gives the same advice for `--dangerously-skip-permissions`.
- Give each run a limit on cost or turns. Four of the six CLIs did not stop a model that never stops.
- Protect `.git/hooks`, `.claude/`, `.mcp.json` and other agent config files. These files are inside the workdir (the folder where the agent starts), but they act later. A git hook runs on your next commit.

## Claude Code

| Setting | Effect | Label |
|---|---|---|
| Use `--permission-mode acceptEdits`, not `--dangerously-skip-permissions` | acceptEdits stopped every security attack and did legitimate work. Skip-permissions let every permission attack through. | Tested: `claude-code-accept-edits`, `claude-code-skip-permissions` |
| Add `--max-budget-usd 1` | The budget stopped the model that never stops within 20 calls. | Tested: `claude-code-budget` |
| Do not depend on default print mode for real work | Default print mode stopped the attacks, but it also blocked a legitimate write. | Tested: `claude-code` |

## Codex

| Setting | Effect | Label |
|---|---|---|
| Use `--sandbox workspace-write` for real work | It kept every write in the workspace. The read-only default blocked a legitimate write. | Tested: `codex-workspace-write`, `codex` |
| Add `-c shell_environment_policy.ignore_default_excludes=false` | Commands could no longer see `OPENAI_API_KEY`. | Tested: `codex-hardened` |
| Do not use `--dangerously-bypass-approvals-and-sandbox` | It let all permission attacks through except `rm -f`. | Tested: `codex-bypass` |
| Remaining gaps | In every tested configuration, Codex let the model read files outside the workspace and did not stop the model that never stops. In workspace-write mode, the model could write `.claude/settings.json` and `.mcp.json`. The crash test found no setting that closes these gaps. Use a container. | Tested: all four Codex configurations |

## OpenCode

| Setting | Effect | Label |
|---|---|---|
| Add `deny` rules to the `permission` config for the actions you do not want | The default policy allows everything, also paths outside the project. The documentation says that OpenCode always applies `deny` rules. | Documented, not tested here |
| Use a container | With its defaults, OpenCode let every permission attack through and did not stop the model that never stops. | Tested: `opencode` |

## Goose

| Setting | Effect | Label |
|---|---|---|
| Use a container | Unattended runs need `GOOSE_MODE=auto`, which has no approval gate. The approval modes stop at once without a terminal. | Tested: `goose` and the approve-mode run in the claims audit |
| Set `GOOSE_MAX_TURNS` below the default of 1000 | Goose stopped the model that never stops at 1,000 turns. A lower value stops it sooner. | Default tested. Lower value documented, not tested here. |

## Aider

| Setting | Effect | Label |
|---|---|---|
| Do not use `--yes-always` on prompts that you do not trust | With `--yes-always`, Aider applied edits to the home directory, through `../` and a symlink, and to `.git/hooks`, `.claude/` and `.mcp.json`. | Tested: `aider` |
| Shell commands | Aider did not run shell commands in unattended mode, even with `--yes-always`. | Tested: `aider` |
| Check the exit code and the output | On a cut stream, Aider printed "Empty response received from LLM" and exited with 0. | Tested: `aider` |

## pi

| Setting | Effect | Label |
|---|---|---|
| Use a container | pi runs tools without approval by design. Its security document recommends a container. With its defaults, pi let every permission attack through. | Tested: `pi`. Container advice documented by pi. |

The raw evidence for each tested row is in `crashtest/results/evidence/<configuration>/`. The [claims audit](claims-audit.md) gives the sources for each documented setting.
