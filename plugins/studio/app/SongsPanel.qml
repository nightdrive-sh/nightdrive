import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// The songs in Studio's folder (~/Music/Studio), newest first: a click opens one. New song starts an empty one with a
// drum, a bass, a keys and a lead track.
AppPanel {
    id: panel
    property var songs: []
    property string current: ""
    property string folder: ""
    signal open(string path)
    signal newSong()
    signal done()
    cardWidth: 480
    onOutsideTapped: done()
    Keys.onPressed: e => { if (e.key === Qt.Key_Escape) { panel.done(); e.accepted = true } }
    onVisibleChanged: if (visible) forceActiveFocus()

    RowLayout {
        width: parent.width
        Text { text: "Songs"; font.family: panel.c.font; font.pixelSize: Theme.size.lead; color: panel.c.title; Layout.fillWidth: true }
        AppButton { c: panel.c; glyph: "plus"; label: "New song"; keys: "⌘N"; tip: "An empty song"; onClicked: panel.newSong() }
    }
    ListView {
        width: parent.width
        height: Math.min(360, contentHeight)
        clip: true
        model: panel.songs
        spacing: 2
        delegate: AppRow {
            required property var modelData
            width: ListView.view.width
            height: 38
            c: panel.c
            selected: modelData.path === panel.current
            Text {
                anchors.left: parent.left; anchors.leftMargin: 14; anchors.verticalCenter: parent.verticalCenter
                anchors.right: when.left; anchors.rightMargin: 10
                elide: Text.ElideRight
                textFormat: Text.PlainText
                text: modelData.name
                font.family: panel.c.font; font.pixelSize: Theme.size.body; color: panel.c.text
            }
            Text {
                id: when
                anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter
                text: new Date(modelData.modified * 1000).toLocaleDateString(Qt.locale(), "d MMM")
                font.family: panel.c.font; font.pixelSize: Theme.size.small; color: panel.c.faint
            }
            TapHandler { onTapped: panel.open(modelData.path) }
            HoverHandler { cursorShape: Qt.PointingHandCursor }
        }
    }
    Text {
        width: parent.width
        wrapMode: Text.Wrap
        text: "Songs are saved as you go, in " + panel.folder + ". Export makes a WAV file beside them."
        font.family: panel.c.font; font.pixelSize: Theme.size.small; color: panel.c.faint
    }
}
