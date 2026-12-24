import QtQuick
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "MapMath.js" as M

// The map with what lies on it: the zoom buttons, the scale and whose data it is. `view` is where it is, { lng, lat,
// zoom }, whether the user's hand moved it (the page says so) or a key did (pan, zoomBy, goTo here). The page draws;
// without it (no QtWebEngine) the view still works, and a line says what is missing.
Item {
    id: root
    required property QtObject c
    property bool light: false
    readonly property var look: ({ light: light, ground: String(c.solid), primary: String(c.primary), text: String(c.text),
                                   font: Theme.font.replace(/ Variable$/, ""), lang: Qt.locale().name.split("_")[0] })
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
    property bool zoneRead: false
    property string zone: ""

    signal lightAsked()

    // Where it was last (AppPlace), or null on a first start: then the time zone's city
    function place(kept) { view = M.valid(kept); placed = true; begin() }
    function begin() {
        if (!placed || !zoneRead || (canDraw && !ready)) return
        if (!view) view = M.zoneView(zones.text(), zone) || { lng: 15, lat: 52, zoom: 3.5 }
        if (!opened) opened = view
        if (canDraw) web.item.run("start", look, view)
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
    function pan(dx, dy) { if (view) goTo(M.pan(target || view, dx * 90, dy * 90), 260) }
    function zoomBy(d) { if (view) goTo(M.zoom(target || view, d), 280) }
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
        }
        if (m.drawn) drawn = true
        if (m.tiles) { some = true; failed = false }
        if (m.error) { console.warn("Maps: " + m.error); failed = true }
    }
    onLookChanged: if (canDraw && ready && view) web.item.run("restyle", look)

    Rectangle { anchors.fill: parent; color: root.light ? "#f3f1f2" : root.c.solid }
    Loader {
        id: web
        anchors.fill: parent
        source: root.canDraw ? "WebMap.qml" : ""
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
        title: root.broken ? "The map can't be drawn." : "The map can't be drawn yet."
        text: root.broken ? root.broken + "\n⌘R tries again." : "It needs QtWebEngine and Nightdrive's newest Quickshell: run nightdrive update, then maps restart."
    }

    // A page that never says it is ready (a file of it missing) would leave the window blank without a word
    Timer { interval: 20000; running: root.canDraw && !root.ready && !root.broken; onTriggered: root.broken = "Its page didn't start (maps log says more)." }
    // Offline at the start: tried again by itself until something has come. Not until it is drawn: MapLibre calls an empty
    // map that too. Later on ⌘R reads the missing parts
    Timer { interval: 15000; repeat: true; running: root.failed && !root.some; onTriggered: root.reload() }

    AppFloatCard {
        c: root.c
        visible: root.failed
        anchors.horizontalCenter: parent.horizontalCenter
        y: 16
        width: Math.min(offline.implicitWidth + 28, parent.width - 32); height: offline.implicitHeight + 18
        Text {
            id: offline
            anchors.centerIn: parent
            width: Math.min(implicitWidth, root.width - 60)
            elide: Text.ElideRight
            textFormat: Text.PlainText
            text: "Part of the map didn't load. ⌘R tries again"
            color: root.c.text; font.family: root.c.font; font.pixelSize: Theme.size.body
        }
    }

    AppFloatCard {
        c: root.c
        anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 16
        width: 36; height: buttons.height + 8
        Column {
            id: buttons
            anchors.centerIn: parent
            spacing: 2
            component Tool: AppIconButton { c: root.c; width: 28; height: 28; glyphSize: 16; hitSize: 34; tipAlign: "right" }
            Tool { glyph: "plus"; tip: "Zoom in"; keys: "+"; onClicked: root.zoomBy(1) }
            Tool { glyph: "minus"; tip: "Zoom out"; keys: "−"; onClicked: root.zoomBy(-1) }
            Tool { glyph: "undo-2"; tip: "Where it opened, and back"; keys: "0"; onClicked: root.toOpened() }
            Tool { glyph: root.light ? "moon" : "sun"; tip: root.light ? "Dark map" : "Light map"; keys: "t"; onClicked: root.lightAsked() }
        }
    }
    MapFoot { c: root.c; light: root.light; view: root.view; anchors { left: parent.left; right: parent.right; bottom: parent.bottom } }
}
