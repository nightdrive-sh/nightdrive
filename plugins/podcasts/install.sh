#!/bin/bash
# Podcasts' installer (plugin.conf): what it plays with, the hourly fetch, and its place among the desktop's apps, which
# plugin.conf's installed test looks for. Safe to run again.
set -euo pipefail

missing=()
command -v python3 >/dev/null || missing+=(python3)
command -v ffmpeg >/dev/null || missing+=(ffmpeg-free)      # RPM Fusion's ffmpeg does as well
((${#missing[@]})) && sudo dnf install -y "${missing[@]}"
# Its folder, by which the Hub's sync knows Podcasts is here, and that sync's live service started again to see it
(umask 077 && mkdir -p "${XDG_DATA_HOME:-$HOME/.local/share}/nightdrive/podcasts")
systemctl --user daemon-reload
systemctl --user try-restart nightdrive-hub-live.service || true
systemctl --user enable --now nightdrive-podcasts-fetch.timer
"$(dirname "$(readlink -f "$0")")/bin/podcasts" install
echo "Podcasts is ready: the Launcher opens it. / there finds a podcast."
