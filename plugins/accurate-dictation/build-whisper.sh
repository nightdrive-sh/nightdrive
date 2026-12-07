#!/bin/bash
# build-whisper.sh: builds whisper.cpp's whisper-server with Vulkan (the GPU) for Accurate Dictation (README.md), into
# ~/.local/share/nightdrive/whisper.cpp, a lasting place: a scratchpad or /tmp is cleared on reboot. Fedora's own
# whisper-cpp package has neither Vulkan nor the server. The source is the pinned tag, checked against its commit, so a
# moved tag never builds. Running it again does nothing while that build is there; --force builds again.
# Needs: cmake gcc-c++ git vulkan-headers vulkan-loader-devel spirv-headers-devel glslc (install.sh installs them).
set -euo pipefail
TAG=v1.9.6
COMMIT=96ec4d9823e9d0211944172da35f9f29134af990
URL=https://github.com/ggml-org/whisper.cpp
dir=${WHISPER_DIR:-$HOME/.local/share/nightdrive/whisper.cpp}
bin=$dir/build/bin/whisper-server

if [[ ${1:-} != --force && -x $bin && $(cat "$dir/.nightdrive-built" 2>/dev/null) == "$COMMIT" ]]; then
  echo "whisper-server $TAG is built: $bin"; exit 0
fi

mkdir -p "$(dirname "$dir")"
if [[ ! -d $dir/.git ]]; then
  rm -rf "$dir"
  git clone --quiet --depth 1 --branch "$TAG" "$URL" "$dir"
else
  git -C "$dir" fetch --quiet --depth 1 origin "refs/tags/$TAG:refs/tags/$TAG"
  git -C "$dir" checkout --quiet --force "$TAG"
fi
have=$(git -C "$dir" rev-parse HEAD)
[[ $have == "$COMMIT" ]] || { echo "whisper.cpp $TAG is $have, not the pinned $COMMIT: not building" >&2; exit 1; }

# Only the server (and the CLI, handy for tests); Release, Vulkan on, nothing else of ggml's optional backends.
# GGML_NATIVE stays on: the build is for this machine.
cmake -S "$dir" -B "$dir/build" -DCMAKE_BUILD_TYPE=Release -DGGML_VULKAN=ON \
  -DWHISPER_BUILD_TESTS=OFF -DWHISPER_BUILD_EXAMPLES=ON -DWHISPER_SDL2=OFF >/dev/null
cmake --build "$dir/build" --config Release -j "$(nproc)" --target whisper-server whisper-cli >/dev/null
echo "$COMMIT" >"$dir/.nightdrive-built"
echo "whisper-server $TAG built: $bin"
