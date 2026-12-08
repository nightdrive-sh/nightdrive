# Making a VM, from an ISO (create) or a ready-made image (create_image: lib/images.sh), and deleting one, for
# bin/garage-ctl (sourced after its helpers, lib/lock.sh, lib/images.sh, lib/firstboot.sh and lib/ssh.sh). A new one is
# made in $ROOT/.new-NAME and becomes NAME once it is whole; one being deleted is .gone-NAME first. So a command cut
# short leaves no half VM that takes its name (#4801): those folders go at its end, or with the next create or delete.

# The hidden folders of commands that were killed: those whose name nobody has locked
sweep() {
  local t name
  mkdir -p "$ROOT/.locks"
  for t in "$ROOT"/.new-* "$ROOT"/.gone-*; do
    [[ -e $t || -L $t ]] || continue
    name=${t##*/}; name=${name#.new-}; name=${name#.gone-}
    good_name "$name" || continue
    ( flock -n 9 && rm -rf "$t" ) 9>"$ROOT/.locks/$name" || true
  done
}

# new_begin NAME: its folder to fill, NEW, which goes if the command ends before new_done
new_begin() {
  local d; d=$(dir "$1")
  sweep
  lock_name "$1" 0
  rmdir "$d" 2>/dev/null || true     # an empty one is nobody's
  [[ -e $d || -L $d ]] && die "$1 exists already"
  NEW=$ROOT/.new-$1
  trap 'rm -rf "$NEW"' EXIT
  rm -rf "$NEW"; mkdir "$NEW"
}
new_done() {
  mv -T "$NEW" "$(dir "$1")"
  trap - EXIT
  ssh_sync
}
# new_failed WHAT: the tools' own lines ("cp: error writing '…/vars.raw': No space left on device"), in $NEW/log, are kept
# from the window's error line: it gets ours, with only why from the last of theirs
new_failed() {
  local why; why=$(grep . "$NEW/log" | tail -1 | sed 's/.*: //') || true
  die "$1${why:+: $why}"
}

create() {
  local name=$1 iso=$2 mem=$3 disk=$4 cpus=${5:-4}
  [[ -e $(dir "$name")/vm.conf ]] && die "$name exists already"
  [[ -f $iso ]] || die "No such ISO: $iso"
  iso_check "$iso"
  sizes "$mem" "$disk" "$cpus"
  need_qemu
  iso=$(iso_path "$iso")
  new_begin "$name"
  { cp "$FW_VARS" "$NEW/vars.raw" &&
    qemu-img create -q -f qcow2 "$NEW/disk.qcow2" "${disk}G" &&
    printf 'MEM=%s\nCPUS=%s\nISO=%s\nSSH_PORT=%s\n' $((mem * 1024)) "$cpus" "$iso" "$(free_port)" > "$NEW/vm.conf"
  } 2>"$NEW/log" || new_failed "$name couldn't be made"
  rm -f "$NEW/log"
  new_done "$name"
}

# unpack IMAGE DISK: the image as the VM's own qcow2. A raw.xz unpacked sparse (dd), as it is mostly empty, then
# converted; a qcow2 converted as it is (its own copy, compacted). Each with its format named (-f), not guessed from
# what the file says, and a qcow2 without a backing file: either could make the copy read another file of the host's
unpack() {
  case $1 in
    *.raw.xz) xz -dcT0 "$1" | dd of="$2.raw" conv=sparse bs=1M status=none &&
              qemu-img convert -f raw -O qcow2 "$2.raw" "$2" && rm "$2.raw" ;;
    *.qcow2)  [[ $(qemu-img info -f qcow2 --output=json "$1" | jq -r '.["backing-filename"] // ""') == "" ]] ||
                { echo "${1##*/} has a backing file" >&2; return 1; }
              qemu-img convert -f qcow2 -O qcow2 "$1" "$2" ;;
    *)        echo "Unknown image format: ${1##*/}" >&2; return 1 ;;
  esac
}

# create-image NAME ID MEM_GB DISK_GB CPUS USER, the password on stdin (not in ps)
create_image() {
  local name=$1 id=$2 mem=$3 disk=$4 cpus=$5 user=$6 pass e f what
  e=$(image "$id"); f=$(image_file "$e"); what=$(jq -r .name <<<"$e")
  [[ -e $(dir "$name")/vm.conf ]] && die "$name exists already"
  [[ -f $f ]] || die "$what isn't downloaded yet"
  sizes "$mem" "$disk" "$cpus"
  # Before vm.conf has it: a line break in it would be a line of its own there
  good_user "$user" || die "User: lower-case letters, digits, - and _, starting with a letter"
  need_qemu
  local min; min=$(jq -r '.minDisk // 0' <<<"$e")
  ((disk >= min)) || die "Disk: at least $min GB for $what"
  IFS= read -r pass || true
  new_begin "$name"
  { unpack "$f" "$NEW/disk.qcow2" &&
    qemu-img resize -q "$NEW/disk.qcow2" "${disk}G" &&
    cp "$FW_VARS" "$NEW/vars.raw" &&
    printf 'MEM=%s\nCPUS=%s\nISO=""\nSSH_PORT=%s\nUSER=%s\nKEYMAP=%s\n' $((mem * 1024)) "$cpus" "$(free_port)" \
      "$user" "$(host_keymap)" > "$NEW/vm.conf"
  } 2>"$NEW/log" || new_failed "$name couldn't be made from $what"
  rm -f "$NEW/log"
  firstboot_creds "$name" "$user" "$pass" "$NEW"
  new_done "$name"
}

# delete NAME: a broken one too, whatever is left of it (list shows it, with why)
delete_vm() {
  local d gone=$ROOT/.gone-$1; d=$(dir "$1")
  is_vm "$d" || die "No VM called $1"
  sweep
  lock_name "$1"
  is_vm "$d" || die "No VM called $1"
  running "$1" && die "$1 is running: shut it down first"
  rm -rf "$gone"; mv -T "$d" "$gone"
  ssh_forget "$1"
  ssh_sync
  rm -rf "$gone"
}
