# The session's lock screens, for hypr/scripts/lock, relock and lid (sourced, not run).
# A lock is a `qs -p …/greeter/lock.qml` that hypr/scripts/lock started: only it sets NIGHTDRIVE_LOCK_PAM. Not one:
# - a preview (`nightdrive preview login` / `lock-saver`, an agent's under testwin): the same argv, with
#   NIGHTDRIVE_LOCK_PREVIEW=1 and nothing locked. Taken for a lock, every lock request did nothing while it was open,
#   and a lid-close sleep woke unlocked (#4743).
# - one that has unlocked (lock.qml logs "nightdrive-lock: unlocked") and quits a second later: a lock asked for in
#   that second (the lid closed right after the password) did nothing either.
# Only this session's (--ns $$): a container's (nightdrive sandbox) runs as the same user.
LOCK_PATTERN='[q]s -p .*/greeter/lock\.qml'
LOCK_RUNTIME=${XDG_RUNTIME_DIR:-/run/user/$UID}
LOCK_PROC=${NIGHTDRIVE_LOCK_PROC:-/proc}   # the tests' fake /proc

lock_log() { echo "$LOCK_RUNTIME/quickshell/by-pid/$1/log.log"; }
# Hyprland has a surface from it on every screen (lock.qml logs it)
lock_secure() { grep -q 'nightdrive-lock: secure' "$(lock_log "$1")" 2>/dev/null; }
lock_unlocked() { grep -q 'nightdrive-lock: unlocked' "$(lock_log "$1")" 2>/dev/null; }
# Started by hypr/scripts/lock, not a preview: read from its environment (NUL-separated)
lock_real() {
  local vars
  vars=$(tr '\0' '\n' < "$LOCK_PROC/$1/environ" 2>/dev/null) || return 1
  grep -q '^NIGHTDRIVE_LOCK_PAM=' <<<"$vars" && ! grep -qx 'NIGHTDRIVE_LOCK_PREVIEW=1' <<<"$vars"
}
# The pids of the locks up now: real and not unlocking, one per line
locks_up() {
  local p
  for p in $(pgrep --ns $$ --nslist pid -u "$UID" -f "$LOCK_PATTERN"); do
    lock_real "$p" && ! lock_unlocked "$p" && echo "$p"
  done
  return 0
}
