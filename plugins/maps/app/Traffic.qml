import QtQuick
import Quickshell
import qs
import qs.kit
import "TrafficInfo.js" as Info

// Disturbances of the traffic (#6064; lib/traffic.py): accidents, road works and closed roads. Those in view are on the map unless hidden
// (⇧T), and those on an open route of a car's are listed with it (RouteTraffic) and marked with the layer hidden too. One opened is a tile on
// the map (TrafficTile). Which countries there are, whose the data is and what the kinds are called all come with the answer: nothing here
// knows one. Read while the window is open, and no oftener than the source lets (lib/traffic.py keeps the copies).
Item {
    id: root
    required property QtObject hands    // RouteHands
    readonly property QtObject route: hands.route
    readonly property Item map: hands.map
    property bool watched: false        // the window is in use
    property bool ready: false          // what was kept has been read: whether it is on
    property bool on: true

    // The map's -----------------------------------------------------------------------------------------------------------
    property var known: null            // the layer's answer: { items, sources, kinds, covers }
    property var asked: null            // the box it is of
    property real came: 0               // when it came, ms: without a newer one it isn't good for ever
    property bool tells: false          // the key or the button was pressed: why there is nothing is told
    property real last: 0               // when it was asked, ms
    readonly property string trouble: on && known ? Info.troubles(known.sources) : ""
    property string failed: ""          // the command itself did
    function box() { return Info.box(map.view, map.width, map.height) }
    readonly property bool able: on && ready && map.seen && map.view !== null && map.width > 0
    onAbleChanged: if (able) read(); else if (!on) { layer.drop(); known = null }
    function read() {
        if (!able) return
        const b = box()
        last = Date.now()
        layer.ask(["layer", b.map(v => v.toFixed(2)).join(",")], (d, error) => {
            failed = error
            if (d) { known = d; asked = b; came = Date.now(); now = new Date() }
            if (tells) { tells = false; tell() }
            // The map may have gone to another country meanwhile. Only if it moved: else one that fails would be asked again without a pause
            if (able && String(box()) !== String(b)) rested.restart()
        })
    }
    function toggle() { on = !on; tells = on }
    function tell() {
        const why = failed || trouble || Info.abroad(known, map.view, map.width, map.height)
        if (why) hands.toast.show(why)
    }
    onTroubleChanged: if (trouble && !map.failed) hands.toast.show(trouble)
    Timer { id: rested; interval: 400; onTriggered: if (root.able && !layer.busy && Info.beyond(root.known, root.asked, root.box())) root.read() }
    Connections { target: root.map; function onViewChanged() { if (root.on) rested.restart() } }

    // The route's ---------------------------------------------------------------------------------------------------------
    // For each of the ways, so a step from one to another waits for nothing: { items (each with metres, from the start), sources, kinds, covers,
    // trouble, here, all }
    property var ways: []
    property real wayCame: 0
    readonly property var found: ways[route.index] || null
    property string wayFailed: ""
    readonly property string way: hands.open && route.mode === "car" && route.way ? JSON.stringify(route.places.map(route.at)) : ""
    onWayChanged: { ways = []; wayFailed = ""; readWay() }
    readonly property string picked: way + route.index
    onPickedChanged: { all = false; atMore = false }
    function readWay() {
        if (!way) { finder.drop(); return }
        finder.ask(hands.lookup.args("traffic", "--json", "--ways", ...route.via, "--route", route.at(route.from), route.at(route.to)), (d, error) => { wayFailed = error; if (d) { ways = d.ways; wayCame = Date.now(); now = new Date() } })
    }
    readonly property var rows: found ? Info.current(found.items, wayCame, now.getTime()) : []
    property bool all: false            // each of them is listed, else the first ones and how many more
    property bool atMore: false         // the keys are on the row that tells that
    readonly property var shown: all || rows.length < 6 ? rows : rows.slice(0, 4)
    readonly property int more: rows.length - shown.length
    readonly property int count: shown.length + (more ? 1 : 0)       // the rows for the keys
    readonly property int row: atMore && more ? shown.length : shown.findIndex(i => i.id === at)
    // Why there is less than all, under them
    readonly property string words: !way ? "" : wayFailed || (!found ? "" : found.trouble ? found.trouble
        : !found.covers || found.all ? "" : (found.here ? "Traffic information covers only the part in " : "Traffic information is available only in ") + found.covers + ".")
    function go(i) {
        if (i < shown.length) show(shown[i].id)
        else { hands.charge.close(); hands.lookup.close(); close(); atMore = true }
    }
    // The rest of them, from the row that tells of them. Whether there was one to open
    function unfold() { if (!atMore || !more) return false; const next = shown.length; all = true; go(next); return true }

    // The open one --------------------------------------------------------------------------------------------------------
    property string at: ""
    readonly property var items: (on && known ? Info.current(known.items, came, now.getTime()).filter(i => !rows.some(r => r.id === i.id)) : []).concat(rows)
    readonly property var item: at ? items.find(i => i.id === at) || null : null
    readonly property var kinds: found ? found.kinds : known ? known.kinds : []
    readonly property var sources: (known && on ? known.sources : []).concat(rows.length ? found.sources : []).filter((s, i, list) => s.asked && list.findIndex(o => o.id === s.id) === i)
    function kindOf(i) { return kinds.find(k => k.id === i.kind) || { label: "", glyph: "info", tone: "quiet" } }
    function tint(i, c) { return ({ danger: c.danger, warning: c.warning })[kindOf(i).tone] || c.dim }
    function sourceOf(i) { return sources.find(s => s.id === i.source) || null }
    property date now: new Date()
    Timer { interval: 60000; repeat: true; running: root.items.length > 0; onTriggered: root.now = new Date() }     // one that ends goes by itself
    readonly property var form: ({ day: (d, year) => Regional.format(d, year ? "short" : "day"), time: d => Regional.format(d, "time") })
    function show(id) {
        hands.lookup.close(); hands.charge.close()
        if (hands.ideas) hands.ideas.drop()
        route.spot = -1; atMore = false; now = new Date()
        at = id
        if (item) tile.made().come(); else at = ""
    }
    // Whether there was one
    function close() { const was = at !== ""; at = ""; atMore = false; return was }
    onItemChanged: if (at && !item) at = ""
    // Another thing opened in its stead
    Connections { target: root.hands.lookup; function onPlaceChanged() { if (root.hands.lookup.place) root.close() } }
    Connections { target: root.hands.charge; function onAtChanged() { if (root.hands.charge.at) root.close() } }
    Connections { target: root.hands.ideas; function onPlaceChanged() { if (root.hands.ideas.place) root.close() } }
    Connections { target: root.route; function onPickingChanged() { if (root.route.picking) root.close() } }

    // To the map ----------------------------------------------------------------------------------------------------------
    function markOf(i) { return { id: i.id, kind: i.kind, at: i.at, lines: i.lines, always: rows.includes(i) } }
    Binding {
        target: root.map; property: "traffic"
        value: !root.items.length ? null : { kinds: root.kinds.reduce((all, k) => { all[k.id] = { glyph: Icons.g(k.glyph), tone: k.tone }; return all }, {}), marks: root.items.map(root.markOf) }
    }
    Binding { target: root.map; property: "incident"; value: root.item ? root.markOf(root.item) : null }
    Binding { target: root.map; property: "trafficked"; value: root.on }
    // Those whose area is in view: theirs is what shows
    readonly property var credits: map.view && map.width > 0 && sources.length ? Info.inBox(sources, box()).map(s => s.credit) : []
    Binding { target: root.map; property: "trafficCredits"; value: root.credits }
    Connections {
        target: root.map
        function onTrafficToggled() { root.toggle() }
        function onTrafficAsked(id, on) {
            const i = root.items.find(i => i.id === id)
            if (i && root.route.picking) root.hands.give(root.route.pointAt(on || { lng: i.at[0], lat: i.at[1] }))
            else if (i) root.show(id)
        }
    }
    AppLater {
        id: tile
        under: root.map
        file: Qt.resolvedUrl("TrafficTile.qml")
        given: () => ({ c: root.hands.win.look, traffic: root, map: root.map })
    }

    function again() { now = new Date(); read(); readWay() }
    readonly property int every: watched ? 120000 : 600000
    onWatchedChanged: if (watched && last && Date.now() - last > 120000) again()
    Timer { interval: root.every; repeat: true; running: root.able || root.way !== ""; onTriggered: root.again() }
    Ask { id: layer; command: ["python3", Quickshell.shellDir + "/../lib/traffic.py"] }
    Ask { id: finder; command: root.hands.lookup.command }

    // For the IPC's where()
    function told(tests) {
        const one = i => ({ id: i.id, kind: i.kind, title: i.title, metres: i.metres })
        return { on: on, count: known ? known.items.length : -1, trouble: trouble || failed, covers: known ? known.covers : "", open: item ? one(item) : null, route: way ? { items: rows.map(one), more: more, words: words, read: found !== null } : null,
                 credits: credits.map(c => c.text), marks: tests ? items.slice(0, 20).map(i => i.id) : null }
    }
}
