import QtQuick
import qs
import qs.kit

// What can be put on an open route, behind one button: a place the user picks, a stop suggested on the way (SuggestStops) and the
// way back to the start. In the sidebar over the ways, and in the route's line on a narrow window's map (RouteChip).
AppButton {
    id: root
    required property QtObject route
    property QtObject ideas: null       // SuggestStops
    signal addAsked()
    signal returnAsked()
    glyph: busy ? "loader-circle" : "plus"; busy: !!ideas && ideas.busy
    label: "Add stop"; opens: true
    tinted: menu.shown
    tip: menu.shown ? "" : "Add a place, charging, food or a cafe"        // it would lie on the menu
    keys: "n"; tipAlign: "left"
    onClicked: menu.open(root, [{ text: "A place…", glyph: "map-pin", keys: "n", act: "place" }]
        .concat(ideas && ideas.ready ? ideas.kinds.map(k => ({ text: (k.id === "charge" ? "Charging" : k.label) + " on the way", glyph: k.glyph, keys: k.key || "", kind: k })) : [],
                route.returnable ? [{ text: "Return to start", glyph: "undo-2", act: "back" }] : []))
    AppMenu {
        id: menu
        visible: false          // no part of the button; what shows is on the window while it is open
        c: root.c
        search: false; menuWidth: 250; offsetX: 0
        onPicked: item => item.kind ? root.ideas.press(item.kind) : item.act === "back" ? root.returnAsked() : root.addAsked()
    }
}
