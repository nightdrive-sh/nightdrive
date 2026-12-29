# shellcheck shell=bash
# shellcheck disable=SC2154  # LIB is picker-setup's; data, state, DROPIN, OFF are picker-files.sh's
# Part of picker-setup (sourced by it): the choice, Files or GTK's as the Open and Save window. It is the shared
# settings' files.json, `picker`: "on" or "off", the same on every machine through sync (docs/sync.md), and unset it is
# on. What a machine has in place is made from it (picker-setup's apply).

SETTINGS=$LIB/../../../config/hypr/scripts/ndsettings.py
SEEDED=$state/nightdrive/picker-seeded

settings() { python3 -I "$SETTINGS" "$@"; }

# "on", "off" or nothing (never chosen). Exit 1 when the settings can't be read: then nothing is known, not that it is on.
# A damaged file too, which ndsettings reads as an empty one
choice() {
  local v f
  for f in "$(settings path files)" "$(settings path files --here)"; do
    [[ ! -e $f ]] || python3 -I -m json.tool "$f" >/dev/null 2>&1 || return 1
  done
  v=$(settings get files) || return 1
  sed -n 's/^  "picker": "\(on\|off\)",\{0,1\}$/\1/p' <<<"$v"
}

choose() { settings set files "picker=$1" >/dev/null; }

# The choice from before it was a setting (#6226), once: the backend in place was on, its flag off. That was
# each machine's own, so an off stays this machine's own value (as the plugins turned off did, ndsettings.py): shared, it
# would go as the machine joins a sync with an on, or be a conflict there. An on is shared, unless a sync brought an off
seed() {
  local was="" now
  [[ -e $SEEDED ]] && return 0
  [[ -f $DROPIN ]] && was=on
  [[ -e $OFF ]] && was=off
  if [[ -n $was ]] && ! grep -qs '^  "picker": ' "$(settings path files --here)"; then
    now=$(choice) || return 1
    if [[ $was == on && -z $now ]]; then choose on || return 1
    elif [[ $now != "$was" ]]; then settings override --no-apply files "picker=$was" >/dev/null || return 1
    fi
  fi
  mkdir -p "${SEEDED%/*}" && : > "$SEEDED"
}

# Never chosen here, but the user's own portal configuration names a backend for FileChooser: that is a choice too, and a
# default doesn't go over it (`files picker on` does)
own_backend() {
  local f
  f=$(conf_of hyprland)
  [[ $f == "$config/"* ]] && grep -qE '^org\.freedesktop\.impl\.portal\.FileChooser[ \t]*=' "$f"
}
# What the choice comes to on this machine: on or off
wanted() {
  local v
  v=$(choice) || return 1
  if [[ -z $v ]] && own_backend; then v=off; fi
  echo "${v:-on}"
}

# Files among this machine's apps (files enable), and not turned off (nightdrive plugins off files)
files_here() { [[ -f $data/applications/nightdrive-files.desktop ]]; }
files_off() { [[ -e $HOME/.local/state/nightdrive/plugins-off/files ]]; }
