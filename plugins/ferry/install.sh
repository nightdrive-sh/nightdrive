#!/bin/bash
# Installs Ferry (https://github.com/nightdrive-sh/ferry) with Ferry's own install script: its server and `ferry`
# command, its window and Files' "Open With → Ferry", but not its tray icon, whose place the top bar's module and menu
# take. Then the hook through which Ferry tells that menu something changed. The release is the one pinned in
# release.conf (./pin writes it): its install script and tarball are downloaded by that tag and run only when Ferry's
# release key signed them (lib/release.sh) and both match the sha256 there, so a changed release asset never runs.
# Running it again updates Ferry to the pinned release; `nightdrive update` runs it with --update, which does nothing
# while the installed Ferry is that release.
# A Ferry from before, this plugin's own server, is replaced, and its phones and box come along (Ferry moves its state).
#
# FERRY_FROM=<a Ferry checkout's linux/ folder, or a folder with a release's install.sh and ferry-linux.tar.gz> installs
# that instead of the release, unchecked (to try a Ferry that isn't released or pinned yet).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
repo=""   # lib/release.sh sets it (named here for shellcheck, which doesn't follow the path)
. "$here/lib/release.sh"
from=${FERRY_FROM:-}
# Ferry's flag that Nightdrive updates it, so Ferry doesn't offer its own update past the pinned release
managed=${XDG_CONFIG_HOME:-$HOME/.config}/ferry/managed

# The pinned release: release.conf's tag, install_sha256 and tarball_sha256
pinned() { sed -nE "s/^$1=//p" "$here/release.conf" 2>/dev/null || true; }
tag=$(pinned tag)
[[ -n $from || ( -n $tag && -n $(pinned install_sha256) && -n $(pinned tarball_sha256) ) ]] \
  || { echo "No Ferry release pinned in $here/release.conf (./pin writes it)" >&2; exit 1; }

# What Ferry's own install script installs with dnf (its dnf list in the pinned release): `nightdrive update` installs
# the missing ones first, with sudo still cached, since this script gets none (#5254). Not plugin.conf's packages=,
# which marks them as the user's: glib2 and gtk4 would show up in System › Remove.
FERRY_PACKAGES="python3 python3-cryptography wl-clipboard xclip libnotify qrencode xdg-utils glib2 xdg-user-dirs curl
openssl python3-gobject gtk4 librsvg2"
[[ ${1:-} != --packages ]] || { echo $FERRY_PACKAGES; exit 0; }

# The installed Ferry is the pinned release: Ferry's own install is in ~/.local/lib/ferry; anything else there is this
# plugin's old server. --current asks only that (exit 0 when it is), for update's steps before this one.
current() {
  local have; have=$(readlink -f "$HOME/.local/bin/ferry" 2>/dev/null) || return 1
  [[ $have == "$HOME/.local/lib/ferry/"* && $("$have" version 2>/dev/null) == "${tag#v}" ]]
}
[[ ${1:-} != --current ]] || { [[ -z $from ]] && current; exit; }

if [[ ${1:-} == --update && -z $from ]] && current; then
  # A Ferry that updated itself to this release before Nightdrive pinned it has no managed flag yet: write it,
  # so it stops offering its own update (install.sh --managed-by would write the same)
  [[ -f $managed ]] || printf 'Nightdrive\n' >"$managed"
  echo "    up to date"; exit 0
fi

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
args=()
if [[ -z $from ]]; then
  # Fedora Minimal has no openssl command, and the signature is checked before Ferry's own script could install it.
  # `nightdrive update` installs it first (New packages: FERRY_PACKAGES), so this asks only on a first install.
  if ! command -v openssl >/dev/null; then
    echo "    Ferry's release is checked with openssl, which isn't installed: asking for your password to install it"
    sudo dnf install -y openssl || true   # release_fetch says it when it's still missing
  fi
  release_fetch "$tag" "$tmp" "not installed"
  # Neither runs unless both are what was pinned: the tarball too, since the script would otherwise fetch its own
  printf '%s  install.sh\n%s  ferry-linux.tar.gz\n' "$(pinned install_sha256)" "$(pinned tarball_sha256)" \
    | (cd "$tmp" && sha256sum --status -c) \
    || { echo "Ferry $tag from github.com/$repo doesn't match the sha256 in $here/release.conf: not installed" >&2; exit 1; }
  script=$tmp/install.sh; args=(--from "$tmp/ferry-linux.tar.gz")
elif [[ -f $from/ferry-linux.tar.gz ]]; then
  script=$from/install.sh; args=(--from "$from/ferry-linux.tar.gz")
else
  script=$from/install.sh; args=(--from "$from")
fi
[[ -f $script ]] || { echo "No Ferry install script in $from" >&2; exit 1; }
# The tray icon stays off on Nightdrive: an install script from before Ferry had one has no such option, and needs none
grep -q -- '--no-tray' "$script" && args+=(--no-tray)
# Nightdrive updates Ferry to the release it pinned (`nightdrive update`): Ferry from 1.0.0-beta.2 on then doesn't offer
# its own update, which would go past the pin
grep -q -- '--managed-by' "$script" && args+=(--managed-by Nightdrive)
# The plugin's old server holds Ferry's port. Ferry turns it off for good itself, but after an update its unit file is gone
# (link.sh removed the dead link), and then `systemctl disable --now` fails before it stops it.
systemctl --user stop nightdrive-ferry.service 2>/dev/null || true
# Ferry's installer asks sudo for Tailscale's operator setting when this user lacks it. `nightdrive update` sets it
# before dropping sudo, while tailscaled answers; when it still lacks it, the password prompt that follows says only
# "[sudo] password for …", so say why first (#5254). Ferry's script asks even when tailscaled isn't running, and fails.
if command -v tailscale >/dev/null && ! sudo -n true 2>/dev/null \
    && ! tailscale debug prefs 2>/dev/null | grep -qF "\"OperatorUser\": \"$USER\""; then
  echo "    Ferry's installer lets $USER publish Ferry on the tailnet (tailscale set --operator): it asks for your password for that"
fi
bash "$script" "${args[@]}"

# The hook: Ferry runs ~/.config/ferry/hook when the box changes or files were picked, and Nightdrive's is this folder's
hook=${XDG_CONFIG_HOME:-$HOME/.config}/ferry/hook
if [[ -e $hook && ! -L $hook ]]; then
  echo "$hook is your own: not replaced (Nightdrive's top bar refreshes Ferry's icon on its own, every 5 s)" >&2
else
  mkdir -p "${hook%/*}" && ln -sfn "$here/hook" "$hook"
fi
qs ipc call bar refreshModule ferry >/dev/null 2>&1 || true
