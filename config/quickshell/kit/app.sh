# The apps' kit for their commands (nightmail, deck-window): each app's window is a Quickshell config of its own, and
# these start it, bring it forward, wait for it and stop it. Sourced, after the app has set
#   QS_DIR      its Quickshell config (the plugin's app/)
#   APP_TITLE   its window's title ("Mail"), which is also how it is named in messages
#   APP_IPC     its IpcHandler's target ("mail")
#   APP_DIR     the plugin's folder, for entry_add (its share/)
# app_command handles what every app's command does (open, restart, quit, log, settings); the app's own case comes first.

running() { qs list -p "$QS_DIR" 2>/dev/null | grep -q 'Process ID'; }
pid() { qs list -p "$QS_DIR" 2>/dev/null | awk '/Process ID/ { print $3; exit }'; }
# </dev/null: started from a terminal (an installer's), Quickshell would keep its stdin and the terminal would stay open
# env -u: a window an app's Claude conversation opened isn't that conversation's (tasks chat's NIGHTDRIVE_CHAT): Forge
# would refuse the user's own Print and Stop in it (#4789)
# QT_QUICK_BACKEND only when the shell gave it: its own way round a GPU driver's fault (desktop-shell, #6126), not the app's.
# The launch lock's descriptor is closed for Quickshell: inherited, it would hold the lock for as long as the app runs.
start() {
  local own=(-u NIGHTDRIVE_CHAT)
  [[ -z ${NIGHTDRIVE_SHELL_SOFTWARE:-} ]] || own+=(-u QT_QUICK_BACKEND -u NIGHTDRIVE_SHELL_SOFTWARE)
  if [[ -n ${_APP_LOCK_FD:-} ]]; then
    env "${own[@]}" setsid -f qs -p "$QS_DIR" </dev/null >/dev/null 2>&1 {_APP_LOCK_FD}>&-
  else
    env "${own[@]}" setsid -f qs -p "$QS_DIR" </dev/null >/dev/null 2>&1
  fi
}

# Between two of Quickshell's engine generations it answers IPC with "Not ready to accept queries yet." (and exit 0):
# during a reload (AppReload's, after a change to the app's files) and for as long as Quickshell's "reloaded" popup
# shows, which has a generation of its own (~2 s; ~5.5 s for a failed reload, and longer under the pointer). `qs kill`
# then leaves the event loop without tearing the app down first: its windows go after the application object, and a
# focused text field (QInputMethod::commit) or a Shortcut (QShortcutMap) segfaults on the way out (Quickshell 0.3.2,
# #5291). Seconds to wait for it to settle before stopping it:
APP_SETTLE=${APP_SETTLE:-8}
settled() { ! timeout 2 qs ipc -p "$QS_DIR" show 2>&1 | grep -q 'Not ready'; }
settle() {
  local end=$((SECONDS + APP_SETTLE))
  until settled; do (( SECONDS < end )) || return 1; sleep 0.1; done
}

# 1 while it is still quitting after 3 s (an app saving on quit takes a while): a start then would make a second copy
# beside it (#4774), so callers start again only after a 0.
# An app with something written and not saved puts the last of it on the disk and quits by itself (AppDraft, #5048).
# One that never settles (a popup held under the pointer) gets SIGTERM instead of `qs kill`: no teardown at all, so no
# crash, and nothing saved on the way out, which that `qs kill` wouldn't have done either.
stop() {
  running || return 0
  local out p ok=
  if settle; then
    ok=1
    if out=$(timeout 2 qs ipc -p "$QS_DIR" call leave quit 2>&1) && [[ $out != *"Not ready"* ]]; then
      for _ in $(seq 40); do running || return 0; sleep 0.1; done
    fi
  fi
  # settled again: a reload may have come while it was asked to leave
  if [[ -n $ok ]] && settle; then
    qs kill -p "$QS_DIR" >/dev/null 2>&1
  else
    p=$(pid) && [[ -n $p ]] && kill -TERM "$p" 2>/dev/null
  fi
  for _ in $(seq 30); do running || return 0; sleep 0.1; done
  return 1
}

# `quit` is the user's own close, as the window's: the next start opens on the sidebar's choice with nothing open. A
# restart isn't, and comes back to all of it (AppPlace, #5904). An app without a place has no such target and says so.
closed_by_user() { if running && settle; then timeout 2 qs ipc -p "$QS_DIR" call place close >/dev/null 2>&1 || :; fi; }

# A window just started answers over IPC once it has loaded: wait for that (3 s at most).
ready() {
  for _ in $(seq 30); do loaded && return 0; sleep 0.1; done
  return 1
}

# The running app's window on Hyprland (its address), for its process PID; empty without one
app_window() {
  hyprctl -j clients | jq -r --argjson pid "$1" --arg t "$APP_TITLE" \
    '[.[] | select(.pid == $pid and .title == $t)] | first | .address // empty'
}
app_raise() { hyprctl dispatch "NIGHTDRIVE_RAISE(\"address:$1\")" >/dev/null; }   # hypr/window-raise.lua

# An app whose closing only hides its window (Tasks, #3967; Mail's writing window alone) shows it again over IPC: its
# `reveal` answers "shown". An app without one answers nothing, and is started again.
app_reveal() { [[ $(qs ipc -p "$QS_DIR" call "$APP_IPC" reveal 2>/dev/null) == shown ]]; }

# Answering over IPC already: loaded, not starting
loaded() { qs ipc -p "$QS_DIR" show 2>/dev/null | grep -q "target $APP_IPC"; }

# Its window, for PID: one still loading (a second launch a fraction of a second after the first) gets the time to load
# and map it first, and isn't taken for one closed while Quickshell stayed (#4774)
loaded_window() {
  local addr
  addr=$(app_window "$1")
  if [[ -z $addr ]] && ! loaded && ready; then
    for _ in $(seq 10); do addr=$(app_window "$1"); [[ -n $addr ]] && break; sleep 0.1; done
  fi
  printf '%s' "$addr"
}

# On Hyprland, a second start brings the open window forward instead of starting another one. Without a window to bring
# forward, a hidden one is shown again (app_reveal), else (closed while Quickshell stayed) it starts again. PID: the
# running app's, when the caller has it already (each `qs list` is ~25 ms on a click's path, #3956).
focus() {
  command -v hyprctl >/dev/null || return 0
  local addr
  addr=$(loaded_window "${1:-$(pid)}")
  if [[ -n $addr ]]; then app_raise "$addr"; elif ! app_reveal; then stop && start && ready; fi
}

# The launches below hold a lock of the app's from its `pid` check until it answers: two at once (a double click, a
# launcher Enter and a key) would each find none running and start a copy each, which then save their own state over
# each other's (#4774). Not nested: a second open of the lock file in the same shell would wait for itself. In a
# subshell, so its descriptor goes with it; past 15 s (a stuck launch) the launch goes on without it.
with_app_lock() {
  local dir=${XDG_RUNTIME_DIR:-}/nightdrive
  if [[ -z ${XDG_RUNTIME_DIR:-} || -n ${_APP_LOCK_FD:-} ]] || ! mkdir -p "$dir" 2>/dev/null; then "$@"; return; fi
  (
    exec {_APP_LOCK_FD}>"$dir/app-$APP_IPC.lock" || { _APP_LOCK_FD=; "$@"; exit; }
    flock -w 15 "$_APP_LOCK_FD"
    "$@"
  )
}

_open_window() { local p; p=$(pid); if [[ -n $p ]]; then focus "$p"; else start && ready; fi; }
open_window() { with_app_lock _open_window; }
# Opened and answering, for an IPC call right after: `open_ready && ipc compose`
_open_ready() { local p; p=$(pid); if [[ -n $p ]]; then focus "$p"; else start && ready; fi; }
open_ready() { with_app_lock _open_ready; }
ipc() { qs ipc -p "$QS_DIR" call "$APP_IPC" "$@" >/dev/null; }
# open_ready, then `ipc ARGS…`; with the window already open, or hidden (#3967), the call goes first and the window
# comes forward or shows after, so what it opens is drawn by the time it is in sight (Tasks' page from the sessions
# bar: #3956)
_open_ipc() {
  local p addr status
  p=$(pid)
  if [[ -n $p ]] && command -v hyprctl >/dev/null; then
    addr=$(loaded_window "$p")
    ipc "$@"; status=$?
    if [[ -n $addr ]]; then app_raise "$addr"; return $status; fi
    app_reveal && return $status
    # Neither: closed while Quickshell stayed, which knows nothing of the call; started again, it is made once more
    stop && start && ready && ipc "$@"; return
  fi
  _open_ready; ipc "$@"
}
open_ipc() { with_app_lock _open_ipc "$@"; }

# The app among the desktop's apps: `entry_add ID` puts its entry and icon there, `entry_remove ID` takes them away. ID is
# the entry's name, from the plugin's share/ID.desktop and .svg without its nightdrive- (nightdrive-notes: notes.desktop,
# whose Exec is `notes`). Exec gets its full path: the compositor's PATH may not have ~/.local/bin, where link.sh put it.
# The entry comes after the icon, as plugin.conf's installed test looks for it.
_entry_files() { local d=${XDG_DATA_HOME:-$HOME/.local/share}; ENTRY=$d/applications/$1.desktop ICON=$d/icons/hicolor/scalable/apps/$1.svg; }
_entry_told() {   # what Files and the launcher read the apps from
  command -v update-desktop-database >/dev/null && update-desktop-database "${ENTRY%/*}" 2>/dev/null
  "$HOME/.config/fuzzel/sync-apps" >/dev/null 2>&1 || true
}
#
# Both keep sync's list of programs (docs/sync.md › Programs), as `nightdrive plugins install|remove` does: an app taken
# out by its own `uninstall` would otherwise be offered back by the next sync (#6196). Only when the entry comes or goes:
# `nightmail enable` run again after a change of accounts installs nothing. install.sh and update (NIGHTDRIVE_INSTALL)
# put nothing on it, and `plugins install` (NIGHTDRIVE_INSTALLING, the plugin's id) does it once the installer succeeded.
_entry_listed() {   # add|removed
  [[ -f $APP_DIR/plugin.conf ]] || return 0      # Settings has an entry, but is no plugin
  local id=${APP_DIR##*/} kit
  [[ $1 == add && ( -n ${NIGHTDRIVE_INSTALL:-} || ${NIGHTDRIVE_INSTALLING:-} == "$id" ) ]] && return 0
  kit=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")
  python3 -I "$kit/../../hypr/scripts/ndsync_programs.py" "$1" plugin "$id" >/dev/null 2>&1 || true
}
entry_add() {
  local ENTRY ICON cmd=${1#nightdrive-} new=
  _entry_files "$1"
  [[ -e $ENTRY ]] || new=1
  mkdir -p "${ENTRY%/*}" "${ICON%/*}"
  cp "$APP_DIR/share/$cmd.svg" "$ICON"
  sed "s|^Exec=$cmd|Exec=$HOME/.local/bin/$cmd|" "$APP_DIR/share/$cmd.desktop" > "$ENTRY"
  _entry_told
  [[ -z $new || ! -e $ENTRY ]] || _entry_listed add
  echo "Installed: $ENTRY"
}
entry_remove() {
  local ENTRY ICON had=
  _entry_files "$1"
  [[ ! -e $ENTRY ]] || had=1
  rm -f "$ENTRY" "$ICON"
  _entry_told
  [[ -z $had ]] || _entry_listed removed
}

# open, restart, quit, log and settings; 2 for anything else, for the app's usage
app_command() {
  case ${1:-open} in
    open)     open_window ;;
    restart)  stop || { echo "$APP_TITLE is still quitting: try again in a moment." >&2; return 1; }; start ;;
    quit)     closed_by_user; stop ;;
    log)      running || { echo "$APP_TITLE is not running." >&2; return 1; }; qs log -p "$QS_DIR" -f ;;
    settings) open_ready; ipc openSettings ;;
    *)        return 2 ;;
  esac
}
