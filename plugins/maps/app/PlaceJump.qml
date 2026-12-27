import QtQuick
import qs.kit

// ⌘K (#6066): Home and Work, the favourites, the saved routes and the recent places as the sidebar has them, then the kinds of service the
// empty search has as buttons. What is picked goes the search's own way, so an end of a route being picked gets the place.
// Words nothing here has the name of are looked up in the search.
AppGoTo {
    id: root
    required property var win
    required property Item keys
    required property Item search           // SearchBox
    required property QtObject favourites
    required property QtObject trips        // SavedRoutes
    required property QtObject services
    required property QtObject kindUse
    required property QtObject route
    readonly property int recentMax: 8      // listed; the rest of them are found by their names
    menuWidth: 400
    placeholder: "Go to a place or a kind of service"
    // Only the town: a whole address would leave the name no room
    function town(p) { return (p.brief || "").split(", ").pop() }
    function placeRow(p, section) {
        return p.empty ? { text: "Add " + p.which + " address", glyph: p.glyph, section: section, address: p.which }
                       : { text: p.name, glyph: p.glyph || "map-pin", detail: town(p), section: section, place: p }
    }
    function kindRow(k) { return { text: k.label, glyph: k.glyph, section: "Services", kind: k } }
    // As the search has them: no kinds, nor an address to be given, while a route's end is picked
    places: () => favourites.rows.filter(f => !f.empty || !route.open).map(f => placeRow(f, "Favourites"))
        .concat(route.picking ? [] : trips.list.map(d => ({ text: d.name, glyph: d.glyph, detail: d.brief, section: "Routes", trip: d })))
        .concat(win.rows.late.all.map((r, i) => Object.assign(placeRow(r, "Recents"), { whenTyped: i >= recentMax })),
                route.picking ? [] : kindUse.order(services.kinds).map(kindRow))
    // By their other names, in Finnish too (koti, bensa), and with nothing by its own name the search
    typed: q => {
        const words = q.toLowerCase(), has = text => text.toLowerCase().includes(words)
        const others = (q.length < 2 ? [] : favourites.named(q).filter(f => !has(f.name)).map(f => placeRow(f, "Favourites")))
            .concat(route.picking ? [] : services.named(q).filter(k => !has(k.label)).map(kindRow))
        return items.some(i => has(i.text)) ? others : others.concat({ text: "Search for “" + q + "”", glyph: "search", find: q })
    }
    onPicked: row => {
        if (row.address) win.askAddress(row.address)
        else if (row.trip) search.tripPicked(row.trip)
        else if (row.kind) search.kindPicked(row.kind)
        else if (row.place) search.picked(row.place)
        else { keys.toList(); search.look(row.find) }       // in a narrow window the sidebar may be over it
    }
}
