# A VM's qemu, for bin/garage-ctl (sourced after its helpers: die, dir, need, running, and lib/arch.sh): the command
# line that starts it, its monitor (QMP) and the guest agent inside it (QGA), both through monitor.py. The command line
# is the one #1527 got Fedora booting with on Asahi (an M2 Max); what differs on a PC (#1572) comes from lib/arch.sh.

MONITOR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/monitor.py
# Sends garage.vm.stopped when qemu goes, however it ends (one per start: resume doesn't run it again)
VMWATCH=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/vmwatch.py
# "Resizing…" over a VM's window while its screen catches up (overlay/shell.qml): one for all VMs, it quits after the last
OVERLAY=$(cd "$(dirname "${BASH_SOURCE[0]}")/../overlay" && pwd)

# One command to its QMP or guest agent socket: monitor.py's exit codes (1 failed, 3 no guest agent). From the VM's
# folder, as a socket's path is short (108)
qmp() { (cd "$(dir "$1")" && python3 -I "$MONITOR" qmp qmp.sock "$2" "$1" ${3:+"$3"}); }
qga() { (cd "$(dir "$1")" && python3 -I "$MONITOR" qga qga.sock "$2" "$1" ${3:+"$3"}); }

# A path as one value in qemu's option syntax, where a comma separates options: doubled, it is a comma of the path's
# (an ISO named "a,b.iso" mustn't add an option b to its drive)
qv() { echo "${1//,/,,}"; }

# The guest's screen, all of it here: the GPU (lib/arch.sh's, virgl) and qemu's window for it. Each time the window
# changes size (tiled, dragged), SDL tells the GPU (a second after its last change: qemu waits for a drag to settle,
# and the picture is stretched till then), and with edid=on (qemu's default, written out as this rests on it) the
# guest gets a new preferred mode, the window's size in real pixels: a Nightdrive guest takes it at once
# (config/hypr/vm-display.lua). SDL draws the picture over the whole window, aspect or not, so a guest that keeps its
# old mode looks stretched. SCREEN is the size it boots with, until the window opens.
# SDL, not GTK: GTK's GL window is black on Wayland (eglMakeCurrent failed), and under XWayland qemu aborts when the
# guest resets the GPU at boot (virgl_renderer_reset: EGL_BAD_ACCESS, the context is GTK's). Needs qemu-ui-sdl.
# GARAGE_HEADLESS=1: no window at all, for a test VM that mustn't come up on the desktop
SCREEN=1600x1000
screen_args() {
  if [[ -n ${GARAGE_HEADLESS:-} ]]; then
    echo -device; echo "$HEADLESS_GPU"; echo -display; echo none
  else
    echo -device; echo "$GPU,xres=${SCREEN%x*},yres=${SCREEN#*x},edid=on"; echo -display; echo sdl,gl=on
  fi
}

# The guest's sound (lib/arch.sh's SOUND), played through PipeWire as a stream named for the VM (in the host's
# mixer, as its own app). None without qemu-audio-pipewire (a Garage installed before sound came: the VM starts
# anyway, silent). Headless, the card is there but plays into nothing: a test VM mustn't play on the user's speakers
sound_args() {
  local backend
  if [[ -n ${GARAGE_HEADLESS:-} ]]; then backend=none,id=snd0
  elif "$QEMU" -audiodev help 2>/dev/null | grep -qx pipewire; then backend="pipewire,id=snd0,out.stream-name=$(qv "$1")"
  else return 0
  fi
  printf '%s\n' -audiodev "$backend" "${SOUND[@]}"
}

# qemu_cmd NAME: its command line, into QEMU_CMD (start runs it, garage-ctl cmdline prints it). Run from the VM's
# folder: the sockets go there by a short path (qmp, qga)
qemu_cmd() {
  local name=$1 d MEM CPUS ISO SSH_PORT SSH_USER; d=$(dir "$1")
  read_conf "$name"
  # The disk boots first and the ISO second: an empty disk falls through to the installer, and once it is installed
  # the VM boots from its disk, ISO or not (#1552: with the ISO first, an installed VM went back into the installer)
  # format=raw, as qemu would otherwise go by what the file says it is: a "downloaded ISO" that is a qcow2 with a
  # backing file could hand the guest any file of the host's (~/.ssh/id_ed25519)
  local cd=()
  [[ -n $ISO ]] && cd=(-device virtio-scsi-pci -device scsi-cd,drive=cd,bootindex=1
                       -drive "if=none,id=cd,media=cdrom,readonly=on,format=raw,file=$(qv "$ISO")")
  local screen=(); mapfile -t screen < <(screen_args)
  local sound=(); mapfile -t sound < <(sound_args "$name")
  # A disk image's first boot: its user and the rest, and a grown disk's root, until they have run (lib/firstboot.sh)
  local firstboot=(); mapfile -t firstboot < <(firstboot_args "$name")
  local pin=(); [[ -n $PIN ]] && pin=(taskset -c "$PIN")
  QEMU_CMD=("${pin[@]}" "$QEMU"
    -name "$name"
    -machine "$MACHINE" -accel kvm -cpu host -smp "$CPUS" -m "${MEM}M"
    -drive "if=pflash,format=raw,unit=0,readonly=on,file=$(qv "$FW_CODE")"
    -drive "if=pflash,format=raw,unit=1,file=$(qv "$d/vars.raw")"
    -drive "if=none,id=disk,format=qcow2,file=$(qv "$d/disk.qcow2"),discard=unmap,cache=writeback"
    -device virtio-blk-pci,drive=disk,bootindex=0
    "${screen[@]}"
    -device qemu-xhci -device usb-kbd -device usb-tablet
    "${sound[@]}"
    "${cd[@]}"
    # The guest's sshd on the host's loopback, at its own port (lib/ssh.sh: `ssh NAME`), as SDL shares no clipboard
    -nic "user,model=virtio-net-pci,hostfwd=tcp:127.0.0.1:$SSH_PORT-:22"
    -device virtio-serial-pci
    -chardev socket,id=qga,path=qga.sock,server=on,wait=off
    -device virtserialport,chardev=qga,name=org.qemu.guest_agent.0
    "${firstboot[@]}"
    -qmp unix:qmp.sock,server,nowait
    -pidfile "$d/pid"
    -serial "file:$d/serial.log")
}

# cmdline NAME: the command start would run, for a test (GARAGE_ARCH=x86_64 shows a PC's): one option a line, those
# before qemu's binary (taskset's) on its first
cmdline() {
  need "$1"; qemu_cmd "$1"
  local a out="" seen=0
  for a in "${QEMU_CMD[@]}"; do
    ((seen)) && [[ $a == -* ]] && out+=$' \\\n '
    [[ $a == "$QEMU" ]] && seen=1
    # Quoted only where the shell needs it (printf %q would escape every comma)
    if [[ $a =~ ^[][A-Za-z0-9_./:,=@+-]+$ ]]; then out+=" $a"; else out+=" $(printf %q "$a")"; fi
  done
  echo "${out# }"
}

start() {
  lock_vm "$1"; running "$1" && return 0
  stopped "$1"      # a snapshot's copy cut short: not from the wrong disk
  need_qemu
  ensure_port "$1"
  local name=$1 d; d=$(dir "$1")
  qemu_cmd "$name"
  rm -f "$d/qmp.sock" "$d/qga.sock"
  cd "$d"     # the sockets by a short path (qmp, qga)
  detach "${QEMU_CMD[@]}" > "$d/qemu.log" 2>&1
  for _ in $(seq 50); do
    if running "$name"; then
      signal garage.vm.started name="$name"
      boot_watch "$name"
      detach python3 -I "$VMWATCH" "$d" >/dev/null 2>&1 < /dev/null
      [[ -n ${GARAGE_HEADLESS:-} ]] || detach flock -n "${XDG_RUNTIME_DIR:-/run/user/$UID}/nightdrive-garage-resizing.lock" \
        qs -p "$OVERLAY" >/dev/null 2>&1 || true
      return 0
    fi
    sleep 0.1
  done
  # The one failure with a known cause: its ssh port, which something else on the host listens on now
  local SSH_PORT MEM CPUS ISO SSH_USER; read_conf "$name"
  grep -q "host forwarding" "$d/qemu.log" \
    && die "Port $SSH_PORT, $name's ssh, is taken: \`garage set $name port N\` gives it another"
  die "qemu didn't start: $(tail -3 "$d/qemu.log" | sed 's/^qemu-system-[a-z0-9_]*: //')"
}

# Shut down: the guest agent's, which works whatever the desktop in it does with the power button, else ACPI's power
# button (with KDE logged in nothing happens, and Nightdrive shows its power menu). Its state says which (lib/state.sh:
# stopping, acpi), and "acpi" is printed then, so the window can say why, if it doesn't go down
stop() {
  need "$1"; running "$1" || return 0
  # Paused, the guest agent can't answer and the power button does nothing: it goes on first
  [[ $(vm_state "$1") == paused* ]] && qmp "$1" cont >/dev/null
  # The agent answering means the first boot's scripts, and a grown disk's, have run (lib/firstboot.sh): their
  # credentials can go
  if qga "$1" guest-shutdown '{"mode": "powerdown"}' >/dev/null 2>&1; then
    state_set "$1" stopping; rm -rf "$(dir "$1")/firstboot" "$(dir "$1")/grow"; return 0
  fi
  qmp "$1" system_powerdown >/dev/null
  state_set "$1" stopping acpi
  echo acpi
}

# Pulling the plug works without QMP too: qemu's own process, if its socket doesn't answer. Asked for again then: only
# what is this VM's qemu now gets the signal
force_off() {
  need "$1"; running "$1" || return 0
  local pid
  qmp "$1" quit >/dev/null 2>&1 || { pid=$(vm_pid "$(dir "$1")") && kill "$pid"; } || ! running "$1" || die "$1 couldn't be stopped"
  state_set "$1" ""
}

# Pause: its CPUs stop where they are (QMP's stop), its memory stays taken; resume goes on from there. Not while it
# shuts down, as the guest is past the point where going on later means anything. Saving its state to the disk
# (savevm) would free the memory too, but the virgl GPU doesn't allow it
pause() {
  need "$1"; running "$1" || die "$1 isn't running"
  local st; read -r st _ < <(vm_state "$1")
  case $st in
    paused)   return 0 ;;
    stopping) die "$1 is shutting down" ;;
  esac
  qmp "$1" stop >/dev/null
  # One paused while it boots is booting again on resume ("booting": bootwait.py stops watching meanwhile)
  state_set "$1" paused "$([[ $st == booting ]] && echo booting)"
}

# Resume: its clock stood still meanwhile, so it is set (synctime), once the state says it runs: without a guest agent
# that takes a few seconds, and the window shouldn't show it paused for those
resume() {
  need "$1"; running "$1" || return 0
  local what="" extra=""
  read -r what _ extra 2>/dev/null < "$(dir "$1")/state" || true
  qmp "$1" cont >/dev/null
  if [[ $what == paused && $extra == booting ]]; then boot_watch "$1"; else state_set "$1" ""; fi
  synctime "$1" || true
}

# The guest's clock to the host's, through its agent: after the host has slept, the guest's clock is behind by as
# long. Quiet without an agent (nothing to do then), as the window asks for it on its own; and while it is paused, as
# its agent can't answer then (resume sets it)
synctime() {
  need "$1"; running "$1" || return 0
  [[ $(vm_state "$1") == paused* ]] && return 0
  local rc=0
  qga "$1" guest-set-time "{\"time\": $(date +%s%N)}" >/dev/null 2>&1 || rc=$?
  ((rc == 0 || rc == 3)) || [[ ! -S $(dir "$1")/qga.sock ]] || die "$1: its clock wasn't set"
}

# The host screen's scale, that of the screen its window is on, into the guest (#1630): a Nightdrive guest takes it
# (config/hypr/vm-display.lua) until one is picked in its Settings › Display, so its text is as big as the host's.
# The overlay (overlay/shell.qml) sends it by qemu's pid, the window's, when the window comes and when it goes to a
# screen of another scale. Through the guest agent: a file in the guest's /run, as Fedora's SELinux lets the agent
# write only there and in /tmp. Exit 3 while the guest has no agent (booting): the overlay tries again
GUEST_SCALE_FILE=/run/nightdrive-host-scale
guest_scale() {
  local pid=$1 scale=$2 d name="" h
  [[ $pid =~ ^[0-9]+$ ]] || die "guest-scale PID SCALE: qemu's pid"
  [[ $scale =~ ^[0-9]+(\.[0-9]+)?$ ]] || die "Bad scale: $scale"
  for d in "$ROOT"/*/; do
    [[ $(vm_pid "${d%/}") == "$pid" ]] && { name=$(basename "$d"); break; }
  done
  [[ -n $name ]] || die "No running VM with pid $pid"
  [[ $(vm_state "$name") == paused* ]] && exit 3
  h=$(qga "$name" guest-file-open "{\"path\": \"$GUEST_SCALE_FILE\", \"mode\": \"w\"}") || exit $?
  qga "$name" guest-file-write "{\"handle\": $h, \"buf-b64\": \"$(printf '%s\n' "$scale" | base64 -w0)\"}" >/dev/null
  qga "$name" guest-file-close "{\"handle\": $h}" >/dev/null
}

# Text typed into it (#1872), for an installer's console, which has no clipboard: lib/typekeys.py, on stdin or from the
# host's clipboard (--clipboard: the window's ⇧P). --keymap: the layout the guest has, us, fi or fi-mac; by default the
# one a VM from a disk image got at its first boot (vm.conf's KEYMAP, lib/firstboot.sh: the host's), else us, which an
# ISO's installer has (#3658)
TYPEKEYS=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/typekeys.py
TYPE_KEYMAPS=(us "fi" fi-mac)
type_text() {
  local name=${1:-} keymap="" clip=0
  shift || true
  while (($#)); do
    case $1 in
      --keymap) keymap=${2:-}; shift 2 || die "--keymap us|fi|fi-mac" ;;
      --clipboard) clip=1; shift ;;
      *) die "type NAME [--keymap us|fi|fi-mac] [--clipboard]" ;;
    esac
  done
  need "$name"; running "$name" || die "$name isn't running"
  [[ $(vm_state "$name") == paused* ]] && die "$name is paused: resume it first"
  if [[ -z $keymap ]]; then
    # An ISO's VM, or one from an image made before vm.conf kept it, has none: us
    keymap=$(type_keymap "$(sed -n 's/^KEYMAP=//p' "$(dir "$name")/vm.conf" | tail -1)")
  elif [[ " ${TYPE_KEYMAPS[*]} " != *" $keymap "* ]]; then
    die "Keymap: us, fi or fi-mac"
  fi
  # exec: the window stops a long typing with a signal to this process (#4805), which must then be typekeys itself,
  # not a shell that dies and leaves it typing
  cd "$(dir "$name")" || die "$name has no folder"
  if ((clip)); then
    local text; text=$(wl-paste -n -t text 2>/dev/null) && [[ -n $text ]] || die "Nothing to type: the clipboard has no text"
    exec python3 -I "$TYPEKEYS" qmp.sock "$name" "$keymap" < <(printf '%s' "$text")
  fi
  exec python3 -I "$TYPEKEYS" qmp.sock "$name" "$keymap"
}

# type_keymap KEYMAP: the one of TYPE_KEYMAPS typed by for a console keymap (localectl's name): itself, else its
# language's (fi-winkeys, fi-nodeadkeys: fi), else us
type_keymap() {
  local k
  for k in "$1" "${1%%-*}"; do
    [[ -n $k && " ${TYPE_KEYMAPS[*]} " == *" $k "* ]] && { printf '%s' "$k"; return; }
  done
  printf us
}

# Its SDL window's address and workspace, found by qemu's pid ("" while it has none)
window_of() {
  hyprctl -j clients | jq -r --argjson pid "$(cat "$(dir "$1")/pid")" \
    '[.[] | select(.pid == $pid)] | first | "\(.address // "") \(.workspace.name // "")"'
}

# Which running VMs' windows show now, for list: { pid: true|false }, a window on a workspace a monitor shows (its own or
# the special one open over it). {} without Hyprland (a container, a tty): the window then says Display, as before
shown_windows() {
  { hyprctl -j monitors && hyprctl -j clients; } 2>/dev/null | jq -sc '
    ([.[0][] | .activeWorkspace.name, .specialWorkspace.name] | map(select(. != ""))) as $seen
    | [.[1][] | select(.class | startswith("qemu-system-")) | { key: (.pid | tostring), value: (.workspace.name | IN($seen[])) }]
    | from_entries' 2>/dev/null || echo '{}'
}

# Its SDL window, found by qemu's pid. On a workspace it is focused where it is, tiled or floating; in a special one
# (special:bg, the drawer) it comes to the current workspace, tiled: focused there it would only float on top of
# everything, with nothing but Open Garage or a move to put it away again
display() {
  need "$1"; running "$1" || die "$1 isn't running"
  local addr ws ws_id
  read -r addr ws < <(window_of "$1")
  [[ -n $addr ]] || die "No window for $1"
  local cmds=()
  if [[ $ws == special:* ]]; then
    ws_id=$(hyprctl -j monitors | jq -r '[.[] | select(.focused)] | first | .activeWorkspace.id')
    cmds+=("dispatch hl.dsp.window.move({ workspace = $ws_id, window = \"address:$addr\" })"
           "dispatch hl.dsp.window.float({ action = \"disable\", window = \"address:$addr\" })")
  fi
  cmds+=("dispatch hl.dsp.focus({ window = \"address:$addr\" })")
  # One batch, so the window doesn't show floating at its old spot before it is tiled
  local IFS=';'
  hyprctl --batch "${cmds[*]}" >/dev/null
}

# Its window out of sight while the VM runs on: qemu's SDL window can't close without qemu quitting, so it goes to
# special:bg, where ⌘W hides the background apps, without showing it (follow = false). display brings it back into the
# current workspace's grid
hide() {
  need "$1"; running "$1" || die "$1 isn't running"
  local addr ws
  read -r addr ws < <(window_of "$1")
  [[ -n $addr ]] || die "No window for $1"
  [[ $ws == special:bg ]] && return 0
  hyprctl dispatch "hl.dsp.window.move({ workspace = \"special:bg\", follow = false, window = \"address:$addr\" })" >/dev/null
}
