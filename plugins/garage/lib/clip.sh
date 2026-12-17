# Text onto a running VM's clipboard (#3117) and back from it (#3442), for bin/garage-ctl (sourced after its helpers and
# lib/qemu.sh: die, dir, need, running, conf, vm_state). lib/guestclip.py and lib/guesttake.py do it through the guest
# agent (and have which guests take it how); this picks the VM, keeps its setting and is quiet where nobody asked.
#   clip_text NAME [--clipboard]   stdin's text, or the host clipboard's (the window's c, the menu's row, garage clip)
#   clip_auto PID                  the overlay's (overlay/ClipSync.qml), when a VM's window gets the keyboard: the host
#                                  clipboard, if the VM's setting allows it and it has changed since it last went there
#   clip_from NAME                 its clipboard's text onto the host's (garage clip --from)
#   clip_back PID                  the overlay's, when a VM's window loses the keyboard: the same, if the setting allows it,
#                                  its clipboard has changed since it and the host's were last the same, and the
#                                  host's hasn't changed since the window got the keyboard
#   clip_set NAME on|off           that setting, CLIP in vm.conf: on unless turned off
# What went last to or from each VM is remembered by its hash, in the session's runtime folder (gone at logout), never the text.

GUESTCLIP=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/guestclip.py
GUESTTAKE=${GUESTCLIP%/*}/guesttake.py
CLIP_SENT_DIR=${XDG_RUNTIME_DIR:-/run/user/$UID}/nightdrive-garage-clip

clip_on() { ! grep -qx 'CLIP=off' "$(dir "$1")/vm.conf"; }

clip_set() {
  need "$1"
  [[ ${2:-} == on || ${2:-} == off ]] || die "set NAME clip on|off"
  conf "$1" CLIP "$2"
  [[ $2 == on ]] || ! running "$1" || [[ $(vm_state "$1") == paused* ]] || clip_stop "$1"
}

# clip_stop NAME: its setting is off, so the guest needn't write what is copied there where the agent takes it
# (lib/guesttake.py). Quiet without an agent: each leave says it again (clip_back)
clip_stop() { (cd "$(dir "$1")" && python3 -I "$GUESTTAKE" qga.sock "$1" --stop) >/dev/null 2>&1 || true; }

# guestclip, guesttake NAME ARGS…: guestclip.py or guesttake.py on its guest agent's socket, what went remembered by qemu's pid (a VM started again
# has an empty clipboard: the same text goes again)
guestclip() { guest_agent "$GUESTCLIP" "$@"; }
guesttake() { guest_agent "$GUESTTAKE" "$@"; }
guest_agent() {
  local script=$1 name=$2 d; d=$(dir "$2"); shift 2
  (cd "$d" && python3 -I "$script" qga.sock "$name" "$@" --sent "$CLIP_SENT_DIR/$name" "$(cat "$d/pid")")
}

# clip_ready NAME: it runs, so its agent can answer
clip_ready() {
  need "$1"; running "$1" || die "$1 isn't running"
  [[ $(vm_state "$1") != paused* ]] || die "$1 is paused: resume it first"
}

clip_text() {
  local name=${1:-} from=()
  shift || true
  case ${1:-} in
    --clipboard) from=(--clipboard) ;;
    "") ;;
    *) die "clip NAME [--clipboard]" ;;
  esac
  clip_ready "$name"
  local how rc=0
  how=$(guestclip "$name" "${from[@]}") || rc=$?
  ((rc == 3)) && die "$name's guest agent doesn't answer (is qemu-guest-agent in it?): ⇧P types the text into it instead"
  ((rc == 0)) || exit "$rc"
  case $how in
    exec) echo "On $name's clipboard" ;;
    file) echo "Sent to $name: Nightdrive in it puts it on its clipboard" ;;
  esac
}

clip_from() {
  local name=${1:-} rc=0 unshared=()
  clip_ready "$name"
  clip_on "$name" || unshared=(--unshared)
  guesttake "$name" "${unshared[@]}" >/dev/null || rc=$?
  ((rc == 3)) && die "$name's guest agent doesn't answer (is qemu-guest-agent in it?)"
  ((rc == 0)) || exit "$rc"
  echo "$name's clipboard is on yours"
}

# Both quiet, whatever happens: the window got or lost the keyboard, nobody pressed anything. A VM without a guest agent
# yet (booting) isn't remembered as sent, so its next focus tries again
clip_auto() { clip_quietly guestclip "${1:-}" --clipboard; }
clip_back() { clip_quietly guesttake "${1:-}"; }
clip_quietly() {
  local what=$1 pid=$2 d name=""; shift 2
  [[ $pid =~ ^[0-9]+$ ]] || die "clip-auto, clip-back PID: qemu's pid"
  for d in "$ROOT"/*/; do
    [[ $(vm_pid "${d%/}") == "$pid" ]] && { name=$(basename "$d"); break; }
  done
  [[ -n $name && $(vm_state "$name") != paused* ]] || return 0
  clip_on "$name" || { [[ $what != guesttake ]] || clip_stop "$name"; return 0; }
  "$what" "$name" "$@" --if-changed >/dev/null 2>&1 || true
}
