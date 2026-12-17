#!/bin/bash
# Downloads the models Accurate Dictation needs and Voxtype doesn't have yet, about 4 GB with Voxtype's own downloader
# (install.sh runs this). A download that breaks off is tried again a few times. Voxtype keeps what it got (a hidden
# .part file) and goes on from there, also when this is run again later.
set -euo pipefail
VOXTYPE="$HOME/.local/bin/voxtype-onnx"
MODELS="$HOME/.local/share/voxtype/models"
# Each file's sha256, as Hugging Face gives them at resolve/main (#4810, #4847): Whisper's from ggerganov/whisper.cpp,
# Parakeet's from istupakov/parakeet-tdt-0.6b-v3-onnx, where Voxtype fetches them (its LFS entries; config.json and
# vocab.txt, kept in git there, hashed from the download). A changed or damaged file would otherwise run at every
# dictation. The tests give one of their own for every file.
TEST_SHA256=${NIGHTDRIVE_TEST_MODEL_SHA256:-}
P=parakeet-tdt-0.6b-v3
PARAKEET=(
  encoder-model.onnx=98a74b21b4cc0017c1e7030319a4a96f4a9506e50f0708f3a516d02a77c96bb1
  encoder-model.onnx.data=9a22d372c51455c34f13405da2520baefb7125bd16981397561423ed32d24f36
  decoder_joint-model.onnx=e978ddf6688527182c10fde2eb4b83068421648985ef23f7a86be732be8706c1
  vocab.txt=d58544679ea4bc6ac563d1f545eb7d474bd6cfa467f0a6e2c1dc1c7d37e3c35d
  config.json=666903c76b9798caf2c210afd4f6cd60b08a8dbf9800ec8d7a3bc0d2148ac466
)
PARAKEET_INT8=(
  encoder-model.int8.onnx=6139d2fa7e1b086097b277c7149725edbab89cc7c7ae64b23c741be4055aff09
  decoder_joint-model.int8.onnx=eea7483ee3d1a30375daedc8ed83e3960c91b098812127a0d99d1c8977667a70
  vocab.txt=d58544679ea4bc6ac563d1f545eb7d474bd6cfa467f0a6e2c1dc1c7d37e3c35d
  config.json=666903c76b9798caf2c210afd4f6cd60b08a8dbf9800ec8d7a3bc0d2148ac466
)
WHISPER=(ggml-large-v3-turbo.bin=1fc70f774d38eb169993ac391eea357ef47c88757ef72ee5943879b7e8e2bc69)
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

# get MODEL DIR KEEP FILE=SHA256…: fetches the model, then checks every file against its sum, and stops when one
# differs: dictation must not run on it. Whisper's (KEEP no) is the plugin's own and is removed, so the next install
# fetches it again. Parakeet's are Voxtype's, plain dictation's own models too: left as they are, with the way out.
get() {
  local model=$1 dir=$2 keep=$3 pair f names=() bad=()
  shift 3
  for pair; do names+=("$dir${pair%%=*}"); done
  fetch "$model" "${names[@]}"
  for pair; do
    f=${pair%%=*}
    [[ $(sha256sum <"$MODELS/$dir$f") == "${TEST_SHA256:-${pair#*=}}  -" ]] && continue
    [[ $keep == yes ]] || rm -f "$MODELS/$dir$f"
    bad+=("$MODELS/$dir$f")
  done
  ((${#bad[@]} == 0)) && return
  if [[ $keep == yes ]]; then
    echo "Not the files Accurate Dictation was tested with (their checksum differs): ${bad[*]}. Left as they are, as" \
      "plain dictation uses them. Damaged? Remove them and install Accurate Dictation again to fetch them anew." >&2
  else
    echo "Not the file expected (its checksum differs), removed: ${bad[*]}. Install Accurate Dictation again." >&2
  fi
  exit 1
}

get $P $P/ yes "${PARAKEET[@]}"
get large-v3-turbo "" no "${WHISPER[@]}"
# The fallback (whisper-cli, when the server is down) is the int8 model the daemon has always used
get $P-int8 $P-int8/ yes "${PARAKEET_INT8[@]}"
