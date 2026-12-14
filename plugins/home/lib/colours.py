"""The colours a group's icon can have (#5127): the kit's palette, as Tasks' projects have. home.json keeps the name, not
the value, so a group follows the palette if it changes; a name this Home doesn't know (a newer one's) shows as none and
stays where it is until another is chosen."""
import json
import os

with open(os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../../config/quickshell/kit/palette.json"), encoding="utf-8") as f:
    PALETTE = json.load(f)        # [{name, color: "#rrggbb"}]
NAMES = [c["name"] for c in PALETTE]
