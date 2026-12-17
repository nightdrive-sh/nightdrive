import QtQuick

// A block this Home doesn't know, a newer one's: kept in its place, so it is there once Home is updated
BlockFrame {
    required property QtObject store
    required property var room
    required property var block
    glyph: "circle-help"
    label: [block.name, block.entity, block.type].find(t => typeof t === "string" && t !== "")
    note: "Needs a newer Home"
    usable: false
    function activate() {}
    function step() {}
}
