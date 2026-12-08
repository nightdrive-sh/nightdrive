# One command at a time on a VM, and work that outlives the window, for bin/garage-ctl (sourced after its helpers: die,
# dir, need). A lock file for each name in $ROOT/.locks, not in the VM's folder: a new VM has none yet, rename-vm moves
# it and delete takes it. What a command started holds its lock too (the fd is inherited): a qemu-img still writing the
# disk after its garage-ctl was killed keeps the others out until it is done.

LOCK_WAIT=30     # seconds to wait for another command on the same VM: each takes a moment, but for making one
LOCKS=()         # the fds held, which detach closes: a VM must not hold its lock for as long as it runs

# lock_name NAME [WAIT]: until this command ends
lock_name() {
  local fd
  dir "$1" >/dev/null
  mkdir -p "$ROOT/.locks"
  exec {fd}>"$ROOT/.locks/$1"
  flock -w "${2:-$LOCK_WAIT}" "$fd" || die "$1 is busy: Garage is still making or changing it"
  LOCKS+=("$fd")
}
# lock_vm NAME: a VM there is, still there once it is ours
lock_vm() { need "$1"; lock_name "$1"; need "$1"; }

# Run CMD in the background, in a systemd scope of its own when the user's manager is there: setsid -f alone leaves it
# in the caller's cgroup, so a caller that is a unit (a Tasks run's nightdrive-task-N.service, #4339) took the VM down
# with it when it ended. Without the manager (a test's throwaway home), plain setsid -f
SCOPE=(systemd-run --user --scope --quiet --collect --)
has_manager() { [[ -n ${XDG_RUNTIME_DIR:-} && -S $XDG_RUNTIME_DIR/bus ]] && command -v systemd-run >/dev/null; }
detach() (
  for fd in "${LOCKS[@]}"; do exec {fd}>&-; done
  has_manager && "${SCOPE[@]}" setsid -f "$@" && exit 0
  setsid -f "$@"
)

# apart ARGS…: the rest of this command (garage-ctl ARGS…) in a process of its own, waited for: its output and exit code
# are this one's, but closing or reloading the window, which kills the command it runs, leaves it working. In a terminal
# it goes on here, so that Ctrl-C stops it
apart() {
  if [[ -n ${GARAGE_APART:-} || -t 2 ]]; then
    unset GARAGE_APART
    trap '' PIPE     # nobody may be there to read an error any more: it still cleans up after itself
    return 0
  fi
  local rc=0 scope=()
  # Tried first: afterwards its failure couldn't be told from the command's
  has_manager && "${SCOPE[@]}" true 2>/dev/null && scope=("${SCOPE[@]}")
  GARAGE_APART=1 "${scope[@]}" setsid -f -w "$0" "$@" || rc=$?
  exit "$rc"
}
