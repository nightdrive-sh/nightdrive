#!/bin/bash
# Studio's installer (plugin.conf): Rust and ALSA's headers to build the engine, Fedora's General MIDI SoundFont for the
# recorded instruments, then the engine built (`nightstudio install`). Safe to run again: it builds anew, which is also how an
# update to the engine arrives.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

# plugin.conf's packages, asked for only when one is missing
rpm -q cargo alsa-lib-devel fluid-soundfont-gm >/dev/null 2>&1 || sudo dnf install -y cargo alsa-lib-devel fluid-soundfont-gm
bin/nightstudio install
echo "Studio is ready (a preview): the launcher or nightstudio opens it, and ? in it lists the keys."
