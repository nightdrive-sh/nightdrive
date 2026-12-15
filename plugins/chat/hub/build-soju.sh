#!/usr/bin/env bash
# Builds soju for the Hub's machine (#5164), on this computer, for its architecture: pure Go (SQLite in Go,
# -tags moderncsqlite, which builds at 0.11.1), so the Hub needs neither Go nor a C compiler, and an x86_64 Hub gets
# its soju from an arm64 computer. Unmodified, from the pinned tag; its licence and where its source is go beside it
# (AGPL-3.0: soju is a program of its own that Chat speaks IRC to, #5148 § 7).
# Usage: build-soju.sh GOARCH OUT_DIR    (GOARCH: amd64, arm64; OUT_DIR gets soju, sojuctl, LICENSE, SOURCE)
# Needs Go >= 1.26 and git. A folder built from the same commit already is left as it is.
set -euo pipefail

# One pin for both builds, build-poc.sh's: one raised there for a fix can't be missed here (#5167). A moved tag builds nothing
POC=$(dirname "$(readlink -f "$0")")/../backend/build-poc.sh
SOJU_TAG=$(sed -n 's/^SOJU_TAG=\(v[0-9.]*\)$/\1/p' "$POC")
SOJU_COMMIT=$(sed -n 's/^SOJU_COMMIT=\([0-9a-f]\{40\}\).*/\1/p' "$POC")
[[ -n $SOJU_TAG && -n $SOJU_COMMIT ]] || { echo "soju's pin not found in $POC" >&2; exit 1; }
SOJU_REPO=https://codeberg.org/emersion/soju
ARCH=${1:?GOARCH: amd64 or arm64}
OUT=${2:?the folder to put it in}

if [[ -f $OUT/SOURCE ]] && grep -q "$SOJU_COMMIT" "$OUT/SOURCE" && [[ -x $OUT/soju && -x $OUT/sojuctl ]]; then
    exit 0
fi
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export GOPATH=$work/go GOCACHE=$work/cache GOFLAGS=-modcacherw GOTOOLCHAIN=local
git -c advice.detachedHead=false clone -q --depth 1 --branch "$SOJU_TAG" "$SOJU_REPO.git" "$work/soju"
[[ $(git -C "$work/soju" rev-parse HEAD) == "$SOJU_COMMIT" ]] || { echo "soju: not the pinned commit $SOJU_COMMIT" >&2; exit 1; }
mkdir -p "$OUT.new"
(cd "$work/soju" && CGO_ENABLED=0 GOOS=linux GOARCH=$ARCH go build -tags moderncsqlite -trimpath -ldflags='-s -w' \
    -o "$OUT.new/" ./cmd/soju ./cmd/sojuctl)
cp "$work/soju/LICENSE" "$OUT.new/LICENSE"
cat > "$OUT.new/SOURCE" <<EOF
soju $SOJU_TAG (commit $SOJU_COMMIT), unmodified, built for linux/$ARCH without cgo (-tags moderncsqlite).
Source: $SOJU_REPO/src/tag/$SOJU_TAG
Licence: GNU Affero General Public License v3.0 (LICENSE beside this file).
Nightdrive runs it as a program of its own and speaks IRC to it; Nightdrive's own code is under its own licence.
EOF
rm -rf "$OUT"
mv "$OUT.new" "$OUT"
