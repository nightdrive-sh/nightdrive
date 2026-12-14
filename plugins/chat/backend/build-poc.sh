#!/usr/bin/env bash
# Builds soju and Ergo (the test networks' server) from pinned tags, for ircclient_test.py and trials (#5148).
# soju publishes only source (codeberg.org/emersion/soju), so a shipped Chat would build it the same way.
# Needs Go >= 1.26 and a C compiler (soju's SQLite is cgo; its pure-Go one, -tags moderncsqlite, didn't build at 0.11).
# Usage: build-poc.sh [--soju-only] [BIN_DIR]   (default ~/.cache/nightdrive/chat/bin; testnet.py looks there and in
# $CHAT_BIN). --soju-only is Chat's installer (install.sh): Ergo is only for the tests, and a soju already built from the
# pinned commit (its stamp in BIN_DIR) isn't built again.
set -euo pipefail
soju_only=0
[[ ${1:-} == --soju-only ]] && { soju_only=1; shift; }

SOJU_TAG=v0.11.1
SOJU_COMMIT=7690ac91c9da6874796b822a47160dba3fc39dcb   # a moved tag builds nothing: the commit must match
ERGO_TAG=v2.19.1
ERGO_COMMIT=63c743a70644f0f19109508ade8580bf37f7d23d
BIN=${1:-$HOME/.cache/nightdrive/chat/bin}
STAMP=$BIN/.soju-commit

if ((soju_only)) && [[ -x $BIN/soju && -x $BIN/sojuctl && $(cat "$STAMP" 2>/dev/null) == "$SOJU_COMMIT" ]]; then
  echo "soju $SOJU_TAG is already built in $BIN"
  exit 0
fi

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export GOPATH=$work/go GOCACHE=$work/cache GOFLAGS=-modcacherw GOTOOLCHAIN=local
mkdir -p "$BIN"

git clone -q --depth 1 --branch "$SOJU_TAG" https://codeberg.org/emersion/soju.git "$work/soju"
check() { [ "$(git -C "$1" rev-parse HEAD)" = "$2" ] || { echo "$1: not the pinned commit $2" >&2; exit 1; }; }
check "$work/soju" "$SOJU_COMMIT"
(cd "$work/soju" && go build -trimpath -ldflags='-s -w' -o "$BIN/" ./cmd/soju ./cmd/sojuctl)
echo "$SOJU_COMMIT" > "$STAMP"
if ((!soju_only)); then
  git clone -q --depth 1 --branch "$ERGO_TAG" https://github.com/ergochat/ergo.git "$work/ergo"
  check "$work/ergo" "$ERGO_COMMIT"
  (cd "$work/ergo" && CGO_ENABLED=0 go build -trimpath -ldflags='-s -w' -o "$BIN/ergo" .)
fi
ls -l "$BIN"
