import QtQuick
import "Blocks.js" as Blocks

// What a sensor says, and its last 24 hours as a small curve when the block has `graph`
ThingBlock {
    id: root
    readonly property var curve: block.graph && store.things.curves[entity] || null
    value: usable ? Blocks.reading(thing) : ""
    lit: usable                          // a reading is what the block is for: never faint
    warm: false
    pressable: false
    function activate() {}

    Curve {
        visible: root.curve !== null
        c: root.c
        points: root.curve || []
        width: root.card ? root.controlsWidth : Math.max(60, Math.min(180, root.width * 0.28))
        height: 28
    }
}
