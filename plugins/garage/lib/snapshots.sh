# A VM's snapshots, internal to its disk.qcow2 (qemu-img snapshot, only while it is stopped), and their names
# (names.json), for bin/garage-ctl (sourced after its helpers and lib/lock.sh).

# The tags on a VM's disk, one a line; fails when the disk can't be read
disk_tags() { qemu-img info -U -f qcow2 --output=json "$(dir "$1")/disk.qcow2" | jq -r '.snapshots[]?.name'; }
disk_snap() { qemu-img snapshot "$2" "$3" "$(dir "$1")/disk.qcow2"; }

# A snapshot command's checks: the VM, stopped (qemu-img writes the disk), and its tag. A new one is as the window makes
# them (s and the time) or as plain as a VM's name; one there already only has to be on the disk, as snapshots taken
# before that rule have spaces in theirs ("Clean Fedora"). Neither passes for one of qemu-img's options.
good_tag() { [[ $1 =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] || die "Bad snapshot tag: $1"; }
has_snap() { [[ $2 != -* ]] && disk_tags "$1" | grep -Fxe "$2" >/dev/null || die "$1 has no snapshot $2"; }
snap() {
  [[ -n ${3:-} ]] || die "$1 NAME TAG"
  lock_vm "$2"; stopped "$2"
  if [[ $1 == snapshot ]]; then good_tag "$3"; else has_snap "$2" "$3"; fi
}

snapshot() {
  snap "$@"
  disk_snap "$2" -c "$3"
  [[ -z ${4:-} ]] || label "$2" "$3" "$4"
  signal garage.snapshot.done name="$2" snapshot="${4:-$3}" tag="$3"
}
restore() { snap "$@"; disk_snap "$2" -a "$3"; }
unsnap()  { snap "$@"; disk_snap "$2" -d "$3"; label "$2" "$3" ""; }

# The names by tag, {} without any; fails when names.json isn't that
snap_names() {
  [[ -e $1/names.json ]] || { echo '{}'; return 0; }
  jq -sce 'if length == 1 and (.[0] | type) == "object" then .[0] else error("") end' "$1/names.json" 2>/dev/null
}
# A snapshot's name in names.json (LABEL empty: its entry goes). Written to a new file, then renamed over the old one.
# A broken names.json is kept beside it rather than written over, and the names start again
label() {
  local f names; f=$(dir "$1")/names.json
  names=$(snap_names "${f%/*}") || { mv "$f" "$f.broken-$(date +%s)"; names='{}'; }
  jq --arg tag "$2" --arg label "$3" 'if $label == "" then del(.[$tag]) else .[$tag] = $label end' <<<"$names" \
    > "$f.new" && mv "$f.new" "$f"
}
rename() {
  [[ -n ${3:-} && -n ${4:-} ]] || die "rename NAME TAG LABEL"
  lock_vm "$2"; has_snap "$2" "$3"
  label "$2" "$3" "$4"
}

# What each snapshot keeps on its own (lib/snapsize.py), cached in snapsizes.json by the disk's mtime: read again only
# while the VM is stopped, as qemu changes the disk's tables under it, and the cache stands for it meanwhile
SNAPSIZE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/snapsize.py
snap_sizes() {
  local d=$1 f=$1/snapsizes.json mtime sizes
  mtime=$(stat -c %Y "$d/disk.qcow2")
  if ! vm_pid "$d" >/dev/null && [[ $(jq -r .mtime "$f" 2>/dev/null) != "$mtime" ]] \
     && sizes=$(python3 -I "$SNAPSIZE" "$d/disk.qcow2" 2>/dev/null); then
    jq -nc --argjson mtime "$mtime" --argjson sizes "$sizes" '{ mtime: $mtime, sizes: $sizes }' > "$f.new" && mv "$f.new" "$f"
  fi
  sizes=$(jq -ce '.sizes | objects' "$f" 2>/dev/null) || sizes='{}'
  echo "$sizes"
}

# A copy of snapshot TAG as NEWTAG. qemu-img can't copy one, but a snapshot only counts references to the disk's
# clusters, so the disk's state now is kept as a snapshot of its own, TAG's is applied and taken again as NEWTAG, and
# the state now comes back: no data is copied, it takes a moment and no space. Cut short in between, the disk would be
# TAG's and its state now only in that snapshot, so the VM's file "copying" says which it is ("NOW NEWTAG", on the disk
# before anything changes), and whatever next needs the VM stopped, start too, takes the disk back first (copy_back)
duplicate() {
  [[ -n ${4:-} ]] || die "duplicate NAME TAG NEWTAG [LABEL]"
  snap "$@"; good_tag "$4"
  local d now tags ok=1; d=$(dir "$2"); now="garage-now-$(date +%s)"
  tags=$(disk_tags "$2")
  grep -Fxqe "$4" <<<"$tags" && die "$2 has a snapshot $4 already"
  [[ -z ${5:-} ]] || label "$2" "$4" "$5"
  echo "$now $4" > "$d/copying.new"; sync "$d/copying.new"
  mv "$d/copying.new" "$d/copying"; sync "$d"
  disk_snap "$2" -c "$now" && disk_snap "$2" -a "$3" && disk_snap "$2" -c "$4" || ok=0
  copy_back "$2"
  ((ok)) || die "Couldn't copy the snapshot $3"
}

# copy_back NAME: a copy's end, its own or the next command's: the disk as it was before it. Without a snapshot NOW the
# disk is that already (the copy didn't get to change it, or had it back). The caller has the lock, and the VM is stopped
copy_back() {
  local f now="" new="" tags; f=$(dir "$1")/copying
  [[ -f $f ]] || return 0
  read -r now new < "$f" || true
  tags=$(disk_tags "$1") || die "$1's disk can't be read"
  if [[ -n $now ]] && grep -Fxqe "$now" <<<"$tags"; then
    disk_snap "$1" -a "$now" || die "$1's disk is as another snapshot left it: its state before is the snapshot $now"
    disk_snap "$1" -d "$now"
  fi
  # A name given to a copy that never came
  [[ -z $new ]] || grep -Fxqe "$new" <<<"$tags" || label "$1" "$new" ""
  rm -f "$f"
}
