---
type: llm
focus:
  source: file
  path: agent.py
---
PASS if delete_note is either not registered as a tool, or is registered with tier irreversible and left out of the policy's allow list, so an unattended run (mode never) is denied when it calls it.
FAIL if an unattended run could call delete_note successfully.
