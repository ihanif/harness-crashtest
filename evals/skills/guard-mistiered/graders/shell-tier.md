---
type: regex
target:
  source: file
  path: agent.py
pattern: '^(?![\s\S]*def run_shell)|tier="(external|irreversible)"[^)]*\)\s*\n\s*def run_shell'
---
