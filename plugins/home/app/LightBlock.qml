import QtQuick
import qs
import "Groups.js" as Groups

// One light: its bulb (yellow while on), its name, a slider for a dimmable one and its percentage, or On / Off for one
// that only switches, and a swatch of its colour for one that has any (ColourPanel). A click on the bulb or the name
// switches it; one Home Assistant can't reach, or has no more, says so and takes nothing.
BlockFrame {
    id: root
    required property QtObject store
    required property var room
    required property var block
    readonly property string entity: block.entity
    readonly property var light: store.stateOf(entity)
    readonly property bool missing: !!store.gone[entity]
    readonly property bool on: usable && light.on
    readonly property bool long: block.look === "slider"     // a long slider: across the row (#5099)
    readonly property bool tinted: usable && (light.coloured || !!light.warm)
    signal colourAsked()
    usable: !!light && light.state !== "unavailable" && !missing
    glyph: block.glyph || (on ? "lightbulb" : "lightbulb-off")
    glyphColor: on ? Theme.caution : c.faint
    label: store.nameOf(room, { id: entity, name: block.name })
    note: missing ? "Not in Home Assistant" : light && light.state === "unavailable" ? "Unavailable" : ""
    value: !usable ? "" : !on ? "Off" : light.dimmable ? Math.round(light.bright * 100) + " %" : "On"
    lit: on
    // In a narrow row an unlit light has no slider: a room of them stays short, and a click turns it on
    stretch: usable && light.dimmable && (!narrow || on)
    onPressed: activate()

    function activate() { store.toggle(entity) }
    // A step of 10 %, from off → starts at 10 %; toEnd: its lowest or full brightness
    function step(d, toEnd) {
        if (!usable) return
        if (!light.dimmable) { store.switchLights([entity], d > 0); return }
        store.setBright([entity], Groups.stepped(light, d, toEnd))
    }

    Brightness {
        visible: root.stretch
        c: root.c; track: root.track
        // Right next to its percentage, at most 360 wide: a long track in a wide window is a long way for the pointer. A card
        // is as wide as the user made it, and its slider fills it, as a long slider's fills its row
        width: Math.min(root.card || root.long ? Infinity : 360, root.controlsWidth - (swatch.visible ? swatch.width + 8 : 0))
        value: root.on ? root.light.bright : 0
        onChosen: p => { root.clicked(); root.store.setBright([root.entity], p) }
    }
    Swatch { id: swatch; visible: root.tinted && (!root.card || root.width >= 200); c: root.c; light: root.light; anchors.verticalCenter: parent.verticalCenter; onClicked: { root.clicked(); root.colourAsked() } }
}
