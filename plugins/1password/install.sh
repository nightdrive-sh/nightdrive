#!/bin/bash
# 1Password: the app (the tarball for this machine's architecture, signature verified) and the op CLI (1Password's RPM
# repo). Starts at login (launcher › Settings › Apps › Startup): the SSH agent, `op` and the launcher's Passwords need it running.
# --update: the app again when 1Password's download has changed since it was installed (the tarball has no updater of
# its own, and its RPM repo has only the CLI on aarch64); dnf updates the CLI. Run as a regular user; sudo asks for the password.
set -euo pipefail
FINGERPRINT=3FEF9748469ADBE15DA7CA80AC2D62742012EA22   # 1Password's signing key (support.1password.com/install-linux)
DIR=/opt/1Password
STAMP=$DIR/.nightdrive-etag                            # the download's ETag when it was installed: --update compares it
update=0; [[ ${1:-} == --update ]] && update=1
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
get() { curl --proto '=https' --tlsv1.2 -fsSL "$@"; }

# 1Password publishes tarballs for both: aarch64 (the MacBook) and x86_64
case $(uname -m) in
  aarch64) arch=aarch64 ;;
  x86_64) arch=x86_64 ;;
  *) echo "1Password has no Linux build for $(uname -m)" >&2; exit 1 ;;
esac
url=https://downloads.1password.com/linux/tar/stable/$arch/1password-latest.tar.gz
etag_of() { sed -n 's/^etag: *//Ip' "$1" | tr -d '\r' | tail -n1; }

# 1Password's key into $tmp/key.asc, once: exactly one key, the expected one. A second key in the same file would be
# imported along with it and its signature would verify too (as setup-rpmfusion.sh checks RPM Fusion's).
checked_key() {
  [[ -f $tmp/key.asc ]] && return
  get -o "$tmp/download.asc" https://downloads.1password.com/linux/keys/1password.asc
  local got
  got=$(gpg --show-keys --with-colons "$tmp/download.asc" 2>/dev/null \
    | awk -F: '$1=="pub" {n++} $1=="fpr" && !f {f=$10} END {if (n==1) print f}' || true)
  [[ $got == "$FINGERPRINT" ]] || { echo "1Password's key isn't $FINGERPRINT alone, aborting" >&2; exit 1; }
  mv "$tmp/download.asc" "$tmp/key.asc"
}

install_app() {
  get -D "$tmp/headers" -o "$tmp/1p.tar.gz" "$url"
  get -o "$tmp/1p.tar.gz.sig" "$url.sig"
  checked_key
  export GNUPGHOME="$tmp/gnupg"; mkdir -m700 "$GNUPGHOME"
  gpg -q --import "$tmp/key.asc" 2>/dev/null
  # VALIDSIG's last field is the signing key's primary fingerprint: a signature by any other key fails here
  local status
  status=$(gpg --status-fd 1 --verify "$tmp/1p.tar.gz.sig" "$tmp/1p.tar.gz" 2>/dev/null || true)
  grep -q "^\[GNUPG:\] VALIDSIG .* $FINGERPRINT\$" <<<"$status" \
    || { echo "1Password's download isn't signed with key $FINGERPRINT, aborting" >&2; exit 1; }
  mkdir "$tmp/x"; tar xzf "$tmp/1p.tar.gz" -C "$tmp/x"
  sudo rm -rf "$DIR"
  sudo cp -a "$tmp"/x/1password-* "$DIR"
  sudo chown -R root:root "$DIR"
  sudo sh "$DIR/after-install.sh"
  etag_of "$tmp/headers" | sudo tee "$STAMP" >/dev/null
}

if [[ ! -x $DIR/1password ]]; then
  install_app
elif (( update )); then
  get -I -o /dev/null -D "$tmp/head" "$url"
  if [[ -n $(etag_of "$tmp/head") && $(etag_of "$tmp/head") == "$(cat "$STAMP" 2>/dev/null)" ]]; then
    echo "1Password is up to date."
  elif pgrep -x 1password >/dev/null; then
    # Its files replaced under it, a running app breaks: the next update (or this one again) brings it
    echo "1Password has an update: quit 1Password (its tray icon › Quit) and run $0 --update again." >&2
    exit 1
  else
    echo "Updating 1Password…"
    install_app
    echo "1Password updated."
  fi
  exit 0   # the CLI comes from its repo with the system's updates
fi
# The repo's gpgkey= is the checked key kept as a file: dnf -y imports whatever a URL serves when a package's key is unknown
checked_key
sudo install -m644 "$tmp/key.asc" /etc/pki/rpm-gpg/RPM-GPG-KEY-1password
sudo tee /etc/yum.repos.d/1password.repo >/dev/null <<'REPO'
[1password]
name=1Password Stable Channel
baseurl=https://downloads.1password.com/linux/rpm/stable/$basearch
enabled=1
gpgcheck=1
gpgkey=file:///etc/pki/rpm-gpg/RPM-GPG-KEY-1password
REPO
sudo dnf install -y 1password-cli

# Start at login. A fresh install seeds this on the first login (hypr/scripts/autostart); an install that already has
# its list (1Password added later from the launcher) gets it here.
"$HOME/.config/hypr/scripts/autostart" add com.onepassword.OnePassword.desktop
"$HOME/.config/fuzzel/sync-apps" >/dev/null 2>&1 || true
echo "1Password installed. Firefox: the 1Password extension from addons.mozilla.org."
