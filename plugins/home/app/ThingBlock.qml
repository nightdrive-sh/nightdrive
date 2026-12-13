import QtQuick
import "Blocks.js" as Blocks

// A block of one thing that isn't a light: its state from the watch, its name, what it says while Home Assistant
// doesn't reach it, and what a press does (Blocks.press). Each kind (SwitchBlock, LockBlock, …) adds its controls.
BlockFrame {
    id: root
    required property QtObject store
    required property var room
    required property var block
    readonly property string entity: block.entity
    readonly property var thing: store.things.states[entity] || null
    readonly property bool missing: !!store.gone[entity]
    property string says: ""             // the note while all is well
    usable: !!thing && thing.ok && !missing
    busy: !!store.things.busy[entity]
    glyph: block.glyph || Blocks.glyph(thing, store.types[block.type].glyph)
    label: store.nameOf(room, { id: entity, name: block.name })
    note: missing ? "Not in Home Assistant" : !thing ? "" : !thing.ok ? "Unavailable" : says
    pressable: usable && Blocks.press(thing) !== ""
    onPressed: activate()

    // The keys (shell.qml): ⏎, and ← → or − +; toEnd: all the way
    function activate() { store.things.press(entity) }
    function step(d, toEnd) {}
}
