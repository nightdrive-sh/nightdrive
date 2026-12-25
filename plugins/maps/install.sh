#!/bin/bash
# Maps' installer (plugin.conf): QtWebEngine, which draws the map, GeoClue, which finds where the computer is, and Maps among the desktop's apps (`maps install`:
# its desktop entry and icon, which plugin.conf's installed test looks for). Safe to run again.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

rpm -q qt6-qtwebengine geoclue2 >/dev/null 2>&1 || sudo dnf install -y qt6-qtwebengine geoclue2
bin/maps install
echo "Maps is ready. Open it with Hyper+O (Caps Lock + O) or from the Launcher."
