import QtQuick
import qs
import qs.kit

// The print's own settings (#5491), under its choices: each one that isn't its default (Claude's "this print only", or
// `nightforge set`), with the default beside it, so a print at 195 °C says it isn't at PLA's. ✕ gives one back to the
// default, and the page slices again. A material's are its own for the material it has; another material's stay kept
// for when it goes back to it.
Column {
    id: root
    required property QtObject c
    required property var store
    required property var draft
    spacing: 6
    readonly property var rows: draft.item && draft.item.tuned ? draft.item.tuned.filter(r => r.own) : []
    visible: rows.length > 0

    Text {
        text: "Its own settings"
        font.family: root.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.demibold
        color: root.c.dim
    }
    Repeater {
        model: root.rows
        Item {
            id: line
            required property var modelData
            width: root.width
            height: Math.max(label.implicitHeight, drop.height)
            Text {
                id: label
                anchors.left: parent.left; anchors.right: value.left; anchors.rightMargin: 8
                anchors.verticalCenter: parent.verticalCenter
                elide: Text.ElideRight; textFormat: Text.PlainText
                text: line.modelData.label + (line.modelData.scope === "material" ? " (" + root.store.materialName(root.draft.material) + ")" : "")
                font.family: root.c.font; font.pixelSize: Theme.size.body; color: root.c.text
            }
            AppIconButton {
                id: drop
                anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                c: root.c; glyph: "x"; tipAlign: "left"
                tip: "Back to " + (line.modelData.scope === "material" ? root.store.materialName(root.draft.material) + "'s " : "")
                     + line.modelData.default_text
                onClicked: root.store.act(["set", root.draft.printId, line.modelData.key, "default"], () => root.draft.sliceAgain())
            }
            Row {
                id: value
                anchors.right: drop.left; anchors.rightMargin: 6; anchors.verticalCenter: parent.verticalCenter
                spacing: 8
                Text {
                    id: now
                    text: line.modelData.text
                    font.family: root.c.font; font.pixelSize: Theme.size.body; color: root.c.primary
                }
                Text {
                    anchors.baseline: now.baseline
                    text: "not " + line.modelData.default_text
                    font.family: root.c.font; font.pixelSize: Theme.size.small; color: root.c.faint
                }
            }
        }
    }
}
