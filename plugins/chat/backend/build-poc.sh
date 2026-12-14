#!/usr/bin/env bash
# Builds soju and Ergo (the test networks' server) from pinned tags, for ircclient_test.py and trials (#5148).
# soju publishes only source (codeberg.org/emersion/soju), so a shipped Chat would build it the same way.
# Needs Go >= 1.26 and a C compiler (soju's SQLite is cgo; its pure-Go one, -tags moderncsqlite, didn't build at 0.11).
# Usage: build-poc.sh [BIN_DIR]   (default ~/.cache/nightdrive/chat/bin; testnet.py looks there and in $CHAT_BIN)
set -euo pipefail

SOJU_TAG=v0.11.1
ERGO_TAG=v2.19.1
BIN=${1:-$HOME/.cache/nightdrive/chat/bin}

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export GOPATH=$work/go GOCACHE=$work/cache GOFLAGS=-modcacherw GOTOOLCHAIN=local
mkdir -p "$BIN"

git clone -q --depth 1 --branch "$SOJU_TAG" https://codeberg.org/emersion/soju.git "$work/soju"
git clone -q --depth 1 --branch "$ERGO_TAG" https://github.com/ergochat/ergo.git "$work/ergo"
(cd "$work/soju" && go build -trimpath -ldflags='-s -w' -o "$BIN/" ./cmd/soju ./cmd/sojuctl)
(cd "$work/ergo" && CGO_ENABLED=0 go build -trimpath -ldflags='-s -w' -o "$BIN/ergo" .)
ls -l "$BIN"
