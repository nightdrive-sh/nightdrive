import QtQuick
import Quickshell
import "MapMath.js" as M
import "TrafficInfo.js" as Info

// The charging points (lib/chargers.py): those on the map while the layer is on, the picked one's card, and those along the
// route. Read again each minute while the window has the keyboard, else every five: only what has changed is fetched.
Item {
    id: root
    required property QtObject lookup
    required property QtObject route
    property Item map: null             // the countries asked are those in its view
    property bool watched: false        // the window is in use
    // The user's own layer, all there are; and a route's Chargers open in the sidebar (RouteHands), which shows its own alone. Two of
    // them, so that closing the list leaves the map as it was, however it is closed
    property bool everywhere: false
    property bool listing: false
    readonly property bool on: everywhere || listing
    readonly property string kind: "Charging point"     // lib/chargers.py's KIND: how a place is known to be one
    readonly property var plugWords: ({ "": "Any plug", ccs: "CCS", type2: "Type 2", chademo: "CHAdeMO" })
    // A plug's name in the choices: the user's own car's is told
    function plugName(p) { return plugWords[p] + (p && Prefs.car && Prefs.car.plug === p ? " (your car)" : "") }
    readonly property var powerWords: ({ 0: "Any power", 50: "50 kW or more", 150: "150 kW or more" })

    property var sites: null            // [[lng, lat, kW, state, free, how many] …], null until read or while off
    property string country: ""         // those there are sources for, in words
    property var sources: []            // lib/chargesources.py's: { id, area: { name, outline, box }, credit, asked, … }
    property var asked: []              // the box they were asked by
    property bool slow: false           // read for so long that the map says so
    Timer { interval: 1000; running: root.on && !root.sites; onRunningChanged: if (running) root.slow = false; onTriggered: root.slow = true }
    property string trouble: ""
    property var card: null             // the picked place's: { operators, mark, … }
    property string cardTrouble: ""
    property var beside: null           // the route's: { sites: [{ a place, kw, state, free, total, price, metres, aside } …], power, connector }
    property string besideTrouble: ""
    readonly property bool cardBusy: carder.busy
    readonly property bool besideBusy: finder.busy

    // Clicked, and its card not read yet (or never): it has neither its name nor its address
    readonly property bool unread: isOne(lookup.place) && lookup.place.name === kind && !card
    function isOne(p) { return !!p && p.kind === kind }
    readonly property string osmKind: "Charging station"       // the search's own, from OpenStreetMap: a site's mark is its too
    function turnPlug() { Prefs.setPlug(next(Prefs.plugs, Prefs.plug)) }
    function turnPower() { Prefs.setPower(next(Prefs.powers, Prefs.power)) }
    function next(list, now) { return list[(list.indexOf(now) + 1) % list.length] }
    readonly property var filter: (Prefs.plug ? ["--connector=" + Prefs.plug] : []).concat(Prefs.power ? ["--power=" + Prefs.power] : [])

    // The map's
    function read() {
        if (!on) { layer.drop(); sites = null; sources = []; trouble = ""; return }
        if (!able) return
        const b = box()
        layer.ask(["layer", "--box=" + b.map(v => v.toFixed(2)).join(",")].concat(filter), (d, error) => {
            trouble = error || d.trouble
            if (d) { sites = d.sites; country = d.country; sources = d.sources; asked = b }
            // The map may have gone to another country meanwhile. Only if it moved: else one that fails would be asked again without a pause
            if (able && String(box()) !== String(b)) rested.restart()
        })
    }
    function box() { return Info.box(map.view, map.width, map.height) }
    readonly property bool able: on && !!map && !!map.view && map.width > 0
    onAbleChanged: if (able) read()
    // Another country's come once it is in view
    Timer { id: rested; interval: 400; onTriggered: if (root.able && root.sites && !layer.busy && Info.beyond(root, root.asked, root.box())) root.read() }
    Connections { target: root.map; function onViewChanged() { if (root.on) rested.restart() } }
    // Whether a part of the map, { lng, lat, zoom } of w x h px, is all outside the countries there are. Not with a mark in it: some
    // operators have one a border away, or at sea
    function abroad(view, w, h) {
        return sources.length > 0 && sources.every(s => M.outside(view, w, h, s.area.outline)) && !(sites || []).some(s => { const o = M.offset(view, s[0], s[1]); return Math.abs(o.x) < w / 2 && Math.abs(o.y) < h / 2 })
    }

    // The marks on the map: with a route's listed (`listed`, else null), those alone: none until they are known, never all there are
    readonly property var listed: !listing ? null : beside ? beside.sites : []
    // The route's charging stops always, with the layer off too: those proposed (ChargePlan) and those accepted. A place of the
    // route's has no state of its own, so it is read for them; rows: the latest known, by its point
    property var suggested: []          // the one a stop is suggested at (SuggestStops) and the others, rows of suggest.py's
    readonly property var proposed: (route.plan ? route.plan.marked : []).concat(suggested)
    readonly property var accepted: route.charged && !route.picking ? route.places.filter(p => p && p.charge).map(spot) : []
    readonly property string points: JSON.stringify(accepted)
    // Where the charger of a place of the route's is: a place of the user's own may be some way off the one it is charged at
    function spot(p) { const c = p.charge && p.charge.lat !== undefined ? p.charge : p; return { lat: c.lat, lng: c.lng } }
    property var rows: ({})
    function key(p) { return p.lat.toFixed(5) + "," + p.lng.toFixed(5) }
    function now(p) { return rows[key(p)] || null }
    property var gone: []               // the points of the route's accepted ones where there is none any more
    function isGone(p) { return gone.includes(key(p)) }
    function learn(list) { const all = Object.assign({}, rows); for (const p of list) if (p && p.state) all[key(p)] = root.told(p); rows = all }
    function told(p) { const q = {}; for (const k of ["lat", "lng", "kw", "kw_free", "state", "free", "total", "operators", "price", "credit"]) q[k] = p[k]; return q }
    onProposedChanged: learn(proposed)
    onPointsChanged: if (accepted.some(p => !now(p))) readOwn()
    function readOwn() {
        const of = accepted.concat(proposed)
        if (of.length) rower.ask([JSON.stringify({ points: of.map(p => ({ lat: p.lat, lng: p.lng })), values: Prefs.carValues })], d => {
            if (!d) return
            learn(d.rows)
            if (!d.failed) gone = of.filter((p, i) => !d.rows[i]).map(key)
        })
        else rower.drop()
    }
    property var opened: null           // the one whose tile is open (ChargeStops), { lat, lng }
    readonly property var marks: {
        const mark = p => [p.lng, p.lat, p.kw_free || p.kw, p.state, p.free, p.total], own = proposed.concat(accepted).map(now).filter((p, i, all) => p && all.indexOf(p) === i)
        const all = !on ? [] : listed ? listed.map(mark) : sites || []
        return !on && !own.length ? null : own.length ? all.concat(own.filter(p => !all.some(s => s[0] === p.lng && s[1] === p.lat)).map(mark)) : all
    }
    // Whose they are, for the map's foot: the countries' in view while the layer is on, and those of the route's own marks
    readonly property var credits: !marks ? [] : (able ? Info.inBox(sources, box()).map(s => s.credit) : []).concat((listed || []).concat(proposed, accepted.map(now)).map(p => p && p.credit))
        .filter((t, i, all) => t && all.findIndex(o => o && o.text === t.text && o.url === t.url) === i)
    // Whether a place has a mark of the layer's now
    function marked(p) { return !!marks && (isOne(p) || p.kind === osmKind) && marks.some(s => M.metres(p.lng, p.lat, s[0], s[1]) < 60) }
    // The picked one's, or null. A saved place may be a little off its site (lib/chargers.py's NEAR) until its card has told
    // which it is; one the filter leaves out has its mark from the card
    readonly property var mark: {
        const open = opened || suggested[0]
        if (marks && open) return marks.find(s => route.same(open, { lng: s[0], lat: s[1] })) || null
        if (!marks || !isOne(lookup.place) && !(lookup.place && lookup.place.kind === osmKind)) return null
        const own = card ? card.mark : null, at = own || [lookup.place.lng, lookup.place.lat]
        let best = null, least = own ? 1 : 60
        for (const s of marks) {
            const off = M.metres(at[0], at[1], s[0], s[1])
            if (off < least) { best = s; least = off }
        }
        return best || own
    }

    // A row of the route's as a place, without what is only a row's
    function bare(p) {
        const q = Object.assign({}, p)
        for (const k of ["operators", "kw", "state", "total", "free", "taken", "broken", "unknown", "last", "price", "price_notes", "credit", "kw_free", "metres", "aside", "place", "old", "arrive", "leave", "seconds", "by", "more", "wish", "charge"]) delete q[k]
        return q
    }
    // One clicked: its place comes with its card. The picked one again is as it was: its
    // card isn't read anew, and a saved one has its own name and point
    function pick(at) {
        if (picked === at.lat + "," + at.lng || picked && mark && mark[0] === at.lng && mark[1] === at.lat) return
        lookup.set({ id: "", name: kind, kind: kind, glyph: "ev-charger", lat: at.lat, lng: at.lng, address: [], full: [], brief: "", cc: "", zoom: 16, box: null })
    }
    readonly property string picked: isOne(lookup.place) ? lookup.place.lat + "," + lookup.place.lng : ""
    onPickedChanged: { card = null; cardTrouble = ""; readCard() }
    function readCard() {
        if (!picked) { carder.drop(); return }
        carder.ask(["card", "--", picked], (d, error) => {
            cardTrouble = error || (d ? d.trouble : "This charging point is no longer listed.")
            if (!d) return
            card = d
            if (lookup.place.name !== kind) return
            lookup.place = d.place          // as clicked, it had no name yet
            lookup.remember(d.place)
        })
    }

    // The route's
    readonly property string along: listing && route.way ? JSON.stringify([route.places.map(route.at), route.index, Prefs.car ? Prefs.car.plug : ""].concat(filter)) : ""
    onAlongChanged: { beside = null; besideTrouble = ""; readBeside() }
    function readBeside() {
        if (!along) { finder.drop(); return }
        finder.ask(lookup.args("chargers", "--way=" + route.index, ...route.via, ...filter, "--route", route.at(route.from), route.at(route.to)), (d, error) => {
            besideTrouble = error || d.trouble
            if (d) beside = d
        })
    }

    onOnChanged: if (!on) read()
    onFilterChanged: if (on) read()
    function again() { if (on) read(); readCard(); readBeside(); readOwn() }
    Timer { interval: root.watched ? 60000 : 300000; repeat: true; running: root.on || root.picked !== "" || root.accepted.length + root.proposed.length > 0; onTriggered: root.again() }

    readonly property var command: ["python3", Quickshell.shellDir + "/../lib/chargers.py"]
    Ask { id: layer; command: root.command }
    Ask { id: carder; command: root.command }
    Ask { id: rower; command: ["python3", Quickshell.shellDir + "/../lib/chargeswap.py"] }
    Ask { id: finder; command: root.lookup.command }
}
