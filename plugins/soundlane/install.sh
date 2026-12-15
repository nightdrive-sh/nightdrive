#!/bin/bash
# Soundlane's installer (plugin.conf): Rust and ALSA's headers to build the engine, Fedora's General MIDI SoundFont for the
# recorded instruments, then the engine built (`soundlane install`). Safe to run again: it builds anew, which is also how an
# update to the engine arrives.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

sudo dnf install -y cargo alsa-lib-devel fluid-soundfont-gm
bin/soundlane install
echo "Soundlane is ready: Hyper+N (Caps Lock + N) or the Launcher opens it."
