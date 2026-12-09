#!/bin/bash
# Installs Accurate Dictation (README.md): checks for a Vulkan GPU, builds whisper.cpp's server with Vulkan
# (build-whisper.sh), downloads the models Voxtype doesn't have yet (models.sh), makes the server's Python venv
# (onnx-asr), and enables the two units. Then restarts the dictation daemon so Voxtype sends its dictations to the
# server. Safe to run again: each step skips what is already there.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
VOXTYPE="$HOME/.local/bin/voxtype-onnx"
VENV="$HOME/.local/share/nightdrive/dictation/venv"
# The server's Python packages, pinned: the versions #3817 was measured with
PIP_PACKAGES=(onnx-asr==0.12.0 onnxruntime==1.32.0 numpy==2.5.5)
PACKAGES=(cmake gcc-c++ git vulkan-headers vulkan-loader-devel spirv-headers-devel glslc vulkan-tools)

[[ -x $VOXTYPE ]] || { echo "Voxtype isn't installed: docs/dictation.md has how. Dictation comes first." >&2; exit 1; }

echo "==> Packages for building whisper.cpp"
rpm -q "${PACKAGES[@]}" >/dev/null 2>&1 || sudo dnf install -y "${PACKAGES[@]}"

# A real GPU, not llvmpipe (Mesa's software Vulkan, which every machine has): Whisper on the CPU takes ~24 s a
# dictation, so without one this plugin would make dictation slower, not better.
if ! vulkaninfo --summary 2>/dev/null | grep -q -E 'deviceType += PHYSICAL_DEVICE_TYPE_(INTEGRATED|DISCRETE)_GPU'; then
  echo "No Vulkan GPU found (vulkaninfo --summary): Accurate Dictation needs one. Dictation stays as it is." >&2
  exit 1
fi

echo "==> whisper.cpp with Vulkan"
"$here/build-whisper.sh"

echo "==> Models"
"$here/models.sh"

echo "==> Python venv for the server"
# Made again unless its pip runs: one cut off has python only, and after a Fedora upgrade's new Python the old venv
# still has bin/pip, but its module is under the old Python's lib/ (#4810)
"$VENV/bin/python" -I -c 'import pip' >/dev/null 2>&1 || python3 -m venv --clear "$VENV"
"$VENV/bin/pip" install -q --disable-pip-version-check "${PIP_PACKAGES[@]}"

echo "==> Services"
# By their path in the folder: systemctl disable removes a linked unit's link, and the path links it again. Whisper's
# unit first: the server's Wants= starts it, and only finds it linked.
[[ -e $HOME/.config/systemd/user/nightdrive-whisper-server.service ]] \
  || systemctl --user link "$here/systemd/nightdrive-whisper-server.service" >/dev/null
systemctl --user enable --now "$here/systemd/nightdrive-accurate-dictation.service"

# The daemon reads its config at start: restarted, it sends dictations to the server (dictate daemon checks the plugin)
if pgrep -u "$USER" -f '[v]oxtype-onnx .*daemon' >/dev/null; then
  echo "==> Restarting dictation"
  "$HOME/.config/hypr/scripts/dictate" restart
fi
"$here/bin/accurate-dictation" status
