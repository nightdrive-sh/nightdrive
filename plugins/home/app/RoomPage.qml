import QtQuick
import qs
import qs.kit
import "Page.js" as Page
import "Rows.js" as Rows

// A page (#5064, #5068): its name, how many of its lights are on, All on / All off, Add and the menu at the right, and
// the row of chips (ChipRow) and its sections of blocks under it (SectionView, Block), in rows and columns (Rows.js, #5129). It knows where the keys are (key: a
// chip's, a block's, a section's or a group's light's, Page.places) and what a key does there; the keys themselves are shell.qml's.
Item {
    id: page
    required property QtObject c
    required property QtObject store
    property var room: null
    property bool active: false           // the keys are on the page, not in the sidebar
    property bool claudeButton: false     // the button that brings Claude beside the page
    property bool claudeAsks: false       // it waits for an answer there
    signal claudeAsked()
    signal addAsked()
    signal menuAsked(point at)            // a right click on what is picked, where in the window (-1, -1: a key)
    signal buttonMenuAsked()              // the … button
    readonly property alias addButton: addButton        // their menus open under them
    readonly property alias menuButton: menuButton
    signal colourAsked(string id)
    signal picked(string key)             // a click on it: the keys come here
    signal carried(string key, string phase, point at)    // a block dragged: BlockDrag has it from here
    property string lifted: ""            // the dragged block's key
    property var mark: null               // where it would go: { x, y, width, height, frame } on the page (Carry.js)

    readonly property var lights: room ? room.lights : []
    readonly property int onCount: room ? store.onCount(room) : 0
    readonly property var sections: Page.sections(room)
    readonly property bool tiled: Page.tiled(store.types, room)      // rows among tiles: they have the cards' ground
    readonly property string roomId: room ? room.id : ""

    // Which closed sections and groups the user has opened, and which open ones closed: until the window closes
    property var open: ({})
    function toggleOpen(key) {
        const p = places.find(q => q.key === key)
        if (!p) return
        const o = Object.assign({}, open)
        o[key] = !Page.isOpen(open, key, p.kind === "section" ? p.section : undefined)
        open = o
    }

    // Where the keys are: by key, and by place for when its key goes (an edit that wrote the sections out, a block taken
    // off). A page comes with its first block picked
    readonly property var places: room ? Page.places(store.types, room, open) : []
    property string key: ""
    property int at: 0
    readonly property var place: places.length ? places[Math.max(0, Math.min(places.length - 1, at))] : null
    onRoomIdChanged: { open = ({}); list.contentY = 0; goFirst() }
    onPlacesChanged: {
        if (key === "") { goFirst(); return }
        const i = places.findIndex(p => p.key === key)
        go(i >= 0 ? i : Math.max(0, Math.min(places.length - 1, at)), true)
    }
    function go(i, quiet) {
        at = Math.max(0, i)
        key = places[at] ? places[at].key : ""
        if (!quiet) Qt.callLater(reveal)
    }
    // The chips are over the first block, a step up from it: a page doesn't come with one of them picked
    function goFirst() {
        const i = places.findIndex(p => p.kind === "block" || p.kind === "member")
        go(Math.max(0, i >= 0 ? i : places.findIndex(p => p.kind !== "chip")), true)
    }
    function goTo(k) { const i = places.findIndex(p => p.key === k); if (i >= 0) go(i) }
    // The same for anything on the page, what is closed around it opened (⌘K); false: it isn't there any more
    function show(k) {
        const p = room ? Page.places(store.types, room, true).find(q => q.key === k) : null
        if (!p) return false
        const o = Object.assign({}, open)
        if (p.section) o[Page.sectionKey(p.section)] = true
        if (p.kind === "member") o[p.block.id] = true
        open = o
        goTo(k)
        settling.left = 6
        settling.restart()
        return true
    }
    // What was just opened, or a page just come in sight, has its places only after a frame or two: in sight again then
    Timer { id: settling; property int left: 0; interval: 30; repeat: true; onTriggered: { page.reveal(); if (--left <= 0) stop() } }
    function ends(last) { go(last ? places.length - 1 : 0) }

    property var placed: ({})             // key → its Block or SectionView, each putting itself here
    function faceOf(p) {
        if (!p) return null
        if (p.kind === "member") { const b = placed[p.block.id]; return b && b.part && b.part.member ? b.part.member(p.id) : null }
        return placed[p.key] ? placed[p.key].face : null
    }
    // The sections and their blocks as they lie on the page, for a drag over them (Carry.js), and the page's own measures
    readonly property alias view: list
    readonly property alias ground: column
    // Where each section stands across the page: the columns, in what the window gives them
    readonly property int inset: list.width >= 340 ? c.rowPad : 0       // SectionView's blocks from its edges
    readonly property var slots: Rows.slots(sections, Math.floor(list.width) - 2 * inset, 2 * c.rowPad)
    function laneOf(s) { return slots[sections.findIndex(x => x.id === s.id)] }
    function laidOut() {
        const box = i => { const o = i.mapToItem(column, 0, 0); return { x: o.x, y: o.y, width: i.width, height: i.height } }
        return sections.map((s, i) => {
            const v = placed[Page.sectionKey(s)]
            if (!v) return null
            return { id: s.id, at: i, row: slots[i].row, column: slots[i].column, line: slots[i].line, rect: box(v), head: v.headed ? box(v.face) : null, open: v.open, cards: v.tiles, wide: v.lineWidth, gap: v.blockGap, count: s.blocks.length,
                     blocks: v.open ? s.blocks.map(b => placed[b.id] ? { id: b.id, rect: box(placed[b.id]) } : null).filter(b => b) : [] }
        }).filter(s => s)
    }
    function chipsLaidOut() { return chipRow.laidOut(column) }
    function partOf(p) { return !p || p.kind === "section" || p.kind === "chip" ? null : p.kind === "member" ? faceOf(p) : placed[p.key] ? placed[p.key].part : null }
    readonly property Item face: faceOf(place)        // an anchor for its menu: asked when it opens
    function rects() {
        return places.map(p => {
            const f = faceOf(p)
            if (!f) return null
            const o = f.mapToItem(column, 0, 0)
            return { x: o.x, y: o.y, width: f.width, height: f.height, lane: p.section ? laneOf(p.section) : undefined }
        })
    }
    // false: nothing that way
    function move(dx, dy) {
        const to = Page.nearest(rects(), at, dx, dy)
        if (to >= 0) go(to)
        return to >= 0
    }
    // Where ← → go to the one beside: among tiles, and along the chips
    readonly property bool inCards: !!place && (place.kind === "chip" || place.kind === "block" && Page.look(store.types, place.section, place.block) === "tile" && !Page.isOpen(open, place.key))
    // Whether ← → change it; on what has nothing to set they go to the column beside
    readonly property bool steps: !!place && (place.kind === "member" || place.kind === "block" && (place.block.type === "sensor" ? !!place.block.days && !!store.things.daily.sensors[place.block.entity] && store.things.usable(place.block.entity) : place.block.type !== "button") && Page.known(store.types, place.block))
    function reveal() {
        const r = rects()[at], room = 12
        if (!r) return
        const most = Math.max(0, list.contentHeight + list.bottomMargin - list.height)
        if (at === 0) list.contentY = 0
        else if (r.y - room < list.contentY) list.contentY = Math.max(0, r.y - room)
        else if (r.y + r.height + room > list.contentY + list.height) list.contentY = Math.min(most, r.y + r.height + room - list.height)
    }

    function activate() {
        if (!place) return
        if (place.kind === "section") toggleOpen(place.key)
        else { const b = partOf(place); if (b) b.activate() }
    }
    function step(d, toEnd) { const b = partOf(place); if (b) b.step(d, toEnd) }
    // o, and → in rows: a group's lights, a section's blocks
    function unfold() { if (place && (place.kind === "section" || (place.kind === "block" && place.block.type === "lights"))) toggleOpen(place.key) }

    AppPageHeader {
        id: head
        width: parent.width
        c: page.c
        title: page.room ? page.room.name : ""
        subtitle: !page.room ? "" : !page.lights.length ? (page.sections.length || chipRow.chips.length ? "" : "Nothing here yet")
                : page.onCount === 0 ? (page.lights.length === 1 ? "Off" : "All " + page.lights.length + " off")
                : page.onCount + " of " + page.lights.length + " on"
        AppButton {
            visible: page.lights.length > 0
            c: page.c; large: true
            glyph: "power"; label: page.onCount ? "All off" : "All on"
            compact: page.width < 520
            tip: page.onCount ? "Turn the group's lights off" : "Turn the group's lights on"; keys: "a"
            onClicked: page.store.switchRoom(page.room)
        }
        AppButton {
            id: addButton
            visible: !!page.room
            c: page.c; large: true; strong: page.room && !page.sections.length
            glyph: "plus"; label: "Add"
            compact: page.width < 520
            tip: "A light or anything else from Home Assistant"; keys: "n"
            onClicked: page.addAsked()
        }
        AppButton {
            id: menuButton
            visible: !!page.room
            c: page.c; large: true
            glyph: "ellipsis"
            tip: "Change the page"; keys: "m"
            onClicked: page.buttonMenuAsked()
        }
        ClaudeButton {
            visible: page.claudeButton
            c: page.c
            asks: page.claudeAsks
            tip: "Arrange the pages with Claude"
            onClicked: page.claudeAsked()
        }
    }

    Flickable {
        id: list
        TouchScroll { view: list }
        anchors.top: head.bottom; anchors.topMargin: 14
        anchors.bottom: parent.bottom
        anchors.left: parent.left; anchors.right: parent.right
        // A section's heading says its name where the page's does; its blocks are set in from there (SectionView.inset)
        anchors.leftMargin: head.indent - page.c.rowPad; anchors.rightMargin: anchors.leftMargin
        clip: true
        contentWidth: width
        contentHeight: column.height
        bottomMargin: 12
        boundsBehavior: Flickable.StopAtBounds
        acceptedButtons: Qt.NoButton          // a drag with the mouse is a block's; the wheel, the touchpad and a finger scroll
        Item {
            id: column
            width: list.width
            height: chipRow.height + stand.height
            readonly property Item host: page        // in the delegate `page` is its own property
            ChipRow { id: chipRow; width: column.width; page: column.host }
            property int made: 0             // itemAt tells no binding when its item comes
            readonly property var stand: {
                made
                const items = page.slots.map((s, i) => each.itemAt(i))
                return Rows.tops(page.slots, items.map(v => v ? v.height : 0), items.map(v => v ? v.lead : 0))
            }
            Repeater {
                id: each
                model: page.sections
                onItemAdded: column.made++
                onItemRemoved: column.made++
                delegate: SectionView {
                    required property var modelData
                    required property int index
                    readonly property var slot: column.host.slots[index] || { x: 0, width: 0 }
                    x: slot.x; y: chipRow.height + (column.stand.y[index] || 0)
                    width: slot.width + 2 * column.host.inset
                    page: column.host
                    section: modelData
                }
            }
        }
        // Where a dragged block would go: a line between two, or a frame around a section's heading
        Rectangle {
            visible: page.mark !== null
            readonly property var at: page.mark || { x: 0, y: 0, width: 0, height: 0, frame: false }
            x: at.x; y: at.y; width: at.width; height: at.height
            radius: at.frame ? page.c.radius : 1.5
            color: at.frame ? "transparent" : page.c.accent
            border.width: at.frame ? 2 : 0
            border.color: page.c.accent
        }
    }

    AppEmpty {
        anchors.centerIn: parent
        c: page.c
        visible: !!page.room && !page.sections.length && !chipRow.chips.length
        title: "Nothing in " + (page.room ? page.room.name : "this group") + " yet."
        text: "Press n to add a light, or anything else, from Home Assistant."
    }
}
