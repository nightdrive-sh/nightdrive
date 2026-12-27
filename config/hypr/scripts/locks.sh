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

# Whether a finger may open the lock beside the password (greeter/fingerprint.py): the system's fingerprint-auth has the
# reader (authselect's with-fingerprint: on by itself on Aurora with a reader, never on Asahi), and this session has been
# opened with the password. That is hypr/autostart.lua's flag, made at the first unlock of an autologin start, whose
# password opens the keyring, or at a login with one. Whether a finger is enrolled the reader's side tells.
# Not with pam_faillock (with-faillock): it counts a wait nobody answers as a wrong try, and the password would be locked.
LOCK_PAM_DIR=${NIGHTDRIVE_LOCK_PAM_DIR:-/etc/pam.d}   # replaced in tests
# shellcheck disable=SC2034  # hypr/scripts/lock reads it
LOCK_FINGER_TRIES=$LOCK_RUNTIME/nightdrive-finger-tries   # the misses since the last unlock (fingerprint.py)
finger_ready() {
  [[ -e $LOCK_RUNTIME/nightdrive-apps-started ]] || return 1
  grep -Eqs '^-?auth[[:space:]].*pam_fprintd\.so' "$LOCK_PAM_DIR/fingerprint-auth" && ! grep -Eqs '^-?auth[[:space:]].*pam_faillock\.so' "$LOCK_PAM_DIR/fingerprint-auth"
}
# The PAM service for the password while a finger is enrolled, where the lock's own would ask for the finger first: Fedora's
# system-auth does, for up to 30 s with the password already typed. password-auth is the same without it. "" on Aurora,
# whose system-auth keeps the finger to sudo and polkit, so the lock's own stays
finger_password() {
  finger_ready || return 0
  grep -Eqs '^-?auth[[:space:]].*pam_fprintd\.so' "$LOCK_PAM_DIR/system-auth" || return 0
  grep -Eqs '^-?auth[[:space:]].*pam_succeed_if\.so service notin ' "$LOCK_PAM_DIR/system-auth" && return 0
  grep -Eqs '^-?auth[[:space:]].*pam_unix\.so' "$LOCK_PAM_DIR/password-auth" && echo password-auth
}
# What the prompt calls the reader; "" when only the password opens the lock
finger_name() {
  finger_ready || return 0
  if [[ $("${BASH_SOURCE[0]%/*}/platform" name 2>/dev/null) == asahi ]]; then echo "Touch ID"; else echo "Fingerprint"; fi
}
