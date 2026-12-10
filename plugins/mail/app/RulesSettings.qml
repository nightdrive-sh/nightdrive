import QtQuick
import qs
import qs.kit

// Settings' list of the account's sorting rules (#3733): each sender (or domain) and the folder its mail goes to, with
// ✕ (or ⌫ on the row the keys are on) ending it; ⌘Z brings it back. The rules come from dragging mail into your own
// folders, so there is nothing to add here. Apart from SettingsPanel.qml, which places it under the settings and moves
// the keys into it (current).
Column {
    id: root
    required property var win
    property int current: -1            // the row the keys are on, or -1
    readonly property var rules: win.sorter.rules.filter(r => r.account === win.account.id)
        .slice().sort((a, b) => (a.folder + (a.sender || a.domain)).localeCompare(b.folder + (b.sender || b.domain)))
    readonly property QtObject c: win.look
    spacing: 10
    function removeAt(i) { if (rules[i]) win.operations.stopSorting(rules[i]) }

    Text { leftPadding: 12; text: "Sorting"; color: root.current >= 0 ? c.title : c.text; font.family: c.font; font.pixelSize: Theme.size.body }
    Text {
        // In line with the rows' text, as the settings' titles and hints are
        width: parent.width; leftPadding: 12; rightPadding: 12; wrapMode: Text.Wrap; color: c.faint; font.family: c.font; font.pixelSize: Theme.size.caption
        text: root.rules.length ? "Mail from these goes to its folder as it arrives, without a notification (" + win.account.address + ")"
                                : "Drag a message into a folder of your own, and its sender's mail goes there from then on"
    }
    Repeater {
        model: root.rules
        delegate: Rectangle {
            id: ruleRow
            required property var modelData
            required property int index
            width: root.width
            readonly property bool here: index === root.current
            implicitHeight: 34
            // The kit's row ground, lit and framed where the keys are, as the settings above (#4968)
            radius: c.radius
            color: c.rowFill(false, here, false, rh.hovered)
            border.color: c.rowLine(false, here, false, true)
            border.width: c.rowFramed(here, true) ? 2 : 1
            HoverHandler { id: rh }
            Text {
                anchors.left: parent.left; anchors.leftMargin: 12; anchors.verticalCenter: parent.verticalCenter
                width: parent.width - 60; elide: Text.ElideMiddle
                textFormat: Text.PlainText
                text: (ruleRow.modelData.sender || "all of " + ruleRow.modelData.domain) + "  →  " + ruleRow.modelData.folder
                color: c.text; font.family: c.font; font.pixelSize: Theme.size.small
            }
            AppIconButton {
                anchors.right: parent.right; anchors.rightMargin: 4; anchors.verticalCenter: parent.verticalCenter
                visible: rh.hovered || ruleRow.here
                c: root.c
                glyph: "x"
                tip: "Stop sorting"; keys: "⌫"; tipAlign: "right"
                onClicked: root.removeAt(ruleRow.index)
            }
        }
    }
}
