#!/bin/bash
# Installs Lan Mouse (https://github.com/feschber/lan-mouse, GPL-3.0) for the plugin: upstream's Linux build pinned in
# release.conf (./pin writes it, a release only: upstream deletes its builds of main, #6181), downloaded for this
# machine's architecture and installed only when it matches the sha256 there (upstream signs nothing). Then its app icon
# from the same commit, a launcher entry that opens its window over the service and the xdph drop-in (#4211). Running it
# again is safe; --update (nightdrive update) only replaces a build that isn't the pinned one, without sudo.
#   install.sh [--update | --current]   --current: exit 0 when the pinned build is installed
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
repo=feschber/lan-mouse
lib=$HOME/.local/lib/nightdrive/lan-mouse
apps=${XDG_DATA_HOME:-$HOME/.local/share}/applications
icon=${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps/de.feschber.LanMouse.svg
units=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user
dropin=$units/xdg-desktop-portal-hyprland.service.d/nightdrive-lan-mouse.conf
# #5272's /dev/uinput rule, for a virtual keyboard the watchdog no longer has (#5282): an install removes it
old_rule=/etc/udev/rules.d/70-nightdrive-lan-mouse-uinput.rules
# What the program needs (its window is GTK 4 and libadwaita) and the watchdog's jq
PACKAGES="gtk4 libadwaita jq"

pinned() { sed -nE "s/^$1=//p" "$here/release.conf" 2>/dev/null || true; }
tag=$(pinned tag) commit=$(pinned commit)
case $(uname -m) in
  x86_64) asset=lan-mouse-linux-x86_64 sum=$(pinned x86_64_sha256) ;;
  aarch64) asset=lan-mouse-linux-arm64 sum=$(pinned aarch64_sha256) ;;
  *) echo "Lan Mouse has no Linux build for $(uname -m)" >&2; exit 1 ;;
esac
[[ -n $tag && -n $commit && -n $sum ]] || { echo "No Lan Mouse build pinned in $here/release.conf (./pin writes it)" >&2; exit 1; }

current() { [[ -x $lib/lan-mouse && $(cat "$lib/tag" 2>/dev/null) == "$tag" ]]; }
[[ ${1:-} != --current ]] || { current; exit; }
update=0
[[ ${1:-} == --update ]] && update=1
if (( update )) && current; then echo "    up to date"; exit 0; fi

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
# fail WHY: ends here, the reason also for a caller that shows only a summary (nightdrive sync's list of what failed)
fail() {
  echo "$1" >&2
  [[ -z ${NIGHTDRIVE_INSTALL_WHY:-} ]] || echo "$1" > "$NIGHTDRIVE_INSTALL_WHY"
  exit 1
}
# fetch URL FILE: on a failure, $why says whether the file is gone or GitHub couldn't be reached
fetch() {
  local err
  err=$(curl --proto '=https' --tlsv1.2 -fsSL -o "$tmp/$2" "$1" 2>&1) && return
  if [[ $err == *" 404"* ]]; then why="its download is no longer there (404: $1)"
  else why="its download failed (${err//$'\n'/ })"; fi
  return 1
}

if (( ! update )); then
  missing=()
  for p in $PACKAGES; do rpm -q "$p" >/dev/null 2>&1 || missing+=("$p"); done
  if (( ${#missing[@]} )); then
    echo "Installing ${missing[*]} (Lan Mouse's window and its watchdog)"
    sudo dnf install -y "${missing[@]}"
  fi
fi

echo "Downloading Lan Mouse $tag"
fetch "https://github.com/$repo/releases/download/$tag/$asset" lan-mouse || fail "Lan Mouse $tag not installed: $why"
echo "$sum  lan-mouse" | (cd "$tmp" && sha256sum --status -c) \
  || fail "Lan Mouse $tag not installed: the download doesn't match the sha256 in $here/release.conf"
mkdir -p "$lib"
# With its own check: set -e doesn't stop at a failure inside an && list, and the tag below would call it installed
{ install -m 755 "$tmp/lan-mouse" "$lib/lan-mouse.new" && mv -f "$lib/lan-mouse.new" "$lib/lan-mouse"; } \
  || fail "Lan Mouse $tag not installed: couldn't write $lib/lan-mouse"
echo "$tag" > "$lib/tag"
# `lan-mouse` in a terminal too (lan-mouse cli …), unless the name is taken: an own build stays the user's
[[ -e $HOME/.local/bin/lan-mouse && ! -L $HOME/.local/bin/lan-mouse ]] || ln -sfn "$lib/lan-mouse" "$HOME/.local/bin/lan-mouse"

# The app icon from the same commit, for the launcher entry and the notifications; one of the user's own stays
if [[ ! -L $icon ]]; then
  if ! fetch "https://raw.githubusercontent.com/$repo/$commit/lan-mouse-gtk/resources/de.feschber.LanMouse.svg" icon.svg; then
    echo "Lan Mouse's icon left out: $why" >&2
  elif echo "$(pinned icon_sha256)  icon.svg" | (cd "$tmp" && sha256sum --status -c); then
    mkdir -p "${icon%/*}" && install -m 644 "$tmp/icon.svg" "$icon"
  else
    echo "Lan Mouse's icon doesn't match its sha256: left out" >&2
  fi
fi

# The window, over the service: closing it leaves sharing on (the menu's switch turns it off)
mkdir -p "$apps"
cat > "$apps/nightdrive-lan-mouse.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Lan Mouse
Comment=One mouse and keyboard for this computer and another
Exec=$HOME/.local/bin/lanmouse window
Icon=de.feschber.LanMouse
Categories=Utility;
StartupWMClass=de.feschber.LanMouse
Terminal=false
EOF

# The units (link.sh links them too; here for an install before it ran) and the portal's room for files
mkdir -p "$units" "${dropin%/*}"
for u in "$here"/systemd/*.service; do
  ln -sfn "$u" "$units/${u##*/}"   # -f: a link left dangling by a removed checkout
done
ln -sfn "$here/share/xdph-files.conf" "$dropin"
# Without a user manager (a container) there is nothing to reload: the units are read as it starts
systemctl --user daemon-reload 2>/dev/null || true

# #5272 let every program of the user at the screen make input devices (/dev/uinput); nothing needs that now. Only
# its own rule goes, by its name and only with the line it wrote, and --update never asks for sudo
if (( ! update )) && [[ -f $old_rule ]] && grep -q 'KERNEL=="uinput".*uaccess' "$old_rule"; then
  echo "Removing $old_rule (/dev/uinput for the user at the screen, no longer needed)"
  if sudo rm -f "$old_rule"; then
    # The device keeps the rule's tag, and logind its access, until it is triggered again
    { sudo udevadm control --reload && sudo udevadm trigger --sysname-match=uinput; } 2>/dev/null || true
  else
    echo "  not removed: $old_rule still lets your programs make input devices; remove it with sudo" >&2
  fi
fi

# 0.12.0 spells 44 of release_bind's keys with other capitals (KeyRightalt is KeyRightAlt). One old name and it reads
# nothing of config.toml, and its next save writes the file without the computers and fingerprints: respelled before it
# starts, the old file kept beside
config=${XDG_CONFIG_HOME:-$HOME/.config}/lan-mouse/config.toml
if [[ -f $config ]]; then
  respell=()
  for k in LeftBrace RightBrace NumLock KpPlus ZenkakuHankaku KatakanaHiragana KpSlash SysRq RightAlt PageUp PageDown \
           KpEqual KpPlusMinus KpComma RightMeta WakeUp SendFile DeleteFile CycleWindows CloseCd EjectCd EjectCloseCd \
           NextSong PlayPause PreviousSong StopCd HomePage ScrollUp ScrollDown KpLeftParen KpRightParen PlayCd PauseCd \
           FastForward BassBoost AltErase BrightnessDown BrightnessUp SwitchVideoMode KbdIllumToggle KbdIllumDown \
           KbdIllumUp ForwardMail MicMute; do
    respell+=(-e "s/([\"'])Key$k\\1/\\1Key$k\\1/Ig")
  done
  sed -E "${respell[@]}" "$config" > "$tmp/config.toml"
  if ! cmp -s "$config" "$tmp/config.toml"; then
    cp -p --update=none "$config" "$config.before-0.12.0"
    cat "$tmp/config.toml" > "$config"   # into the same file: it may be a link
    echo "Respelled release_bind's keys for Lan Mouse 0.12 in $config (before: $config.before-0.12.0)"
  fi
fi

# A running Lan Mouse takes the new build at once
if systemctl --user -q is-active nightdrive-lan-mouse.service 2>/dev/null; then
  systemctl --user restart nightdrive-lan-mouse.service
fi
qs ipc call bar refreshModule lan-mouse >/dev/null 2>&1 || true
echo "Lan Mouse $tag installed. Add the other computer in its window (Lan Mouse in the launcher, or the top bar's menu)."
