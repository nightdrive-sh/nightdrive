# The session's lock screens, for hypr/scripts/lock, relock and lid (sourced, not run).
# A lock is a `qs -p …/greeter/lock.qml` that hypr/scripts/lock started: only it sets NIGHTDRIVE_LOCK_PAM. Not one:
# - a preview (`nightdrive preview login` / `lock-saver`, an agent's under testwin): the same argv, with
#   NIGHTDRIVE_LOCK_PREVIEW=1 and nothing locked. Taken for a lock, every lock request did nothing while it was open,
#   and a lid-close sleep woke unlocked (#4743).
# - one that has unlocked (lock.qml logs "nightdrive-lock: unlocked") and quits a second later: a lock asked for in
#   that second (the lid closed right after the password) did nothing either.
# - the lock's own child while it checks a password (1-2 s): Quickshell's PamContext forks the lock without an exec, so
#   the child has its argv and environment. Taken for a lock, one that crashed just then wasn't started again, as
#   another seemed to be up: the session stayed on Hyprland's "lockscreen app died" screen (#6161).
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
# What look like locks by their command line, into lock_all, and PID's parent, into lock_ppid ("" once PID has ended)
lock_all=() lock_ppid=
lock_list() { mapfile -t lock_all < <(pgrep --ns $$ --nslist pid -u "$UID" -f "$LOCK_PATTERN"); }
lock_parent() {
  local key value
  lock_ppid=
  while read -r key value; do
    [[ $key == PPid: ]] && { lock_ppid=$value; break; }
  done 2>/dev/null < "$LOCK_PROC/$1/status"
}
# A password check left behind by a lock that died (by lock_ppid and lock_all): its parent is no lock, and it has no
# Quickshell log of its own. A lock just started has none yet either, but hypr/scripts/lock is its parent.
lock_orphan() {
  [[ -n $lock_ppid && " ${lock_all[*]} " != *" $lock_ppid "* ]] || return 1
  [[ -e $LOCK_RUNTIME/quickshell/by-pid/$1 ]] && return 1
  [[ $(tr '\0' ' ' 2>/dev/null < "$LOCK_PROC/$lock_ppid/cmdline") != *hypr/scripts/lock\ * ]]
}
# The pids of the locks up now: real, not a password check and not unlocking, one per line
locks_up() {
  local p
  lock_list
  for p in "${lock_all[@]}"; do
    lock_real "$p" || continue
    lock_parent "$p"
    [[ -z $lock_ppid || " ${lock_all[*]} " == *" $lock_ppid "* ]] && continue   # ended meanwhile, or a lock's check
    lock_orphan "$p" || lock_unlocked "$p" || echo "$p"
  done
  return 0
}
# Ends the checks dead locks left behind. Nobody waits for their answer, but each holds its lock's Wayland connection:
# if that lock was never secure, Hyprland silently ignores a new one until the connection closes.
end_orphans() {
  local p
  lock_list
  for p in "${lock_all[@]}"; do
    lock_real "$p" || continue
    lock_parent "$p"
    lock_orphan "$p" && kill -9 "$p" 2>/dev/null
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
# Fedora's system-auth asks for the finger itself, before it looks at the password: for up to 30 s with one enrolled, and
# at the first lock too. Not Aurora's, which keeps the finger to sudo and polkit. A smart card's lines need system-auth
asks_finger() {
  local f=$LOCK_PAM_DIR/system-auth
  grep -Eqs '^-?auth[[:space:]].*pam_fprintd\.so' "$f" || return 1
  grep -Eqs '^-?auth[[:space:]].*(pam_succeed_if\.so service notin |pam_pkcs11|cert_auth)' "$f" && return 1
  grep -Eqs '^-?auth[[:space:]].*pam_unix\.so' "$LOCK_PAM_DIR/password-auth"
}
# The PAM service that checks the lock's password: nightdrive-lock (greeter/switch.sh autologin), which opens the keyring
# too, else login. Where that would ask for the finger first, password-auth, the same without it. An older nightdrive-lock
# has login in it: at the first lock it stays, for the keyring, until `nightdrive update` puts the new one in
lock_pam() {
  local own=$LOCK_PAM_DIR/nightdrive-lock
  if [[ ! -e $own ]]; then
    if asks_finger; then echo password-auth; else echo login; fi
  elif [[ -e $LOCK_RUNTIME/nightdrive-apps-started ]] && asks_finger && grep -Eqs '^auth[[:space:]]+include[[:space:]]+login' "$own"; then
    echo password-auth
  else echo nightdrive-lock; fi
}
# What the prompt calls the reader; "" when only the password opens the lock
finger_name() {
  finger_ready || return 0
  if [[ $("${BASH_SOURCE[0]%/*}/platform" name 2>/dev/null) == asahi ]]; then echo "Touch ID"; else echo "Fingerprint"; fi
}
