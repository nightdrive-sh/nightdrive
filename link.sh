#!/bin/bash
# Symlinks the config/ directories into ~/.config and copies the fonts.
# An existing file or directory is moved to <name>.bak-<timestamp>, which is said and, for install.sh's list at its end,
# added to the file $NIGHTDRIVE_KEPT names. Safe to re-run.
set -euo pipefail
repo=$(cd "$(dirname "$0")" && pwd)

# What this run links, "source<TAB>link" a line: `nightdrive doctor` (config/doctor/check_links.py) tells from it which
# links are gone since. Moved into place at the end, so a run that stops halfway leaves the last whole one.
links=$HOME/.local/state/nightdrive/links
mkdir -p "${links%/*}"; : > "$links.$$"
trap 'rm -f "$links.$$"' EXIT

link() {
  local src=$1 dst=$2
  [[ -z ${links:-} ]] || printf '%s\t%s\n' "$src" "$dst" >> "$links.$$"   # unset: install.d/link_test.py's link() alone
  if [[ -L $dst && $(readlink -f "$dst") == $(readlink -f "$src") ]]; then echo "ok          $dst"; return; fi
  # A dead link to the same file of a checkout that was moved (mv ~/dotfiles ~/elsewhere): replaced, not moved aside as
  # a .bak, which in ~/.local/bin is a command and in ~/.config/systemd/user a unit (#4728). Only on the same path in the
  # repo and of two parts at least (bin/foo, config/hypr): one ending in just /wallpapers may be a drive of the user's
  # that isn't mounted, and is kept as a .bak
  local rel=${src#"$repo/"}
  if [[ -L $dst && ! -e $dst && $src == "$repo/"* && $rel == */* && $(readlink "$dst") == */"$rel" ]]; then
    rm "$dst" && echo "removed     $dst (a moved checkout's)"
  fi
  if [[ -e $dst || -L $dst ]]; then
    local bak; bak=$dst.bak-$(date +%s)
    # ~/.bashrc sources every file in ~/.bashrc.d but hidden ones: yours would still run, after Nightdrive's
    [[ $dst != */.bashrc.d/* ]] || bak=${bak%/*}/.${bak##*/}
    mv "$dst" "$bak"
    echo "moved aside ${dst/#$HOME/\~} -> ${bak##*/}"
    [[ -z ${NIGHTDRIVE_KEPT:-} ]] || echo "$bak" >> "$NIGHTDRIVE_KEPT"
  fi
  mkdir -p "$(dirname "$dst")"
  ln -s "$src" "$dst"
  echo "linked      $dst -> $src"
}

# Links into the repo whose file is gone (it moved, e.g. into the plugin folders on 18.10.2026 or with a branch switch,
# or was removed) go before anything is linked again: link() would move a dead one aside as a .bak file, which in
# ~/.local/bin is a command and in ~/.config/systemd/user a unit. Only where link.sh (and plugins installed) links, and
# only dead links into the repo (or an external plugin's folder, also a removed one's): a link of your own to somewhere
# else stays. A Nightdrive unit's dead .wants link goes too (enable points it at the unit's file in the repo, not at the
# link), and the unit is enabled again once its new link is in place (below): otherwise it wouldn't start at the next
# login. A link into a checkout that was moved (mv ~/dotfiles ~/elsewhere) is left to link() (#4728).
external=$HOME/.local/share/nightdrive/plugins   # plugins from elsewhere (nightdrive plugins add)
reenable=()
for l in "$HOME"/.config/* "$HOME"/.config/{systemd/user,systemd/user/wireplumber.service.d,environment.d,keyd,alsa,voxtype,gtk-3.0,gtk-4.0}/* \
  "$HOME"/.config/systemd/user/*.wants/* "$HOME"/.config/fontconfig/conf.d/* "$HOME"/.config/wireplumber/wireplumber.conf.d/* \
  "$HOME"/.local/bin/* "$HOME"/.local/share/* "$HOME"/.local/share/{applications,nightdrive,easyeffects/output,voxtype/quickshell}/* \
  "$HOME"/.local/share/nautilus-python/extensions/* "$HOME"/.bashrc.d/* "$HOME"/.local/state/nightdrive/plugins.d/icons/*; do
  [[ -L $l && ! -e $l ]] || continue
  t=$(readlink "$l")
  if [[ $l == *.wants/* && ${l##*/} == nightdrive-* ]] || [[ $t == "$repo/"* || $t == "$external/"* ]]; then
    [[ $l == *.wants/* ]] && reenable+=("${l##*/}")
    rm "$l" && echo "removed     $l (its file is gone)"
  fi
done

for d in hypr hyprpolkitagent topbar fuzzel kitty ghostty alacritty foot quickshell screensaver greeter welcome; do   # hyprpolkitagent: the polkit password prompt's size; greeter: the lock at startup (greeter/lock.qml) and the preview; welcome: Welcome to Nightdrive
  link "$repo/config/$d" "$HOME/.config/$d"
done
# foot's config includes your local.ini and won't start without one
[[ -e $repo/config/foot/local.ini ]] || : > "$repo/config/foot/local.ini"
# Waybar drew the top bar until 13.10.2026; its config is gone from the repo (a leftover config/waybar only holds
# the old generated bar.css and your local.css), so the link goes
[[ -L $HOME/.config/waybar && $(readlink "$HOME/.config/waybar") == "$repo/config/waybar" ]] && rm "$HOME/.config/waybar" && echo "removed     $HOME/.config/waybar"
# The top bar used to be Waybar (config/waybar): drop its old link
[[ -L $HOME/.config/waybar && ! -e $HOME/.config/waybar ]] && rm "$HOME/.config/waybar" && echo "removed     $HOME/.config/waybar (old link)"
# Mako showed the notifications until 14.10.2026; Quickshell does now (quickshell/Notifs.qml). Its old link goes, and the
# unit is masked: D-Bus activation would start mako for the first notification and take the name from Quickshell.
[[ -L $HOME/.config/mako && ! -e $HOME/.config/mako ]] && rm "$HOME/.config/mako" && echo "removed     $HOME/.config/mako (old link)"
mako=$(systemctl --user list-unit-files --no-legend mako.service 2>/dev/null | awk '{ print $2 }' || true)
systemctl --user mask --now mako.service >/dev/null 2>&1 || true
[[ -z $mako || $mako == masked ]] || echo "turned off  mako.service (systemctl --user unmask mako.service turns it on)"
# The share window (Screen Mirroring, Cast, video calls): xdg-desktop-portal-hyprland runs our picker (hypr/scripts/share-picker,
# quickshell/SharePicker.qml). Written here: the path must be absolute, and the file is git-ignored. Read when xdph starts.
xdph="$repo/config/hypr/xdph.conf"
want="screencopy {
    custom_picker_binary = $HOME/.config/hypr/scripts/share-picker
}"
if [[ $(cat "$xdph" 2>/dev/null) != "$want" ]]; then
  printf '%s\n' "$want" > "$xdph"; echo "wrote       $xdph"
  systemctl --user try-restart xdg-desktop-portal-hyprland >/dev/null 2>&1 || true
fi
# ~/.local/bin in the PATH of the user's systemd (Hyprland's: hypr/path.lua), read when it starts
link "$repo/config/environment.d/50-nightdrive-path.conf" "$HOME/.config/environment.d/50-nightdrive-path.conf"
link "$repo/config/gtk-4.0/gtk.css" "$HOME/.config/gtk-4.0/gtk.css"   # GTK 4 / libadwaita apps (Nautilus) in the theme's colours
link "$repo/config/gtk-3.0/gtk.css" "$HOME/.config/gtk-3.0/gtk.css"
# Apostrophe is a Flatpak: it reads its own config dir (plugins/apostrophe/install.sh lets the sandbox read config/gtk-4.0)
link "$repo/config/gtk-4.0/apostrophe.css" "$HOME/.var/app/org.gnome.gitlab.somas.Apostrophe/config/gtk-4.0/gtk.css"
# sans-serif and system-ui are Inter, monospace JetBrains Mono, for every app that asks fontconfig (#3867)
link "$repo/config/fontconfig/conf.d/05-nightdrive-fonts.conf" "$HOME/.config/fontconfig/conf.d/05-nightdrive-fonts.conf"
link "$repo/config/fontconfig/conf.d/10-nerd-font-symbols.conf" "$HOME/.config/fontconfig/conf.d/10-nerd-font-symbols.conf"

# EasyEffects (headphone EQ): presets as links, settings as a copy (KConfig would replace a link with a regular file)
mkdir -p "$HOME/.local/share/easyeffects/output" "$HOME/.config/easyeffects/db"
for f in "$repo"/config/easyeffects/output/*.json; do link "$f" "$HOME/.local/share/easyeffects/output/$(basename "$f")"; done
cp -n "$repo/config/easyeffects/db/easyeffectsrc" "$HOME/.config/easyeffects/db/easyeffectsrc"

link "$repo/config/wireplumber/wireplumber.conf.d/51-bt-no-headset-autoswitch.conf" "$HOME/.config/wireplumber/wireplumber.conf.d/51-bt-no-headset-autoswitch.conf"   # don't make the BT headset mic the default
# Network speakers (AirPlay, Sonos) aren't the default or an app's output after a login (hypr/scripts/forget-network-sound)
link "$repo/config/systemd/user/wireplumber.service.d/50-nightdrive-forget-network-sound.conf" "$HOME/.config/systemd/user/wireplumber.service.d/50-nightdrive-forget-network-sound.conf"

link "$repo/config/applications/nm-connection-editor.desktop" "$HOME/.local/share/applications/nm-connection-editor.desktop"   # Fedora ships none
# Settings (config/settings): its entry and icon, with Exec's full path, which a link can't have
"$repo/bin/settings" install
# slack:, zoommtg: … links of apps with no Linux version: a notification instead of the portal's "No Apps available"
link "$repo/config/applications/nightdrive-app-link.desktop" "$HOME/.local/share/applications/nightdrive-app-link.desktop"
# macbook_mic alias for dictation (voxtype): the MacBook's mic on Asahi, by its filter's name there, and on Aurora, whose
# filter's name `dictate daemon` reads (#6155); the default mic elsewhere
case $("$repo/config/hypr/scripts/platform" remix) in
  asahi) asound=asoundrc ;;
  aurora) asound=asoundrc.aurora ;;
  *) asound=asoundrc.generic ;;
esac
link "$repo/config/alsa/$asound" "$HOME/.config/alsa/asoundrc"
# Mac Keyboard Shortcuts plugin (plugins/keyd): keyd-application-mapper's per-app keys (the link from before the folder,
# config/keyd, went with the dead links above). The mapper dies when its app.conf goes for a moment (a branch switch
# moves the file), and the plugin's hyprland.lua starts it only with Hyprland: it starts again here while the plugin is
# on. It reads the windows from Hyprland, so only inside a Hyprland session. Only when /etc/keyd's config is the
# plugin's (plugins/keyd/ours): with a keyd of the user's own from before Nightdrive, our per-app keys would change theirs
if "$repo/plugins/keyd/ours"; then
  link "$repo/plugins/keyd/app.conf" "$HOME/.config/keyd/app.conf"
  # The mapper is a Python script: its command line starts with python3 and its path. Matching the name anywhere would
  # count any process that mentions it (a grep, an editor), and another user's mapper doesn't read this app.conf.
  if [[ ! -e $HOME/.local/state/nightdrive/plugins-off/keyd && -n ${HYPRLAND_INSTANCE_SIGNATURE:-} ]] \
    && ! pgrep -u "$UID" -f '^([^ ]*/)?python3?[0-9.]* ([^ ]*/)?keyd-application-mapper( |$)' >/dev/null; then
    setsid sg keyd -c "keyd-application-mapper -d" </dev/null >/dev/null 2>&1 &
    echo "started     keyd-application-mapper"
  fi
else
  # Before #4806 a keyd of the user's own got our app.conf too: theirs goes back (#4844)
  "$repo/plugins/keyd/restore-app-conf" || true
fi
# VS Code plugin (plugins/vscode): its Wayland flags. The link from before the folder (config/code-flags.conf, 19.10.2026)
# went with the dead links above.
command -v code >/dev/null && link "$repo/plugins/vscode/code-flags.conf" "$HOME/.config/code-flags.conf"
# Deck's desktop file from before 23.10.2026 runs deck-open (in hypr/scripts before its folder, 18.10.2026), now
# deck-window in plugins/deck/bin (~/.local/bin)
deck_desktop=$HOME/.local/share/applications/deck.desktop
if [[ -f $deck_desktop ]] && grep -q '^Exec=.*deck-open' "$deck_desktop"; then
  sed -i "s#^Exec=.*deck-open#Exec=$HOME/.local/bin/deck-window#" "$deck_desktop" && echo "fixed       $deck_desktop"
fi
# Web apps from before 19.10.2026 lack --no-first-run (webapp-add): each has a Chromium profile of its own, so each was a
# first run, and Fedora's /etc/chromium/master_preferences opened its first_run_tabs page in a window of its own
for f in "$HOME"/.local/share/applications/webapp-*.desktop; do
  [[ -f $f ]] && grep -q '^Exec=chromium-browser .*--app=' "$f" && ! grep -q -- '--no-first-run' "$f" || continue
  sed -i 's#^Exec=chromium-browser #Exec=chromium-browser --no-first-run #' "$f" && echo "fixed       $f"
done

# Session target: brings up graphical-session.target, which xdg-desktop-portal needs (started by hyprland.lua)
link "$repo/config/systemd/user/nightdrive-session.target" "$HOME/.config/systemd/user/nightdrive-session.target"
# Update check: every 6 h a fetch, and a notification when new commits are waiting (nightdrive update check).
# The controller's Xbox button (nightdrive-gamepad.service) and the printers' service (nightdrive-printers.service) are
# enabled below, with the update check.
# Snippets, crash reports, Companion, the Hub's sync and backup: linked only, started when turned on (nightdrive snippets enable; launcher ›
# Settings › Notifications; Settings › Companion; nightdrive backup setup). The plugin folders' units are linked below.
# The services' failure notice: OnFailure=nightdrive-unit-failed@%n.service in a unit (hypr/scripts/unit_failed.py).
units=(nightdrive-update-check.service nightdrive-update-check.timer nightdrive-snippets.service
       nightdrive-crash-reports.service nightdrive-companion.service nightdrive-unit-failed@.service
       nightdrive-hub-sync.service nightdrive-hub-sync.timer nightdrive-hub-live.service nightdrive-backup.service nightdrive-backup.timer
       nightdrive-gamepad.service nightdrive-signals.service nightdrive-signals-logind.service
       nightdrive-signals-hyprland.service nightdrive-signals-devices.service
       nightdrive-signals-pipewire.service nightdrive-signals-downloads.service nightdrive-signals-journal.service
       nightdrive-signals-graphics.service nightdrive-printers.service)
for u in "${units[@]}"; do link "$repo/config/systemd/user/$u" "$HOME/.config/systemd/user/$u"; done

# ⌘Enter (terminal) and ⌘⌃Enter (Claude Code) open in ~/Projects, and kitty fails to start in a folder that doesn't exist
mkdir -p "$HOME/Projects"

# Claude Code's notifications come from "Claude" with the session's topic, a click goes to its window, and a permission
# request has Allow and Deny (hypr/scripts/claude-notify: Notification and PermissionRequest hooks in
# ~/.claude/settings.json, each added once and kept beside your own hooks). Its own terminal notification (kitty's, the
# same for every session) goes off, unless you picked a channel.
cn='~/.config/hypr/scripts/claude-notify'
# In CLAUDE_CONFIG_DIR when link.sh runs in another account's terminal, with the .claude.json below: the hooks go to
# the same account whose own notification goes off (#4920)
cs="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/settings.json"
# A permission request or question waits in the hook for Companion's answer as long as it is open in the terminal, up
# to a day (claude-notify's WAIT_OPEN, #3162), not Claude Code's default 600 s: its PermissionRequest hook gets this
hook_timeout=86400
mkdir -p "$(dirname "$cs")"; [[ -s $cs ]] || echo '{}' > "$cs"
# jq's output replaces the file the path leads to, keeping its mode: a plain `> tmp && mv tmp FILE` made a 0600
# ~/.claude.json (MCP servers' env can hold secrets) readable by all, and a symlinked settings.json a plain file (#4728).
# The new file is written beside the target and moved over it, so Claude Code never reads half of one
jq_edit() {
  local f; f=$(readlink -f "$1") || return 1; shift
  local t; t=$(umask 077 && mktemp "$f.XXXXXX") || return 1
  if jq "$@" "$f" > "$t" && chmod --reference="$f" "$t" && mv "$t" "$f"; then return 0; fi
  rm -f "$t"; return 1
}
for ev in Notification PermissionRequest; do
  jq -e --arg e "$ev" --arg c "$cn" '[.hooks[$e][]?.hooks[]?.command] | index($c)' "$cs" >/dev/null 2>&1 && continue
  jq_edit "$cs" --arg e "$ev" --arg c "$cn" '.hooks[$e] += [{matcher: "", hooks: [{type: "command", command: $c}]}]' || true
done
if jq -e --arg c "$cn" --argjson t "$hook_timeout" 'any(.hooks.PermissionRequest[]?.hooks[]?; .command == $c and .timeout != $t)' \
     "$cs" >/dev/null 2>&1; then
  jq_edit "$cs" --arg c "$cn" --argjson t "$hook_timeout" \
    '.hooks.PermissionRequest[]?.hooks[]? |= (if .command == $c then .timeout = $t else . end)' || true
fi
cg="${CLAUDE_CONFIG_DIR:-$HOME}/.claude.json"
if [[ -s $cg ]] && jq -e '.preferredNotifChannel == null or .preferredNotifChannel == "auto"' "$cg" >/dev/null 2>&1; then
  jq_edit "$cg" '.preferredNotifChannel = "notifications_disabled"' || true
fi

# The nightdrive command (bin/nightdrive). Its parts in bin/nightdrive.d are sourced from the repo, not commands: not linked
mkdir -p "$HOME/.local/bin"
for f in "$repo"/bin/*; do [[ -d $f ]] || link "$f" "$HOME/.local/bin/$(basename "$f")"; done

# Plugin folders (plugins/<id>/ and the external ones, see plugins/README.md): their commands (bin/), user units
# (systemd/) and Files extensions (nautilus-python/, which show only while the plugin is on), whether installed or not: an
# installer runs its own command and enables its unit. A unit that now comes
# from somewhere else is restarted if it runs, so it runs the new file. An external one whose id the repo already has is
# skipped, as bin/nightdrive skips it, and its files never replace one that is already there (link() would move that
# aside): it can't take over the repo's commands or units.
restart=()
declare -A owner=()   # a plugin folder's unit -> the plugin's id (one that is off isn't started below)
taken=" $(grep -vE '^\s*(#|$)' "$repo/plugins.txt" | cut -d'|' -f1 | tr '\n' ' ')"
held() {   # $2 is there and isn't $1's link, while $1 is an external plugin's file
  [[ $1 == "$external/"* && ( -e $2 || -L $2 ) && $(readlink -f "$2") != "$(readlink -f "$1")" ]] || return 1
  echo "skipped     $2 (already there, not replaced by the external plugin's)"
}
for d in "$repo"/plugins/*/ "$external"/*/; do
  [[ -f $d/plugin.conf && $taken != *" $(basename "$d") "* ]] || continue
  taken+="$(basename "$d") "
  for f in "$d"bin/*; do
    [[ -f $f && $f != *_test.py ]] || continue   # a test kept beside its command isn't a command (#5256)
    held "$f" "$HOME/.local/bin/$(basename "$f")" || link "$f" "$HOME/.local/bin/$(basename "$f")"
  done
  for f in "$d"nautilus-python/*.py; do
    [[ -f $f ]] || continue
    held "$f" "$HOME/.local/share/nautilus-python/extensions/$(basename "$f")" \
      || link "$f" "$HOME/.local/share/nautilus-python/extensions/$(basename "$f")"
  done
  for f in "$d"systemd/*; do
    [[ -f $f ]] || continue
    u=$HOME/.config/systemd/user/$(basename "$f")
    held "$f" "$u" && continue
    [[ $(readlink "$u") == "$f" ]] || restart+=("$(basename "$f")")
    link "$f" "$u"
    units+=("$(basename "$f")"); owner[$(basename "$f")]=$(basename "$d")
  done
done
systemctl --user daemon-reload 2>/dev/null || true
systemctl --user enable --now nightdrive-update-check.timer 2>/dev/null || true
# The controller's Xbox button opens Games (hypr/scripts/gamepad-home): on for everyone, idle without a controller
systemctl --user enable --now nightdrive-gamepad.service 2>/dev/null || true
# The default printer by network and the printers' state (config/printers/service.py): on for everyone
systemctl --user enable --now nightdrive-printers.service 2>/dev/null || true
# The signal bus (docs/signals.md): on for everyone, as sources and rules come to rely on it (Dashboard #3747)
systemctl --user enable --now nightdrive-signals.service nightdrive-signals-logind.service \
  nightdrive-signals-hyprland.service nightdrive-signals-devices.service \
  nightdrive-signals-pipewire.service nightdrive-signals-downloads.service \
  nightdrive-signals-journal.service nightdrive-signals-graphics.service 2>/dev/null || true
# enable --now doesn't restart a running one, which keeps the code it started with (an update's, #4689): restarted when
# a file it loads is newer than its start, not every time, as a restart empties the bus's history and the sensors send
# their states again (config/signals/stale.py). Then the bus reads the catalogue again, a plugin's signals.json too.
mapfile -t stale < <(python3 -I "$repo/config/signals/stale.py" 2>/dev/null)
(( ${#stale[@]} )) && systemctl --user try-restart "${stale[@]}" 2>/dev/null && echo "restarted   ${stale[*]} (new code)"
"$repo/config/hypr/scripts/signals" reload >/dev/null 2>&1 || true
# The Hub's sync on every change (#4069) came after the timer: on wherever the timer is, as `nightdrive hub timer on`
# turns both on now. Restarted when it runs, as a long-running Python keeps the code it started with (an update).
[[ $(systemctl --user is-enabled nightdrive-hub-sync.timer 2>/dev/null) == enabled ]] &&
  { systemctl --user enable nightdrive-hub-live.service 2>/dev/null || true; systemctl --user restart nightdrive-hub-live.service \
    2>/dev/null || true; }
# Home Assistant's states on the bus (#3775) came after its installer had run for some: on where it is set up, unless
# the plugin is off. Idle while no rule names an entity. Restarted, as hub-live: a running one keeps its old code
# (enable --now doesn't restart it, #4809)
[[ -f $HOME/.config/nightdrive/home-assistant && ! -e $HOME/.local/state/nightdrive/plugins-off/home-assistant ]] &&
  { systemctl --user enable nightdrive-home-assistant-signals.service 2>/dev/null || true
    systemctl --user restart nightdrive-home-assistant-signals.service 2>/dev/null || true; }
# Forge's printer keeping its computer awake (#4570) came after Forge: on where Forge is installed, unless it is off.
# Restarted, as it runs all the time with the code it started with.
[[ -f ${XDG_DATA_HOME:-$HOME/.local/share}/applications/nightforge.desktop && ! -e $HOME/.local/state/nightdrive/plugins-off/forge ]] &&
  { systemctl --user enable nightdrive-forge-awake.service 2>/dev/null && systemctl --user restart nightdrive-forge-awake.service \
    2>/dev/null || true; }
# Controllers' service runs all the time with the code it started with; try: only where it is installed and on
systemctl --user try-restart nightdrive-controllers.service 2>/dev/null || true
# Companion's server, when its code is newer than its start and nothing started from the phone runs under it (#6197)
python3 -I "$repo/config/companion/lib/stale_server.py" || true
for u in "${reenable[@]}"; do
  [[ -e $HOME/.config/systemd/user/$u ]] && systemctl --user enable "$u" 2>/dev/null && echo "enabled     $u (again)"
done
(( ${#restart[@]} )) && { systemctl --user try-restart "${restart[@]}" 2>/dev/null || true; }
# A unit that failed stays failed, and neither enable nor try-restart starts it: e.g. one that systemd kept restarting on
# its old path until a branch switch removed the file hit the start limit ("Start request repeated too quickly"). An
# enabled one starts again (a static one, like the update check's service, is the timer's to start), unless its plugin
# is off (nightdrive plugins off).
for u in "${units[@]}" "${reenable[@]}"; do
  [[ -n ${owner[$u]:-} && -e $HOME/.local/state/nightdrive/plugins-off/${owner[$u]} ]] && continue
  [[ $(systemctl --user is-enabled "$u" 2>/dev/null) == enabled ]] && systemctl --user -q is-failed "$u" 2>/dev/null || continue
  systemctl --user reset-failed "$u" 2>/dev/null || true
  if systemctl --user start "$u" 2>/dev/null; then echo "started     $u (it had failed)"
  else echo "failed      $u: see systemctl --user status $u"; fi
done

link "$repo/wallpapers" "$HOME/.local/share/wallpapers"   # wallpapers (chosen via: launcher › Settings › Background, hypr/scripts/wallpaper)
link "$repo/sounds" "$HOME/.local/share/nightdrive/sounds"   # notification sounds (launcher › Settings › Notifications, hypr/scripts/sounds)
# Fedora Asahi's steam package installs a steam locomotive as the hicolor "steam" icon (the launcher and the bar fall back
# to hicolor): Papirus's Steam logo goes in front of it in the user's hicolor
papirus_steam=/usr/share/icons/Papirus/32x32/apps/steam.svg
[[ -f $papirus_steam ]] && link "$papirus_steam" "$HOME/.local/share/icons/hicolor/scalable/apps/steam.svg"

# Bash: prompt, history, ble.sh (Fedora's ~/.bashrc sources ~/.bashrc.d/*)
mkdir -p "$HOME/.bashrc.d"
for f in "$repo"/config/bash/*.sh; do link "$f" "$HOME/.bashrc.d/$(basename "$f")"; done

# Voxtype (speech to text, F5): config. The binaries ~/.local/bin/voxtype{,-onnx} and models ~/.local/share/voxtype/models are installed by hand (see docs/dictation.md).
mkdir -p "$HOME/.config/voxtype"
link "$repo/config/voxtype/config.toml" "$HOME/.config/voxtype/config.toml"
# Until 30.10.2026 Voxtype drew the dictation toast in a Quickshell of its own (our OsdSurface.qml linked into
# ~/.local/share/voxtype/quickshell, its links removed above); now Nightdrive's shell does (quickshell/DictationToast.qml)
# and config.toml turns Voxtype's off. A daemon started before that still runs it: restart the daemon once, as at login
# (dictate daemon closes the old card).
if pgrep -u "$(id -u)" -f '[q]s -p .*/voxtype/quickshell' >/dev/null && [[ -n ${WAYLAND_DISPLAY:-} ]]; then
  pkill -u "$(id -u)" -f '[v]oxtype.* daemon$' && sleep 0.5
  setsid -f env PATH="$HOME/.local/bin:$PATH" "$HOME/.config/hypr/scripts/dictate" daemon >/dev/null 2>&1
  echo "restarted   the dictation daemon (its toast is Nightdrive's own now)"
fi

# Firefox: userChrome.css (tabs below the address bar) into the default profile, and user.js (enables userChrome.css)
# with the choices of launcher › Settings › Apps › Firefox: firefox-prefs writes it, as it isn't a link. The profile is in
# ~/.mozilla/firefox when that existed before Firefox 147 moved new ones under ~/.config/mozilla (#4728)
for p in "$HOME"/.config/mozilla/firefox/*.default-release "$HOME"/.mozilla/firefox/*.default-release; do
  [[ -d $p ]] || continue
  mkdir -p "$p/chrome"
  link "$repo/config/firefox/userChrome.css" "$p/chrome/userChrome.css"
  link "$repo/config/firefox/userContent.css" "$p/chrome/userContent.css"
done
"$repo/config/hypr/scripts/firefox-prefs" apply

# Thunderbird: Nightdrive's userChrome.css (Lucide icons are read straight from the repo's icons/ directory), user.js
# and the folder-pane toggle button add-on. The toolbar button order lives in xulstore.json (see docs/thunderbird.md).
for p in "$HOME"/.config/thunderbird/*.default-release; do
  [[ -d $p ]] || continue
  mkdir -p "$p/chrome" "$p/extensions"
  link "$repo/config/thunderbird/userChrome.css" "$p/chrome/userChrome.css"
  link "$repo/config/thunderbird/userContent.css" "$p/chrome/userContent.css"
  link "$repo/config/thunderbird/user.js" "$p/user.js"
  sed "s|@DIR@|$repo/config/thunderbird|" "$repo/config/thunderbird/icons.css.in" > "$p/chrome/nightdrive-icons.css"
  xpi="$p/extensions/folderpane-toggle@jokela-night.xpi"
  rm -f "$xpi"
  (cd "$repo/config/thunderbird/folderpane-toggle" && zip -qj "$xpi" manifest.json background.js sidebar.svg)
  echo "built       $xpi"
done

# The installed parts' list, and the installed plugin folders' parts gathered where the desktop reads them
"$repo/bin/nightdrive" plugins installed >/dev/null 2>&1 || true

mkdir -p "$HOME/.local/share/fonts"
cp -u "$repo"/fonts/*.ttf "$HOME/.local/share/fonts/"   # -u: an updated font in the repo replaces the old one
fc-cache -f

mv "$links.$$" "$links"
