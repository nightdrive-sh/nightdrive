# shellcheck shell=bash
# shellcheck disable=SC2154  # LIB is picker-setup's; data, state, DROPIN, OFF are picker-files.sh's
# Part of picker-setup (sourced by it): the choice, Files or GTK's as the Open and Save window. It is the shared
# settings' files.json, `picker`: "on" or "off", the same on every machine through sync (docs/sync.md), and unset it is
# on. What a machine has in place is made from it (picker-setup's apply).

SETTINGS=$LIB/../../../config/hypr/scripts/ndsettings.py
SEEDED=$state/nightdrive/picker-seeded

settings() { python3 -I "$SETTINGS" "$@"; }

# "on", "off" or nothing (never chosen). Exit 1 when the settings can't be read: then nothing is known, not that it is on
choice() {
  local v
  v=$(settings get files) || return 1
  sed -n 's/^  "picker": "\(on\|off\)",\{0,1\}$/\1/p' <<<"$v"
}

choose() { settings set files "picker=$1" >/dev/null; }

# The choice from before it was a setting (#6226), once: the backend in place was on, its flag off. Where another
# machine's sync brought a choice first and it differs, this machine keeps its own, as its own value
seed() {
  local was="" now
  [[ -e $SEEDED ]] && return 0
  [[ -f $DROPIN ]] && was=on
  [[ -e $OFF ]] && was=off
  if [[ -n $was ]] && ! grep -qs '^  "picker": ' "$(settings path files --here)"; then
    now=$(choice) || return 1
    if [[ -z $now ]]; then choose "$was" || return 1
    elif [[ $now != "$was" ]]; then settings override --no-apply files "picker=$was" >/dev/null || return 1
    fi
  fi
  mkdir -p "${SEEDED%/*}" && : > "$SEEDED"
}

# Files among this machine's apps (files enable), and not turned off (nightdrive plugins off files)
files_here() { [[ -f $data/applications/nightdrive-files.desktop ]]; }
files_off() { [[ -e $HOME/.local/state/nightdrive/plugins-off/files ]]; }
