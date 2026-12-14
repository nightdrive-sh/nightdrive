import QtQuick
import qs
import qs.kit
import "Page.js" as Page
import "RoomOrder.js" as Order
import "Rows.js" as Rows
import "Carry.js" as Carry

// Changing a page by hand (#5068): Add's menu of everything Home Assistant has, the menu of what is picked (m, or a
// right click), and the renames, moves and removals the keys do too. Everything here works without Claude. A page that
// shows just its lights keeps doing so: their edits go to `nighthome light`, and only what needs sections (another kind
// of block, cards, a second section) writes them out (lib/sections.py).
Item {
    id: root
    required property QtObject c
    required property QtObject store
    required property Item page           // RoomPage
    required property AppPrompt prompt
    required property IconPanel icons     // a block's
    required property RoomLook roomLook   // a group's, with its colour
    property ListSlide roomSlide: null    // the sidebar's: a room moved with the keys slides there (#5162)
    required property ColourPanel colours
    required property AppToast toast
    property bool inPage: false           // the keys are on the page: the menu is of what is picked there too
    property bool held: false             // a question is up: a menu whose rows come only now isn't opened over it
    readonly property var room: page.room
    readonly property var place: inPage ? page.place : null
    readonly property bool plain: !!room && !room.sections       // just its lights
    readonly property bool asking: addMenu.shown || menu.shown || widthMenu.shown || lookMenu.shown || chips.asking || sections.asking
    signal removeRoomAsked()
    signal roomAsked(string id)           // a change taken back was in another room: that one shows
    signal shown(string key)              // what was added: the keys go there
    signal closed()

    // ⌘Z and ⇧⌘Z: the last change of any room, by hand or Claude's, from the list nighthome keeps (lib/history.py), so
    // they reach past a restart of the window. It says what it was and shows the room it was in
    property var keyOf: ({})              // a change's id → the key of what it took away, to go back to
    function turn(back, version) {
        toast.hide()
        store.turn(back, version, t => {
            const here = room && t.rooms.indexOf(room.id) >= 0
            const there = here ? "" : t.rooms.find(id => root.store.rooms.some(r => r.id === id)) || ""
            if (there) roomAsked(there)
            if (back && here && keyOf[t.id]) shown(keyOf[t.id])
            toast.show((back ? "Undone: " : "Done again: ") + t.what)
        }, why => toast.show(why.charAt(0).toUpperCase() + why.slice(1)))
    }
    // An edit that takes something away, said with Undo beside it: that very change, whatever came after
    function undoably(args, text, key) {
        store.edit(args, (added, version) => {
            if (!version) return
            keyOf[version] = key
            toast.show(text, { action: "Undo", run: () => root.turn(true, version) })
        })
    }

    readonly property alias chips: chips
    ChipEdits { id: chips; anchors.fill: parent; edits: root }
    readonly property alias sections: sections
    SectionEdits { id: sections; anchors.fill: parent; edits: root }

    function nameOf(p) {
        if (p.kind === "chip") return chips.nameOf(p.chip)
        if (p.kind === "section") return p.section.title || "The section"
        if (p.kind === "member") return store.nameOf(room, room.lights.find(l => l.id === p.id) || { id: p.id })
        if (p.block.type === "lights") return p.block.name || (p.block.entities ? "Lights" : "All lights")
        return Page.known(store.types, p.block) ? store.nameOf(room, { id: p.block.entity, name: p.block.name }) : p.block.name || p.block.type
    }
    function isLight(p) { return p.kind === "member" || (p.kind === "block" && p.block.type === "light") }
    function lightOf(p) { return p.kind === "member" ? p.id : p.block.entity }

    // What every block of the page shows already, left out of Add
    function here() {
        const have = {}
        for (const s of page.sections) for (const b of s.blocks) if (b.type !== "lights" && b.entity) have[b.entity] = true
        return have
    }
    function near(d) { return d.area !== "" && (d.area === room.area || d.area === room.name) }
    function rowOf(d) {
        return { text: d.name, detail: [near(d) ? "" : d.area, d.detail].filter(t => t).join(" · ") || (store.types[d.type] || {}).label || "",
                 glyph: d.type === "light" && !d.on ? "lightbulb-off" : (store.types[d.type] || {}).glyph, tint: d.type === "light" && d.on ? Theme.caution : "",
                 section: near(d) ? "In " + (room.area || room.name) : "Everything in Home Assistant", device: d }
    }
    function sorted(list) {
        const order = Object.keys(store.types)
        return list.sort((a, b) => (near(b) ? 1 : 0) - (near(a) ? 1 : 0) || order.indexOf(a.type) - order.indexOf(b.type) || a.name.localeCompare(b.name))
    }

    // Anything Home Assistant has that the page doesn't show yet: the room's own area first, lights before the rest
    function add() {
        if (!room) return
        const r = room, sec = place && place.section ? place.section.id : ""
        store.loadAll(() => {
            if (root.held || !root.room || root.room.id !== r.id) return
            const have = here(), rows = sorted(store.all.filter(d => store.types[d.type] && !have[d.id])).map(rowOf)
            for (const row of rows) row.run = () => root.put(r, sec, row.device)
            const first = [{ text: "New section", glyph: "heading", section: "The page", run: () => root.newSection() },
                           { text: "Chip…", detail: "Under the title", glyph: "rectangle-ellipsis", section: "The page", run: () => root.chips.add() }]
            if (r.lights.length) first.unshift({ text: "All its lights as one", glyph: "lamp-ceiling", section: "The page",
                                                 run: () => root.store.edit(["block", "add", r.id, sec, "lights"], id => root.shown(id)) })
            addMenu.title = "Add to " + r.name
            under(addMenu, page.addButton, first.concat(rows), first.length)
        })
    }
    function put(r, sec, d) {
        if (d.type === "light" && !r.sections) store.edit(["light", "add", r.id, d.id], () => root.shown(d.id))
        else store.edit(["block", "add", r.id, sec, d.type, d.id], id => root.shown(id))
    }
    function addToGroup(p) {
        const r = room, ids = Page.entities(store.types, r, p.block)
        store.loadAll(() => {
            if (root.held) return
            const rows = sorted(store.all.filter(d => d.type === "light" && ids.indexOf(d.id) < 0)).map(rowOf)
            for (const row of rows) row.run = () => root.store.edit(["block", "light", r.id, p.block.id, "add", row.device.id])
            addMenu.title = "Add to " + nameOf(p)
            under(addMenu, page.addButton, rows)
        })
    }

    function rename() {
        const p = place, r = room
        if (!r) return
        if (!p) { prompt.ask("Rename the group", r.name, name => root.store.edit(["room", "rename", r.id, name])); return }
        if (p.kind === "chip") { chips.rename(p.chip); return }
        if (p.kind === "section") { renameSection(p.section); return }
        if (p.kind === "member" && !r.lights.some(l => l.id === p.id)) { toast.show("A light of another group: rename it there"); return }
        const shownAs = nameOf(p), entry = p.kind === "member" ? r.lights.find(l => l.id === p.id) : p.block
        // ⏎ on the name as it was changes nothing: Home Assistant's, shown shortened, isn't made the block's own
        prompt.ask("Rename " + (isLight(p) ? "the light" : "it"), shownAs, name => {
            if (!entry.name && name === shownAs) return
            root.store.edit(p.kind === "member" || root.plainly(r, p) ? ["light", "rename", r.id, lightOf(p), name] : ["block", "rename", r.id, p.block.id, name])
        }, -1, p.block.type === "lights" ? "" : "Empty: Home Assistant's name. It changes only in Home.")
    }
    function plainly(r, p) { return !r.sections && isLight(p) }
    function newSection() {
        const r = room
        prompt.ask("New section", "", name => { if (name) root.store.edit(["section", "add", r.id, name], id => root.shown("s:" + id)) })
    }
    function renameSection(s) {
        const r = room
        prompt.ask("Rename the section", s.title || "", name => root.store.edit(["section", "rename", r.id, s.id, name]), -1, "Empty: no heading.")
    }

    function remove() {
        const p = place, r = room
        if (!r) return
        if (!p) { removeRoomAsked(); return }
        if (p.kind === "chip") { chips.remove(p.chip); return }
        const name = nameOf(p)
        if (p.kind === "section") { removeSection(p.section); return }
        if (p.kind === "member") undoably(["block", "light", r.id, p.block.id, "remove", p.id], name + " is out of " + nameOf({ kind: "block", block: p.block }), p.key)
        else undoably(plainly(r, p) ? ["light", "remove", r.id, p.block.entity] : ["block", "remove", r.id, p.block.id], name + " is out of " + r.name, p.key)
    }
    function removeSection(s) { undoably(["section", "remove", room.id, s.id], (s.title || "The section") + " is out of " + room.name, Page.sectionKey(s)) }

    // ⌥↑ ⌥↓: a block among its section's, and over its edge into the next one; a section among the page's; a room,
    // under the next heading too
    function moveRoom(id, to, group) { store.edit(["room", "move", id, String(to), group]) }
    function move(d) {
        const p = place, r = room
        if (!r) return
        if (!p) {
            const to = Order.step(store.rooms, r.id, d)
            if (!to) return
            if (roomSlide) roomSlide.remember(r.id)
            moveRoom(r.id, to.to, to.group)
        } else if (p.kind === "section") {
            sections.step(p.section, 0, d)
        } else if (p.kind === "block") {
            const to = Page.moved(r, p, d, page.slots)
            if (to) store.edit(plainly(r, p) ? ["light", "move", r.id, p.block.entity, String(to.index)] : ["block", "move", r.id, p.block.id, to.section, String(to.index)],
                               () => Qt.callLater(page.reveal))
        }
    }

    // ⌥← ⌥→: a chip along its row, a section to the column there, a tile along its line and past its end, as any block,
    // into the column beside, level with where it was
    function moveAlong(d) {
        const p = place, r = room
        if (!p) return
        if (p.kind === "chip") { chips.move(p.chip, d); return }
        if (p.kind === "section") { sections.step(p.section, d, 0); return }
        if (p.kind !== "block" || !r.sections) return
        const laid = page.laidOut(), i = page.sections.findIndex(s => s.id === p.section.id), own = laid.find(s => s.id === p.section.id)
        const me = own ? own.blocks.findIndex(b => b.id === p.block.id) : -1
        if (me < 0) return
        const r0 = own.blocks[me].rect, to = Page.nearest(own.blocks.map(b => b.rect), me, d, 0)
        let t = to >= 0 ? { section: own.id, index: to } : null
        if (!t) {
            const there = Rows.beside(page.slots, i, d), secs = laid.filter(s => there.indexOf(s.at) >= 0)
            if (secs.length) t = Carry.aim({ x: d > 0 ? secs[0].rect.x : secs[0].rect.x + secs[0].rect.width, y: r0.y + r0.height / 2 }, secs, p.key)
        }
        if (t) store.edit(["block", "move", r.id, p.block.id, t.section, String(t.index)], () => Qt.callLater(page.reveal))
    }
    // ⌥⇧ and an arrow: the whole section of what is picked, one without a heading too
    function moveSection(dx, dy) { if (place && place.section && room.sections) sections.step(place.section, dx, dy) }

    function tint() {
        if (place && isLight(place)) showColours(lightOf(place))
    }
    function showColours(id) {
        const own = room.lights.find(l => l.id === id)
        if (!colours.show(id, store.nameOf(room, own || { id: id }))) toast.show("This light has no colours to set")
    }

    // How many cards wide the picked one is (#5088). In rows there is nothing to widen
    function widen(anchor) {
        const p = place, r = room
        if (!p) return
        if (p.kind === "section") { sections.widen(p.section, anchor); return }
        if (p.kind !== "block") { toast.show(p.section && p.section.view === "cards" ? "Pick a card to change its width" : "Only a tile has a width: m › Look, or As cards"); return }
        if (!Page.known(store.types, p.block)) { toast.show("It needs a newer Home to be changed"); return }
        if (Page.look(store.types, p.section, p.block) !== "tile") { toast.show("Only a tile has a width: m › Look makes it one"); return }
        const now = p.block.width || 1
        const row = (w, text, key) => ({ text: text, keys: key, width: w, dot: w === now ? "" : "transparent", glyph: "check",
                                         run: () => { if (w !== now) root.store.edit(["block", "width", r.id, p.block.id, String(w)], () => Qt.callLater(page.reveal)) } })
        const rows = [1, 2, 3, 4, 5].map(n => row(n, n === 1 ? "One card" : n + " cards", String(n))).concat([row("full", "The whole section", "f")])
        widthMenu.title = "How wide " + nameOf(p) + " is"
        widthMenu.open(anchor || page, rows, rows.findIndex(x => x.width === now))
    }

    // How the picked block is drawn (#5099): the looks its type may take, the one it has checked. The section's own
    // is kept as none, so the block follows a change of the section's view; a sensor's curve or its days are chosen here too
    function restyle(anchor) {
        const p = place, r = room
        if (!p || p.kind !== "block" || !Page.known(store.types, p.block)) return
        const b = p.block, now = Page.look(store.types, p.section, b), plain = p.section.view === "cards" ? "tile" : "row"
        const edit = args => root.store.edit(args, () => Qt.callLater(page.reveal))
        // A check before the one it has, as Width's: the dot's place stays empty before the rest
        const sensor = b.type === "sensor"
        const rows = Page.looks(store.types, b).map(l => ({ text: store.looks[l] || l, glyph: "check", section: sensor ? "Drawn as" : "",
            dot: l === now ? "" : "transparent", look: l,
            run: () => { if (l !== now) edit(["block", "look", r.id, b.id].concat(l === plain ? [] : [l])) } }))
        const shows = b.days ? "days" : b.graph ? "graph" : ""
        if (sensor) for (const [what, text] of [["", "The value"], ["graph", "Its last day as a curve"], ["days", "Its last 7 days as bars"]]) {
            if (what === "days" && !counts(b)) continue
            rows.push({ text: text, glyph: "check", section: "Shows", dot: shows === what ? "" : "transparent",
                        run: () => { if (shows !== what) edit(["block", what || shows, r.id, b.id, what ? "on" : "off"]) } })
        }
        lookMenu.title = "How " + nameOf(p) + " looks"
        lookMenu.open(anchor || page, rows, Math.max(0, rows.findIndex(x => x.look === now)))
    }

    // Whether its days can be shown: Home Assistant has sums of them (the watch's `daily`), or they are already
    function counts(b) { const t = store.things.states[b.entity]; return !!b.days || !!t && !!t.daily }

    // The menu: what is picked, its section, the page
    function rows() {
        const r = room, p = place, out = []
        const row = (section, text, glyph, run, more) => out.push(Object.assign({ section: section, text: text, glyph: glyph, run: run }, more || {}))
        const edit = args => root.store.edit(args)
        if (p && p.kind === "chip") chips.rows(p.chip, row)
        else if (p && p.kind !== "section") {
            const name = nameOf(p), b = p.block, ok = Page.known(store.types, b), light = isLight(p) ? store.stateOf(lightOf(p)) : null
            if (ok) row(name, "Rename…", "pencil", () => root.rename(), { keys: "r" })
            if (light && (light.coloured || light.warm)) row(name, "Colour…", "palette", () => root.tint(), { keys: "t" })
            if (p.kind === "member") row(name, "Take it out of these lights", "x", () => root.remove(), { keys: "d" })
            else {
                if (ok) row(name, "Icon…", "shapes", () => root.icons.ask("An icon for " + name, b.glyph || store.types[b.type].glyph, g => edit(["block", "glyph", r.id, b.id, g])))
                if (ok && b.type === "lights") row(name, "Add a light to it…", "plus", () => root.addToGroup(p))
                // Width beside Look, the two that shape the block, before its switches (#5139)
                if (ok) row(name, "Look…", "layout-template", () => root.restyle(root.anchor))
                if (ok && Page.look(store.types, p.section, b) === "tile") row(name, "Width…", "move-horizontal", () => root.widen(root.anchor), { keys: "w" })
                if (ok && b.type === "sensor") row(name, "Its last day as a curve", "activity", () => edit(["block", "graph", r.id, b.id, b.graph ? "off" : "on"]), { checked: !!b.graph })
                if (ok && b.type === "sensor" && counts(b)) row(name, "Its last 7 days as bars", "chart-column", () => edit(["block", "days", r.id, b.id, b.days ? "off" : "on"]), { checked: !!b.days })
                if (store.things.trusted.indexOf(b.entity) >= 0) row(name, "Ask before it runs", "shield", () => root.store.things.distrust(b.entity), { checked: false })
                row(name, "Take it off the page", "x", () => root.remove(), { keys: "d" })
            }
        }
        if (p && p.section) {
            const s = p.section, title = s.title ? "Section " + s.title : "This section"
            const cards = s.view === "cards"
            row(title, "As cards", "layout-grid", () => edit(["section", "view", r.id, s.id, cards ? "rows" : "cards"]), { checked: cards })
            row(title, "Closed until opened", "chevrons-down-up", () => edit(["section", "closed", r.id, s.id, s.closed ? "off" : "on"]), { checked: !!s.closed })
            row(title, s.title ? "Rename…" : "Name…", "heading", () => root.renameSection(s))
            sections.rows(s, title, row)
            if (r.sections) row(title, "Remove", "trash-2", () => root.removeSection(s))
        }
        row(r.name, "Add…", "plus", () => root.add(), { keys: "n" })
        row(r.name, "Chip…", "rectangle-ellipsis", () => root.chips.add())
        row(r.name, "New section…", "heading", () => root.newSection())
        row(r.name, "Rename…", "pencil", () => root.prompt.ask("Rename the group", r.name, name => edit(["room", "rename", r.id, name])), p ? {} : { keys: "r" })
        row(r.name, "Icon…", "shapes", () => root.roomLook.ask(r))
        row(r.name, "Heading in the sidebar…", "list", () => root.prompt.ask("The heading over " + r.name, r.group || "", name => edit(["room", "group", r.id, name]), -1,
                                                                              "Groups beside each other with the same heading share it. Empty: none."))
        row(r.name, "Remove…", "trash-2", () => root.removeRoomAsked(), p ? {} : { keys: "d" })
        return out
    }
    // anchor: what is picked (a block, a room's row in the sidebar); none: the page's … button. at: a right click's place
    // in the window, where the menu opens, its corner at the pointer, and Look's and Width's after it (#5099)
    property Item anchor: null
    function openMenu(anchor, at) {
        if (!room) return
        // From the … button, Look and Width open at what is picked, not where an earlier right click was
        if (!anchor) { root.anchor = page.face; under(menu, page.menuButton, rows(), -1); return }
        if (at && at.x >= 0) {
            const p = root.mapFromItem(null, at.x, at.y)
            spot.x = p.x - 24; spot.y = p.y         // AppMenu puts its card 24 px right of the anchor's left (offsetX)
            anchor = spot
        }
        root.anchor = anchor
        menu.offsetX = 24
        menu.open(anchor, rows(), -1)
    }
    Item { id: spot; width: 0; height: 0 }
    // Under a button of the page's header, its right edge at the button's. Never anchored to the page itself: with no
    // room under that, the menu went to the window's top, over the header or far from the button (#5093). In a narrow window's list
    // of rooms the page is hidden, buttons and all: in the middle then
    function under(which, button, list, at) {
        which.offsetX = button.width - which.menuWidth
        which.open(button.visible ? button : null, list, at)
    }

    AppMenu {
        id: addMenu
        c: root.c
        menuWidth: 360
        onPicked: item => item.run()
        onClosed: root.closed()
    }
    AppMenu {
        id: menu
        c: root.c
        menuWidth: 300
        maxRows: Math.max(6, Math.min(17, Math.floor((root.height - 80) / rowHeight)))     // whole, or scrolled in a low window
        rowHeight: 32
        search: false
        // The app's own letters move in it as on the page
        keyFilter: e => {
            if (e.text === "j") menu.move(1)
            else if (e.text === "k") menu.move(-1)
            else if (e.text === "m") menu.close()
            else return
            e.accepted = true
        }
        onPicked: item => item.run()
        onClosed: root.closed()
    }
    AppMenu {
        id: lookMenu
        c: root.c
        menuWidth: 260
        rowHeight: 32
        search: false
        keyFilter: e => {
            if (e.text === "j") lookMenu.move(1)
            else if (e.text === "k") lookMenu.move(-1)
            else return
            e.accepted = true
        }
        onPicked: item => item.run()
        onClosed: root.closed()
    }
    AppMenu {
        id: widthMenu
        c: root.c
        menuWidth: 240
        rowHeight: 32
        search: false
        hint: "Never wider than its section"
        // 1–5 and f pick at once
        keyFilter: e => {
            const i = items.findIndex(x => x.keys === e.text)
            if (e.text === "j") widthMenu.move(1)
            else if (e.text === "k") widthMenu.move(-1)
            else if (e.text === "w") widthMenu.close()
            else if (i >= 0) widthMenu.pick(i, 0)
            else return
            e.accepted = true
        }
        onPicked: item => item.run()
        onClosed: root.closed()
    }
}
