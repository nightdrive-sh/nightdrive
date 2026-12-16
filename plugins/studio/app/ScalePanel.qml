import QtQuick
import qs
import qs.kit
import "music.js" as Music

// The scale the pencil draws in: its root and its kind. In a scale the roll shows only its notes, so every row drawn
// on sounds right; All notes shows every key, as a piano.
AppPanel {
    id: panel
    property var scale: ({ root: 0, mode: "chromatic" })
    signal edit(var scale)
    signal done()
    cardWidth: 520
    onOutsideTapped: done()
    Keys.onPressed: e => { if (e.key === Qt.Key_Escape || e.key === Qt.Key_Return) { panel.done(); e.accepted = true } }
    onVisibleChanged: if (visible) forceActiveFocus()

    Text {
        text: "Scale"
        font.family: panel.c.font; font.pixelSize: Theme.size.lead; color: panel.c.title
    }
    Flow {
        width: parent.width
        spacing: 6
        Repeater {
            model: Music.SCALES
            delegate: Chip {
                required property var modelData
                c: panel.c
                text: modelData.name
                on: panel.scale.mode === modelData.id
                onClicked: panel.edit({ root: panel.scale.root, mode: modelData.id })
            }
        }
    }
    Text {
        text: "Root"
        font.family: panel.c.font; font.pixelSize: Theme.size.body; color: panel.c.text
        opacity: panel.scale.mode === "chromatic" ? 0.4 : 1
    }
    Flow {
        width: parent.width
        spacing: 6
        enabled: panel.scale.mode !== "chromatic"
        opacity: enabled ? 1 : 0.4
        Repeater {
            model: Music.NAMES
            delegate: Chip {
                required property var modelData
                required property int index
                c: panel.c
                text: modelData
                on: panel.scale.root === index
                onClicked: panel.edit({ root: index, mode: panel.scale.mode })
            }
        }
    }
}
