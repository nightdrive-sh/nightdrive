import QtQuick
import qs

// How much is what, as one bar: parts are [{ look, value }] of all. look: "main", "quiet", "next" (about to be), "ghost" (striped: what
// isn't there any more) or "bad"
Row {
    id: root
    required property QtObject c
    property var parts: []
    property real all: 1
    height: 12
    spacing: 2
    function tone(look) { return look === "main" ? c.primary : look === "next" ? c.accent : look === "bad" ? c.danger : look === "ghost" ? Qt.darker(c.dim, 3) : Qt.darker(c.dim, 1.35) }
    Repeater {
        model: root.parts.filter(p => p.value > 0)
        Rectangle {
            id: part
            required property var modelData
            // The gaps are taken from the parts, so that two bars of one scale end level
            width: Math.max(2, Math.min(root.width, root.width * modelData.value / Math.max(1, root.all)) - root.spacing)
            height: root.height
            radius: 3
            color: root.tone(modelData.look)
            clip: true
            Repeater {
                model: part.modelData.look === "ghost" ? Math.ceil(part.width / 7) + 2 : 0
                Rectangle { required property int index; x: index * 7 - 6; y: -4; width: 2; height: 22; rotation: 45; color: Qt.darker(root.c.dim, 1.6) }
            }
        }
    }
}
