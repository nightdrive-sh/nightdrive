#!/bin/bash
# Home's installer (plugin.conf): the Home Assistant plugin first when it isn't set up (Home uses its address and
# token), then Home among the desktop's apps (`nighthome install`: its desktop entry and icon, which plugin.conf's
# installed test looks for). Safe to run again.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

if ! ../home-assistant/bin/home-assistant configured; then
  echo "Home talks to Home Assistant through the Home Assistant plugin: setting that up first."
  # Through nightdrive, so the plugin is marked installed too (its menu, the Launcher's Home)
  "$HOME/.local/bin/nightdrive" plugins install home-assistant
fi

bin/nighthome install
echo "Home is ready: Hyper+H (Caps Lock + H) or the Launcher opens it. It suggests groups from Home Assistant's areas; keep, change or remove them there."
