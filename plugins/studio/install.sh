#!/bin/bash
# Studio's installer (plugin.conf): Rust and ALSA's headers to build the engine, Fedora's General MIDI SoundFont for the
# recorded instruments, a udev rule for a Komplete Kontrol A keyboard, then the engine built (`nightstudio install`).
# Safe to run again: it builds anew, which is also how an update to the engine arrives.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

# plugin.conf's packages, asked for only when one is missing
rpm -q cargo alsa-lib-devel fluid-soundfont-gm >/dev/null 2>&1 || sudo dnf install -y cargo alsa-lib-devel fluid-soundfont-gm
# A Komplete Kontrol A25/A49/A61's buttons, knobs and display are reached over HID (#5416), and /dev/hidraw is root's
# unless this rule gives it to the user at the desk; without it the keyboard is only its keys, wheels and knobs as MIDI
rule=/etc/udev/rules.d/70-nightdrive-komplete-kontrol.rules
want='SUBSYSTEM=="hidraw", ATTRS{idVendor}=="17cc", ATTRS{idProduct}=="1730|1740|1750", TAG+="uaccess"'
if [[ $(cat "$rule" 2>/dev/null) != "$want" ]]; then
  echo "Adding $rule, for a Komplete Kontrol A keyboard's buttons and knobs"
  echo "$want" | sudo tee "$rule" >/dev/null
  sudo udevadm control --reload
  sudo udevadm trigger --subsystem-match=hidraw --action=add
fi
bin/nightstudio install
echo "Studio is ready (a preview): the launcher or nightstudio opens it, and ? in it lists the keys."
