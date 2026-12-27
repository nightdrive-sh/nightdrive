import QtQuick
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "Charge.js" as Charge
import "MapMath.js" as M

// The map with what lies on it: the zoom buttons, the scale and whose data it is. `view` is where it is, { lng, lat,
// zoom }, whether the user's hand moved it (the page says so) or a key did (pan, zoomBy, goTo here). The page draws;
// without it (no QtWebEngine) the view still works, and a line says what is missing.
Item {
    id: root
    required property QtObject c
    property bool light: false
    readonly property var look: ({ light: light, ground: String(c.solid), primary: String(c.primary), text: String(c.text),
                                   go: String(c.ok), goDark: String(Qt.darker(c.ok, 1.7)), warn: String(c.warning), warnDark: String(Qt.darker(c.warning, 1.6)), busy: Charge.TAKEN, stop: String(c.danger), stopDark: String(Qt.darker(c.danger, 1.45)), faint: String(c.dim),
                                   font: Theme.font.replace(/ Variable$/, ""), icons: Icons.familyMedium, lang: Qt.locale().name.split("_")[0] })
    // Quickshell's part of a WebEngineView (shell.qml's pragma) sets this once it has made one possible
    readonly property bool canDraw: Quickshell.env("QS_WEBENGINE") === "1"

    property var view: null             // null until it is known where to open
    property var opened: null           // where it opened: 0 goes there
    property var before: null           // and where 0 was pressed: 0 again comes back
    property var target: null           // where a move of the app's is on its way to
    property int moves: 0
    property bool failed: false         // the tiles don't come
    property bool drawn: false
    property bool ready: false          // the page waits for start()
    property bool placed: false         // place() has said where, or that it doesn't know
    property bool some: false           // a part of the map has come since it was loaded
    property string broken: ""          // why the page can't draw at all
    property var home: null             // the user's Home, { lng, lat }: a first start opens there
    property bool homeKnown: true       // whether there is one is known
    onHomeKnownChanged: if (!view) begin()
    property bool zoneRead: false
    property string zone: ""

    property var pin: null              // the picked place, { lng, lat }, when it has no mark of its own
    property var marks: []              // the favourites: [{ key, name, glyph, lng, lat }], glyph the icon's character
    property string picked: ""         // the picked one's key
    property var way: null              // the route: { lines, index } with the one picked, or null
    property var ends: null             // its { from, to }, those there are, or null
    property var step: null             // the step of it looked at, { lng, lat }
    property var here: null             // where this computer is, as web/here.js takes it, or null
    property bool seeking: false        // it is being looked up
    property var chargers: null         // the charging points as lib/chargers.py's layer gives them, null while they are off
    property bool layered: false        // they are on; else those there are a route's proposed stops
    property var charger: null          // the picked one of them
    property var services: null         // those searched for, as web/services.js takes them, null for none
    property var service: null          // the picked one of them
    property var traffic: null          // the disturbances of the traffic as web/traffic.js takes them, null for none (Traffic.qml's, as the rest of these)
    property var incident: null         // the picked one of them
    property bool trafficked: false     // they are on
    property var trafficCredits: []
    property var chargerCredits: []
    // What lies over the map's left side and its foot (the place card), in px: a place gone to is shown in the middle of the rest
    property real coverLeft: 0
    property real coverFoot: 0
    // Where the computer was found, until the map has left it, and the view before: `told` is what is kept on the disk and
    // told outside the window, never that place
    property var went: null
    property var beforeHere: null
    property bool hiding: false
    readonly property var told: went ? beforeHere : view
    onViewChanged: leave()
    onTargetChanged: leave()
    function leave() {
        const v = target || view
        if (hiding || !went || !v) return
        const o = M.offset(v, went.lng, went.lat)
        if (Math.abs(o.x) > width / 2 || Math.abs(o.y) > height / 2) went = null
    }
    // The buttons at the top right: what they take from the right edge, with a gap to what is beside them, and where they end
    readonly property real toolsRoom: tools.width + 28
    readonly property real toolsFoot: tools.y + tools.height
    // How far up from the foot the © button and what it opens go, with a gap: what lies over the map's foot begins above them
    readonly property real creditRoom: foot.creditRoom
    readonly property alias foot: foot
    property real wordsTop: 68              // where its own words show: under the search, and what else is there

    signal lightAsked()
    // A click on the map: { lng, lat, zoom }, and { id, name } where a place's own mark is under it
    signal asked(var at)
    // A click on a favourite's mark; menu: where a right click was, { x, y }, else null
    signal markAsked(string key, var menu)
    signal hereAsked()                  // the button for where this computer is
    signal chargersAsked()              // their button
    signal chargerAsked(var at, var menu)      // a click on one: { lng, lat }; menu as above
    signal serviceAsked(string id, var menu)   // a click on one searched for
    signal trafficToggled()             // the disturbances' button
    signal trafficAsked(string id, var on)      // a click on one; on: where, when it was on its road and not on its sign
    signal wayAsked(int index)          // a click on another way of the route's

    // Where it was last (AppPlace), or null on a first start: then Home, or the time zone's city
    function place(kept) { view = M.valid(kept); placed = true; begin() }
    function begin() {
        if (!placed || !zoneRead || (canDraw && !ready)) return
        if (!view && !homeKnown) return
        if (!view) view = home ? { lng: home.lng, lat: home.lat, zoom: 13 } : M.zoneView(zones.text(), zone) || { lng: 15, lat: 52, zoom: 3.5 }
        if (!opened) opened = view
        if (canDraw) { web.item.run("start", look, view); showPin(); showMarks(); showWay(); showEnds(); showStep(); showChargers(); showCharger(); showServices(); showService(); showTraffic(); showIncident(); showHere(); showPicked() }
    }
    FileView { id: zones; path: "/usr/share/zoneinfo/zone.tab"; blockLoading: true; printErrors: false }

    // From the system, not the page: a browser gives some zones their old names (Asia/Calcutta), which zone.tab hasn't
    Process {
        running: true
        command: ["readlink", "-f", "/etc/localtime"]
        stdout: StdioCollector { id: linked }
        onExited: {
            root.zone = Quickshell.env("TZ") || linked.text.trim().replace(/^.*\/zoneinfo\//, "")
            root.zoneRead = true
            root.begin()
        }
    }

    function goTo(v, ms) {
        const to = M.valid(v)
        if (!to) return false
        if (!canDraw || !drawn) view = to
        if (canDraw && ready) { target = to; web.item.run("go", to, drawn ? ms : 0, ++moves) }
        return true
    }
    // On from where the move under way goes, so a held key goes on evenly
    function pan(dx, dy) { foot.shut(); if (view) goTo(M.pan(target || view, dx * 90, dy * 90), 260) }
    function zoomBy(d) { foot.shut(); if (view) goTo(M.zoom(target || view, d), 280) }
    // A view with its middle where the card isn't
    function beside(v) { return M.pan(v, -coverLeft / 2, coverFoot / 2) }
    // To a found place (Lookup.qml's)
    function toPlace(p) {
        const v = M.placeView(p, Math.max(120, width - coverLeft - 60), Math.max(120, height - coverFoot - 120), target || view)
        return !!v && goTo(beside(v), 1600)
    }
    // A point clicked stays where it is, unless the card comes over it
    function clear(at) {
        if (!view) return
        const o = M.offset(view, at.lng, at.lat)
        if (o.x + width / 2 < coverLeft + 24 || o.y + height / 2 > height - coverFoot - 24)
            goTo(beside({ lng: at.lng, lat: at.lat, zoom: view.zoom }), 400)
    }
    // One of a list on the map: into sight if it isn't, as close as the map is now
    function toSee(at) {
        if (!view) return
        const o = M.offset(target || view, at.lng, at.lat)
        if (Math.abs(o.x) > width / 2 - 40 || Math.abs(o.y) > height / 2 - 60) goTo(beside({ lng: at.lng, lat: at.lat, zoom: (target || view).zoom }), 600)
        else clear(at)
    }
    function showPin() { if (canDraw && ready) web.item.run("pin", pin ? { lng: pin.lng, lat: pin.lat } : null) }
    onPinChanged: showPin()
    function showMarks() { if (canDraw && ready) web.item.run("marks", marks) }
    onMarksChanged: showMarks()
    function showPicked() { if (canDraw && ready) web.item.run("picked", picked) }
    onPickedChanged: showPicked()
    function showWay() { if (canDraw && ready) web.item.run("route", way) }
    onWayChanged: showWay()
    function showEnds() { if (canDraw && ready) web.item.run("ends", ends) }
    onEndsChanged: showEnds()
    function showStep() { if (canDraw && ready) web.item.run("step", step) }
    onStepChanged: showStep()
    function showChargers() { if (canDraw && ready) web.item.run("chargers", chargers) }
    onChargersChanged: showChargers()
    function showCharger() { if (canDraw && ready) web.item.run("charger", charger) }
    onChargerChanged: showCharger()
    function showServices() { if (canDraw && ready) web.item.run("services", services) }
    onServicesChanged: showServices()
    function showService() { if (canDraw && ready) web.item.run("service", service) }
    onServiceChanged: showService()
    function showTraffic() { if (canDraw && ready) web.item.run("traffic", traffic) }
    onTrafficChanged: showTraffic()
    function showIncident() { if (canDraw && ready) web.item.run("incident", incident) }
    onIncidentChanged: showIncident()
    function showHere() { if (canDraw && ready) web.item.run("here", here) }
    onHereChanged: showHere()
    // A route whole, under the search and beside the zoom buttons
    function toBox(box) {
        const v = M.boxView(box, Math.max(120, width - coverLeft - 2 * toolsRoom), Math.max(120, height - coverFoot - 170))
        return !!v && goTo(M.pan(v, -coverLeft / 2, coverFoot / 2 - 20), 1200)
    }
    // To where this computer is, the whole of what it is sure of in sight
    function toHere(h) {
        const up = Math.max(h.accuracy, 100) / 111320, side = up / Math.max(0.01, Math.cos(h.lat * Math.PI / 180))
        const v = M.boxView([h.lng - side, h.lat - up, h.lng + side, h.lat + up], Math.max(120, width - coverLeft - 2 * toolsRoom), Math.max(120, height - coverFoot - 170))
        if (!v) return false
        if (!went) beforeHere = target || view
        const to = beside(Object.assign(v, { zoom: Math.min(v.zoom, 16) }))
        hiding = true               // the move changes the view and the target one after the other
        went = { lng: h.lng, lat: h.lat }
        goTo(to, 1600)
        hiding = false
        return true
    }
    function toOpened() {
        if (!view) return
        const there = M.same(target || view, opened)
        if (there && !before) return
        const to = there ? before : opened
        before = there ? null : target || view
        goTo(to, 1600)
    }
    function reload() { drawn = false; ready = false; failed = false; some = false; broken = ""; target = null; if (web.item) web.item.reload() }

    function heard(m) {
        if (m.ready) { ready = true; drawn = false; some = false; broken = ""; begin() }
        if (m.broken) { console.warn("Maps: " + m.broken); broken = m.broken }
        if (m.view) {
            if (!m.by) target = null                    // the user's hand took over
            else if (m.still && m.by === moves) target = null
            view = m.view
            foot.moved(view, !m.by)
        }
        // A click on the map is one beside its credits
        if (m.asked || m.mark || m.charger || m.service || m.traffic || m.way !== undefined) foot.shut()
        if (m.asked) asked(m.asked)
        if (m.mark) markAsked(m.mark, m.menu || null)
        if (m.charger) chargerAsked(m.charger, m.menu || null)
        if (m.service) serviceAsked(m.service, m.menu || null)
        if (m.traffic) trafficAsked(m.traffic, m.on || null)
        if (m.way !== undefined) wayAsked(m.way)
        if (m.drawn) drawn = true
        if (m.tiles) { some = true; failed = false }
        if (m.error) { console.warn("Maps: " + m.error); failed = true }
    }
    onLookChanged: if (canDraw && ready && view) web.item.run("restyle", look)

    Rectangle { anchors.fill: parent; color: root.light ? "#f3f1f2" : root.c.solid }
    // The page is made after the window's first frame (#6049): QtWebEngine's library and its processes take as long as the
    // rest of the window. All it is told meanwhile waits in the view, as it does until the page is ready
    property bool seen: false
    Connections { target: root.seen ? null : root.Window.window; function onFrameSwapped() { root.seen = true } }
    Timer { interval: 1000; running: !root.seen; onTriggered: root.seen = true }      // a window that draws nothing (out of sight)
    Loader {
        id: web
        anchors.fill: parent
        source: root.canDraw && root.seen ? "WebMap.qml" : ""
        Connections {
            target: web.item
            function onSaid(what) { root.heard(what) }
            // A click gives the page the keys; they stay the window's (AppKeys)
            function onActiveFocusChanged() { if (web.item.activeFocus) Qt.callLater(() => root.forceActiveFocus()) }
        }
    }
    AppEmpty {
        visible: !root.canDraw || web.status === Loader.Error || root.broken !== ""
        anchors.centerIn: parent
        c: root.c
        title: root.broken ? "The map can't be shown." : "Maps needs an update."
        text: root.broken ? root.broken + "\nPress ⌘R to try again." : "It needs QtWebEngine and a newer Quickshell. Run nightdrive update, then maps restart."
    }

    // A page that never says it is ready (a file of it missing) would leave the window blank without a word
    Timer { interval: 20000; running: root.canDraw && !root.ready && !root.broken; onTriggered: root.broken = "The map didn't start. Run maps log for details." }
    // Offline at the start: tried again by itself until something has come. Not until it is drawn: MapLibre calls an empty
    // map that too. Later on ⌘R reads the missing parts
    Timer { interval: 15000; repeat: true; running: root.failed && !root.some; onTriggered: root.reload() }

    AppFloatCard {
        c: root.c
        visible: root.failed
        x: Math.min((parent.width - width) / 2, parent.width - root.toolsRoom - width)
        y: root.wordsTop
        width: Math.min(offline.implicitWidth + 28, parent.width - 16 - root.toolsRoom); height: offline.implicitHeight + 18
        Text {
            id: offline
            anchors.centerIn: parent
            width: Math.min(implicitWidth, root.width - 16 - root.toolsRoom - 28)
            elide: Text.ElideRight
            textFormat: Text.PlainText
            text: "Part of the map didn't load. Press ⌘R to try again."
            color: root.c.text; font.family: root.c.font; font.pixelSize: Theme.size.body
        }
    }

    AppFloatCard {
        id: tools
        c: root.c
        anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 16
        width: 44; height: buttons.height + 8         // as wide as the search is high
        Column {
            id: buttons
            anchors.centerIn: parent
            spacing: 2
            component Tool: AppIconButton { c: root.c; width: 36; height: 36; glyphSize: 20; hitSize: 40; tipAlign: "right" }
            Tool { glyph: "plus"; tip: "Zoom in"; keys: "+"; onClicked: root.zoomBy(1) }
            Tool { glyph: "minus"; tip: "Zoom out"; keys: "−"; onClicked: root.zoomBy(-1) }
            Tool { glyph: root.seeking ? "loader-circle" : "locate-fixed"; spinning: root.seeking; tip: "My location"; keys: "⇧L"; picked: !!root.here; onClicked: root.hereAsked() }
            Tool { glyph: "ev-charger"; tip: "Charging points"; keys: "e"; picked: root.layered; onClicked: root.chargersAsked() }
            Tool { glyph: "traffic-cone"; tip: "Accidents and road works"; keys: "⇧T"; picked: root.trafficked; onClicked: root.trafficToggled() }
            Tool { glyph: root.light ? "moon" : "sun"; tip: root.light ? "Dark map" : "Light map"; keys: "t"; onClicked: root.lightAsked() }
        }
    }
    MapFoot { id: foot; c: root.c; light: root.light; view: root.view; routed: !!root.way; charging: root.chargerCredits; traffic: root.trafficCredits; drawn: root.visible && (root.canDraw && !root.broken ? root.drawn : !!root.view); anchors { left: parent.left; right: parent.right; bottom: parent.bottom } }
}
