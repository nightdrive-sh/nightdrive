import QtQuick
import qs
import qs.kit

// One proposal of Claude's in Files (#5154), the kit's ClaudeOfferCard: each change on a row, from → to, as
// lib/chat_offer.py read it from the disk (not as Claude tells it): a move, a rename, a new folder, the trash, with a
// folder's file count. One not made when accepted says why in the warning colour (changed since, a name taken now). A
// click on a row shows the file in the window.
// A conversion (#5169) is one row with the trash of its original folded in ("Then … to the trash"): its ✓ makes both,
// the original going only once its new file is written, and its ✕ keeps the original too. One whose new name is taken
// stays on the card as skipped, with why. While they are made, a bar says how far, picture by picture.
ClaudeOfferCard {
    id: root
    required property var win
    property var progress: null             // a conversion under way: { progress: pictures done, total, name }
    // items: [{ n, action, state, path, from, to, to_shown, kind, size, files, makes, why, after, most }]
    // An original's trash that waits for its conversion, folded into the conversion's row
    function partner(i) {
        return i.action === "convert" ? offer.items.find(t => t.after === i.n && t.state === i.state) || null : null
    }
    function folded(i) {
        return i.after !== undefined && offer.items.some(c => c.n === i.after && c.state === i.state)
    }
    group: i => { const t = partner(i); return t ? [i, t] : [i] }
    // Those that wait, then the skipped ones
    rows: offer.items.filter(i => i.state === "open" && !folded(i))
          .concat(offer.items.filter(i => i.state === "skipped" && !folded(i)))
    heading: {
        const n = openRows.length, converts = n > 0 && openRows.every(i => i.action === "convert")
        if (converts) return n === 1 ? "Claude proposes converting a picture" : "Claude proposes converting " + n + " pictures"
        return n === 1 ? "Claude proposes a change" : "Claude proposes " + n + " changes"
    }
    note: "Nothing changes before you accept, nothing is written over, and Undo (⌘Z) takes it back."
    titleElide: Text.ElideMiddle
    onOpened: i => { if (i.action !== "mkdir") win.go(folderOf(i.path), i.path) }
    look: i => ({
        glyph: { move: "folder-input", rename: "pencil", mkdir: "folder-plus", trash: "trash", convert: "image" }[i.action],
        danger: i.action === "trash", title: title(i),
        lines: [{ text: line(i), path: true }, { text: size(i) }, { text: why(i), color: c.warning }].filter(l => l.text)
    })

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
}
