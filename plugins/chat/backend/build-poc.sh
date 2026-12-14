#!/usr/bin/env bash
# Builds soju and Ergo (the test networks' server) from pinned tags, for ircclient_test.py and trials (#5148).
# soju publishes only source (codeberg.org/emersion/soju), so a shipped Chat would build it the same way.
# Needs Go >= 1.26 and a C compiler (soju's SQLite is cgo; its pure-Go one, -tags moderncsqlite, didn't build at 0.11).
# Usage: build-poc.sh [BIN_DIR]   (default ~/.cache/nightdrive/chat/bin; testnet.py looks there and in $CHAT_BIN)
set -euo pipefail

SOJU_TAG=v0.11.1
SOJU_COMMIT=7690ac91c9da6874796b822a47160dba3fc39dcb   # a moved tag builds nothing: the commit must match
ERGO_TAG=v2.19.1
ERGO_COMMIT=63c743a70644f0f19109508ade8580bf37f7d23d
BIN=${1:-$HOME/.cache/nightdrive/chat/bin}

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export GOPATH=$work/go GOCACHE=$work/cache GOFLAGS=-modcacherw GOTOOLCHAIN=local
mkdir -p "$BIN"

git clone -q --depth 1 --branch "$SOJU_TAG" https://codeberg.org/emersion/soju.git "$work/soju"
git clone -q --depth 1 --branch "$ERGO_TAG" https://github.com/ergochat/ergo.git "$work/ergo"
check() { [ "$(git -C "$1" rev-parse HEAD)" = "$2" ] || { echo "$1: not the pinned commit $2" >&2; exit 1; }; }
check "$work/soju" "$SOJU_COMMIT"
check "$work/ergo" "$ERGO_COMMIT"
(cd "$work/soju" && go build -trimpath -ldflags='-s -w' -o "$BIN/" ./cmd/soju ./cmd/sojuctl)
(cd "$work/ergo" && CGO_ENABLED=0 go build -trimpath -ldflags='-s -w' -o "$BIN/ergo" .)
ls -l "$BIN"
