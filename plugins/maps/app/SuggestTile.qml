import QtQuick
import qs
import qs.kit
import "Charge.js" as Charge
import "MapMath.js" as M
import "Suggest.js" as Suggest

// A suggested stop opened on the map (#6062, StopTile): how far on the way it is, what it takes more, and whether it is open when one
// gets there. Accept puts it on the route, Change lists the others found, and Earlier and Later look elsewhere on the way.
StopTile {
    id: root
    required property QtObject ideas    // SuggestStops
    readonly property var none: ({ name: "", kind: "", brief: "", open: null, until: "", metres: 0, arrive: 0, more: 0, charge: null })
    readonly property var p: stop || none
    readonly property bool power: p.kw !== undefined
    property var kind: null             // as it was, too
    now: ideas.place; hidden: ideas.charge.hidden
    readonly property var kindNow: ideas.place ? ideas.kind : null
    onKindNowChanged: if (kindNow) kind = kindNow
    about: power ? "Plugs, prices and opening hours" : "Opening hours, phone and website"
    onClosed: ideas.close()
    onAsked: { const at = stop; if (power) ideas.hands.chargers.pick({ lat: at.lat, lng: at.lng }); else ideas.hands.lookup.pick(ideas.bare(at), true) }
    function clock(time) { return Regional.time(time) }
    function change() {
        menu.title = "Instead of " + p.name
        menu.open(changer, ideas.others.length ? ideas.others.map(o => ({ text: o.name, note: Suggest.note(o, clock), detail: Suggest.detail(o),
                                                                           glyph: kind.glyph, row: o })) : [{ text: "No others found here", glyph: "info", stay: true }], 0)
    }

    sign: [
        ChargeSign { visible: root.power; c: root.c; site: root.power ? root.p : ({ kw: 0, state: "unknown", free: 0, total: 0 }) },
        Rectangle {
            visible: !root.power
            width: words.width + 18; height: 24; radius: 7
            color: root.c.primary
            Row {
                id: words
                anchors.centerIn: parent
                spacing: 6
                Text { anchors.verticalCenter: parent.verticalCenter; textFormat: Text.PlainText; text: root.kind ? Icons.g(root.kind.glyph) : ""; font.family: Icons.familyMedium; font.pixelSize: 13; color: root.c.solid }
                Text { anchors.verticalCenter: parent.verticalCenter; textFormat: Text.PlainText; text: root.kind ? root.kind.label : ""; color: root.c.solid; font.family: root.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.bold }
            }
        }
    ]
    StopTile.Name { c: root.c; text: root.p.name }
    StopTile.Words {
        c: root.c
        visible: text !== ""
        text: (root.power ? [root.p.brief] : [root.p.kind, root.p.brief]).filter(t => t && t !== root.p.name).join(" · ")
        maximumLineCount: 1; elide: Text.ElideRight
    }
    StopTile.Words {
        c: root.c
        text: root.power ? [Charge.said(root.p), root.p.price || ""].filter(t => t).join(" · ") : Suggest.hours(root.p, root.clock)
        color: root.power ? Charge.tint(root.p.state, root.c) : root.p.open ? root.c.ok : root.c.dim
    }
    // Eaten while the car charges: said, as that is why it is suggested
    StopTile.Words {
        c: root.c
        visible: !!root.p.charge
        text: root.p.charge && root.kind ? Suggest.beside(root.p, root.kind, Prefs.imperial) : ""
        color: root.c.text
    }
    StopTile.Words {
        c: root.c
        visible: root.p.had !== undefined
        text: visible ? Suggest.filled(root.p) : ""
        color: root.c.text
    }
    Row {
        width: parent.width
        topPadding: 8; bottomPadding: 10
        component Fact: StopTile.Fact { c: root.c; width: root.wide / 3 }
        Fact { title: "From the start"; text: M.duration(root.p.arrive) }
        Fact { title: "Distance"; text: M.distance(root.p.metres, Prefs.imperial) }
        Fact { title: "Extra time"; text: Suggest.extra(root.p) }
    }
    Row {
        spacing: 8
        AppButton {
            c: root.c; strong: true; glyph: "check"; label: "Accept"; cap: "n"
            tip: root.p.charge ? "Add it with the charging stop" : "Add this stop to the route"; tipAlign: "left"
            enabled: root.ideas.ready; opacity: enabled ? 1 : 0.5
            onClicked: root.ideas.accept()
        }
        AppButton {
            id: changer
            c: root.c; glyph: "arrow-left-right"; label: "Change"; cap: "⇧X"
            tip: "Choose another one"; tipAlign: "left"
            onClicked: root.change()
        }
    }
    Row {
        topPadding: 4
        spacing: 8
        component Turn: AppButton {
            property int way: 0
            readonly property bool mine: root.ideas.turn === way
            c: root.c; quiet: true; tipAlign: "left"
            busy: mine; opacity: root.ideas.busy && !mine ? 0.5 : 1
            onClicked: root.ideas.shift(way)
        }
        Turn { way: -1; glyph: busy ? "loader-circle" : "arrow-left"; label: "Earlier"; tip: "Look earlier on the route"; keys: "," }
        Turn { way: 1; glyph: busy ? "loader-circle" : "arrow-right"; label: "Later"; tip: "Look later on the route"; keys: "." }
    }
    AppMenu {
        id: menu
        c: root.c
        search: false; offsetX: 0
        menuWidth: Math.min(340, root.map.width - 24)
        onPicked: item => { if (item.row) root.ideas.pick(item.row) }
    }
    Connections { target: root.ideas; function onPlaceChanged() { menu.close() } }
}
