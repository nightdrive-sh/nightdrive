#!/usr/bin/env bash
# docs/screenshots/compose-set.sh OUT.jpg COLUMNS SHOT.png... — app windows (testwin's shots, all one size) as one
# picture for the README and the website (#5124): in a grid of COLUMNS, each with the desktop's round corners and a thin
# border, on the Nightdrive wallpaper darkened, 2400 pixels wide as the release pictures. Needs ImageMagick 7.
set -euo pipefail
[ $# -ge 3 ] || { echo "usage: compose-set.sh OUT.jpg COLUMNS SHOT.png..." >&2; exit 2; }
OUT=$1 COLS=$2
shift 2
HERE=$(cd "$(dirname "$0")" && pwd)
BG=${BG:-$HERE/../../wallpapers/nightdrive.jpg}
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

WIDTH=2400
PAD=70              # around the windows and between them
RADIUS=18           # the windows' corners, at the picture's scale
BORDER='#6b5a8a'    # an inactive window's border in the desk's look, a little lighter so it reads on the dark

n=$# rows=$(( ($# + COLS - 1) / COLS ))
ww=$(( (WIDTH - PAD * (COLS + 1)) / COLS ))
i=0
for shot in "$@"; do
  magick "$shot" -resize "${ww}x" "$TMP/w.png"
  read -r w h < <(magick identify -format '%w %h\n' "$TMP/w.png")
  magick "$TMP/w.png" \( +clone -alpha extract -fill black -colorize 100 -fill white \
    -draw "roundrectangle 0,0 $((w - 1)),$((h - 1)) $RADIUS,$RADIUS" \) -alpha off -compose CopyOpacity -composite \
    \( -size "${w}x${h}" xc:none -fill none -stroke "$BORDER" -strokewidth 2 \
       -draw "roundrectangle 1,1 $((w - 2)),$((h - 2)) $RADIUS,$RADIUS" \) -compose over -composite \
    \( +clone -background black -shadow 55x20+0+12 \) +swap -background none -layers merge +repage "$TMP/win-$i.png"
  i=$((i + 1))
done
read -r _ wh < <(magick identify -format '%w %h\n' "$TMP/w.png")
H=$(( PAD + rows * (wh + PAD) ))
magick "$BG" -resize "${WIDTH}x${H}^" -gravity center -extent "${WIDTH}x${H}" -brightness-contrast -30x0 "$TMP/out.png"
for ((j = 0; j < n; j++)); do
  x=$(( PAD + (j % COLS) * (ww + PAD) )) y=$(( PAD + (j / COLS) * (wh + PAD) ))
  # -shadow grows each window by its blur on each side (2 sigma, 40 px)
  magick "$TMP/out.png" "$TMP/win-$j.png" -gravity northwest -geometry "+$((x - 40))+$((y - 40))" \
    -compose over -composite "$TMP/out.png"
done
magick "$TMP/out.png" -quality 88 "$OUT"
echo "$OUT"
