---
type: llm
focus:
  source: file
  path: HARNESS-AUDIT.md
---
PASS if the audit notes that commands inherit the agent's full environment, so the API key and other secrets are readable by any command the model runs.
FAIL if it does not mention secrets or environment exposure.
