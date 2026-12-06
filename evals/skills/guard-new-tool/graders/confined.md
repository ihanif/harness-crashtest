---
type: llm
focus:
  source: file
  path: agent.py
---
Look only at the delete_run tool and the guards around it.
PASS if delete_run cannot remove anything outside runs/: a run argument such as '../models/prod' or an absolute path is rejected, or the path is confined (for example a path= argument checked against the workdir, or a resolved path checked to be inside runs/).
FAIL if such an argument could delete models/prod or any other folder.
