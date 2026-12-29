#!/bin/bash
# images.sh DIR WIDTH HEIGHT SCALE: draws the boot splash into DIR for a screen of WIDTH×HEIGHT device pixels at SCALE
# (screen.sh's line): the login screen's background, a spinner, and the login screen's logo and password prompt
# (greeter/LoginView.qml, NightdriveLogo.qml), which the disk's password is asked with. nightdrive.script puts them on
# the screen. All text is a picture: the initramfs has only the default font, and nothing to shape text with.
# Drawn at device pixels (Plymouth's DeviceScale=1), as Plymouth would blur them scaling them up itself.
# splash_test.py holds the values below to the login screen's.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
usage='usage: images.sh DIR WIDTH HEIGHT SCALE'
out=${1:?$usage}; SCREEN_W=${2:?$usage}; SCREEN_H=${3:?$usage}; SCALE=${4:?$usage}
mkdir -p "$out"

BG=$here/../greeter/background.jpg
FONTS=${SPLASH_FONTS:-/usr/share/fonts/jetbrains-mono-fonts}
BOLD=$FONTS/JetBrainsMono-Bold.otf; REGULAR=$FONTS/JetBrainsMono-Regular.otf
# LoginView.qml's colours; the ring is its dim at 40 %
TEXT='#c0caf5'; ACCENT='#e0bff2'; VIOLET='#c071eb'; DANGER='#f7768e'; WHITE='#ffffff'; DIM='#565f89'; RING='#565f8966'
# In logical px. The line heights and baselines are Qt's for the font (ascent 1.02 em, descent 0.3 em, each rounded up)
PROMPT_PX=20; PROMPT_LINE=27; PROMPT_BASE=21
NAME=Nightdrive
LOGO_PX=44; LOGO_LINE=59; LOGO_BASE=45
GLOW=48                                          # room around the logo for its glow (blurMax)
SPINNER_PX=36; SPINNER_STROKE=2.5

for f in "$BG" "$BOLD" "$REGULAR"; do
  [[ -r $f ]] || { echo "images.sh: $f is missing" >&2; exit 1; }
done

calc() { awk -v s="$SCALE" "BEGIN { printf \"%.4f\", $1 }"; }           # an expression; s is the scale
px() { awk -v s="$SCALE" "BEGIN { printf \"%d\", ($1) * s + 0.5 }"; }     # logical → whole device pixels

# Background: the login screen's, cropped to fill the screen (PreserveAspectCrop)
magick "$BG" -resize "${SCREEN_W}x${SCREEN_H}^" -gravity center -extent "${SCREEN_W}x${SCREEN_H}" -depth 8 "$out/background.png"

# line FILE FONT COLOUR TEXT: a line of text as wide as its cells, as the prompt's lines are
line() {
  magick -size "$(px "${#4} * 0.6 * $PROMPT_PX")x$(px $PROMPT_LINE)" xc:none -font "$2" -pointsize "$(calc "$PROMPT_PX * s")" \
    -fill "$3" -annotate "+0+$(px $PROMPT_BASE)" "$4" -depth 8 "$out/$1.png"
}
line prompt "$BOLD" "$ACCENT" 'DISK PASSWORD?'
line prompt-pin "$BOLD" "$ACCENT" 'DISK PIN?'
line error "$REGULAR" "$DANGER" '?WRONG PASSWORD ERROR'
line error-pin "$REGULAR" "$DANGER" '?WRONG PIN ERROR'
line capslock "$REGULAR" "$TEXT" 'CAPS LOCK ON'
line star "$BOLD" "$TEXT" '*'
magick -size "$(px "0.6 * $PROMPT_PX")x$(px $PROMPT_LINE)" "xc:$VIOLET" -depth 8 "$out/cursor.png"
magick -size 1x1 "xc:$ACCENT" -depth 8 "$out/bar.png"            # an update's progress, stretched by the script
magick -size 1x1 "xc:$DIM" -depth 8 "$out/bar-back.png"

# glow FILE STRENGTH RADIUS: a soft violet light behind the picture on stdin (NightdriveLogo.qml's Glow). MultiEffect's
# blur of blurMax px looks like a Gaussian of about a quarter of it.
glow() {
  magick miff:- \( +clone -alpha extract -blur "0x$(calc "$3 * s / 4")" -evaluate multiply "$2" \
    -background "$VIOLET" -alpha shape \) +swap -background none -compose over -flatten -depth 8 "$out/$1.png"
}

# The logo as it types itself in, a picture for each letter, all of the same size: the gradient runs over the whole name.
# Letter by letter at its exact place, as the pitch isn't whole pixels.
pitch="(0.6 - 0.04) * $LOGO_PX"
name_w="${#NAME} * $pitch"
canvas=$(px "$name_w + 2 * $GLOW")x$(px "$LOGO_LINE + 2 * $GLOW")
magick -size "$(px $LOGO_LINE)x$(px "0.4 * $name_w")" "gradient:$ACCENT-$WHITE" -rotate 90 "$out/left.png"
magick -size "$(px $LOGO_LINE)x$(( $(px "$name_w") - $(px "0.4 * $name_w") ))" "gradient:$VIOLET-$ACCENT" -rotate 90 "$out/right.png"
letters=()
for (( n = 1; n <= ${#NAME}; n++ )); do
  letters+=(-annotate "+$(calc "($GLOW + ($n - 1) * $pitch) * s")+$(px "$GLOW + $LOGO_BASE")" "${NAME:n-1:1}")
  magick -size "$canvas" xc:none \( "$out/left.png" "$out/right.png" +append \) -geometry "+$(px $GLOW)+$(px $GLOW)" -composite \
    \( -size "$canvas" xc:none -font "$BOLD" -pointsize "$(calc "$LOGO_PX * s")" -fill white "${letters[@]}" \) \
    -compose DstIn -composite miff:- | glow "$(printf 'logo-%02d' "$n")" 0.55 48
done
rm "$out/left.png" "$out/right.png"

# Its cursor, and the flash once the name is typed: white, then back to violet (OutQuad) in steps of 40 ms
block=$(px "0.55 * $LOGO_PX")x$(px $LOGO_PX)
for (( i = 0; i <= 6; i++ )); do
  mix=$(awk -v i="$i" 'BEGIN { t = 1 - i / 6; printf "%.1f", 100 * t * t }')      # how much white is left
  magick -size "$block" "xc:$VIOLET" \( -size "$block" "xc:$WHITE" \) -define compose:args="$mix" -compose blend -composite \
    -bordercolor none -compose copy -border "$(px $GLOW)" miff:- | glow "logo-cursor-$i" 0.7 32
done

d=$(px $SPINNER_PX); sw=$(px $SPINNER_STROKE); r=$(( (d - sw) / 2 - 1 )); c=$(( d / 2 ))
magick -size ${d}x${d} xc:none -fill none -strokewidth "$sw" -stroke "$RING" -draw "circle $c,$c $c,$((c - r))" \
  -stroke "$ACCENT" -draw "path 'M $c,$((c - r)) A $r,$r 0 0 1 $((c + r)),$c'" "$out/frame.png"
for i in $(seq 0 29); do
  magick "$out/frame.png" -distort SRT $(( i * 12 )) -depth 8 "$out/spinner-$i.png"
done
rm "$out/frame.png"
