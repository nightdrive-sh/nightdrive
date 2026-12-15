import QtQuick
import qs
import qs.kit

// One proposal of Claude's in Files (#5154): each change on a row, from → to, as lib/chat_offer.py read it from the
// disk (not as Claude tells it): a move, a rename, a new folder, the trash, with a folder's file count. One not made
// when accepted says why in the warning colour (changed since, a name taken now). A row's ✓ makes that one, ✕ drops
// it; the buttons under them make or drop all that wait. A click on a row shows the file in the window.
// A conversion (#5169) is one row with the trash of its original folded in ("Then … to the trash"): its ✓ makes both,
// the original going only once its new file is written, and its ✕ keeps the original too. One whose new name is taken
// stays on the card as skipped, with why. While they are made, a bar says how far, picture by picture.
// Calendar's OfferCard is the same card for events; the kit's ClaudeOfferCards holds both.
Rectangle {
    id: root
    required property QtObject c
    required property var win
    property var offer: ({ items: [] })     // { id, items: [{ n, action, state, path, from, to, to_shown, kind, size, files, makes, why, after, most }] }
    property bool busy: false
    property var progress: null             // a conversion under way: { progress: pictures done, total, name }
    property int keyRow: -2                 // the keys' row (its index), the buttons' line (-1), or elsewhere (-2)
    property int keyAt: 0                   // the button on that line
    signal accept(var items)
    signal drop(var which)                  // a change's n, or "all"
    readonly property var open: offer.items.filter(i => i.state === "open")
    // An original's trash that waits for its conversion, folded into the conversion's row
    function partner(i) {
        return i.action === "convert" ? offer.items.find(t => t.after === i.n && t.state === i.state) || null : null
    }
    function folded(i) {
        return i.after !== undefined && offer.items.some(c => c.n === i.after && c.state === i.state)
    }
    // The rows the card shows and the keys go through: those that wait, then the skipped ones
    readonly property var rows: offer.items.filter(i => i.state === "open" && !folded(i))
                                .concat(offer.items.filter(i => i.state === "skipped" && !folded(i)))
    readonly property var openRows: rows.filter(i => i.state === "open")
    function withPartner(i) { const t = partner(i); return t ? [i, t] : [i] }
    function press() {
        if (keyRow >= 0 && keyRow < rows.length) { if (rows[keyRow].state === "open") accept(withPartner(rows[keyRow])) }
        else buttons.press()
    }
    function dropKey() { if (keyRow >= 0 && keyRow < rows.length && rows[keyRow].state === "open") drop(rows[keyRow].n) }

    function folderOf(p) { return p.slice(0, p.lastIndexOf("/")) || "/" }
    function nameOf(p) { return p.slice(p.lastIndexOf("/") + 1) }
    function title(i) {
        const name = nameOf(i.path)
        return { move: "Move " + name, rename: "Rename " + name, mkdir: "New folder " + name, trash: "To the trash: " + name,
                 convert: "Convert " + name }[i.action]
    }
    function line(i) {
        if (i.action === "move") return folderOf(i.from) + "  →  " + folderOf(i.to_shown) + (i.makes ? " (a new folder)" : "")
        if (i.action === "rename") return "→  " + nameOf(i.to_shown)
        if (i.action === "mkdir") return "In " + folderOf(i.from)
        if (i.action === "convert") return "→  " + nameOf(i.to_shown) + (i.most ? ", at most " + i.most + " px" : "")
        return i.from
    }
    function size(i) {
        if (i.kind === "folder" && i.action !== "mkdir") return i.files === 1 ? "A folder of 1 file" : "A folder of " + i.files + " files"
        if (i.kind === "link") return "A link: only the link goes"
        const t = partner(i)
        if (t && t.state === "open") return "Then " + nameOf(i.path) + " to the trash, once its " + i.format.toUpperCase() + " opens"
        return ""
    }
    function why(i) {
        if (!i.why) return ""
        if (i.state !== "skipped") return "Not made: " + i.why
        const t = partner(i)
        return "Skipped: " + i.why + (t ? ", and " + nameOf(i.path) + " is kept" : "")
    }
    function glyph(a) { return { move: "folder-input", rename: "pencil", mkdir: "folder-plus", trash: "trash", convert: "image" }[a] }
    readonly property bool converts: openRows.length > 0 && openRows.every(i => i.action === "convert")
    function heading() {
        const n = openRows.length
        if (converts) return n === 1 ? "Claude proposes converting a picture" : "Claude proposes converting " + n + " pictures"
        return n === 1 ? "Claude proposes a change" : "Claude proposes " + n + " changes"
    }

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
            text: root.heading()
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
            model: root.rows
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
                    opacity: row.modelData.state === "skipped" ? 0.5 : 1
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
                        color: row.modelData.state === "skipped" ? root.c.dim : root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.medium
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
                        wrapMode: Text.Wrap
                        text: root.size(row.modelData)
                        color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.caption
                    }
                    Text {
                        visible: text !== ""
                        textFormat: Text.PlainText
                        width: parent.width
                        wrapMode: Text.Wrap
                        text: root.why(row.modelData)
                        color: root.c.warning; font.family: root.c.font; font.pixelSize: Theme.size.caption
                    }
                }
                Row {
                    id: tools
                    visible: row.modelData.state === "open"
                    anchors.right: parent.right; anchors.rightMargin: 2; y: 2
                    spacing: 0
                    AppIconButton {
                        c: root.c
                        enabled: !root.busy
                        glyph: "check"; tip: "Accept this one"; keys: "⏎"; tipAlign: "right"
                        onClicked: root.accept(root.withPartner(row.modelData))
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
        // A conversion under way: how far, and the picture it is on; the window stays free meanwhile
        Column {
            visible: root.busy && !!root.progress
            width: parent.width
            spacing: 5
            Text {
                textFormat: Text.PlainText
                width: parent.width
                elide: Text.ElideMiddle
                text: root.progress ? "Converting " + (root.progress.progress + 1) + " of " + root.progress.total + ": " + root.progress.name : ""
                color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.caption
            }
            AppProgress {
                width: parent.width
                c: root.c
                value: root.progress && root.progress.total ? root.progress.progress / root.progress.total : 0
            }
            Item { width: 1; height: 2 }
        }
        ClaudeOfferButtons {
            id: buttons
            c: root.c
            width: parent.width
            glyph: "check"
            visible: root.openRows.length > 0
            label: root.openRows.length === 1 ? "Accept" : "Accept all " + root.openRows.length
            dismissLabel: root.openRows.length === 1 ? "Drop" : "Drop all"
            busy: root.busy
            keyAt: root.keyRow === -1 ? root.keyAt : -1
            onAccept: root.accept(root.open)
            onDismiss: root.drop("all")
        }
    }
}
