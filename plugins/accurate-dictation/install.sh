#!/bin/bash
# Installs Accurate Dictation (README.md): checks for a Vulkan GPU, builds whisper.cpp's server with Vulkan
# (build-whisper.sh), downloads the two models Voxtype doesn't have yet, makes the server's Python venv (onnx-asr), and
# enables the two units. Then restarts the dictation daemon so Voxtype sends its dictations to the server. Safe to run
# again: each step skips what is already there.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
VOXTYPE="$HOME/.local/bin/voxtype-onnx"
MODELS="$HOME/.local/share/voxtype/models"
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
# setup --download writes the model it fetched into the config it is given: a throwaway one, not config.toml (the
# repo's, through link.sh)
cfg=$(mktemp --suffix=.toml)
trap 'rm -f "$cfg"' EXIT
printf 'engine = "parakeet"\n' >"$cfg"
[[ -f $MODELS/parakeet-tdt-0.6b-v3/encoder-model.onnx.data ]] \
  || "$VOXTYPE" -c "$cfg" setup --download --model parakeet-tdt-0.6b-v3 --no-post-install
[[ -f $MODELS/ggml-large-v3-turbo.bin ]] \
  || "$VOXTYPE" -c "$cfg" setup --download --model large-v3-turbo --no-post-install
# The fallback (whisper-cli, when the server is down) is the int8 model the daemon has always used
[[ -d $MODELS/parakeet-tdt-0.6b-v3-int8 ]] \
  || "$VOXTYPE" -c "$cfg" setup --download --model parakeet-tdt-0.6b-v3-int8 --no-post-install

echo "==> Python venv for the server"
# pip comes last into a venv: one cut off before it has python only, and is made again
[[ -x $VENV/bin/pip ]] || python3 -m venv --clear "$VENV"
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
