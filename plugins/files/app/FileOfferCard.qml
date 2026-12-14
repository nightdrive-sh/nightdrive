import QtQuick
import qs
import qs.kit

// One proposal of Claude's in Files (#5154): each change on a row, from → to, as lib/chat_offer.py read it from the
// disk (not as Claude tells it): a move, a rename, a new folder, the trash, with a folder's file count. One not made
// when accepted says why in the warning colour (changed since, a name taken now). A row's ✓ makes that one, ✕ drops
// it; the buttons under them make or drop all that wait. A click on a row shows the file in the window.
// Calendar's OfferCard is the same card for events; the kit's ClaudeOfferCards holds both.
Rectangle {
    id: root
    required property QtObject c
    required property var win
    property var offer: ({ items: [] })     // { id, items: [{ n, action, state, path, from, to, to_shown, kind, size, files, makes, why }] }
    property bool busy: false
    property int keyRow: -2                 // the keys' row (its index), the buttons' line (-1), or elsewhere (-2)
    property int keyAt: 0                   // the button on that line
    signal accept(var items)
    signal drop(var which)                  // a change's n, or "all"
    readonly property var open: offer.items.filter(i => i.state === "open")
    function press() {
        if (keyRow >= 0 && keyRow < open.length) accept([open[keyRow]])
        else buttons.press()
    }
    function dropKey() { if (keyRow >= 0 && keyRow < open.length) drop(open[keyRow].n) }

    function folderOf(p) { return p.slice(0, p.lastIndexOf("/")) || "/" }
    function nameOf(p) { return p.slice(p.lastIndexOf("/") + 1) }
    function title(i) {
        const name = nameOf(i.path)
        return { move: "Move " + name, rename: "Rename " + name, mkdir: "New folder " + name, trash: "To the trash: " + name }[i.action]
    }
    function line(i) {
        if (i.action === "move") return folderOf(i.from) + "  →  " + folderOf(i.to_shown) + (i.makes ? " (a new folder)" : "")
        if (i.action === "rename") return "→  " + nameOf(i.to_shown)
        if (i.action === "mkdir") return "In " + folderOf(i.from)
        return i.from
    }
    function size(i) {
        if (i.kind === "folder" && i.action !== "mkdir") return i.files === 1 ? "A folder of 1 file" : "A folder of " + i.files + " files"
        if (i.kind === "link") return "A link: only the link goes"
        return ""
    }
    function glyph(a) { return { move: "folder-input", rename: "pencil", mkdir: "folder-plus", trash: "trash" }[a] }

    implicitHeight: col.implicitHeight + 26
    radius: 12
    color: c.solid
    border.width: 1
    border.color: c.divider
    Column {
        id: col
        x: 14; y: 13
        width: parent.width - 28
        spacing: 6
        Text {
            textFormat: Text.PlainText
            width: parent.width
            wrapMode: Text.Wrap
            text: root.open.length === 1 ? "Claude proposes a change" : "Claude proposes " + root.open.length + " changes"
            color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
        }
        Text {
            textFormat: Text.PlainText
            width: parent.width
            wrapMode: Text.Wrap
            text: "Nothing changes before you accept, nothing is written over, and Undo (⌘Z) takes it back."
            color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.caption
        }
        Repeater {
            model: root.open
            delegate: Rectangle {
                id: row
                required property var modelData
                required property int index
                width: col.width
                height: words.implicitHeight + 12
                radius: 8
                color: index === root.keyRow ? root.c.sel : over.hovered ? root.c.hover : "transparent"
                HoverHandler { id: over; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: if (row.modelData.action !== "mkdir") root.win.go(root.folderOf(row.modelData.path), row.modelData.path) }
                Text {
                    x: 6; y: 7
                    textFormat: Text.PlainText
                    text: Icons.g(root.glyph(row.modelData.action))
                    font.family: Icons.family; font.pixelSize: 15
                    color: row.modelData.action === "trash" ? root.c.danger : root.c.dim
                }
                Column {
                    id: words
                    x: 30; y: 6
                    width: parent.width - x - tools.width - 6
                    spacing: 1
                    Text {
                        textFormat: Text.PlainText
                        width: parent.width
                        elide: Text.ElideMiddle
                        text: root.title(row.modelData)
                        color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.medium
                    }
                    Text {
                        textFormat: Text.PlainText
                        width: parent.width
                        wrapMode: Text.WrapAtWordBoundaryOrAnywhere
                        maximumLineCount: 3
                        elide: Text.ElideMiddle
                        text: root.line(row.modelData)
                        color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.caption
                    }
                    Text {
                        visible: text !== ""
                        textFormat: Text.PlainText
                        width: parent.width
                        text: root.size(row.modelData)
                        color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.caption
                    }
                    Text {
                        visible: !!row.modelData.why
                        textFormat: Text.PlainText
                        width: parent.width
                        wrapMode: Text.Wrap
                        text: "Not made: " + (row.modelData.why || "")
                        color: root.c.warning; font.family: root.c.font; font.pixelSize: Theme.size.caption
                    }
                }
                Row {
                    id: tools
                    anchors.right: parent.right; anchors.rightMargin: 2; y: 2
                    spacing: 0
                    AppIconButton {
                        c: root.c
                        enabled: !root.busy
                        glyph: "check"; tip: "Accept this one"; keys: "⏎"; tipAlign: "right"
                        onClicked: root.accept([row.modelData])
                    }
                    AppIconButton {
                        c: root.c
                        enabled: !root.busy
                        glyph: "x"; tip: "Drop it"; keys: "d"; tipAlign: "right"
                        onClicked: root.drop(row.modelData.n)
                    }
                }
            }
        }
        Item { width: 1; height: 4 }
        ClaudeOfferButtons {
            id: buttons
            c: root.c
            width: parent.width
            glyph: "check"
            label: root.open.length === 1 ? "Accept" : "Accept all " + root.open.length
            dismissLabel: root.open.length === 1 ? "Drop" : "Drop all"
            busy: root.busy
            keyAt: root.keyRow === -1 ? root.keyAt : -1
            onAccept: root.accept(root.open)
            onDismiss: root.drop("all")
        }
    }
}
