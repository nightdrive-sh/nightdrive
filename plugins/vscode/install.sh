#!/bin/bash
# VS Code (Microsoft's RPM repo, aarch64) + Wayland flags. Run as a regular user; sudo asks for the password.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)

FINGERPRINT=BC528686B50D79E339D3721CEB3E94ADBE1229CF   # Microsoft's package signing key

# The Microsoft key, checked before rpm imports it: exactly one key, the expected one. rpm imports every key in the
# file, so a second one beside it (whoever controls the download, which the pin is for) would sign packages too.
key=$(mktemp); trap 'rm -f "$key"' EXIT
curl --proto '=https' --tlsv1.2 -fsSL -o "$key" https://packages.microsoft.com/keys/microsoft.asc
got=$(gpg --show-keys --with-colons "$key" 2>/dev/null \
  | awk -F: '$1=="pub" {n++} $1=="fpr" && !f {f=$10} END {if (n==1) print f}' || true)
[[ $got == "$FINGERPRINT" ]] || { echo "Microsoft's key isn't $FINGERPRINT alone, aborting" >&2; exit 1; }
sudo rpm --import "$key"
# The repo's gpgkey= is that checked file: dnf -y imports whatever its URL serves when a package's key is unknown
sudo install -m644 "$key" /etc/pki/rpm-gpg/RPM-GPG-KEY-microsoft

sudo tee /etc/yum.repos.d/vscode.repo >/dev/null <<'REPO'
[code]
name=Visual Studio Code
baseurl=https://packages.microsoft.com/yumrepos/vscode
enabled=1
autorefresh=1
type=rpm-md
gpgcheck=1
gpgkey=file:///etc/pki/rpm-gpg/RPM-GPG-KEY-microsoft
REPO
sudo dnf install -y code

# Wayland: sharp text and correct scaling (2.0). link.sh keeps the link while VS Code is installed.
mkdir -p "$HOME/.config"
ln -sfn "$here/code-flags.conf" "$HOME/.config/code-flags.conf"
"$HOME/.config/fuzzel/sync-apps"
echo "Done: run 'code' or find it in the Launcher (⌘Space)."
