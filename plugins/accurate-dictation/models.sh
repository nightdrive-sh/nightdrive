#!/bin/bash
# Downloads the models Accurate Dictation needs and Voxtype doesn't have yet, about 4 GB with Voxtype's own downloader
# (install.sh runs this). A download that breaks off is tried again a few times. Voxtype keeps what it got (a hidden
# .part file) and goes on from there, also when this is run again later.
set -euo pipefail
VOXTYPE="$HOME/.local/bin/voxtype-onnx"
MODELS="$HOME/.local/share/voxtype/models"
# Seconds before each new try: Voxtype itself gives up after 30 s without data, and has no retry for a model's files
PAUSES=(5 15 30)

# setup --download writes the model it fetched into the config it is given: a throwaway one, not config.toml (the
# repo's, through link.sh)
cfg=$(mktemp --suffix=.toml)
trap 'rm -f "$cfg"' EXIT
trap 'exit 130' INT # Ctrl+C ends this, not only the try that is going on
printf 'engine = "parakeet"\n' >"$cfg"

# whole FILE…: every file of a model is there. Voxtype gives a file its name only once it is whole.
whole() {
  local f
  for f; do [[ -s $MODELS/$f ]] || return 1; done
}

# One try. Voxtype takes a Parakeet model for ready without its config.json or encoder-model.onnx and downloads nothing;
# without vocab.txt (94 KB) it checks every file and fetches what is missing. So that one is put aside for the try, and
# back if the try didn't get as far as fetching it: dictation may be using the model.
try() {
  local model=$1 vocab=$MODELS/$1/vocab.txt
  [[ ! -f $vocab ]] || mv -f "$vocab" "$vocab.aside"
  "$VOXTYPE" -c "$cfg" setup --download --model "$model" --no-post-install || true
  if [[ -f $vocab ]]; then rm -f "$vocab.aside"
  elif [[ -f $vocab.aside ]]; then mv "$vocab.aside" "$vocab"; fi
}

# fetch MODEL FILE…: its files decide whether it worked, not Voxtype's exit code (above)
fetch() {
  local model=$1 pause
  shift
  whole "$@" && return
  try "$model"
  for pause in "${PAUSES[@]}"; do
    whole "$@" && return
    echo "==> The download of $model broke off: going on with it in $pause s"
    sleep "$pause"
    try "$model"
  done
  whole "$@" && return
  echo "The download of $model didn't finish. Install Accurate Dictation again later: it goes on from where it stopped." >&2
  exit 1
}

P=parakeet-tdt-0.6b-v3
fetch $P $P/{encoder-model.onnx,encoder-model.onnx.data,decoder_joint-model.onnx,vocab.txt,config.json}
fetch large-v3-turbo ggml-large-v3-turbo.bin
# The fallback (whisper-cli, when the server is down) is the int8 model the daemon has always used
fetch $P-int8 $P-int8/{encoder-model.int8.onnx,decoder_joint-model.int8.onnx,vocab.txt,config.json}
