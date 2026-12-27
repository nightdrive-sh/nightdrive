#!/bin/bash
# Whether Nightdrive's packages still fit on Aurora (#6126): Aurora's Fedora Minimal is installed into a throwaway root in a container,
# from its public repository, and dnf is asked what installing Nightdrive's lists there would do. Nothing may be removed
# or replaced: Aurora's kernel, Mesa, upower and speaker protection are its own. Run by hand before a release or an
# install on a new Aurora (needs the network, Podman, an aarch64 machine, ~4 GB and ~5 minutes), not in CI.
#   aurora-packages.sh [RPMS]   RPMS: a folder with createrepo_c's metadata, for Nightdrive's packages before their COPR
#                               has them for this Fedora; without it the COPR's
#   FEDORA=45 CHANNEL=testing   which of Aurora's repositories
# Exit 0 when only additions come, 1 with what else would.
set -euo pipefail
repo=$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)
FEDORA=${FEDORA:-45}; CHANNEL=${CHANNEL:-testing}

inside() {
  # What Aurora's image installs (fedora-aurora's images/configure.py: BootCore and Common), on Fedora's Minimal
  local base=(@core @standard kernel-aurora kernel-aurora-modules-extra aura uboot-aurora aurora-vendor-firmware update-aura
    aurora-userpages aurora-release aurora-repos aurora-logos aurora-platform aurora-remix-scripts aurora-firstboot
    aurora-secboot aurora-sep aurora-wifisync aurora-sep-luks libfprint mesa-aurora-dri-drivers mesa-aurora-vulkan-drivers
    mesa-aurora-va-drivers mesa-aurora-libOpenCL linux-firmware mt7xxx-firmware realtek-firmware aurora-flatpak-gl
    aurora-firmware avd-fw libva-v4l2-request-avd libavcodec-freeworld upower alsa-ucm-conf-aurora aurora-audio
    speakerguardd-v2 aurora-speaker-upgrade openssh-server aurora-fido aurora-sep-sk bolt dnf5)
  local d=(dnf -y --installroot=/r --releasever="$FEDORA" "--setopt=tsflags=noscripts,nodocs")
  mkdir -p /r
  printf '[aurora]\nname=aurora\nbaseurl=https://aurorasilicon.org/fedora-aurora/%s/%s/aarch64\ngpgcheck=0\npriority=1\n' \
    "$FEDORA" "$CHANNEL" > /etc/yum.repos.d/aurora.repo
  # Scriptlets don't run in it, so a file that needs one may fail: what counts is that rpm knows the packages
  "${d[@]}" --setopt=reposdir=/usr/share/dnf5/repos.d,/etc/yum.repos.d install "${base[@]}" > /tmp/base.log 2>&1 || true
  rpm --root /r -q aurora-platform-core kernel-aurora speakerguardd-v2 upower || { tail -20 /tmp/base.log; return 2; }
  # From here on as on the Mac: Aurora's own repository file and its excludes, and Nightdrive's packages
  rm /etc/yum.repos.d/aurora.repo
  if [[ -d /rpms ]]; then printf '[nightdrive]\nname=nightdrive\nbaseurl=file:///rpms\ngpgcheck=0\n' > /etc/yum.repos.d/nightdrive.repo
  else dnf -q -y copr enable @nightdrive/nightdrive "fedora-$FEDORA-aarch64" >/dev/null; fi
  cp /r/etc/pki/rpm-gpg/RPM-GPG-KEY-aurora /etc/pki/rpm-gpg/
  mkdir -p /etc/dnf/libdnf5.conf.d; cp /nd/config/system/dnf-excludes.conf /etc/dnf/libdnf5.conf.d/90-nightdrive.conf
  d+=("--setopt=reposdir=/r/usr/share/dnf5/repos.d,/r/etc/yum.repos.d,/etc/yum.repos.d" --setopt=aurora.repo_gpgcheck=0)
  # The lists as install.sh reads them there: config/system/packages asks `platform`, which finds Aurora by os-release
  export NIGHTDRIVE_OS_RELEASE=/r/usr/lib/os-release
  [[ $(/nd/config/hypr/scripts/platform remix) == aurora ]] || { echo "platform doesn't find Aurora"; return 2; }
  local want
  want=$(rpm() { command rpm --root /r "$@"; }; export -f rpm
         /nd/config/system/packages /nd/packages.txt /nd/packages-hyprland.txt /nd/packages-asahi.txt
         sed -n 's/^packages=//p' /nd/plugins/*/plugin.conf | tr -d "\"'" | tr ' ' '\n' | grep . )
  # shellcheck disable=SC2086  # a list of names
  LC_ALL=C "${d[@]}" install --assumeno --skip-unavailable $want > /tmp/add.log 2>&1 || true
  sed -n '/^Transaction Summary/,$p' /tmp/add.log
  if ! grep -q '^Transaction Summary' /tmp/add.log; then tail -30 /tmp/add.log; return 1; fi
  if grep -E '^(Removing|Upgrading|Downgrading|Replacing|Reinstalling)|^ +replacing ' /tmp/add.log; then
    echo "Not only additions:"; sed -nE '/^(Removing|Upgrading|Downgrading)/,/^(Installing|$)/p' /tmp/add.log; return 1
  fi
  # …and what --remove-unused would take along
  want=$(/nd/config/system/packages /nd/packages-remove-asahi.txt)
  # shellcheck disable=SC2086
  LC_ALL=C "${d[@]}" remove --assumeno $want > /tmp/remove.log 2>&1 || true
  grep -qE '^Transaction Summary|^(Nothing to do|No packages to remove)' /tmp/remove.log ||
    { tail -20 /tmp/remove.log; echo "dnf didn't say what --remove-unused would take"; return 1; }
  if grep -iE '^ (kernel|aura|aurora|speakerguardd|mesa|upower|uboot|update-aura)[^ ]* ' /tmp/remove.log; then
    echo "--remove-unused would take these of Aurora's"; return 1
  fi
  echo "Only additions; --remove-unused leaves Aurora's own."
}

if [[ ${1:-} == --inside ]]; then inside; exit; fi
rpms=${1:+$(readlink -f "$1")}
exec podman run --rm --cpus 4 --security-opt label=disable -e FEDORA="$FEDORA" -e CHANNEL="$CHANNEL" -v "$repo:/nd:ro" \
  ${rpms:+-v "$rpms:/rpms:ro"} "registry.fedoraproject.org/fedora:$FEDORA" bash /nd/.github/ci/aurora-packages.sh --inside
