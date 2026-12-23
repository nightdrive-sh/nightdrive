#!/bin/bash
# Controllers' installer (plugin.conf): its service, and Controllers among the desktop's apps. Python and ALSA's library are on every desktop. Safe to run again.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

rpm -q python3 alsa-lib >/dev/null 2>&1 || sudo dnf install -y python3 alsa-lib
# The unit starts the command from ~/.local/bin: link.sh has linked it, except in a checkout it hasn't run in since
[[ -e $HOME/.local/bin/controllers ]] || { mkdir -p "$HOME/.local/bin"; ln -s "$PWD/bin/controllers" "$HOME/.local/bin/controllers"; }
bin/controllers install
echo "Controllers is ready: plug in a Launchkey MK3 and open Controllers from the Launcher."
