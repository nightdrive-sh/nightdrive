import QtQuick
import "Blocks.js" as Blocks

// A number Home Assistant lets you set, in its own limits and steps. It is sent where the drag ends, not along the way:
// what a number does (a charge limit, a volume) may be slow or loud.
ThingBlock {
    id: root
    property real shown: -1              // where a drag is, 0–100; -1: none
    readonly property real now: !usable ? 0 : shown >= 0 ? at(shown) : thing.value === null ? thing.min : thing.value
    function at(pct) { return Blocks.snap(thing, thing.min + (thing.max - thing.min) * pct / 100) }
    stretch: usable
    lit: usable
    warm: false
    value: !usable ? "" : thing.value === null && shown < 0 ? Blocks.word(thing.state) : Blocks.withUnit(now, thing.unit)
    pressable: false
    function activate() {}
    function step(d, toEnd) {
        if (usable) set(toEnd ? (d > 0 ? thing.max : thing.min) : Blocks.snap(thing, now + d * Blocks.keyStep(thing)))
    }
    function set(v) { if (v !== thing.value) store.things.act(entity, "set", v) }

    Brightness {
        c: root.c; track: root.track
        width: Math.min(root.card || root.block.look === "slider" ? Infinity : 360, root.controlsWidth)     // a long slider: across the row (#5099)
        tint: root.c.primary
        whole: false; live: false; wheelStep: 0
        value: root.usable && root.thing.max > root.thing.min ? Math.max(0, Math.min(1, ((root.thing.value === null ? root.thing.min : root.thing.value) - root.thing.min) / (root.thing.max - root.thing.min))) : 0
        onDragged: p => root.shown = p
        onChosen: p => { root.clicked(); root.set(root.at(p)) }
    }
}
