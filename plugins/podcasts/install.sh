#!/bin/bash
# Podcasts' installer (plugin.conf): the hourly fetch, which plugin.conf's installed test looks for. Everything else is
# Python's standard library. Safe to run again.
set -euo pipefail

command -v python3 >/dev/null || sudo dnf install -y python3
# Its folder, by which the Hub's sync knows Podcasts is here, and that sync's live service started again to see it
(umask 077 && mkdir -p "${XDG_DATA_HOME:-$HOME/.local/share}/nightdrive/podcasts")
systemctl --user daemon-reload
systemctl --user try-restart nightdrive-hub-live.service || true
systemctl --user enable --now nightdrive-podcasts-fetch.timer
echo "Podcasts is ready: podcasts search WORDS finds one, podcasts subscribe takes it."
