#!/bin/bash
# In CI's container (container.py runs it there): the change as a checkout of its own, as actions/checkout makes one in
# CI, then the rounds. inside.sh COMMIT ROUNDS JOBS LIMIT FILE…
# The commits are read from the user's git folder, mounted read only, and the change's own from container.py's. Both
# are under /opt, which the tests' guard shows them (guard.py's SYSTEM): some of them ask git.
set -euo pipefail
commit=$1; shift
root=/__w/nightdrive/nightdrive
git init -q "$root" 2>/dev/null
cd "$root"
printf '%s\n' /opt/nd-objects /opt/nd-change > .git/objects/info/alternates
git checkout -q --detach "$commit"
exec python3 -I .github/ci/rounds.py "$@"
