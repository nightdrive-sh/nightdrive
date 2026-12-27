import QtQuick
import qs.kit

// What a right click on a saved or a recent place, or a saved route, gives, on its row in the sidebar and on its mark on the map: one menu for
// both. `row` is the place itself, not where it is in a list: a sync may change the rows under an open menu.
AppMenu {
    id: root
    property var row: null              // not `place`: AppMenu has a function of that name, and wouldn't open
    signal addressAsked(string which)
    signal edited(var favourite)
    signal placeAsked(var favourite)
    signal removed(var place)
    signal cleared()
    signal opened(var route)            // a saved one
    search: false; menuWidth: 290

    // p: a saved route, a favourite, a Place, Home or Work (also without an address), or with `recent` one of Recents; at: a point in item
    function openFor(p, recent, item, at) {
        row = p
        const address = [{ text: p.empty ? "Add address" : "Change address", glyph: "map-pin", act: "address" }]
        openAt(item, at, p.places ? [{ text: "Open route", glyph: "route", keys: "⏎", act: "open" }, { text: "Rename", glyph: "pencil", keys: "r", act: "edit" },
                                     { text: "Remove from Routes", glyph: "trash-2", keys: "d", act: "remove" }]
            : p.empty ? address
            : recent ? [{ text: "Remove from Recents", glyph: "x", keys: "d", act: "remove" }, { text: "Clear Recents", glyph: "trash-2", act: "clear" }]
            : p.which && !p.saved ? address.concat([{ text: "Remove address", glyph: "trash-2", keys: "d", act: "remove" }])
            : !p.saved ? [{ text: "Save to Favourites", glyph: "star", act: "edit" }]
            : [{ text: "Edit name, icon and note", glyph: "pencil", keys: "r", act: "edit" }]
                .concat(p.which ? address : [], p.place ? [] : [{ text: "Use for reminders", glyph: "radius", act: "place" }],
                        [{ text: "Remove from Favourites", glyph: "trash-2", keys: "d", act: "remove" }]))
    }
    onPicked: item => {
        if (item.act === "clear") cleared()
        else if (item.act === "open") opened(row)
        else if (item.act === "address") addressAsked(row.which)
        else if (item.act === "edit") edited(row)
        else if (item.act === "place") placeAsked(row)
        else removed(row)
    }
}
