import QtQuick
import qs.kit as Kit

// What Hyper Space found selected in the window it opened Ask Claude over, offered in the field beside its + (#5156;
// inside the field and quiet since #5487, Jari: it stood out above the field): "Attach 3 files", "Attach the selected
// text", "Attach the picture on the clipboard". Nothing goes along until it is taken: a click on it, or Tab in the field
// (AskClaudeField.offer). Its ▾ (or a right click) lists the other parts instead (an older selection, the clipboard's
// text, the window's screenshot).
// It looks unlike an attached piece on purpose: dim words with Tab's cap, no box and no ×, brighter under the mouse.
// AskClaudeCapture decides what is offered and takes it; this is only the chip.
Item {
    id: o
    required property var c             // Kit.AppLook
    property string text: ""
    property string glyph: "paperclip"
    property bool hasMenu: false        // other parts to pick from
    property bool picked: false         // the keys on it (↓ from the field, #5568): the kit's picked look
    property real maxWidth: 360
    signal taken()
    signal menuRequested(Item anchor)

    // --- Tunables ---
    readonly property int pad: 8
    readonly property int menuW: 20

    implicitWidth: Math.min(maxWidth, row.implicitWidth + 2 * pad + (hasMenu ? menuW : 0))
    implicitHeight: 32

    Rectangle {
        id: chip
        anchors.fill: parent
        radius: 10
        color: o.picked ? o.c.sel : hover.hovered ? o.c.hover : "transparent"
        Row {
            id: row
            x: o.pad; anchors.verticalCenter: parent.verticalCenter
            spacing: 7
            Text {
                textFormat: Text.PlainText
                anchors.verticalCenter: parent.verticalCenter
                text: Icons.g(o.glyph)
                font.family: Icons.family; font.pixelSize: 13
                color: hover.hovered ? Theme.accent : Theme.dim
            }
            Text {
                id: label
                textFormat: Text.PlainText
                anchors.verticalCenter: parent.verticalCenter
                // What is left beside the glyph, the cap and the menu
                width: Math.min(implicitWidth, o.maxWidth - 2 * o.pad - (o.hasMenu ? o.menuW : 0) - 13 - cap.width - 2 * row.spacing)
                text: o.text
                elide: Text.ElideMiddle
                font.family: o.c.font; font.pixelSize: Theme.size.body
                color: hover.hovered || o.picked ? Theme.text : Theme.dim
            }
            Kit.Key { id: cap; key: "tab"; dim: true; size: 18; anchors.verticalCenter: parent.verticalCenter }
        }
        HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: o.taken() }
        TapHandler { acceptedButtons: Qt.RightButton; enabled: o.hasMenu; onTapped: o.menuRequested(chip) }
        // The other parts, at its right end
        Text {
            visible: o.hasMenu
            anchors { right: parent.right; rightMargin: 6; verticalCenter: parent.verticalCenter }
            textFormat: Text.PlainText
            text: Icons.g("chevron-down")
            font.family: Icons.family; font.pixelSize: 11
            color: menuHover.hovered ? Theme.accent : Theme.dim
            HoverHandler { id: menuHover; cursorShape: Qt.PointingHandCursor }
            MouseArea { anchors.fill: parent; anchors.margins: -4; onClicked: o.menuRequested(chip) }
        }
    }
}
