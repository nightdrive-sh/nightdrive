# shellcheck shell=bash
# shellcheck disable=SC2154  # repo, scripts, cache, external, off and fresh are bin/nightdrive's, which sources this file
# Part of the nightdrive command (sourced by bin/nightdrive): what adds or takes away a plugin. `plugins install`
# (and `apps install`, offer_apps), `plugins add` for an external one (linked when installed), `plugins remove`.

# plugins install NAME…: one as plugin_install does it; several in the order given, where a failure doesn't stop the rest.
# An unknown name is said before anything is installed, and the end lists what came and what didn't (exit 1).
# sudo asks once: its timestamp is kept alive while they install (as in install.sh), and the list of installed plugins is
# made anew only after the last, as that drops the timestamp where an external plugin is installed (plugins). An
# external one among these gets no such root: plugin_run drops it first, and nothing is kept alive (#4726).
plugins_install() {
  local n id name dir ids=() unknown=() came=() failed=() again=() keep="" ext=0 stopped=0 why rc
  local -A names=() from=()
  (( $# )) || { echo "usage: nightdrive plugins install NAME…" >&2; return 2; }
  for n; do
    IFS=$'\t' read -r id name dir < <(plugin_find "$n")
    [[ -n ${id:-} ]] || { unknown+=("${n:-\"\"}"); continue; }
    [[ -n ${names[$id]:-} ]] && continue      # named twice (by its id and its name)
    ids+=("$id"); names[$id]=$name; from[$id]=$dir
    [[ $dir == "$external/"* ]] && ext=1
  done
  if (( ${#unknown[@]} )); then
    printf 'Unknown plugin: %s\n' "${unknown[@]}" >&2
    echo "Nothing installed (see: nightdrive plugins)" >&2; return 1
  fi
  (( ${#ids[@]} > 1 )) || { plugin_install "${ids[0]}"; return; }
  # Its output elsewhere: the sleep left after the kill would hold a caller's pipe open
  if (( !ext )); then
    while sleep 50; do kill -0 $$ 2>/dev/null || exit; sudo -n -v; done </dev/null >/dev/null 2>&1 &
    keep=$!
  fi
  why=$(mktemp)      # an installer that knows why it failed says it here (#6181): its output has scrolled past by the end
  trap 'stopped=1' INT      # Ctrl+C ends the one installing and the rest, but those that came are still taken into use
  for id in "${ids[@]}"; do
    if (( stopped )); then failed+=("${names[$id]}: not tried"); again+=("$id"); continue; fi
    : > "$why"
    if NIGHTDRIVE_INSTALL_WHY=$why plugin_run "$id"; then came+=("$id")
    else
      rc=$?; n=$(head -c 500 "$why" | tr -s '[:cntrl:][:space:]' ' ')
      failed+=("${names[$id]}: ${n:-its installer failed (exit $rc)}"); again+=("$id")
    fi
  done
  trap - INT
  rm -f "$why"
  [[ -z $keep ]] || kill "$keep" 2>/dev/null
  plugins_refresh
  for id in "${came[@]}"; do plugin_signal "$id" "${names[$id]}" "${from[$id]}"; done
  echo
  n=""; for id in "${came[@]}"; do n+="${n:+, }${names[$id]}"; done
  [[ -z $n ]] || echo "Installed: $n."
  (( ${#failed[@]} )) || return 0
  printf 'Failed: %s\n' "${failed[@]}" >&2
  echo "Run again: nightdrive plugins install ${again[*]}" >&2
  (( stopped )) && return 130
  return 1
}

# One plugin installed and taken into use (offer_apps too)
plugin_install() {
  local id name dir rc
  IFS=$'\t' read -r id name dir < <(plugin_find "$1")
  [[ -n ${id:-} ]] || { echo "Unknown plugin: ${1:-} (see: nightdrive plugins)" >&2; exit 1; }
  plugin_run "$id"; rc=$?
  plugins_refresh
  (( rc == 0 )) && plugin_signal "$id" "$name" "$dir"
  return $rc
}
# The desktop told of what was installed
plugins_refresh() {
  plugins_installed >/dev/null
  bus_reload      # an external one's signals.json joins the catalogue only now, with $fresh gone (catalog.files)
  qs ipc call bar refresh >/dev/null 2>&1 || true
}
plugin_signal() {      # ID NAME FOLDER
  bus_signal plugin.installed plugins "name=$1" "title=$2" \
    "source=$([[ $3 == "$external/"* ]] && echo external || echo nightdrive)"
}

# Runs a plugin's installer (by its id) in its folder (the repo for plugins.txt); plugins_refresh comes after. One
# that is off is turned on first: installing it again means it's wanted (and its unit could not start while off).
# Found in plugin_rows, not plugins: that would run every plugin's installed test, a just added external one's too.
plugin_run() {
  local id name inst dir rc pk
  IFS=$'\t' read -r id name inst dir < <(plugin_rows | awk -F'\x1f' -v n="$1" '$1 == n { print $1 "\t" $2 "\t" $6 "\t" $9; exit }')
  # Off here: installing it is the user's word that they want it here. Off by the setting: on for this machine only
  # (another machine's off stays); only a marker left over: just the marker's state
  if [[ -e $off/$id ]]; then
    if plugins_wanted_off | grep -qxF "$id"; then plugin_switch on "$id" --here >/dev/null
    else plugin_toggle on "$id" "$name" "$dir" >/dev/null; fi
  fi
  [[ $dir == - ]] && dir=$repo
  rm -f "$fresh/$id"     # installing it is the user's word that its code may run (plugins add left it unrun)
  [[ ${NIGHTDRIVE_INSTALL:-} == install.sh ]] || echo "==> $name"   # install.sh has a heading of its own for each
  # Its commands first, as link.sh links them: an installer that puts the app among the desktop's apps (Recorder's) would
  # otherwise leave an entry whose Exec isn't there yet after a pull without link.sh (9.11.2026). An external one's too:
  # plugins add links nothing
  [[ -f $dir/plugin.conf ]] && plugin_link "$dir"
  # Code from another repo doesn't get the root an earlier sudo left cached: it asks for its own (as plugins' tests)
  [[ $dir == "$external/"* ]] && sudo -k 2>/dev/null
  # Each in a subshell, which Ctrl+C ends whole: plugins_install traps it in this one, and would go on to the next command
  case $inst in
    "flatpak "*)
      (flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
      flatpak install --user -y --noninteractive flathub ${inst#flatpak } && { "$repo/config/fuzzel/sync-apps" >/dev/null 2>&1 || true; }) ;;
    "webapp "*)
      (NIGHTDRIVE_PROGRAMS=0 "$scripts/webapp-add" "$name" "${inst#webapp }" && { "$repo/config/fuzzel/sync-apps" >/dev/null 2>&1 || true; }) ;;
    *)
      [[ -f $dir/${inst%% *} && ${inst%% *} != */* ]] && inst="./$inst"      # a plugin folder's script (install.sh)
      # NIGHTDRIVE_INSTALLING: the app's own install (kit/app.sh) leaves sync's list to the line below
      (cd "$dir" && NIGHTDRIVE_INSTALLING=$id bash -c "$inst") ;;
  esac
  rc=$?
  # Its packages= as wanted: one KDE (or another plugin) had already pulled in stays a dependency otherwise, and removing
  # KDE (nightdrive minimal) would take it along
  if (( rc == 0 )) && [[ $dir != "$repo" ]]; then
    pk=$(installed_names $(conf_value "$dir/plugin.conf" packages))
    [[ -z $pk ]] || sudo dnf mark user -y -- $pk >/dev/null || true
  fi
  # On sync's list of programs (docs/sync.md › Programs), unless install.sh or update installs it: those come everywhere
  (( rc == 0 )) && [[ -z ${NIGHTDRIVE_INSTALL:-} ]] && programs_note add plugin "$id"
  return $rc
}

# Puts a program on sync's list or takes it off (ndsync_programs.py add|removed): quietly, and never a failure of
# the install or removal it follows
programs_note() { python3 -I "$scripts/ndsync_programs.py" "$@" >/dev/null 2>&1 || true; }

# Links a plugin folder's commands (bin/), user units (systemd/) and Files extensions (nautilus-python/) as link.sh does. A name that something else already
# has is left alone, with a note. For an external plugin that means anywhere: ~/.local/bin comes first in PATH, so its
# bin/sudo or bin/git would run instead of the real one, and a unit in ~/.config/systemd/user would replace the system's
# user unit of that name (pipewire.service) (#4726).
plugin_link() {
  local f dst n ext=0
  [[ $1 == "$external/"* ]] && ext=1
  for f in "$1"/bin/* "$1"/systemd/* "$1"/nautilus-python/*.py; do
    [[ -f $f ]] || continue
    [[ $f == "$1/bin/"*_test.py ]] && continue   # a test beside its command isn't one, as in link.sh (#5256)
    n=${f##*/}
    case ${f%/*} in
      "$1/bin") dst=$HOME/.local/bin/$n ;;
      "$1/systemd") dst=$HOME/.config/systemd/user/$n ;;
      *) dst=$HOME/.local/share/nautilus-python/extensions/$n ;;
    esac
    if [[ -e $dst || -L $dst ]] && [[ $(readlink -f "$dst") != "$(readlink -f "$f")" ]]; then
      echo "    $dst is already there: not linked" >&2; continue
    fi
    if (( ext )) && [[ ! -L $dst ]]; then
      if [[ $dst == "$HOME/.local/bin/"* ]] && { [[ $n != [A-Za-z0-9]* ]] || type -P -- "$n" >/dev/null; }; then
        echo "    $n is already a command: not linked" >&2; continue
      fi
      if [[ $dst == "$HOME/.config/systemd/user/"* && ( -e /etc/systemd/user/$n || -e /usr/lib/systemd/user/$n ) ]]; then
        echo "    $n is already a unit: not linked" >&2; continue
      fi
    fi
    mkdir -p "${dst%/*}" && ln -sfn "$f" "$dst"
  done
  systemctl --user daemon-reload 2>/dev/null || true
}

# plugins add GIT-URL [ID]: clones an external plugin, a repo whose top is a plugin folder (plugin.conf at its root), into
# $external/<id>. The id is the repo's name without .git and a nightdrive-plugin- prefix, unless given. One that the
# repo's plugins or plugins.txt (or another external one) already have is refused: an external plugin can't replace them.
# Not installed here: its installer may ask things, so it runs from the launcher or `plugins install`. Nor does any of its
# code run (#4726): asked first (--yes on its own), then cloned, and marked in $fresh until installed, so its installed=
# test isn't run and nothing of its bin/ or systemd/ is linked before then.
plugin_add() {
  local yes=0 url id tmp taken name a
  [[ ${1:-} == --yes ]] && { yes=1; shift; }
  url=${1:-} id=${2:-}
  [[ ${3:-} == --yes ]] && yes=1
  [[ -n $url ]] || { echo "Usage: nightdrive plugins add [--yes] GIT-URL [ID]" >&2; return 1; }
  if [[ -z $id ]]; then id=${url%/}; id=${id##*/}; id=${id##*:}; id=${id%.git}; id=${id#nightdrive-plugin-}; id=${id,,}; fi
  [[ $id =~ ^[a-z0-9][a-z0-9_-]*$ ]] || { echo "Not a usable id: $id (letters, digits, - and _; give one: nightdrive plugins add URL ID)" >&2; return 1; }
  IFS=$'\t' read -r taken name _ < <(plugin_rows | awk -F'\x1f' -v n="$id" '$1 == n { print $1 "\t" $2 "\t" $9; exit }')
  if [[ -n ${taken:-} ]]; then
    echo "The id $id is taken (by $name): give this one another id, nightdrive plugins add URL OTHER-ID" >&2; return 1
  fi
  [[ -e $external/$id ]] && { echo "$external/$id is already there (but has no plugin.conf): move it away first" >&2; return 1; }
  echo "A plugin's code runs as you, like Nightdrive's own: its installer, its commands and its services."
  echo "Add only plugins whose source you trust: $url"
  if (( !yes )); then
    [[ -t 0 ]] || { echo "Not on a terminal to ask: nightdrive plugins add --yes URL once you trust it" >&2; return 1; }
    read -rp "Add it? [y/N] " a
    [[ $a == [yY]* ]] || { echo "Nothing added."; return 1; }
  fi
  mkdir -p "$external" "$fresh"
  tmp=$(mktemp -d "$external/.add-XXXXXX")      # a dot folder: not read as a plugin while it's cloning
  # --: a URL starting with - would be an option to git
  if ! git clone -q -- "$url" "$tmp/$id"; then rm -rf "$tmp"; echo "Couldn't clone $url" >&2; return 1; fi
  if [[ ! -f $tmp/$id/plugin.conf ]]; then
    rm -rf "$tmp"; echo "$url has no plugin.conf at its top: not a Nightdrive plugin" >&2; return 1
  fi
  : > "$fresh/$id"      # before it is in place: never read as a plugin whose test may run
  mv "$tmp/$id" "$external/$id" && rmdir "$tmp"
  qs ipc call bar refresh >/dev/null 2>&1 || true
  name=$(sed -n 's/^name=//p' "$external/$id/plugin.conf" | head -1); name=${name//[[:cntrl:]]/}
  echo "Added ${name:-$id} ($id) in $external/$id. Nothing of it has run yet: read it there first."
  echo "Install it: nightdrive plugins install $id (or Launcher › Install). nightdrive update keeps it up to date."
}

# plugins remove NAME: an external plugin only (the repo's own are turned off instead). Turned off, its units disabled
# and its links removed, then the folder deleted. A folder with work of its own (uncommitted changes, commits that
# aren't pushed, or no git at all) needs --force. What its installer put elsewhere (packages, settings) stays.
plugin_remove() {
  local force=0 id name dir u l
  [[ ${1:-} == --force ]] && { force=1; shift; }
  [[ ${2:-} == --force ]] && { force=1; set -- "$1" "${@:3}"; }
  (( $# == 1 )) || { echo "usage: nightdrive plugins remove NAME [--force] (one at a time; nothing removed)" >&2; return 2; }
  IFS=$'\t' read -r id name dir < <(plugin_find "${1:-}")
  [[ -n ${id:-} ]] || { echo "Unknown plugin: ${1:-} (see: nightdrive plugins)" >&2; return 1; }
  if [[ $dir != "$external/$id" ]]; then
    echo "$name comes with Nightdrive and can't be removed: nightdrive plugins off $id hides it." >&2; return 1
  fi
  if (( !force )); then
    if [[ ! -e $dir/.git ]]; then
      echo "$dir isn't a git clone, so it may be the only copy: nothing removed (--force removes it anyway)" >&2; return 1
    fi
    if [[ -n $(git -C "$dir" status --porcelain 2>/dev/null) || $(git -C "$dir" rev-list --count HEAD --not --remotes 2>/dev/null) != 0 ]]; then
      echo "$dir has changes or commits of its own: nothing removed (--force removes it anyway)" >&2; return 1
    fi
  fi
  # Stopped here only: the shared setting (plugins.json) is another machine's choice too, and a reinstall starts clean
  plugin_toggle off "$id" "$id" "$dir" >/dev/null
  for u in $(plugin_units "$dir"); do
    systemctl --user disable "$u" >/dev/null 2>&1
    rm -f "$HOME/.config/systemd/user/$u.d/nightdrive-off.conf"; rmdir "$HOME/.config/systemd/user/$u.d" 2>/dev/null
  done
  for l in "$HOME"/.local/bin/* "$HOME"/.config/systemd/user/* "$HOME"/.config/systemd/user/*.wants/* \
           "$HOME"/.local/share/nautilus-python/extensions/*; do
    [[ -L $l && $(readlink "$l") == "$dir/"* ]] && rm -f "$l"
  done
  rm -rf "${dir:?}" && rm -f "$off/$id" "$fresh/$id"
  programs_note removed plugin "$id"
  systemctl --user daemon-reload 2>/dev/null
  plugins_installed >/dev/null
  bus_reload
  qs ipc call bar refresh >/dev/null 2>&1 || true
  bus_signal plugin.removed plugins "name=$id" "title=$name" source=external
  echo "Removed $name ($dir). What its installer set up elsewhere (packages, settings) stays."
}
