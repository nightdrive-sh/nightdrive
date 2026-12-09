import QtQuick
import qs.kit

// The back arrow before a page's name (a print's, a template's): bigger than the header's other buttons, with room for
// the pointer around it and space from the sidebar's edge (#4848). The page moves its header right by `room` to make way.
AppIconButton {
    id: back
    required property Item head             // AppPageHeader: the name it lines up with
    readonly property int room: 44          // what the header gives up at its left
    x: c.pad + 10
    y: head.nameItem.y + (head.nameItem.height - height) / 2
    implicitWidth: 34; implicitHeight: 34; radius: 8
    glyph: "arrow-left"; glyphSize: 20; hitSize: 44
    tip: "Back"
}
