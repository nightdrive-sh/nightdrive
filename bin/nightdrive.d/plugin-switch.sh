# shellcheck shell=bash
# shellcheck disable=SC2154  # scripts and off are bin/nightdrive's, which sources this file
# Part of the nightdrive command (sourced by bin/nightdrive): `nightdrive plugins off|on` (and `apps off|on`), with the
# user units a plugin folder brings. Apart from installing because it only hides and stops, never adds or deletes.

# A plugin folder's user units, by name: its systemd/ ones, and those its installer set up elsewhere (plugin.conf's units=,
# Ferry's ferry.service)
plugin_units() {
  local f
  for f in "$1"/systemd/*; do [[ -f $f ]] && echo "${f##*/}"; done
  sed -n 's/^units=//p' "$1/plugin.conf" 2>/dev/null | tr ' ' '\n' | sed '/^$/d'
}
# The units to stop and start: a template (name@.service, an instance per thing: VNC Display's devices) can't be either,
# so it stands for its instances, the ones loaded now and the ones enabled. Its drop-in (plugin_switch) covers them all.
unit_instances() {
  local u f
  for u; do
    [[ $u == *@.service ]] || { echo "$u"; continue; }
    {
      systemctl --user list-units --all --plain --no-legend "${u%.service}*.service" 2>/dev/null | awk '{ print $1 }'
      for f in "$HOME"/.config/systemd/user/*.wants/"${u%.service}"*.service; do [[ -e $f ]] && echo "${f##*/}"; done
    } | sort -u
  done
}

# Of the units given, those there is something to stop: not one systemd doesn't know on this machine (the plugin's
# installer hasn't set it up here), whose stop fails with "not loaded" (#5021). With no user systemd to ask, all of them
units_known() {
  local u s
  for u; do
    s=$(systemctl --user show -p LoadState -p ActiveState "$u" 2>/dev/null)
    [[ $s == *LoadState=not-found* && $s == *ActiveState=inactive* ]] || echo "$u"
  done
}

# plugins off|on NAME [--here]. The choice is the shared settings' plugins.json (ndsettings.py, #3360): {id: "off"}, the
# same on every machine through sync, or with --here this machine's own value ("off" or "on") over the shared one, kept
# only while it differs from it: off --here and on --here undo each other, leaving no value behind (#5021). A
# plugin this machine has its own value for changes only here without --here too, by the same rule (#5032): a value
# left behind, equal to the shared one, would keep a later shared change from this machine. Then this machine
# is made to match (plugin_toggle); `plugins apply` does the same after a sync.
plugin_switch() {
  local id name dir shared own here=""
  (( $# <= 3 )) || { echo "usage: nightdrive plugins $1 NAME [--here] (one at a time; nothing changed)" >&2; return 2; }
  IFS=$'\t' read -r id name dir < <(plugin_find "${2:-}")
  [[ -n ${id:-} ]] || { echo "Unknown plugin: ${2:-} (see: nightdrive plugins)" >&2; return 1; }
  case ${3:-} in
    --here) here=1 ;;
    "") ;;
    *) echo "usage: nightdrive plugins $1 NAME [--here] (one at a time; nothing changed)" >&2; return 2 ;;
  esac
  # First, as reading it moves in the plugins turned off before #3360, which are this machine's own values
  shared=$(python3 -I "$scripts/ndsettings.py" get --shared plugins) || return 1
  own=$(python3 -I "$scripts/ndsettings.py" path plugins --here) || return 1
  # A key a line, as in plugins_off_in; a null ("not set here") is an own value too
  grep -qs "^  \"$id\": " "$own" && here=1
  if [[ -z $here ]]; then
    python3 -I "$scripts/ndsettings.py" set plugins "$id=${1/#on/}" || return 1      # on is the key unset
  else
    if plugins_off_in <<<"$shared" | grep -qxF "$id"; then shared=off; else shared=on; fi
    if [[ $1 == "$shared" ]]; then
      python3 -I "$scripts/ndsettings.py" share --no-apply plugins "$id" >/dev/null || return 1
    else
      python3 -I "$scripts/ndsettings.py" override --no-apply plugins "$id=$1" >/dev/null || return 1
    fi
  fi
  plugin_toggle "$1" "$id" "$name" "$dir"
}

# The plugins that are off in the plugins area as `ndsettings get` prints it (stdin): a key a line, two spaces in, so a
# pattern reads them
plugins_off_in() { sed -n 's/^  "\([a-z0-9][a-z0-9_-]*\)": "off",\{0,1\}$/\1/p'; }
# Those off on this machine (its own values over the shared ones)
plugins_wanted_off() {
  local v
  v=$(python3 -I "$scripts/ndsettings.py" get plugins) || return 1
  plugins_off_in <<<"$v"
}

# plugins apply: this machine made to match the setting, after a sync brought another machine's change (ndsettings_apply)
plugins_apply() {
  local want id name dir
  # Unread, every plugin off would look wanted on: nothing changes then
  want=$(plugins_wanted_off) || { echo "plugins apply: the setting couldn't be read; nothing changed" >&2; return 1; }
  while IFS=$'\t' read -r id name dir; do
    [[ -n $id ]] || continue
    if grep -qxF "$id" <<<"$want"; then
      [[ -e $off/$id ]] || plugin_toggle off "$id" "$name" "$dir"
    elif [[ -e $off/$id ]]; then
      plugin_toggle on "$id" "$name" "$dir"
    fi
  done < <(plugin_rows | awk -F'\x1f' '{ print $1 "\t" $2 "\t" $9 }')
}

# Off: the desktop treats it as not installed (no bar module, menu, launcher rows, keys or shortcut lines:
# plugins_installed leaves it out) and its folder's units are stopped. They stay enabled, so its installed test (often
# `is-enabled`) still holds; a drop-in keeps them from starting at login while it's off. On: the drop-in goes and the
# units that ran when it was turned off (listed in its file in $off) or are enabled start again. A plugins.txt line has
# no units of its own here: only its rows and keys go. Needs nothing from the desktop, so it works from a terminal when
# the bar is stuck. $off's files are this machine's state, written from the setting: the units' drop-ins and the
# scripts read them.
plugin_toggle() {
  local id=$2 name=$3 dir=$4 u units=() run=() was=() stopped=""
  [[ $dir == - ]] || mapfile -t units < <(plugin_units "$dir")
  (( ${#units[@]} )) && mapfile -t run < <(unit_instances "${units[@]}")
  if [[ $1 == off ]]; then
    [[ -e $off/$id ]] && { echo "$name is already off."; return 0; }
    for u in "${run[@]}"; do systemctl --user -q is-active "$u" 2>/dev/null && was+=("$u"); done
    mkdir -p "$off" && printf '%s\n' "${was[@]}" | sed '/^$/d' > "$off/$id"
    for u in "${units[@]}"; do
      mkdir -p "$HOME/.config/systemd/user/$u.d"
      printf '%s\n' "# nightdrive plugins off $id: not started while the plugin is off (nightdrive plugins on $id removes this)" \
        "[Unit]" "ConditionPathExists=!%h/.local/state/nightdrive/plugins-off/$id" > "$HOME/.config/systemd/user/$u.d/nightdrive-off.conf"
    done
    if (( ${#units[@]} )); then
      systemctl --user daemon-reload 2>/dev/null
      mapfile -t run < <(units_known "${run[@]}")
      if (( ! ${#run[@]} )); then :
      elif systemctl --user stop "${run[@]}" 2>/dev/null; then stopped=", ${run[*]} stopped"
      else stopped=" (couldn't stop ${run[*]}: no user systemd?)"; fi
    fi
  else
    [[ -e $off/$id ]] || { echo "$name is already on."; return 0; }
    mapfile -t was < "$off/$id"
    rm -f "$off/$id"
    for u in "${units[@]}"; do
      rm -f "$HOME/.config/systemd/user/$u.d/nightdrive-off.conf"; rmdir "$HOME/.config/systemd/user/$u.d" 2>/dev/null
    done
    if (( ${#units[@]} )); then
      systemctl --user daemon-reload 2>/dev/null
      for u in "${run[@]}"; do
        [[ " ${was[*]} " == *" $u "* || $(systemctl --user is-enabled "$u" 2>/dev/null) == enabled ]] && systemctl --user start "$u" 2>/dev/null
      done
    fi
  fi
  plugins_installed >/dev/null
  bus_reload      # its sent_on commands and default notifications leave the catalogue while it's off (catalog.load, #4915)
  (session_env; qs ipc call bar refresh >/dev/null 2>&1) || true
  if [[ $1 == off ]]; then
    echo "$name is off: hidden from the desktop$stopped. Still installed: nightdrive plugins on $id brings it back."
  else
    echo "$name is on again."
  fi
}
