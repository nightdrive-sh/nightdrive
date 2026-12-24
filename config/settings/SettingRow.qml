import QtQuick
import Quickshell
import qs
import qs.kit

// A setting on its page, under its section's name when it is the section's first; among the search's hits, with its page at
// the right. What stands at its right is its control's (SettingsPage.qml): a value, a switch, a slider, a check. Without a
// control an arrow says it opens elsewhere: the launcher, or an app's own settings.
Item {
    id: root
    required property QtObject c
    required property var row
    property var control: null
    property string heading: ""
    property bool first: false          // the page's first: no room over its heading
    property bool selected: false
    property bool active: false
    signal clicked()
    signal muted()                      // a slider's icon clicked
    signal binned()                     // the bin of one that can be removed
    readonly property bool hit: row.where !== undefined
    readonly property string kind: hit ? "hit" : control ? control.kind : "elsewhere"
    readonly property string note: hit ? "" : (control && control.note) || row.note || ""
    readonly property bool wraps: !hit && !!control && control.wraps === true
    readonly property bool off: !hit && !!control && control.off === true
    readonly property alias ground: ground
    implicitHeight: ground.y + ground.height

    Text {
        id: head
        visible: root.heading !== ""
        textFormat: Text.PlainText
        x: root.c.rowPad; y: root.first ? 0 : 18
        text: root.heading
        color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.demibold
    }
    AppRow {
        id: ground
        c: root.c
        y: head.visible ? head.y + head.height + 6 : 0
        width: root.width
        height: root.note === "" ? 40 : root.wraps ? Math.max(52, name.height + 16) : 52
        selected: root.selected
        active: root.active
        TapHandler {
            id: tap
            onTapped: {
                const x = tap.point.pressPosition.x
                if (root.kind === "slider" && x < name.x) root.muted()
                else if (end.binned && x > end.x + end.binX - 6) root.binned()
                else root.clicked()
            }
        }
        Text {
            id: glyph
            opacity: icon.visible ? 0 : 1
            textFormat: Text.PlainText
            x: root.c.rowPad; anchors.verticalCenter: parent.verticalCenter
            text: Icons.g((root.control && root.control.glyph) || root.row.glyph || ""); font.family: Icons.familyLight; font.pixelSize: 17
            color: root.selected ? root.c.accent : root.c.dim
        }
        Image {     // an app's own, where it has one
            id: icon
            anchors.centerIn: glyph
            width: 20; height: 20; sourceSize: Qt.size(40, 40)
            source: !root.row.icon ? "" : root.row.icon.startsWith("/") ? "file://" + root.row.icon : Quickshell.iconPath(root.row.icon, true)
            visible: status === Image.Ready
        }
        Column {
            id: name
            anchors { left: glyph.right; leftMargin: 14; right: end.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
            spacing: 1
            opacity: root.off ? 0.5 : 1
            Text {
                width: parent.width
                textFormat: Text.PlainText
                elide: Text.ElideRight
                text: (root.control && root.control.name) || root.row.name
                color: root.c.text; font.family: root.c.font; font.pixelSize: Theme.size.text
            }
            Text {
                visible: root.note !== ""
                width: parent.width
                textFormat: Text.PlainText
                elide: Text.ElideRight
                wrapMode: root.wraps ? Text.Wrap : Text.NoWrap
                maximumLineCount: root.wraps ? 6 : 1
                text: root.note
                color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small
            }
        }
        RowEnd {
            id: end
            anchors { right: parent.right; rightMargin: root.c.rowPad; verticalCenter: parent.verticalCenter }
            c: root.c
            kind: root.kind
            row: root.row
            control: root.control
            room: ground.width
        }
    }
}
