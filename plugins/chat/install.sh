#!/bin/bash
# Chat's installer (plugin.conf): builds soju and sojuctl from their pinned commit (backend/build-poc.sh: soju publishes
# only source) into ~/.cache/nightdrive/chat/bin, where Chat looks for them, and puts Chat among the apps. Safe to run
# again: a soju already built at the pinned tag isn't built again.
# --update (nightdrive update, #5167): only where Chat's soju is built, and only when its pin moved (a security fix in
# soju): built again from the new pin, and a soju running restarted on it. Nothing else of the install is redone.
# --watch (nightdrive update, every time, #5280): the top bar's watcher came after Chat's first installs, so it is
# enabled once where Chat is installed and on (an update that doesn't move soju's pin runs no --update).
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

BIN=$HOME/.cache/nightdrive/chat/bin
UNIT=nightdrive-chat-soju      # backend/soju_service.py's

if [[ ${1:-} == --watch ]]; then
  # Installed as plugin.conf's installed= tests it (an uninstall leaves soju's build), on, and never offered before:
  # a watcher the user turned off, or Chat's uninstall did, stays off (bin/chat's enable_watch leaves the mark)
  [[ -x $BIN/soju && -f ${XDG_DATA_HOME:-$HOME/.local/share}/applications/nightdrive-chat.desktop ]] || exit 0
  [[ ! -e $HOME/.local/state/nightdrive/plugins-off/chat && ! -e $HOME/.local/state/nightdrive/chat/watch-enabled ]] || exit 0
  exec bin/chat enable-watch
fi

if [[ ${1:-} == --update ]]; then
  [[ -x $BIN/soju ]] || exit 0                      # Chat isn't installed here (or ~/.cache was cleared): nothing to bring along
  pin=$(sed -n 's/^SOJU_COMMIT=\([0-9a-f]\{40\}\).*/\1/p' backend/build-poc.sh)
  [[ -n $pin && $(cat "$BIN/.soju-commit" 2>/dev/null) != "$pin" ]] || exit 0
  rpm -q python3 golang git gcc >/dev/null 2>&1 || sudo dnf install -y python3 golang git gcc
  backend/build-poc.sh --soju-only "$BIN"
  # The running soju still has the old binary open: restarted, it reconnects to its networks on the new one in a moment.
  # A failed restart fails the step, so the update lists it: the unit is collected then, and Chat only gets soju back
  # when its window opens again. (A soju started without systemd keeps the old build until it stops.)
  if systemctl --user -q is-active "$UNIT" 2>/dev/null; then
    systemctl --user restart "$UNIT" || { echo "soju didn't start again on the new build: open Chat to start it" >&2; exit 1; }
    echo "soju restarted on the new build"
  fi
  exit 0
fi

rpm -q python3 golang git gcc >/dev/null 2>&1 || sudo dnf install -y python3 golang git gcc
backend/build-poc.sh --soju-only
bin/chat install
echo "Chat is ready (a preview): chat, or Chat in the launcher, opens it, and ? in it lists the keys."
