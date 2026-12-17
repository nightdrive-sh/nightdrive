import QtQuick
import qs.kit
import "Blocks.js" as Blocks

// Blinds, a garage door, a gate: open, stop, close. Closing and stopping are done at once, opening asks (lib/guard.py).
// ⏎ stops one that moves, opens a closed one and closes the rest; ← closes, → opens.
ThingBlock {
    id: root
    value: usable ? Blocks.coverWord(thing) : ""
    lit: usable && thing.state !== "closed"
    warm: false
    function step(d) { store.things.act(entity, d > 0 ? "open" : "close") }
    function order(action) { clicked(); store.things.act(entity, action) }

    AppIconButton { c: root.c; glyph: "chevron-up"; glyphSize: 16; tip: "Open"; keys: "→"; tipAlign: "right"; onClicked: root.order("open") }
    AppIconButton { c: root.c; glyph: "square"; glyphSize: 11; tip: "Stop"; tipAlign: "right"; onClicked: root.order("stop") }
    AppIconButton { c: root.c; glyph: "chevron-down"; glyphSize: 16; tip: "Close"; keys: "←"; tipAlign: "right"; onClicked: root.order("close") }
}
