# The apps' kit for their commands (nightmail, deck-window): each app's window is a Quickshell config of its own, and
# these start it, bring it forward, wait for it and stop it. Sourced, after the app has set
#   QS_DIR      its Quickshell config (the plugin's app/)
#   APP_TITLE   its window's title ("Mail"), which is also how it is named in messages
#   APP_IPC     its IpcHandler's target ("mail")
# app_command handles what every app's command does (open, restart, quit, log, settings); the app's own case comes first.

running() { qs list -p "$QS_DIR" 2>/dev/null | grep -q 'Process ID'; }
pid() { qs list -p "$QS_DIR" 2>/dev/null | awk '/Process ID/ { print $3; exit }'; }
# </dev/null: started from a terminal (an installer's), Quickshell would keep its stdin and the terminal would stay open
# env -u: a window an app's Claude conversation opened isn't that conversation's (tasks chat's NIGHTDRIVE_CHAT): Forge
# would refuse the user's own Print and Stop in it (#4789)
start() { env -u NIGHTDRIVE_CHAT setsid -f qs -p "$QS_DIR" </dev/null >/dev/null 2>&1; }

stop() {
  running || return 0
  qs kill -p "$QS_DIR" >/dev/null 2>&1
  for _ in 1 2 3 4 5 6 7 8 9 10; do running || return 0; sleep 0.1; done
}

# A window just started answers over IPC once it has loaded: wait for that (3 s at most).
ready() {
  for _ in $(seq 30); do
    qs ipc -p "$QS_DIR" show 2>/dev/null | grep -q "target $APP_IPC" && return 0
    sleep 0.1
  done
  return 1
}

# The running app's window on Hyprland (its address), for its process PID; empty without one
app_window() {
  hyprctl -j clients | jq -r --argjson pid "$1" --arg t "$APP_TITLE" \
    '[.[] | select(.pid == $pid and .title == $t)] | first | .address // empty'
}
app_raise() { hyprctl dispatch "hl.dsp.focus({ window = \"address:$1\" })" >/dev/null; }

# An app whose closing only hides its window (Tasks, #3967; Mail's writing window alone) shows it again over IPC: its
# `reveal` answers "shown". An app without one answers nothing, and is started again.
app_reveal() { [[ $(qs ipc -p "$QS_DIR" call "$APP_IPC" reveal 2>/dev/null) == shown ]]; }

# On Hyprland, a second start brings the open window forward instead of starting another one. Without a window to bring
# forward, a hidden one is shown again (app_reveal), else (closed while Quickshell stayed) it starts again. PID: the
# running app's, when the caller has it already (each `qs list` is ~25 ms on a click's path, #3956).
focus() {
  command -v hyprctl >/dev/null || return 0
  local addr
  addr=$(app_window "${1:-$(pid)}")
  if [[ -n $addr ]]; then app_raise "$addr"; elif ! app_reveal; then stop; start; fi
}

open_window() { local p; p=$(pid); if [[ -n $p ]]; then focus "$p"; else start; fi; }
# Opened and answering, for an IPC call right after: `open_ready && ipc compose`
open_ready() { local p; p=$(pid); if [[ -n $p ]]; then focus "$p"; else start; ready; fi; }
ipc() { qs ipc -p "$QS_DIR" call "$APP_IPC" "$@" >/dev/null; }
# open_ready, then `ipc ARGS…`; with the window already open, or hidden (#3967), the call goes first and the window
# comes forward or shows after, so what it opens is drawn by the time it is in sight (Tasks' page from the sessions
# bar: #3956)
open_ipc() {
  local p addr status
  p=$(pid)
  if [[ -n $p ]] && command -v hyprctl >/dev/null; then
    addr=$(app_window "$p")
    ipc "$@"; status=$?
    if [[ -n $addr ]]; then app_raise "$addr"; return $status; fi
    app_reveal && return $status
    # Neither: closed while Quickshell stayed, which knows nothing of the call; started again, it is made once more
    stop; start; ready; ipc "$@"; return
  fi
  open_ready; ipc "$@"
}

# open, restart, quit, log and settings; 2 for anything else, for the app's usage
app_command() {
  case ${1:-open} in
    open)     open_window ;;
    restart)  stop; start ;;
    quit)     stop ;;
    log)      running || { echo "$APP_TITLE is not running." >&2; return 1; }; qs log -p "$QS_DIR" -f ;;
    settings) open_ready; ipc openSettings ;;
    *)        return 2 ;;
  esac
}
