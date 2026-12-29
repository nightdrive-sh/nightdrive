import QtQuick
import qs
import "Rows.js" as Rows

// The timeline, or a folder's photos: rows of photos in their own shapes under their days, months or years (Rows.js).
// Only what is in sight is there: a few dozen tiles that are given other photos as the page scrolls (PhotoTile), so a
// library of any size scrolls alike. The size steps go around the photo under the pointer (GridZoom.qml).
Item {
    id: root
    required property QtObject c
    required property var store
    property var photos: []                 // newest first, `photos timeline`'s
    property int step: Rows.START
    property string file                    // the picked photo, by its path: it stays picked as others come and go
    property string away                    // the one open over the window, whose tile is empty meanwhile
    property real edge: c.pad + 16          // the photos' distance from the sides, as the page's name
    readonly property real dpr: Screen.devicePixelRatio
    signal opened(int index)
    signal menuAsked(bool photo, Item item, point at)
    readonly property PhotoMarks marks: PhotoMarks { grid: root }
    property var ghost: null                // PhotoDrag
    property bool trash: false              // what is shown is in the Trash: its days left are the headings

    readonly property int count: photos.length
    readonly property int index: { const i = lay.at.get(file); return i === undefined ? -1 : i }
    readonly property alias view: view
    readonly property alias contentY: view.contentY
    readonly property real most: Math.max(0, view.contentHeight - view.height)
    readonly property int steps: Rows.STEPS.length

    // The strip of the months at the right (MonthBars) where there is something to go through; a folder of a screenful has none
    property bool strip: false
    readonly property int stripWidth: c.compact ? 44 : 66

    // The layout ------------------------------------------------------------------------------------------------------
    property var lay: Rows.NONE
    property var list: Rows.prepare([])     // photos, gone through once
    function layOut() {
        const wide = width - 2 * edge
        let l = Rows.flow(list, wide - stripWidth, step, c.compact)
        strip = l.months.length > 6 && l.height > height * 2.2
        if (!strip) l = Rows.flow(list, wide, step, c.compact)
        lay = l
        look()
    }
    // Laid out again with the photo at the page's top staying there; at the very top it stays at the top
    function again() {
        if (held) { layOut(); toHeld(); look(); return }
        const y = view.contentY, i = y < 4 || !lay.tiles.length ? -1 : Rows.within(lay, y, y + view.height).first
        const was = i < 0 ? null : lay.tiles[i], top = was ? was.p.file : ""
        layOut()
        const now = lay.at.get(top)
        scrollTo(now === undefined ? y : lay.tiles[now].y + y - was.y)
        look()
    }
    // Photos that were just moved: where each is now, so the picked one, the marked and the open one stay what they are
    property var became: ({})
    function nowOf(f) { return !list.at.has(f) && became[f] ? became[f] : f }
    onPhotosChanged: {
        const was = list.photos, i = list.at.get(file), n = photos.length      // count may still be the old list's here
        list = Rows.prepare(photos)
        file = nowOf(file)
        // The picked one gone: the next of those that were after it, before the layout tells the viewer
        if (!list.at.has(file)) {
            let j = i === undefined ? was.length : i + 1
            while (j < was.length && !list.at.has(was[j].file)) j++
            file = j < was.length ? was[j].file : n ? photos[i === undefined ? 0 : Math.min(n - 1, i)].file : ""
        }
        again()
        marks.keep()
    }
    // Once for a change of several of these, and a window's edge being dragged
    onWidthChanged: Qt.callLater(again)
    onHeightChanged: Qt.callLater(again)
    onEdgeChanged: Qt.callLater(again)

    // The photo at the page's top, and how far the page is scrolled past its top edge: the window's place (PhotosKeep).
    // Another width lays the rows out anew, so pixels alone wouldn't do. null at the very top
    readonly property var atTop: {
        const y = view.contentY, i = y < 4 ? -1 : Rows.within(lay, y, y + view.height).first, t = lay.tiles[i]
        return held || (t ? { file: t.p.file, dy: Math.round(y - t.y) } : null)
    }
    // One put back at the start holds until the window has its size
    property var held: null
    Timer { id: holding; interval: 1500; onTriggered: root.held = null }
    function toHeld() { const i = lay.at.get(held.file); if (i !== undefined) scrollTo(lay.tiles[i].y + held.dy); return i !== undefined }

    // Another view, from its top (or where it was left: y, or at a photo: { file, dy })
    function show(list, y, picked, at) {
        held = null
        file = ""
        marks.clear()
        view.contentY = 0
        photos = list
        file = picked && lay.at.has(picked) ? picked : count ? photos[0].file : ""
        held = at || null
        if (held) holding.restart()
        if (!held || !toHeld()) { held = null; scrollTo(y || 0) }
    }
    function scrollTo(y) { view.contentY = Math.max(0, Math.min(most, y)) }

    // What is in sight, and a little more --------------------------------------------------------------------------------
    property int first: 0
    property int last: -1
    property int firstHead: 0
    property int lastHead: -1
    property real more: 200                 // px over and under the window: GridZoom takes more while the page shrinks
    onMoreChanged: look()
    function look() {
        const r = Rows.within(lay, view.contentY - more, view.contentY + view.height + more)
        slots = room(tiles, r.last - r.first + 1, 32)
        headSlots = room(heads, r.lastHead - r.firstHead + 1, 8)
        first = r.first; last = r.last; firstHead = r.firstHead; lastHead = r.lastHead
        ask.restart()
    }
    // As many tiles as it takes and no fewer until the size changes: making them costs, one not in use doesn't
    // slots and headSlots are how many are in use: every tile goes by them, so they change once, not at each one made
    property int slots: 0
    property int headSlots: 0
    function room(model, n, by) {
        if (model.count < n) model.append(Array.from({ length: Math.ceil((n - model.count) / by) * by }, () => ({ made: true })))
        return model.count
    }
    function trim() {
        const n = Math.ceil(Math.max(64, last - first + 1) / 32) * 32
        if (tiles.count > n * 2) { slots = n; tiles.remove(n, tiles.count - n) }
    }
    // The number a tile shows now: each keeps its photo for as long as that is in sight
    function numberOf(slot, from, n) { const r = (slot - from) % n; return slot >= n ? -1 : from + (r < 0 ? r + n : r) }
    ListModel { id: tiles }
    ListModel { id: heads }

    // Those in sight without a thumbnail are drawn before the rest
    Timer { id: ask; interval: 250; onTriggered: root.store.want(root.photos.slice(root.first, root.last + 1)) }

    // Moving ----------------------------------------------------------------------------------------------------------
    function inSight(i) { const t = lay.tiles[i]; return !!t && t.y + t.h > view.contentY + 8 && t.y < view.contentY + view.height - 8 }
    function pick(i) {
        if (i < 0 || i >= count) return
        file = photos[i].file
        reveal(i)
    }
    function reveal(i) {
        const t = lay.tiles[i], over = i === 0 ? t.y : 34
        if (t.y - over < view.contentY) scrollTo(t.y - over)
        else if (t.y + t.h + 12 > view.contentY + view.height) scrollTo(t.y + t.h + 12 - view.height)
    }
    // From the picked photo; gone far by the strip or the wheel, from what is in sight there rather than back to it
    function from() {
        if (index >= 0 && inSight(index)) return index
        const r = Rows.within(lay, view.contentY, view.contentY + view.height)
        for (let i = r.first; i <= r.last; i++) if (lay.tiles[i].y >= view.contentY) return -1 - i
        return -1 - r.first
    }
    function move(d) { const i = from(); pick(i < 0 ? -1 - i : Math.max(0, Math.min(count - 1, i + d))) }
    function moveRow(d) { const i = from(); pick(i < 0 ? -1 - i : Rows.beside(lay, i, d)) }
    function page(d) { glide.stop(); glide.to = Math.max(0, Math.min(most, view.contentY + d * view.height * 0.85)); glide.start() }
    NumberAnimation { id: glide; target: view; property: "contentY"; duration: 180; easing.type: Easing.OutCubic }

    function zoom(d) { zoomer.to(zoomer.going() + d) }
    function zoomTo(n) { zoomer.to(n) }
    readonly property alias zoomer: zoomer

    // A photo's place in this item, for the viewer that grows out of it; null when it is out of sight
    function place(i) {
        const t = lay.tiles[i]
        return t && inSight(i) ? Qt.rect(edge + t.x, t.y - view.contentY, t.w, t.h) : null
    }

    clip: true
    Flickable {
        id: view
        anchors.fill: parent
        contentWidth: width
        contentHeight: Math.max(height, root.lay.height)
        boundsBehavior: Flickable.StopAtBounds
        flickableDirection: Flickable.VerticalFlick
        acceptedButtons: Qt.NoButton            // a drag with the mouse is a photo's; the wheel, the touchpad and a finger scroll
        onContentYChanged: root.look()
        TouchScroll { view: view }
        transform: zoomer.moves

        GridMouse {
            id: mouse
            grid: root
            ghost: root.ghost
            width: view.width
            height: view.contentHeight
            onMenuAsked: (photo, at) => root.menuAsked(photo, mouse, at)
        }
        Item {
            x: root.edge
            Repeater {
                model: tiles
                PhotoTile {
                    required property int index
                    readonly property int number: root.numberOf(index, root.first, root.slots)
                    grid: root
                    spot: number >= 0 && number <= root.last ? root.lay.tiles[number] || null : null
                }
            }
            Repeater {
                model: heads
                PhotoHeading {
                    required property int index
                    readonly property int number: root.numberOf(index, root.firstHead, root.headSlots)
                    c: root.c
                    spot: number >= 0 && number <= root.lastHead ? root.lay.heads[number] || null : null
                }
            }
            Rectangle {
                readonly property var spot: root.lay.tiles[mouse.over] || null
                visible: spot !== null && spot.p.file !== root.away
                x: spot ? spot.x : 0; y: spot ? spot.y : 0; width: spot ? spot.w : 0; height: spot ? spot.h : 0
                radius: root.lay.size > 60 ? 5 : 0
                color: Qt.rgba(1, 1, 1, 0.07)
            }
            // The picked one: a frame just outside it, the window's ground between. While photos are marked it is white (dark
            // on a light ground): the theme's colour is then the marks' (PhotoTile), and the two frames can be on one photo
            Rectangle {
                readonly property color line: !root.marks.count ? root.c.primary : root.c.solid.hslLightness > 0.5 ? "#1a1a1a" : "#ffffff"
                readonly property var spot: root.lay.tiles[root.index] || null
                readonly property int off: root.lay.size > 60 ? 4 : 2
                visible: spot !== null && spot.p.file !== root.away
                x: spot ? spot.x - off : 0; y: spot ? spot.y - off : 0
                width: spot ? spot.w + off * 2 : 0; height: spot ? spot.h + off * 2 : 0
                radius: root.lay.size > 60 ? 5 + off : 2
                color: "transparent"
                border.width: 2
                border.color: root.c.keyboard && root.activeFocus ? line : Qt.rgba(line.r, line.g, line.b, 0.7)
            }
        }
    }
    GridZoom { id: zoomer; anchors.fill: parent; grid: root }
}
