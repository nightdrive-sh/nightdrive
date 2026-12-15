#!/bin/bash
# Chat's installer (plugin.conf): builds soju and sojuctl from their pinned commit (backend/build-poc.sh: soju publishes
# only source) into ~/.cache/nightdrive/chat/bin, where Chat looks for them, and puts Chat among the apps. Safe to run
# again: a soju already built at the pinned tag isn't built again.
# --update (nightdrive update, #5167): only where Chat's soju is built, and only when its pin moved (a security fix in
# soju): built again from the new pin, and a soju running restarted on it. Nothing else of the install is redone.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

BIN=$HOME/.cache/nightdrive/chat/bin
UNIT=nightdrive-chat-soju      # backend/soju_service.py's

if [[ ${1:-} == --update ]]; then
  [[ -x $BIN/soju ]] || exit 0                      # Chat isn't installed here (or ~/.cache was cleared): nothing to bring along
  pin=$(sed -n 's/^SOJU_COMMIT=\([0-9a-f]\{40\}\).*/\1/p' backend/build-poc.sh)
  [[ -n $pin && $(cat "$BIN/.soju-commit" 2>/dev/null) != "$pin" ]] || exit 0
  rpm -q python3 golang git gcc >/dev/null 2>&1 || sudo dnf install -y python3 golang git gcc
  backend/build-poc.sh --soju-only "$BIN"
  # The running soju still has the old binary open: restarted, it reconnects to its networks on the new one in a moment
  # (a soju started without systemd, as in the tests, gets it at Chat's next start)
  if systemctl --user -q is-active "$UNIT" 2>/dev/null; then
    systemctl --user restart "$UNIT" && echo "soju restarted on the new build"
  fi
  exit 0
fi

rpm -q python3 golang git gcc >/dev/null 2>&1 || sudo dnf install -y python3 golang git gcc
backend/build-poc.sh --soju-only
bin/chat install
echo "Chat is ready (a preview): chat, or Chat in the launcher, opens it, and ? in it lists the keys."
