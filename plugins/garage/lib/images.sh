# Ready-made disk images for new VMs (share/images.json, by the host's architecture: lib/arch.sh's ARCH), for
# bin/garage-ctl (sourced after its helpers and lib/firstboot.sh). Fedora makes a Minimal image (raw.xz) for aarch64
# only, so x86_64's is Cloud Base (qcow2): both boot without an installer. One is downloaded once, in the background,
# over HTTPS only, and checked against its sha256 in images.json; each new VM's disk is then made from it: unpacked,
# converted to qcow2 and grown to its size (lib/newvm.sh), with its first boot's user (lib/firstboot.sh). In images/ beside the VMs:
#   FILE                 a checked image
#   FILE.part, FILE.pid  one on its way (curl, resumed where it stopped), and its download's process
#   FILE.error           why the last try failed

IMAGES_JSON=$(cd "$(dirname "${BASH_SOURCE[0]}")/../share" && pwd)/images.json
IMG_DIR=$ROOT/images

image() { jq -ce --arg id "$1" --arg a "$ARCH" '.[$a][]? | select(.id == $id)' "$IMAGES_JSON" || die "No image $1 for $ARCH"; }
image_file() { echo "$IMG_DIR/$(basename "$(jq -r .url <<<"$1")")"; }
fetching() { fetch_pid "$1.pid" "$2" >/dev/null; }     # FILE ID (lib/vmpid.sh)

# JSON: [{ id, name, about, size, minDisk (GB, the image's own), state: ready | downloading | failed | none,
#         done: bytes so far, error }]
images() {
  local e f state got err
  jq -c --arg a "$ARCH" '.[$a][]?' "$IMAGES_JSON" | while read -r e; do
    f=$(image_file "$e"); state=none; got=0; err=""
    if [[ -f $f ]]; then state=ready
    elif fetching "$f" "$(jq -r .id <<<"$e")"; then state=downloading; got=$(stat -c %s "$f.part" 2>/dev/null || echo 0)
    elif [[ -f $f.error ]]; then state=failed; err=$(cat "$f.error")
    fi
    jq -c --arg state "$state" --argjson got "$got" --arg err "$err" \
       '{ id, name, about, size, minDisk, state: $state, done: $got, error: $err }' <<<"$e"
  done | jq -sc .
}

# Its download, started in the background (garage-ctl fetch-run), unless it is there or on its way
fetch() {
  local e f; e=$(image "$1"); f=$(image_file "$e")
  [[ -f $f ]] || fetching "$f" "$1" && return 0
  mkdir -p "$IMG_DIR"; rm -f "$f.error"
  detach "$0" fetch-run "$1" </dev/null >/dev/null 2>&1
}
fetch_run() {
  local e f url sum; e=$(image "$1"); f=$(image_file "$e"); url=$(jq -r .url <<<"$e")
  echo $$ > "$f.pid"
  failed() { echo "$*" > "$f.error"; rm -f "$f.pid"; exit 1; }
  # HTTPS all the way, redirects to a mirror too
  curl -fsSL --proto =https --proto-redir =https --retry 3 -C - -o "$f.part" "$url" \
    || failed "The download stopped: try again, it goes on from there"
  # The hash is images.json's, taken from the release's CHECKSUM file once its Fedora signature checked out (gpgv): a
  # CHECKSUM fetched now would come from the same mirror as the image, and a bad mirror would serve a matching one
  sum=$(jq -r .sha256 <<<"$e")
  [[ $(sha256sum "$f.part" | cut -d' ' -f1) == "$sum" ]] || { rm -f "$f.part"; failed "It didn't match its checksum, so it was deleted: try again"; }
  mv "$f.part" "$f"; rm -f "$f.pid"
}
