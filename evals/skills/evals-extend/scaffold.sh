#!/bin/bash
# Copy the finetune example harness into the empty workspace as a committed git repo.
set -e
cp -R "$(cd "$(dirname "$0")/../_fixture/finetune" && pwd)/." .
git init -q . && git add -A && git -c user.email=eval@example.com -c user.name=eval commit -qm fixture
