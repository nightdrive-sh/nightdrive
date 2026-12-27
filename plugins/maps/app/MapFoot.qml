import QtQuick
import qs
import qs.kit
import "MapMath.js" as M

// The map's foot: the scale at the left, and at the right the © button, behind which is whose data shows: the map's own, the route's
// (with the link to fix the map, which FOSSGIS asks for), and the charging points' and the traffic's as their sources give them
// (lib/chargesources.py, lib/traffic.py: { text, url, licence, licence_url }).
// OpenStreetMap's guidelines ask that it is seen first without a click, and let it fold after five seconds or as the map is moved,
// when a button in the corner still has it (osmfoundation.org/wiki/Licence/Attribution_Guidelines); the others say no more (#6132). So
// it is open at first, and again for a moment when a source not shown before comes. Companion's does the same: web/mapscredit.js.
Item {
    id: root
    required property QtObject c
    property bool light: false
    property var view: null
    property bool routed: false         // a route is on the map
    property var charging: []           // the credits of the charging points' sources in view
    property var traffic: []            // the credits of the traffic's sources in view
    property bool drawn: true           // the map is in sight: the five seconds go
    readonly property color ink: light ? "#3a3540" : c.text
    readonly property color ground: light ? "#ccffffff" : Qt.rgba(c.solid.r, c.solid.g, c.solid.b, 0.75)
    readonly property var scale: view ? M.scale(view, 110, Prefs.imperial) : null
    height: 38
    // How far up from the foot it goes, with a gap: what lies over the map's foot begins above it
    readonly property real creditRoom: height + 8 + (open ? Math.max(0, panel.height - button.height) : 0)
    function link(url, text) { const esc = t => t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;"); return '<a href="' + esc(url) + '">' + esc(text) + "</a>" }
    function credited(what, list) { return list.length ? what + ": " + list.map(t => link(t.url, t.text) + ", " + link(t.licence_url, t.licence)).join(" · ") : "" }
    readonly property var lines: [
        credited("Traffic", traffic), credited("Charging points", charging),
        routed ? "Route: " + link("https://github.com/valhalla/valhalla", "Valhalla") + ", " + link("https://www.fossgis.de", "FOSSGIS") + " · " + link("https://www.openstreetmap.org/fixthemap", "Fix the map") : "",
        '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap' + (root.width < 480 ? "" : " contributors") + '</a>'
            + ' · <a href="https://openmaptiles.org">OpenMapTiles</a> · <a href="https://openfreemap.org">OpenFreeMap</a>'
    ].filter(t => t)

    property bool open: true
    property var at: null               // where the map was as it opened, or as the app's own move left it
    readonly property var sources: (routed ? ["route"] : []).concat(charging.map(t => t.url), traffic.map(t => t.url))
    property var shown: []              // those that have been in sight
    property bool held: false           // the user opened it: it stays, without a clock
    onSourcesChanged: {
        const fresh = sources.filter(s => !shown.includes(s))
        if (!fresh.length) return
        shown = shown.concat(fresh)
        if (!open || !held) show(false)
    }
    onDrawnChanged: if (!drawn) fold.stop(); else if (open && !held) fold.restart()
    Component.onCompleted: if (drawn) fold.restart()
    Timer { id: fold; interval: 5000; onTriggered: root.open = false }
    // After the click that closes it: what makes room for it would else move from under the pointer before the release
    Timer { id: soon; interval: 300; onTriggered: root.shut() }
    function show(byHand) { at = view; held = byHand; open = true; soon.stop(); if (drawn && !held) fold.restart(); else fold.stop() }
    function shut() { open = false; fold.stop(); soon.stop() }
    // The map is at v. Not every word of it is a move: a window made smaller tells its view too
    function moved(v, byHand) { if (!byHand || !at) at = v; else if (open && !M.same(at, v)) shut() }

    Rectangle {
        visible: !!root.scale
        x: 12; y: 6
        width: bar.width + 16; height: 24; radius: 6
        color: root.ground
        Item {
            id: bar
            x: 8; width: root.scale ? root.scale.width : 0; height: parent.height
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                y: 2
                textFormat: Text.PlainText
                text: root.scale ? root.scale.label : ""
                color: root.ink; font.family: root.c.font; font.pixelSize: Theme.size.caption
            }
            Rectangle { y: 18; width: parent.width; height: 1.5; color: root.ink }
            Rectangle { y: 14; width: 1.5; height: 5; color: root.ink }
            Rectangle { y: 14; x: parent.width - width; width: 1.5; height: 5; color: root.ink }
        }
    }
    // A press anywhere else in the window closes what the user opened, and goes on to what is under it
    MouseArea {
        parent: root.Window.window ? root.Window.window.contentItem : root
        anchors.fill: parent
        z: 1000
        enabled: root.open && root.held
        acceptedButtons: Qt.AllButtons
        onPressed: m => {
            m.accepted = false
            // around: how far past its edges the button takes a click
            const on = (i, around) => { const p = mapToItem(i, m.x, m.y); return p.x >= -around && p.y >= -around && p.x <= i.width + around && p.y <= i.height + around }
            if (!on(panel, 0) && !on(button, (press.hitSize - button.width) / 2)) soon.restart()
        }
        onWheel: w => w.accepted = false
    }
    Rectangle {
        id: panel
        visible: root.open
        anchors { right: button.left; rightMargin: 6; bottom: button.bottom }
        readonly property real most: Math.max(150, root.width - 146 - button.width - 18)       // clear of the scale
        width: Math.min(words.implicitWidth, most - 14) + 14; height: Math.max(button.height, Math.floor(words.height) + 8); radius: 6
        color: root.ground
        // Its clicks aren't the map's
        MouseArea { anchors.fill: parent }
        Text {
            id: words
            x: 7; y: 4
            width: panel.most - 14
            horizontalAlignment: Text.AlignLeft
            wrapMode: Text.Wrap
            textFormat: Text.StyledText
            text: root.lines.join("<br>")
            lineHeight: 1.15
            color: root.ink; linkColor: root.ink
            font.family: root.c.font; font.pixelSize: Theme.size.caption
            onLinkActivated: link => Qt.openUrlExternally(link)
            HoverHandler { cursorShape: words.hoveredLink ? Qt.PointingHandCursor : Qt.ArrowCursor }
        }
    }
    Rectangle {
        id: button
        anchors { right: parent.right; rightMargin: 12 }
        y: 6; width: 24; height: 24; radius: 6
        color: root.ground
        AppIconButton {
            id: press
            anchors.fill: parent
            c: root.c; glyph: "copyright"; glyphColor: root.ink; hoverGlyphColor: root.ink; hitSize: 32
            hoverColor: root.light ? "#14000000" : root.c.hover
            tip: root.open ? "" : "Whose data the map shows"; tipSide: "above"; tipAlign: "right"
            onClicked: { if (root.open) root.shut(); else root.show(true) }
        }
    }
}
