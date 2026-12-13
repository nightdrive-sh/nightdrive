import QtQuick
import qs
import qs.kit
import "Format.js" as Format
import "Versions.js" as Words

// A row of Previous versions (VersionsPanel): a version by when its backup was made and its size (a folder's, how many
// items), or in a folder looked into, a file or folder it had, with a mark on those that aren't there now.
AppRow {
    id: row
    required property var modelData
    required property int index
    required property var panel
    readonly property var file: modelData
    readonly property bool inside: panel.model.level !== null
    implicitHeight: 38
    selected: index === panel.model.current
    active: true

    TapHandler { onTapped: { panel.model.current = row.index; panel.focusKeys() } onDoubleTapped: panel.openRow() }
    Text {
        id: glyph
        anchors.left: parent.left; anchors.leftMargin: 10; anchors.verticalCenter: parent.verticalCenter
        width: 18
        text: Icons.g(row.inside ? Format.glyph(row.file) : "history")
        font.family: Icons.family; font.pixelSize: 15
        color: row.inside && row.file.dir ? row.c.primary : row.c.dim
    }
    Text {
        textFormat: Text.PlainText
        anchors.left: glyph.right; anchors.leftMargin: 10
        anchors.right: note.left; anchors.rightMargin: 10
        anchors.verticalCenter: parent.verticalCenter
        elide: Text.ElideMiddle
        text: row.inside ? row.file.name : Words.when(row.file.time, Regional.region)
        font.family: row.c.font; font.pixelSize: Theme.size.text
        color: row.selected ? row.c.title : row.c.text
    }
    Text {
        id: note
        anchors.right: size.left; anchors.rightMargin: text ? 12 : 0
        anchors.verticalCenter: parent.verticalCenter
        text: row.file.current ? "as it is now" : row.inside && !row.file.here ? "not here now" : ""
        font.family: row.c.font; font.pixelSize: Theme.size.small
        color: row.file.current ? row.c.faint : row.c.accent
    }
    Text {
        id: size
        anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter
        width: 64
        horizontalAlignment: Text.AlignRight
        text: !row.file.dir ? Format.size(row.file.size) : row.file.items === undefined ? "" : row.file.items + (row.file.items === 1 ? " item" : " items")
        font.family: row.c.font; font.pixelSize: Theme.size.small
        color: row.c.faint
    }
}
