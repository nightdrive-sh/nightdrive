#!/bin/bash
# The Python venv of Accurate Dictation's server (README.md): made, or made again when its Python or packages aren't the
# ones wanted. install.sh runs it, and `nightdrive update` when --check says so (a Fedora upgrade brings a new Python).
#   venv.sh          makes it; asks for sudo only when no Python that fits is installed
#   venv.sh --check  exit 0 when it is as wanted; changes nothing
#   venv.sh --python [--check]  only the Python for it, installed when there is none (--check: exit 0 when there is one).
#                    For update, which has sudo cached then: runs nothing from the venv, whose packages are others' code
set -euo pipefail
VENV="$HOME/.local/share/nightdrive/dictation/venv"
# Pinned: the versions #3817 was measured with
PIP_PACKAGES=(onnx-asr==0.12.0 onnxruntime==1.32.0 numpy==2.5.5)
# The Pythons all of them have wheels for, newest first: onnxruntime 1.32.0 has none for Fedora 45's 3.15 (#6187), numpy
# 2.5.5 none below 3.12. Look at both on PyPI when a version above changes.
PYTHONS=(3.14 3.13 3.12)

# fits PYTHON: it runs, and is one of PYTHONS. -S: without its site-packages, whose .pth files would run code
fits() {
  local v
  v=$("$1" -I -S -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null) && [[ " ${PYTHONS[*]} " == *" $v "* ]]
}

# The packages by their metadata, not imported: onnxruntime alone takes a while to load
as_wanted() {
  fits "$VENV/bin/python" && "$VENV/bin/python" -I -c '
import sys
from importlib.metadata import version
sys.exit(any(version(name) != want for name, want in (p.split("==") for p in sys.argv[1:])))' \
    "${PIP_PACKAGES[@]}" 2>/dev/null
}

# Prints the installed Python to make the venv with: the system's when it fits, else the newest that does
installed() {
  local v
  for v in python3 "${PYTHONS[@]/#/python}"; do
    if fits "$v"; then echo "$v"; return; fi
  done
  return 1
}

# The same, installed with dnf when there is none
pick() {
  local v found
  installed && return
  for v in "${PYTHONS[@]/#/python}"; do
    # Asked first, without sudo: a Fedora drops its oldest Pythons, and dnf install would ask for the password to fail
    # Its own failure (no network) isn't "no such package": dnf says why
    found=$(dnf -q repoquery "$v") || { echo "dnf couldn't look for $v (above)" >&2; return 1; }
    [[ -n $found ]] || continue
    echo "    installing $v: the server's packages don't support $(python3 -V 2>&1) yet" >&2
    sudo dnf install -y "$v" >&2 || return 1
    echo "$v"; return
  done
  echo "No Python the server's packages support (${PYTHONS[*]}) is installed or in dnf's repositories." >&2
  return 1
}

case "$*" in
  "") ;;
  --check) as_wanted; exit ;;
  --python) pick >/dev/null; exit ;;
  "--python --check") installed >/dev/null; exit ;;
  *) echo "usage: venv.sh [--check | --python [--check]]" >&2; exit 2 ;;
esac
as_wanted && exit
# Made again unless its Python fits and its pip runs: one cut off has python only, and after a Fedora upgrade's new
# Python the old venv still has bin/pip, but its module is under the old Python's lib/ (#4810)
if ! { fits "$VENV/bin/python" && "$VENV/bin/python" -I -c 'import pip' >/dev/null 2>&1; }; then
  python=$(pick)
  "$python" -I -m venv --clear "$VENV"
fi
# Wheels only: a source package would run its build's code
"$VENV/bin/python" -I -m pip install -q --only-binary :all: --disable-pip-version-check "${PIP_PACKAGES[@]}"
