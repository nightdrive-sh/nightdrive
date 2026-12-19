import QtQuick
import qs.kit as Kit

// What Hyper Space found selected in the window it opened Ask Claude over, offered above the field (#5156): "Attach 3
// files", "Attach the selected text", "Attach the picture on the clipboard". Nothing goes along until it is taken: a
// click on it, or Tab in the field (AskClaudeField.offer). Its ▾ (or a right click) lists the other parts instead
// (an older selection, the clipboard's text, the window's screenshot).
// It looks unlike an attached piece on purpose: a tinted outline and a "+", with Tab's cap, and no ×.
// AskClaudeCapture decides what is offered and takes it; this is only the chip.
Item {
    id: o
    required property var c             // Kit.AppLook
    property string text: ""
    property string glyph: "paperclip"
    property bool hasMenu: false        // other parts to pick from
    property color fill: "transparent"  // over the desktop rather than in a card (#5486): Ask Claude's black
    signal taken()
    signal menuRequested(Item anchor)

    implicitWidth: chip.width
    implicitHeight: chip.height

    Rectangle {
        id: chip
        width: Math.min(row.implicitWidth, 420) + 24 + (o.hasMenu ? 28 : 0)
        height: 36
        radius: 8
        color: hover.hovered ? o.c.hover : o.fill
        border.width: 1
        border.color: Qt.rgba(Theme.primary.r, Theme.primary.g, Theme.primary.b, 0.55)
        Row {
            id: row
            x: 12; anchors.verticalCenter: parent.verticalCenter
            spacing: 8
            Text {
                textFormat: Text.PlainText
                anchors.verticalCenter: parent.verticalCenter
                text: Icons.g("plus")
                font.family: Icons.family; font.pixelSize: 14
                color: Theme.primary
            }
            Text {
                id: glyphText
                textFormat: Text.PlainText
                anchors.verticalCenter: parent.verticalCenter
                text: Icons.g(o.glyph)
                font.family: Icons.family; font.pixelSize: 14
                color: o.c.dim
            }
            Text {
                textFormat: Text.PlainText
                anchors.verticalCenter: parent.verticalCenter
                width: Math.min(implicitWidth, 300)
                text: o.text
                elide: Text.ElideMiddle
                font.family: o.c.font; font.pixelSize: Theme.size.body
                color: o.c.text
            }
            Kit.Key { key: "tab"; dim: true; size: 20; anchors.verticalCenter: parent.verticalCenter }
        }
        HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: o.taken() }
        TapHandler { acceptedButtons: Qt.RightButton; enabled: o.hasMenu; onTapped: o.menuRequested(chip) }
        // The other parts, at its right end
        Rectangle {
            visible: o.hasMenu
            anchors { right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter }
            width: 20; height: 20; radius: 10
            color: menuHover.hovered ? o.c.hover : Qt.rgba(0, 0, 0, 0.6)
            Text {
                textFormat: Text.PlainText
                anchors.centerIn: parent
                text: Icons.g("chevron-down")
                font.family: Icons.family; font.pixelSize: 11
                color: "white"
            }
            HoverHandler { id: menuHover; cursorShape: Qt.PointingHandCursor }
            MouseArea { anchors.fill: parent; onClicked: o.menuRequested(chip) }
        }
    }
}
