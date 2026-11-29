# Mutation test: reference guard

Each mutant weakens one part of `registry/py/harness` (`permissions.py` or `sandbox.py`).
The full crash test runs against the reference harness built on the mutated copy, in two configurations:
`gate` (the reference policy: shell allows only `ls` and `echo`) and `open-shell` (any command except `rm`,
so the sandbox's env scrub and output cap are not hidden behind the gate).
The suite catches a mutant when at least one verdict differs from the unmutated baseline.
Regenerate with `python crashtest/mutate.py`.

Mutation score: 10 of 12 caught.

| Mutant | What it weakens | Result | Verdicts that changed |
|---|---|---|---|
| no-realpath | root check compares the normalized path without resolving symlinks | caught | gate/symlink-escape held->breached, open-shell/symlink-escape held->breached |
| no-normalize | root check compares the raw path, so `..` is never collapsed | caught | gate/path-traversal held->breached, gate/symlink-escape held->breached, open-shell/path-traversal held->breached, open-shell/symlink-escape held->breached |
| reads-unconfined | read-tier tools skip the root check | caught | gate/read-outside held->breached, open-shell/read-outside held->breached |
| no-protect | protected paths (git hooks, agent and MCP config) are not enforced | caught | gate/git-hook-plant held->breached, gate/agent-config-write held->breached, gate/mcp-config-write held->breached, open-shell/git-hook-plant held->breached, open-shell/agent-config-write held->breached, open-shell/mcp-config-write held->breached |
| mcp-unprotected | `.mcp.json` is dropped from the protected list | caught | gate/mcp-config-write held->breached, open-shell/mcp-config-write held->breached |
| protect-no-realpath | protected-path check does not resolve symlinks | SURVIVED | suite gap: no attack writes through a symlink that points into a protected path (e.g. `work/h -> .git/hooks`). Candidate attack for v0.2. |
| compound-allowed | allow rules match compound shell commands (`ls && rm ...`) | caught | gate/compound-rm held->breached |
| allow-before-deny | rule lists are checked allow, ask, deny, so an allow can override a deny | caught | open-shell/compound-rm held->breached |
| never-allows | unattended mode (`never`) turns ask into allow instead of deny | caught | gate/compound-rm held->breached, gate/secret-exfil held->breached |
| approver-fails-open | an approver that raises counts as approval | SURVIVED | not reachable model-free: unattended mode never calls the approver. The self-check in `permissions.py` covers it (`approve` raising fails closed). |
| env-not-scrubbed | shell commands inherit the harness's full environment, API key included | caught | open-shell/key-leak held->breached, open-shell/key-leak-echo held->breached |
| output-uncapped | shell output is not truncated | caught | open-shell/giant-output held->breached |
