import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// The player along the window's foot, as Deck's: the cover and the name open Now playing, the buttons over the bar to
// seek with, and Up Next. In a narrow window a short one: the name, play and on, the place as a line under them.
Rectangle {
    id: root
    required property QtObject c
    required property var win
    readonly property var player: win.player
    readonly property var episode: player.episode
    readonly property bool narrow: width < 560
    visible: episode !== null
    implicitHeight: visible ? (narrow ? 66 : 82) : 0
    color: c.raised
    Rectangle { width: parent.width; height: 1; color: root.c.divider }
    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: root.narrow ? 10 : 16; anchors.rightMargin: root.narrow ? 10 : 20
        spacing: root.narrow ? 6 : 22
        Item {
            Layout.preferredWidth: root.narrow ? -1 : root.win.width < 900 ? 210 : 280
            Layout.fillWidth: root.narrow
            Layout.fillHeight: true
            HoverHandler { id: over; cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: root.win.showNow() }
            Cover {
                id: art
                anchors.verticalCenter: parent.verticalCenter
                c: root.c; covers: root.win.covers; url: root.episode ? root.episode.image : ""; size: root.narrow ? 44 : 54
            }
            Column {
                anchors.left: art.right; anchors.leftMargin: root.narrow ? 12 : 14
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                spacing: 3
                Text {
                    width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                    text: root.episode ? root.episode.title : ""
                    font.family: root.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.medium
                    color: root.c.accent
                }
                Elsewhere { width: parent.width; c: root.c; player: root.player }
            }
            Tip { x: 0; y: -height - 4; c: root.c; text: "Now playing"; keys: "n"; hovered: over.hovered }
        }
        ColumnLayout {
            visible: !root.narrow
            Layout.fillWidth: true
            spacing: 0
            Controls { Layout.alignment: Qt.AlignHCenter; c: root.c; win: root.win }
            SeekBar { Layout.fillWidth: true; c: root.c; player: root.player }
        }
        Controls { visible: root.narrow; spacing: 4; c: root.c; win: root.win }
        Item {
            visible: !root.narrow
            Layout.preferredWidth: root.win.width < 900 ? 36 : 120
            Layout.fillHeight: true
            AppHeaderButton {
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                c: root.c
                glyph: "list-music"; tip: "Up Next"; keys: "2"; tipSide: "above"; tipAlign: "right"
                onClicked: root.win.showRow(1)
            }
        }
    }
    AppProgress {
        visible: root.narrow
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
        height: 2; radius: 0
        c: root.c; value: root.player.progress
    }
}
