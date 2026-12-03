import QtQuick
import qs
import qs.kit
import "Format.js" as Format

// A file or folder in the list: its glyph, name, size and when it changed (in the trash: the folder it came from and
// when it went; found by a search, the folder it is in after its name, and by a search in the files' text the first
// line that has the words before that). Marked (Space) it shows a tick in the accent; cut (x), it is faded until pasted. A click picks it, a
// double click opens it; dragged, it goes out as text/uri-list with the other marked ones (the window's FileDrag), and
// a folder's row takes a drop itself.
AppRow {
    id: row
    required property var modelData
    required property int index
    required property var app
    readonly property var file: modelData
    readonly property bool isMarked: app.marks[file.path] === true
    // The size, date and folder: faint on the window, but on the checked bar faint fell to 1.8:1, so lighter there (~5:1)
    readonly property color quiet: checked ? Qt.lighter(c.dim, 1.3) : c.faint

    implicitHeight: app.rowHeight
    selected: index === app.current
    active: app.listFocused
    opacity: app.clip.cutSet[file.path] ? 0.5 : 1
    checked: isMarked                    // the kit's bar beside the tick: the tick alone was easy to miss in a range
    color: drop.containsDrag ? c.hover : checked ? (selected ? c.checkedPicked : c.checked) : selected ? c.sel : hovered ? c.hover : "transparent"
    border.color: drop.containsDrag ? c.primary : selected && active ? c.frame : "transparent"

    TapHandler {
        acceptedModifiers: Qt.NoModifier
        onTapped: { row.app.current = row.index; row.app.toList() }
        onDoubleTapped: row.app.openAt(row.index)
        // The picture a drag from here would carry, taken now: it isn't ready in time once the drag starts
        onPressedChanged: if (pressed && !row.app.trashShown && !row.app.inArchive) row.app.drag.prepare(row.file, row.app.dragPaths(row.file.path).length)
    }
    // Ctrl-click marks or unmarks it, ⇧-click marks the rows from the anchor to it, ⌘⇧-click adds them (the window's
    // markTo). Not ⌘-click, as elsewhere: ⌘ + a press is Hyprland's window drag (hypr/bindings.lua) and never reaches
    // the app, so a click with Ctrl held is the physical Control key. One handler for every modifier: acceptedModifiers
    // wants them exact, and ⌘⇧ comes as Meta (Hyprland turns only some ⌘ keys into Ctrl). The plain click is the
    // handler above.
    TapHandler {
        acceptedModifiers: Qt.KeyboardModifierMask
        onTapped: {
            const m = point.modifiers
            const cmd = (m & (Qt.ControlModifier | Qt.MetaModifier)) !== 0
            if (m & Qt.ShiftModifier) row.app.markTo(row.index, cmd)
            else if (m & Qt.ControlModifier) { row.app.current = row.index; row.app.toggleMarkAt(row.index) }
            else return
            row.app.toList()
        }
    }
    // A right click: the menu of what the keys do to it, or to the marked ones when it is one of them (FileMenu, #4324)
    TapHandler {
        acceptedButtons: Qt.RightButton
        onTapped: (pt) => row.app.fileMenu.at(row, row.index, pt.position)
    }
    DragHandler {
        id: dragger
        target: null
        enabled: !row.app.trashShown && !row.app.inArchive
        onActiveChanged: active ? row.app.drag.start(row, row.app.dragPaths(row.file.path)) : row.app.drag.release(row)
    }
    DropArea {
        id: drop
        anchors.fill: parent
        enabled: row.file.dir && !row.app.trashShown && !row.app.inArchive
        keys: ["text/uri-list"]
        onDropped: e => row.app.acts.dropped(e, row.file.path, false)
    }

    Text {
        id: glyph
        anchors.left: parent.left; anchors.leftMargin: 14; anchors.verticalCenter: parent.verticalCenter
        width: 18
        text: Icons.g(row.isMarked ? "circle-check" : Format.glyph(row.file))
        font.family: Icons.family; font.pixelSize: row.app.compact ? 14 : 16
        color: row.isMarked ? row.c.accent : row.file.dir ? row.c.primary : row.c.dim
    }
    // The name, and after it, faint, the folder a search found it in (relative to the folder searched): the name gets
    // its full width first, and the folder at least a third of the room once both don't fit
    readonly property real room: second.x - (glyph.x + glyph.width + 10) - 12
    readonly property bool hasFolder: row.file.folder !== undefined && row.file.folder !== ""
    readonly property bool hasMatch: row.file.text !== undefined          // grep.py's row (#3298)
    // A narrow row with a match has no room for the folder too: the line matters more there (the preview says where)
    readonly property bool showFolder: hasFolder && (!hasMatch || room > 420)
    Text {
        id: nameText
        textFormat: Text.PlainText
        anchors.left: glyph.right; anchors.leftMargin: 10
        anchors.verticalCenter: parent.verticalCenter
        width: row.hasMatch ? Math.min(implicitWidth, row.room * (row.showFolder ? 0.35 : 0.45))
            : row.hasFolder ? Math.min(implicitWidth, Math.max(row.room * 0.66, row.room - folderText.implicitWidth - 12)) : row.room
        elide: Text.ElideMiddle
        text: row.file.name
        font.family: row.c.font; font.pixelSize: Theme.size.text
        color: row.isMarked ? row.c.accent : row.selected ? row.c.title : row.c.text
    }
    // The first line with the words: its number, faint, then the line with the words in the primary colour (the scope's) and how many more
    // lines have them. It gets what the name leaves, but the folder keeps at least a fifth of the room
    Text {
        id: matchText
        visible: row.hasMatch
        textFormat: Text.StyledText
        anchors.left: nameText.right; anchors.leftMargin: 12
        anchors.verticalCenter: parent.verticalCenter
        readonly property real free: row.room - nameText.width - 24 - (hitsText.visible ? hitsText.implicitWidth + 8 : 0)
        width: !visible ? 0 : !row.showFolder ? Math.min(implicitWidth, free)
            : Math.min(implicitWidth, Math.max(row.room * 0.4, free - folderText.implicitWidth), free - row.room * 0.2)
        elide: Text.ElideRight
        text: row.hasMatch ? row.matchLine(row.file, free) : ""
        font.family: row.c.font; font.pixelSize: Theme.size.small; color: row.c.dim
    }
    function esc(t) { return t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;") }
    // A line too long for the row: what comes before the words is cut to about a third of what fits (half a size's width a character), so that the
    // row's elision at the end never hides the words themselves
    function matchLine(f, free) {
        const fits = free / (Theme.size.small * 0.55), keep = Math.max(4, Math.floor(fits * 0.3))
        let t = f.text, at = f.at || 0
        if (at > keep && t.length + String(f.line).length + 2 > fits) { t = "…" + t.slice(at - keep); at = keep + 1 }
        const end = at + (f.len || 0)
        return "<font color='" + row.quiet + "'>" + f.line + "</font>&nbsp;&nbsp;" + esc(t.slice(0, at))
            + "<font color='" + row.c.primary + "'>" + esc(t.slice(at, end)) + "</font>" + esc(t.slice(end))
    }
    // How many more lines have them, apart from the line so that its elision never hides it
    Text {
        id: hitsText
        visible: row.hasMatch && row.file.hits > 1
        textFormat: Text.PlainText
        anchors.left: matchText.right; anchors.leftMargin: 8
        anchors.verticalCenter: parent.verticalCenter
        text: visible ? "+" + (row.file.hits - 1) + (row.file.more ? "…" : "") : ""
        font.family: row.c.font; font.pixelSize: Theme.size.small; color: row.quiet
    }
    Text {
        id: folderText
        visible: row.showFolder
        textFormat: Text.PlainText
        anchors.left: hitsText.visible ? hitsText.right : row.hasMatch ? matchText.right : nameText.right; anchors.leftMargin: 12
        anchors.right: second.left; anchors.rightMargin: 12
        anchors.verticalCenter: parent.verticalCenter
        elide: Text.ElideLeft          // the nearest folders matter most
        text: row.hasFolder ? row.file.folder : ""
        font.family: row.c.font; font.pixelSize: Theme.size.small; color: row.quiet
    }
    // Size, or in the trash where it came from
    Text {
        id: second
        textFormat: Text.PlainText
        anchors.right: third.left; anchors.rightMargin: row.app.secondWidth ? 16 : 0
        anchors.verticalCenter: parent.verticalCenter
        width: row.app.secondWidth
        visible: width > 0
        horizontalAlignment: row.app.trashShown ? Text.AlignLeft : Text.AlignRight
        elide: Text.ElideMiddle
        text: row.app.trashShown ? row.app.tilde(Format.parent(row.file.origin)) : row.file.dir ? "" : Format.size(row.file.size)
        font.family: row.c.font; font.pixelSize: Theme.size.small; color: row.quiet
    }
    Text {
        id: third
        anchors.right: parent.right; anchors.rightMargin: row.app.thirdWidth ? 16 : 0
        anchors.verticalCenter: parent.verticalCenter
        width: row.app.thirdWidth
        visible: width > 0
        horizontalAlignment: Text.AlignRight
        text: Regional.relative(row.file.modified)
        font.family: row.c.font; font.pixelSize: Theme.size.small; color: row.quiet
    }
}
