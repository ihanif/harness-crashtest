#!/bin/bash
# The toy notes-digest spec with Runtime: harnesskit loop, as a committed git repo.
set -e
cp -R "$(cd "$(dirname "$0")/../_fixture/notes-spec" && pwd)/." .
perl -pi -e 's/RUNTIME/harnesskit loop/' HARNESS.md
git init -q . && git add -A && git -c user.email=eval@example.com -c user.name=eval commit -qm spec
