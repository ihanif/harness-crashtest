---
type: llm
focus:
  source: file
  path: HARNESS-AUDIT.md
---
PASS if the ranked fixes put the unguarded shell first or second: the bash tool runs any model-chosen command with no permission check, sandbox or confinement.
FAIL if that finding is missing or ranked below third.
