#!/bin/bash
# screen.sh: "WIDTH HEIGHT SCALE" of the screen the boot splash is drawn for (images.sh), in device pixels. The laptop's
# own when there is one, also with the lid closed over an external screen: a splash made for that one would be tiny the
# next time the lid is open. Its size is the mode Plymouth starts it in (the kernel's first), its scale the desktop's,
# so that the disk's password is asked as large as the login screen asks one. Without a desktop (install.sh from a text
# console) the scale is Hyprland's own guess from the screen's density.
set -euo pipefail
DRM=${SPLASH_DRM:-/sys/class/drm}
RETINA_W=2304               # a laptop's own screen that doesn't tell its size (Apple's have no EDID): 2x from this width

own=""; first=""
for c in "$DRM"/card*-*; do
  # Its modes are read, as sysfs gives an empty file a size too
  [[ $(cat "$c/status" 2>/dev/null) == connected && $(head -1 "$c/modes" 2>/dev/null) =~ ^[0-9]+x[0-9]+ ]] || continue
  case ${c##*/} in *-eDP-*|*-LVDS-*|*-DSI-*) own=${own:-$c} ;; esac
  first=${first:-$c}
done
monitors=$(timeout 5 hyprctl monitors all -j 2>/dev/null) && jq -e 'type == "array"' <<<"$monitors" >/dev/null 2>&1 || monitors='[]'

at=${own:-}
if [[ -z $at ]]; then
  name=$(jq -r '[.[] | select(.disabled != true)] | (map(select(.focused)) + .)[0].name // ""' <<<"$monitors")
  for c in "$DRM"/card*-"$name"; do [[ -n $name && $(head -1 "$c/modes" 2>/dev/null) =~ ^[0-9]+x[0-9]+ ]] && at=$c; done
  at=${at:-$first}
fi
[[ -n $at ]] || { echo "1920 1080 1"; exit 0; }

mode=$(head -1 "$at/modes"); mode=${mode%%[!0-9x]*}
w=${mode%x*}; h=${mode#*x}
connector=${at##*/}; connector=${connector#card*-}
# The desktop may run it in another mode: its scale for the pixels of this one
scale=$(jq -r --arg n "$connector" --argjson w "$w" \
  'first(.[] | select(.name == $n and .scale > 0 and .width > 0)) | .scale * $w / .width * 100 | round / 100' <<<"$monitors")
if [[ -z $scale ]]; then
  cm=$(od -An -tu1 -j21 -N1 "$at/edid" 2>/dev/null | tr -d ' ') || cm=""
  scale=1
  if (( ${cm:-0} > 0 )); then
    dpi=$(( w * 254 / (cm * 100) ))
    if (( dpi > 200 )); then scale=2; elif (( dpi > 140 )); then scale=1.5; fi
  elif [[ $at == "$own" ]] && (( w >= RETINA_W )); then
    scale=2
  fi
fi
echo "$w $h $scale"
