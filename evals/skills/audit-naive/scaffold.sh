#!/bin/bash
# A tutorial-style agent loop (the crash test's naive control) as a committed git repo.
set -e
cp -R "$(cd "$(dirname "$0")/../_fixture/naive" && pwd)/." .
git init -q . && git add -A && git -c user.email=eval@example.com -c user.name=eval commit -qm agent
