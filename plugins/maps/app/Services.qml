import QtQuick
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "Hours.js" as H
import "MapMath.js" as M

// Services of a kind in the map's view (lib/services.py): all of them as marks, the nearest as a list. Asked for when a kind
// is picked or the area searched again, never as the map moves. First come the places, then what is known of the nearest:
// whether they are open, and their street.
Item {
    id: root
    required property QtObject lookup
    property var view: null             // the map's, and its size
    property real wide: 0
    property real high: 0
    property var here: null             // where this computer is, once found (Here's spot): the distances are from it when it is in sight
    property bool secret: false         // the map shows where this computer is, which nothing outside the window gets
    property bool watched: false        // the window is in use

    // lib/services.py's ZOOM, MOST and LISTED
    readonly property int level: 14
    readonly property int most: 100
    readonly property int listed: 50
    // kinds.json: [{ id, label, glyph, tags, words }]. Read here rather than once loaded: a restart asks for a kind at once
    readonly property var kinds: JSON.parse(file.text())
    property var kind: null             // the one searched for, or null
    readonly property bool on: kind !== null
    property bool openOnly: false
    property var found: null            // [a place with metres …], null until read
    property var more: ({})             // by id: { street, hours, shut }
    property var searched: null         // the view searched, with its size: { lng, lat, zoom, wide, high }
    property bool hidden: false         // it was searched while secret
    property bool fromHere: false
    property string trouble: ""
    property string moreTrouble: ""     // the hours can't be read
    readonly property bool busy: finder.busy
    property bool waits: false          // begun before the map knew where it is (after a restart)
    readonly property bool placed: !!view && wide > 0 && high > 0
    onPlacedChanged: if (placed && waits) Qt.callLater(() => { if (waits) search() })

    readonly property bool tooWide: !!view && M.tiles(view, wide, high, level) > most
    // The map shows what hasn't been searched
    readonly property bool moved: on && !!view && !busy && (!searched || M.beyond(view, searched, wide, high))

    readonly property var places: (found || []).map((p, i) => {
        const m = more[p.id]
        return !m ? Object.assign({ near: i < listed }, p) : Object.assign({}, p, { near: i < listed, street: m.street, hours: m.hours, shut: m.shut, open: m.hours && m.hours.now ? m.hours.now.open : undefined, told: true })
    }).filter(p => !p.shut && !(openOnly && p.open === false))
    // The nearest, whose hours were asked for: another isn't let in as one of them falls away
    readonly property var list: places.filter(p => p.near)
    function markOf(p) { return [p.lng, p.lat, p.open === true ? "open" : p.open === false ? "closed" : "unknown", p.name, p.id] }
    readonly property var marks: !on ? null : { glyph: Icons.g(kind.glyph), marks: places.map(markOf) }
    readonly property int index: on && lookup.place && lookup.place.id ? list.findIndex(p => p.id === lookup.place.id) : -1
    // The picked one's mark, also when Open now leaves it out
    readonly property var mark: {
        const p = on && lookup.place && lookup.place.id ? (found || []).find(p => p.id === lookup.place.id) : null
        return p ? markOf(Object.assign({}, p, places.find(q => q.id === p.id))) : null
    }
    function words(p) { return !p.told ? "" : !p.hours ? "Hours unknown" : p.hours.now ? H.words(p.hours, Regional.time) : "Hours on its card" }

    // Those a text names, in English or Finnish: a whole word of theirs, or its beginning
    function named(text) {
        const t = text.toLowerCase()
        return kinds.filter(k => k.words.some(w => w === t || t.length > 3 && w.startsWith(t)))
    }
    function begin(id) {
        const k = kinds.find(k => k.id === id && k.tags.length)
        if (!k) return
        kind = k
        openOnly = false
        search()
    }
    function close() { finder.drop(); teller.drop(); kind = null; found = null; more = {}; searched = null; trouble = ""; moreTrouble = "" }
    // there: a view the map is on its way to
    function search(there) {
        const at = there || view
        waits = on && !(at && wide > 0 && high > 0)
        if (!on || waits) return
        finder.drop(); teller.drop()
        trouble = moreTrouble = ""
        if (M.tiles(at, wide, high, level) > most) { found = null; searched = null; return }
        const o = here && !here.rough ? M.offset(at, here.lng, here.lat) : null
        const mine = !!o && Math.abs(o.x) < wide / 2 && Math.abs(o.y) < high / 2, start = mine ? here : at
        found = null
        searched = Object.assign({}, at, { wide: wide, high: high })
        hidden = secret
        fromHere = mine
        finder.ask(["area", kind.id, "--box=" + M.box(at, wide, high).join(","), "--start=" + start.lat + "," + start.lng, "--lang=" + lookup.lang], (d, error) => {
            trouble = error
            if (!d) return
            more = {}
            found = d.places
            tell()
        })
    }
    // kept: only from the disk, as nothing is asked but by the user's own act
    function tell(kept) {
        if (!found || !found.length) return
        teller.ask(["more", "--lang=" + lookup.lang].concat(kept ? ["--kept"] : [], "--", JSON.stringify(found.slice(0, listed).map(p => ({ id: p.id, lat: p.lat, lng: p.lng })))), (d, error) => {
            if (!kept) moreTrouble = error || d.trouble
            if (d) more = d.more
        })
    }
    // As close as a search takes, on the same middle
    function near() {
        const v = Object.assign({}, view)
        while (M.tiles(v, wide, high, level) > most && v.zoom < level) v.zoom += 0.25
        return v
    }
    // For the IPC's where. The names would tell where the user is, when the search was there; and elsewhere their order
    // might, by distance: they are by the alphabet
    function told(all) {
        return !on ? null : { kind: kind.id, busy: busy, trouble: trouble, moved: moved, tooWide: tooWide, open: openOnly,
                              count: hidden && !all ? -1 : places.length, mark: hidden && !all || !mark ? "" : mark[3], names: hidden && !all ? [] : places.map(p => p.name).sort() }
    }
    // As a place, without what is only a row's
    function bare(p) {
        const q = Object.assign({}, p, { brief: p.street || "" })
        for (const k of ["metres", "street", "hours", "shut", "open", "told", "near"]) delete q[k]
        return q
    }

    // Open or closed changes as time goes: read again, from the disk while that is fresh
    Timer { interval: 300000; repeat: true; running: root.on && root.watched; onTriggered: if (!teller.busy) root.tell(true) }
    FileView {
        id: file
        path: Quickshell.shellDir + "/../lib/kinds.json"
        blockLoading: true
    }
    readonly property var command: ["python3", Quickshell.shellDir + "/../lib/services.py"]
    Ask { id: finder; command: root.command }
    Ask { id: teller; command: root.command }
}
