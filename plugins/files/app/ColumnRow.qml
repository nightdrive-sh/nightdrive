import QtQuick
import qs
import qs.kit
import "Format.js" as Format

// A file or folder in one of the columns (FolderColumn, ColumnView): its glyph, its name cut to the column's width,
// and › after a folder, as Finder has it. In the window's own column it is FileRow's row: picked, marked and cut as
// there, a click picks it and a double click opens it. In another column, the folder on the way is lit faintly, and a
// click goes to that column's folder with the row picked (the window's go), so it becomes the window's own column.
// Marks, the menu, drags and drops are FileHands'.
AppRow {
    id: row
    required property var modelData
    required property int index
    required property var app
    required property var column              // its FolderColumn: own, path, pick
    readonly property var file: modelData
    readonly property bool own: column.own
    readonly property bool isMarked: own && app.marks[file.path] === true

    implicitHeight: app.rowHeight
    selected: own && index === column.pick   // none for the moment the column shows the rows seen before
    marked: !own && index === column.pick     // the folder on the way, while the keys are in a column to its right
    active: own && app.listFocused
    opacity: app.clip.cutSet[file.path] ? 0.5 : 1
    checked: isMarked
    color: hands.dropping ? c.hover : fill
    border.color: hands.dropping ? c.primary : line

    // A row another column shows becomes the window's own once clicked, and the columns move: the window's columnTap()
    // tells a double click by the row clicked first, wherever the second click lands
    FileHands {
        id: hands
        app: row.app; file: row.file; index: row.index; own: row.own
        onTapped: {
            const a = row.app
            a.toList()
            if (a.columnTap(row.file, !row.own)) return
            if (row.own) a.current = row.index
            else a.go(row.column.path, row.file.path)
        }
    }

    Text {
        id: glyph
        anchors.left: parent.left; anchors.leftMargin: 10; anchors.verticalCenter: parent.verticalCenter
        width: 18
        text: Icons.g(row.isMarked ? "circle-check" : Format.glyph(row.file))
        font.family: Icons.family; font.pixelSize: row.app.compact ? 14 : 16
        color: row.isMarked ? row.c.accent : row.file.dir ? row.c.primary : row.c.dim
    }
    // The name keeps to the room between the glyph and the chevron: a long one is cut in the middle, never over the next
    // column
    Text {
        textFormat: Text.PlainText
        anchors.left: glyph.right; anchors.leftMargin: 8
        anchors.right: chevron.left; anchors.rightMargin: 6
        anchors.verticalCenter: parent.verticalCenter
        elide: Text.ElideMiddle
        text: row.file.name
        font.family: row.c.font; font.pixelSize: Theme.size.text
        color: row.isMarked ? row.c.accent : row.selected || row.marked ? row.c.title : row.c.text
    }
    Text {
        id: chevron
        anchors.right: parent.right; anchors.rightMargin: 8
        anchors.verticalCenter: parent.verticalCenter
        width: 12
        text: row.file.dir ? Icons.g("chevron-right") : ""
        font.family: Icons.family; font.pixelSize: 12
        color: row.c.faint
    }
}
