import QtQuick
import qs
import "Format.js" as Format

// Move or Copy, beside the chip that follows the pointer (FileDrag), while files dragged from Files are over a folder: a
// move on the same disk, a copy onto another or with ⌥ held (#5028). It is drawn in the window under the pointer, as the
// drag's own picture can't change once the drag runs. The DropAreas (FileDrop, SidebarDrop) say where the drag is.
Rectangle {
    id: root
    required property var app
    required property QtObject c
    property Item area: null              // the DropArea the drag is over; a row that goes away takes the label with it
    property Item source: null            // FileDrag's src: paths, option
    property string into: ""              // "" : nowhere a folder is
    property point at: Qt.point(0, 0)     // the pointer

    // Which it is for a folder, as cli.py says, asked once a folder in each drag: { folder: "move"|"copy" }
    property var kinds: ({})
    property var asked: null              // the paths the answers are for
    readonly property string kind: {
        if (!source || !into || source.paths.indexOf(into) >= 0 || app.archive.owner(into)) return ""
        if (source.option) return "copy"
        // Let go where they are, nothing happens
        return source.paths.every(p => Format.parent(p) === into) ? "" : kinds[into] || ""
    }

    function over(area, source, into, x, y) {
        root.area = area
        root.source = app.drag.from(source)
        root.into = into
        at = area.mapToItem(parent, x, y)
        if (!root.source || !into) return
        const paths = root.source.paths
        if (asked !== paths) { asked = paths; kinds = {} }
        if (kinds[into] !== undefined || !paths.length) return
        const set = kind => { if (asked === paths) { const k = Object.assign({}, kinds); k[into] = kind; kinds = k } }
        set("")
        app.ops.run(["drop-kind", "--into", into, "--"].concat(paths), d => set(d ? d.kind : ""))
    }

    visible: area !== null && area.containsDrag && kind !== ""
    // Above the pointer: the chip hangs at its level or under it (Hyprland doesn't centre it as its hot spot asks) and
    // would cover it there. Under both where there is no room above
    readonly property int above: at.y - 22 - height
    x: Math.max(6, Math.min(at.x + 12, parent.width - width - 6))
    y: above >= 6 ? above : at.y + 44
    width: 10 + 14 + 6 + word.implicitWidth + 12; height: 26; radius: 8
    color: kind === "copy" ? c.primary : c.sel
    border.color: kind === "copy" ? c.primary : c.frame
    Text {
        x: 10; width: 14
        anchors.verticalCenter: parent.verticalCenter
        text: Icons.g(root.kind === "copy" ? "plus" : "arrow-right"); font.family: Icons.family; font.pixelSize: 13
        color: word.color
    }
    Text {
        id: word
        x: 30
        anchors.verticalCenter: parent.verticalCenter
        text: root.kind === "copy" ? "Copy" : "Move"
        font.family: root.c.font; font.pixelSize: Theme.size.small
        color: root.kind === "copy" ? root.c.bg : root.c.title
    }
}
