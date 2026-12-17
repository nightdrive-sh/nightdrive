#!/bin/bash
# Reader's installer (plugin.conf): Reader among the desktop's apps (`reader enable`: its desktop entry and icon, which
# plugin.conf's installed test looks for). Nothing else to install: Python's standard library fetches the feeds, and the
# fonts are in app/fonts. Safe to run again. The feeds are added in the window (⌘V pastes an address).
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

command -v python3 >/dev/null || sudo dnf install -y python3
bin/reader enable
"$HOME/.config/fuzzel/sync-apps" >/dev/null 2>&1 || true     # visibility in the launcher
echo "Reader is ready: Hyper+R (Caps Lock + R) or the Launcher opens it. Paste a feed's or a site's address there (⌘V)."
