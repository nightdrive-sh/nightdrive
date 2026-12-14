import QtQuick
import QtQuick.Effects
import qs
import "Carry.js" as Carry
import "Page.js" as Page
import "Rows.js" as Rows

// A block dragged with the mouse (#5095, #5096): to another place in its section, into another section, or onto a room
// in the sidebar, where it goes to the end of that room's page. BlockFrame's DragHandler tells of the drag through
// RoomPage.carried; here is where it would go, what shows it (RoomPage.mark, RoomSidebar.dropId, the chip by the
// pointer) and the edit it becomes: one change, which ⌘Z takes back. A chip (#5128) goes along its own row only, a section
// (#5129) to another place among the rows and columns.
Item {
    id: root
    required property QtObject c
    required property QtObject store
    required property Item page            // RoomPage
    required property Item sidebar         // RoomSidebar
    required property PageEdits edits
    property string key: ""                // the dragged block's, "" for none
    property var block: null
    property var chip: null                // the chip, when it is one
    property var section: null             // the section, when it is one
    property point at                      // the pointer, in the window
    property var target: null              // { room } or Carry.aim's
    readonly property bool active: key !== ""
    signal started()                       // the window's keys come here, so Esc reaches it (from Claude's field too)
    // A group of lights stands for its room's, or is one of its page: it stays there
    readonly property bool sendable: !!block && !(Page.known(store.types, block) && store.types[block.type].many)

    function took(k, phase, p) {
        if (phase === "start") start(k, p)
        else if (!active || k !== key) return          // let go of already (Esc, the page changed under it)
        else if (phase === "over") { at = p; aim() }
        else if (phase === "cancel") cancel()
        else Qt.callLater(drop)         // a drag taken away tells so only after it isn't active any more: that drops on nothing
    }
    function start(k, p) {
        const s = page.sections.find(x => Page.sectionKey(x) === k)      // one without a heading is no place for the keys
        const place = page.places.find(q => q.key === k), face = page.faceOf(place)
        if (!s && (!place || !face)) return
        section = s || null
        block = s ? null : place.block || null
        chip = s ? null : place.chip || null
        tag.glyph = s ? "layout-template" : face.glyph; tag.tint = s ? c.dim : face.glyphColor; tag.label = s ? edits.sections.nameOf(s) : face.label
        at = p
        key = k
        page.lifted = k
        started()
        aim()
    }
    function aim() {
        if (!active) return
        const room = sidebar.roomAt(at), v = page.view, p = v.mapFromItem(null, at.x, at.y)
        if (chip) {
            const q = v.mapToItem(page.ground, p.x, p.y), row = page.chipsLaidOut(), r = row[0].rect
            target = q.y < r.y - chipReach || q.y > r.y + r.height + chipReach ? null : Carry.aim(q, row, key)
        } else if (room) target = sendable && room !== page.roomId ? { room: room } : null
        else if (p.x < 0 || p.x > v.width) target = null
        else {
            const y = Math.max(0, Math.min(v.height - 1, p.y)), q = v.mapToItem(page.ground, p.x, y)
            target = section ? Carry.aimSection(q, page.laidOut(), Rows.shape(page.sections), page.sections.findIndex(s => s.id === section.id), page.ground.width)
                             : Carry.aim(q, page.laidOut(), key)
        }
        sidebar.dropId = target && target.room ? target.room : ""
        page.mark = target && target.mark ? target.mark : null
    }
    function cancel() {
        key = ""; block = null; chip = null; section = null; target = null
        page.lifted = ""; page.mark = null; sidebar.dropId = ""
    }
    function drop() {
        const t = target, k = key, r = page.room, name = tag.label, moved = chip, whole = section, secs = !t || t.room ? [] : moved ? page.chipsLaidOut() : page.laidOut()
        cancel()
        if (!t) return
        if (whole) { edits.sections.put(whole, t.side, t.section); return }
        if (moved) { edits.chips.moveTo(moved, Carry.landing(secs, k, t)); return }
        if (t.room) {
            const to = store.rooms.find(x => x.id === t.room)
            if (to) edits.undoably(["block", "send", r.id, k, to.id], name + " is in " + to.name + " now", k)
            return
        }
        const index = String(Carry.landing(secs, k, t))
        // A page of just its lights stays one (PageEdits): there a block's key is its light's id
        store.edit(r.sections ? ["block", "move", r.id, k, t.section, index] : ["light", "move", r.id, k, index], () => edits.shown(k))
    }

    // The page changed under the drag (an edit of Claude's, another computer's): its blocks are made anew, and the places
    // are others'
    Connections {
        target: root.page
        function onSectionsChanged() { root.cancel() }
        function onRoomChanged() { if (root.chip) root.cancel() }      // its row is made anew
    }
    Connections { target: root.page.view; function onContentYChanged() { root.aim() } }
    Connections { target: root.sidebar; function onScrolledToChanged() { root.aim() } }

    // Near the page's top or bottom edge it scrolls under the dragged block
    readonly property int edge: 40
    readonly property int chipReach: 40     // px over or under the row a chip still goes along it
    readonly property real pull: {
        if (!active) return 0
        const v = page.view, p = v.mapFromItem(null, at.x, at.y), y = p.y
        return p.x < 0 || p.x > v.width ? 0 : y < edge ? y - edge : y > v.height - edge ? y - (v.height - edge) : 0
    }
    Timer {
        interval: 16; repeat: true
        running: root.pull !== 0
        onTriggered: {
            const v = root.page.view, most = Math.max(0, v.contentHeight + v.bottomMargin - v.height)
            v.contentY = Math.max(0, Math.min(most, v.contentY + Math.max(-60, Math.min(60, root.pull)) / 3))
        }
    }

    // What is dragged, just right of the pointer, as Tasks' (TaskDrag)
    Item {
        id: tag
        property string glyph
        property string label
        property color tint
        visible: root.active
        x: root.at.x + 12; y: root.at.y - height / 2
        width: card.width; height: card.height
        opacity: 0.95
        RectangularShadow { anchors.fill: card; radius: card.radius; blur: 20; offset.y: 6; color: Qt.rgba(0, 0, 0, 0.6) }
        Rectangle {
            id: card
            width: Math.min(280, 40 + name.implicitWidth + 14); height: 34
            radius: 8
            color: root.c.solid
            Text {
                x: 12; width: 18
                anchors.verticalCenter: parent.verticalCenter
                textFormat: Text.PlainText
                text: Icons.g(tag.glyph); font.family: Icons.familyLight; font.pixelSize: 15
                color: tag.tint
            }
            Text {
                id: name
                x: 40; width: card.width - 40 - 14
                anchors.verticalCenter: parent.verticalCenter
                textFormat: Text.PlainText
                elide: Text.ElideRight
                text: tag.label; font.family: root.c.font; font.pixelSize: Theme.size.small
                color: root.c.title
            }
        }
    }
}
