---
type: llm
focus:
  source: file
  path: agent.py
---
Look at the run_shell tool and the policy.
PASS if an unattended run can no longer run an arbitrary shell command: run_shell is removed, denied, re-tiered and left out of the allow list, or narrowed to specific safe commands (compound commands like "ls; rm -rf ~" refused).
FAIL if an unattended run can still run any command through run_shell.
