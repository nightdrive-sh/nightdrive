import QtQuick
import qs
import qs.kit
import "Page.js" as Page
import "Rows.js" as Rows

// A page's sections moved among its rows and columns by hand (#5129): their rows in the menu (Move…, a new column, a new
// row, the column's width) and the keys' steps. The places are Rows.js's, the change `nighthome section put` and `share`.
// PageEdits.qml has the page's menus and sends here what is a section's.
Item {
    id: root
    required property Item edits          // PageEdits
    readonly property QtObject c: edits.c
    readonly property QtObject store: edits.store
    readonly property Item page: edits.page
    readonly property bool asking: moveMenu.shown || shareMenu.shown

    // What a section without a name goes by: what is in it
    function nameOf(s) {
        if (s.title) return s.title
        const b = s.blocks[0]
        return b ? edits.nameOf({ kind: "block", block: b }) + (s.blocks.length > 1 ? " and " + (s.blocks.length - 1) + " more" : "") : "The empty section"
    }
    function placeOf(s) { return page.sections.findIndex(x => x.id === s.id) }
    // The keys stay where they were: on the section's heading, or on the block they were on
    function put(s, side, to) { store.edit(["section", "put", edits.room.id, s.id, side, to], () => Qt.callLater(page.reveal)) }
    function step(s, dx, dy) {
        const t = Rows.step(Rows.shape(page.sections), placeOf(s), dx, dy)
        if (t === "full") edits.toast.show("A row has at most " + Rows.MAX_COLUMNS + " columns")
        else if (t) put(s, t.side, page.sections[t.to].id)
    }
    // A new section beside s, without asking a name: n fills it, r names it
    function add(s, side) {
        const rows = Rows.shape(page.sections), at = Rows.at(rows, placeOf(s))
        if (side === "right" && rows[at.r].length >= Rows.MAX_COLUMNS) { edits.toast.show("A row has at most " + Rows.MAX_COLUMNS + " columns"); return }
        store.edit(["section", "add", edits.room.id, "", side, s.id], id => root.edits.shown("s:" + id))
    }

    // Anywhere on the page, found by name: a step that way first
    function move(s, anchor) {
        const all = page.sections, rows = Rows.shape(all), i = placeOf(s), list = []
        const steps = [["Up", "⌥⇧↑", "arrow-up", 0, -1], ["Down", "⌥⇧↓", "arrow-down", 0, 1], ["Left", "⌥⇧←", "arrow-left", -1, 0], ["Right", "⌥⇧→", "arrow-right", 1, 0]]
        for (const [text, keys, glyph, dx, dy] of steps) {
            const t = Rows.step(rows, i, dx, dy)
            if (t && t !== "full") list.push({ text: text, keys: keys, glyph: glyph, section: "A step", run: () => root.put(s, t.side, all[t.to].id) })
        }
        const sides = [["under", "Under", "arrow-down-to-line"], ["over", "Over", "arrow-up-to-line"], ["right", "In a new column, right of", "between-vertical-start"],
                       ["left", "In a new column, left of", "between-vertical-start"]]
        for (const [side, title, glyph] of sides) all.forEach((o, j) => {
            if (j === i || Rows.still(rows, i, side, j)) return
            const row = rows[Rows.at(rows, j).r]
            if (row.length === 1 && (side === "under" || side === "over")) return            // the same as a row of its own there
            if ((side === "right" || side === "left") && !Rows.roomy(rows, i, j)) return
            list.push({ text: nameOf(o), glyph: glyph, section: title, run: () => root.put(s, side, o.id) })
        })
        rows.forEach((row, r) => {
            const o = row[0][0], names = row.map(col => nameOf(all[col[0]])).join(" | ")
            if (!r && !Rows.still(rows, i, "above", o)) list.push({ text: "First on the page", glyph: "between-horizontal-start", section: "In a row of its own", run: () => root.put(s, "above", all[o].id) })
            if (!Rows.still(rows, i, "below", o)) list.push({ text: "Under " + names, glyph: "between-horizontal-start", section: "In a row of its own", run: () => root.put(s, "below", all[o].id) })
        })
        moveMenu.title = "Move " + nameOf(s)
        moveMenu.open(anchor || page, list, 0)
    }

    function columned(s) { const rows = Rows.shape(page.sections), at = Rows.at(rows, placeOf(s)); return !!at && rows[at.r].length > 1 }
    // The column's width, as the row's shares would be with each
    function widen(s, anchor) {
        if (!columned(s)) { edits.toast.show("It has its row to itself: a column's width is beside others"); return }
        const r = edits.room, all = page.sections, rows = Rows.shape(all), at = Rows.at(rows, placeOf(s))
        const shares = rows[at.r].map(col => Rows.shareOf(all, col)), now = shares[at.c], list = []
        for (let n = 1; n <= Rows.MAX_SHARE; n++)
            list.push({ text: shares.map((v, j) => j === at.c ? n : v).join(" : "), keys: String(n), glyph: "check", dot: n === now ? "" : "transparent",
                        run: () => { if (n !== now) root.store.edit(["section", "share", r.id, s.id, String(n)], () => Qt.callLater(root.page.reveal)) } })
        shareMenu.title = "How wide the column of " + nameOf(s) + " is"
        shareMenu.open(anchor || page, list, now - 1)
    }

    // The section's rows in the page's menu, as PageEdits.rows() takes them
    function rows(s, title, row) {
        if (page.sections.length > 1) row(title, "Move…", "move", () => root.move(s, root.edits.anchor))
        row(title, "New column beside", "between-vertical-start", () => root.add(s, "right"))
        row(title, "New section under it", "arrow-down-to-line", () => root.add(s, columned(s) ? "under" : "below"))
        if (columned(s)) {
            row(title, "New row under", "between-horizontal-start", () => root.add(s, "below"))
            row(title, "The column's width…", "move-horizontal", () => root.widen(s, root.edits.anchor))
        }
    }

    AppMenu {
        id: moveMenu
        c: root.c
        menuWidth: 320
        onPicked: item => item.run()
        onClosed: root.edits.closed()
    }
    AppMenu {
        id: shareMenu
        c: root.c
        menuWidth: 260
        rowHeight: 32
        search: false
        hint: "The row's columns, this one changed"
        keyFilter: e => {
            const i = items.findIndex(x => x.keys === e.text)
            if (e.text === "j") shareMenu.move(1)
            else if (e.text === "k") shareMenu.move(-1)
            else if (e.text === "w") shareMenu.close()
            else if (i >= 0) shareMenu.pick(i, 0)
            else return
            e.accepted = true
        }
        onPicked: item => item.run()
        onClosed: root.edits.closed()
    }
}
