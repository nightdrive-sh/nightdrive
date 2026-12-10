#!/bin/bash
# Forge's installer (plugin.conf): the slicer, OpenSCAD for the templates' models and bubblewrap to keep your own ones apart (and socat with it, Claude Code's sandbox for the conversation they are designed in), what the window draws models with, its file dialog and the keyring's command,
# then Forge among the desktop's apps (`nightforge install`). Safe to run again. The printer is set up in the window (⌘,).
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

# Without the weak dependencies: PrusaSlicer's bring 750 MB of map projections (proj-data), which no print needs
sudo dnf install -y --setopt=install_weak_deps=False prusa-slicer openscad bubblewrap socat python3-numpy qt6-qtquick3d zenity libsecret jq

bin/nightforge install
echo "Forge is ready: Hyper+D (Caps Lock + D) or the Launcher opens it. Its settings (⌘,) take your printer's address."
