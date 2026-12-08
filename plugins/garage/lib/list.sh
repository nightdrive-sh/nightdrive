# garage-ctl list, for bin/garage-ctl (sourced after the rest of lib/). One broken VM (its vm.conf, disk or names.json
# missing or not what it should be) is a row with its error, never the end of the list: the window, the top bar's menu and
# Claude's garage_list would have none of the others either (#4801).

# JSON: [{ name, error (what is broken in it, else ""; what can't be read is 0 or empty), mem, cpus, disk, used, iso,
# running (qemu is), state (lib/state.sh: stopped, booting, running, stopping, paused), slow (stopping for long), acpi
# (stopping by the power button), shown (its window on a workspace that shows), ssh (its port), user, clip (the clipboard
# goes to it on focus: lib/clip.sh), snapshots: [{ tag, name, date (local YYYY-MM-DDTHH:MM: the app writes it the
# region's way), size }], newest first }]
list() {
  local d name row rows="" shown='{}'
  # One look at Hyprland for all the VMs, and none while none runs
  for d in "$ROOT"/*/; do vm_pid "${d%/}" >/dev/null && { shown=$(shown_windows); break; }; done
  for d in "$ROOT"/*/; do
    d=${d%/}; name=${d##*/}
    # A folder made by hand with a name garage-ctl wouldn't take: the window and the menu would pass it back to it
    good_name "$name" && is_vm "$d" || continue
    row=$(list_row "$name" "$d" "$shown" 2>/dev/null) && [[ -n $row ]] ||
      row=$(jq -nc --arg name "$name" '{ name: $name, error: "It can'\''t be read", mem: 0, cpus: 0, iso: "", running: false,
        state: "stopped", slow: false, acpi: false, shown: false, ssh: null, user: "", clip: false, disk: 0, used: 0, snapshots: [] }')
    [[ -d $d ]] || continue      # deleted meanwhile
    rows+=${rows:+,}$row
  done
  echo "[$rows]"
}

list_row() {
  local name=$1 d=$2 shown=$3 MEM=0 CPUS=0 ISO="" SSH_PORT="" SSH_USER="" err="" pid st slow acpi
  local info='{}' names='{}' sizes='{}' copying="" clip=false e
  if [[ ! -e $d/vm.conf ]]; then err="its vm.conf is missing"
  else
    e=$(conf_error "$name")
    if [[ -n $e ]]; then err=${e//"$d/"/}; else read_conf "$name"; fi
    clip_on "$name" && clip=true
  fi
  pid=$(vm_pid "$d") || pid=""
  read -r st slow acpi < <(vm_state "$name")
  # -U reads the disk while qemu holds its lock; -f, as a broken qcow2 would pass for a raw disk
  if [[ ! -e $d/disk.qcow2 ]]; then err+=${err:+; }"its disk.qcow2 is missing"
  elif info=$(qemu-img info -U -f qcow2 --output=json "$d/disk.qcow2"); then sizes=$(snap_sizes "$d")
  else
    info='{}'
    e=$(qemu-img info -U -f qcow2 "$d/disk.qcow2" 2>&1 >/dev/null | tail -1 | sed 's/.*: //')
    err+=${err:+; }"its disk.qcow2 can't be read${e:+: $e}"
  fi
  names=$(snap_names "$d") || { names='{}'; err+=${err:+; }"its snapshots' names (names.json) can't be read"; }
  # A copy under way, or cut short (lib/snapshots.sh): the snapshot that keeps the disk meanwhile isn't the user's
  [[ -f $d/copying ]] && read -r copying _ < "$d/copying"
  jq -nc --arg name "$name" --arg err "$err" --argjson mem "$MEM" --argjson cpus "$CPUS" --arg iso "$ISO" \
     --argjson shown "$shown" --arg pid "$pid" --argjson info "$info" --arg ssh "$SSH_PORT" --arg user "$SSH_USER" \
     --argjson names "$names" --argjson sizes "$sizes" --arg copying "$copying" \
     --arg state "$st" --argjson slow "$slow" --argjson acpi "$acpi" --argjson clip "$clip" \
     '($pid != "") as $run
      | { name: $name, error: $err, mem: $mem, cpus: $cpus, iso: $iso, running: $run, state: $state, slow: $slow, acpi: $acpi,
         shown: ($run and ($shown[$pid] // false)),
         ssh: (if $ssh == "" then null else ($ssh | tonumber) end), user: $user, clip: $clip,
         disk: (($info["virtual-size"] // 0) / 1073741824 | floor),
         used: ((($info["actual-size"] // 0) / 1073741824 * 10 | floor) / 10),
         snapshots: [($info.snapshots // []) | map(select(.name != $copying)) | sort_by(-.["date-sec"])[]
                     | { tag: .name, name: (($names[.name] | strings) // .name), date: (.["date-sec"] | strflocaltime("%Y-%m-%dT%H:%M")), size: $sizes[.name] }] }'
}
