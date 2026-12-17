import QtQuick
import qs
import qs.kit
import "effects.js" as Effects

// The Effects page's right-click menu (#5363), on the chain's list (EffectChain.qml). On an effect: switching it, then
// copying and resetting it, moving it to either end, last what takes it away, as TrackMenu's order. On the list's empty
// room (or + Effect): + Effect's own menu at the pointer, the kinds and Chains ›, since a menu of a lone "Add Effect ›"
// would only be one more click. Each row is one undo step in Song.qml, the track sent to the engine as any edit.
Item {
    id: em
    required property QtObject c
    required property QtObject song
    required property Item panel             // EffectsPanel: its picked effect follows what the menu does

    property int effect: -1
    property string type: ""                 // the effect's kind when opened: one gone or moved meanwhile is left alone
    property bool wasOn: true                // as the menu said it: Turn Off turns it off, whatever came between
    readonly property bool shown: menu.shown

    // At the pointer: pos in item's coordinates, as TrackMenu's; j the effect, -1 for the list's empty room
    function openAt(item, pos, j) {
        spot.parent = item
        spot.x = pos.x - 24
        spot.y = pos.y
        const list = panel.effects, fx = list[j]
        if (!fx) { effect = -1; panel.openMenu(spot); return }
        effect = j
        type = fx.type
        wasOn = fx.on
        const n = list.length, known = !!Effects.byType(fx.type)
        const rows = [{ id: "toggle", text: fx.on ? "Turn Off" : "Turn On", glyph: fx.on ? "power-off" : "power" }]
        rows.push({ id: "duplicate", text: "Duplicate", glyph: "copy", line: true })
        if (known) rows.push({ id: "reset", text: "Reset to Defaults", glyph: "rotate-ccw" })
        if (j > 0) rows.push({ id: "top", text: "Move to Top", glyph: "arrow-up-to-line", line: true })
        if (j < n - 1) rows.push({ id: "bottom", text: "Move to Bottom", glyph: "arrow-down-to-line", line: j === 0 })
        rows.push({ id: "delete", text: "Delete", glyph: "trash-2", line: true })
        menu.open(spot, rows)
    }

    function act(id) {
        const i = panel.target, list = panel.effects, j = effect
        if (!list[j] || list[j].type !== type) return
        if (id === "toggle") song.setEffectOn(i, j, !wasOn)
        else if (id === "duplicate") panel.current = song.duplicateEffect(i, j)
        else if (id === "reset") { song.resetEffect(i, j); panel.current = j }
        else if (id === "top") panel.move(j, 0)
        else if (id === "bottom") panel.move(j, list.length - 1)
        else if (id === "delete") panel.remove(j)
    }

    function close() { if (menu.shown) menu.close() }
    // The chain changed under an open menu (⌘Z, a MIDI knob): its rows may name another effect at that place now, so
    // it goes rather than act on the wrong one (the review's finding)
    Connections { target: em.panel; function onEffectsChanged() { em.close() } }

    Item { id: spot; width: 1; height: 0 }

    AppMenu {
        id: menu
        objectName: "effectRowMenu"
        c: em.c
        search: false
        menuWidth: 240
        onPicked: item => em.act(item.id)
    }
}
