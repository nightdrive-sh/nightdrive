import QtQuick
import qs
import qs.kit
import "Groups.js" as Groups
import "Page.js" as Page

// Several lights as one (#5068): a press turns them all on or off, the slider dims those that are on (all of them when
// none is), and its chevron opens the lights under it. Without a list of its own it stands for the page's lights.
// Opened among cards it takes the section's whole width, so its lights are rows in it, on one ground with it.
Rectangle {
    id: root
    required property QtObject c
    required property QtObject store
    required property var room
    required property var block
    property bool card: false
    property bool grounded: false
    property bool selected: false
    property bool active: false
    property bool open: false
    property string pickedMember: ""     // the light of it the keys are on
    signal clicked()
    signal menuAsked(point at)
    signal openToggled()
    signal carried(string phase, point at)
    signal memberClicked(string id)
    signal memberMenuAsked(string id, point at)
    signal colourAsked(string id)
    readonly property var ids: Page.entities(store.types, room, block)
    readonly property var now: Groups.together(store.lights, ids)      // { on, bright, dimmable, usable, lit, of }
    readonly property Item face: head
    function member(id) { for (let i = 0; i < members.count; i++) if (members.itemAt(i) && members.itemAt(i).entity === id) return members.itemAt(i); return null }
    readonly property bool panel: open && (card || grounded)
    color: panel ? c.raised : "transparent"
    radius: c.radius
    implicitHeight: head.height + (open ? list.height + (panel ? 6 : 0) : 0)
    height: implicitHeight

    function lit() { const on = ids.filter(id => { const s = store.stateOf(id); return s && s.on }); return on.length ? on : ids }
    function activate() { store.switchLights(ids, !now.on) }
    function step(d, toEnd) { if (now.usable) store.setBright(lit(), Groups.stepped(now, d, toEnd)) }

    BlockFrame {
        id: head
        width: parent.width
        c: root.c
        card: root.card && !root.open
        grounded: root.grounded && !root.open
        selected: root.selected
        active: root.active
        usable: root.now.usable
        lit: root.now.on
        glyph: root.block.glyph || "lamp-ceiling"
        glyphColor: root.now.on ? Theme.caution : root.c.faint
        label: root.block.name || (root.block.entities ? "Lights" : "All lights")
        note: !root.ids.length ? "No lights yet" : !root.now.usable ? "Unavailable"
            : (root.now.lit ? root.now.lit + " of " + root.now.of + " on" : root.now.of + " lights, all off")
        value: !root.now.usable ? "" : !root.now.on ? "Off" : root.now.dimmable ? Math.round(root.now.bright * 100) + " %" : "On"
        stretch: root.now.usable && root.now.dimmable
        onPressed: root.activate()
        onClicked: root.clicked()
        onMenuAsked: at => root.menuAsked(at)
        onCarried: (phase, at) => root.carried(phase, at)
        Brightness {
            visible: head.stretch
            c: root.c; track: head.track
            width: Math.min(head.card || root.block.look === "slider" ? Infinity : 360, head.controlsWidth - fold.width - 4)
            anchors.verticalCenter: parent.verticalCenter
            value: root.now.on ? root.now.bright : 0
            onChosen: p => { root.clicked(); root.store.setBright(root.lit(), p) }
        }
        AppIconButton {
            id: fold
            c: root.c; glyph: root.open ? "chevron-up" : "chevron-down"; glyphSize: 15; tipAlign: "right"
            tip: root.open ? "Close" : "Its lights"; keys: "o"
            onClicked: { root.clicked(); root.openToggled() }
        }
    }
    Column {
        id: list
        anchors.top: head.bottom
        width: parent.width
        visible: root.open
        Repeater {
            id: members
            model: root.open ? root.ids : []
            delegate: LightBlock {
                required property string modelData
                width: list.width
                c: root.c
                store: root.store
                room: root.room
                block: ({ id: modelData, type: "light", entity: modelData, name: (root.room.lights.find(l => l.id === modelData) || {}).name })
                indent: 24
                movable: false
                selected: root.active && root.pickedMember === modelData
                active: root.active && selected
                onClicked: root.memberClicked(modelData)
                onMenuAsked: at => root.memberMenuAsked(modelData, at)
                onColourAsked: root.colourAsked(modelData)
            }
        }
    }
}
