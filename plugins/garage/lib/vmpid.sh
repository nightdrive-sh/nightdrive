# Whose process a pid file names, the one place that decides it: bin/garage-ctl and ./status source this, and vmpid.py
# runs it for the Python helpers. qemu removes its pid file only when it ends in order, so after a power cut, a crash or
# the OOM killer the file stays, and its number may be any other process of the user's by now: kill -0 alone showed such
# a VM as running, and Force off killed the stranger (#4801). The process must be the one that wrote the file.

# pid_args FILE: the pid in FILE into PID and its command line into PID_ARGS; fails when there is no such process
pid_args() {
  PID=""; PID_ARGS=()
  read -r PID 2>/dev/null < "$1" || [[ -n $PID ]] || return 1
  [[ $PID =~ ^[1-9][0-9]*$ ]] || return 1
  # In a group: bash reports a missing file itself, before a 2> on the same command
  { mapfile -d '' -t PID_ARGS < "/proc/$PID/cmdline"; } 2>/dev/null
  ((${#PID_ARGS[@]}))
}

# vm_pid DIR: the pid of the qemu that runs the VM in DIR, or failure. qemu's own -pidfile says which VM it runs; -ef,
# as the path may be spelled another way (a home through a symlink)
vm_pid() {
  local PID PID_ARGS i
  pid_args "$1/pid" && [[ ${PID_ARGS[0]##*/} == qemu-system-* ]] || return 1
  for ((i = 1; i < ${#PID_ARGS[@]} - 1; i++)); do
    [[ ${PID_ARGS[i]} == -pidfile && ${PID_ARGS[i + 1]} -ef $1/pid ]] && { echo "$PID"; return 0; }
  done
  return 1
}

# fetch_pid FILE ID: the pid of the garage-ctl fetch-run that downloads image ID, its number in FILE (lib/images.sh)
fetch_pid() {
  local PID PID_ARGS n
  pid_args "$1" || return 1
  n=${#PID_ARGS[@]}
  ((n >= 3)) && [[ ${PID_ARGS[n - 2]} == fetch-run && ${PID_ARGS[n - 1]} == "$2" ]] && echo "$PID"
}
