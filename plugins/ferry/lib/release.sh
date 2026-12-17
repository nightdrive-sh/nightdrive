# shellcheck shell=bash
# A Ferry release's Linux files from GitHub, checked against Ferry's signature: sourced by ../install.sh (which also
# compares them with release.conf) and ../pin (which writes release.conf), so neither takes a release Ferry didn't sign.
# shellcheck disable=SC2034  # used by the scripts that source this
repo=nightdrive-sh/ferry
# The public half of Ferry's release key (Ed25519, base64): RELEASE_KEY in linux/install.sh of the release that is pinned.
# When Ferry changes its key, the release that moves to the new one is still signed with the old: this changes only with
# the pin to the release after it (Ferry's docs/releasing.md › The Linux release key).
RELEASE_KEY=MCowBQYDK2VwAyEAYT1xzgtMmr5MqCTXrcXGjtVau/Btkf4rFi0GBWtG1LQ=  # gitleaks:allow (a public key)

# release_fetch TAG DIR OUTCOME: the release's install.sh and ferry-linux.tar.gz into DIR, or one line that ends in
# OUTCOME ("not installed") and exit 1. Both must be the files SHA256SUMS names, and SHA256SUMS signed with RELEASE_KEY.
release_fetch() {
  local tag=$1 dir=$2 outcome=$3 f err want
  command -v openssl >/dev/null \
    || { echo "Checking Ferry's signature needs openssl (sudo dnf install openssl): $outcome" >&2; exit 1; }
  for f in SHA256SUMS SHA256SUMS.sig install.sh ferry-linux.tar.gz; do
    err=$(curl --proto '=https' --tlsv1.2 -fsSL -o "$dir/$f" "https://github.com/$repo/releases/download/$tag/$f" 2>&1) \
      || { echo "Couldn't download $f of Ferry $tag from github.com/$repo (${err//$'\n'/ }): $outcome" >&2; exit 1; }
  done
  printf -- '-----BEGIN PUBLIC KEY-----\n%s\n-----END PUBLIC KEY-----\n' "$RELEASE_KEY" >"$dir/release-key.pem"
  openssl pkeyutl -verify -rawin -pubin -inkey "$dir/release-key.pem" -in "$dir/SHA256SUMS" \
      -sigfile "$dir/SHA256SUMS.sig" >/dev/null 2>&1 \
    || { echo "The signature of Ferry $tag (SHA256SUMS.sig) isn't made with Ferry's release key: $outcome" >&2; exit 1; }
  for f in install.sh ferry-linux.tar.gz; do
    want=$(awk -v n="$f" '$2 == n || $2 == "*" n { print $1; exit }' "$dir/SHA256SUMS")
    [[ -n $want && $(sha256sum <"$dir/$f") == "$want "* ]] \
      || { echo "$f of Ferry $tag isn't the file its signed SHA256SUMS names: $outcome" >&2; exit 1; }
  done
}
