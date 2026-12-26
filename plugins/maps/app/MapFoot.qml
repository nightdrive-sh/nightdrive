import QtQuick
import qs
import qs.kit
import "MapMath.js" as M

// The map's foot: the scale at the left, and at the right whose map it is. The credit is OpenStreetMap's licence's and
// OpenFreeMap's terms' own condition: always in sight, with its links. So is the route's over it, with the link to
// fix the map, and the charging points' (Fintraffic's CC BY 4.0). Over them those of the disturbances of the traffic, as their sources give
// them (lib/traffic.py: { text, url, licence, licence_url }).
Item {
    id: root
    required property QtObject c
    property bool light: false
    property var view: null
    property bool routed: false         // a route is on the map
    property bool charging: false       // the charging points are
    property var traffic: []            // the credits of the traffic's sources in view
    readonly property color ink: light ? "#3a3540" : c.text
    readonly property color ground: light ? "#ccffffff" : Qt.rgba(c.solid.r, c.solid.g, c.solid.b, 0.75)
    readonly property var scale: view ? M.scale(view, 110, Prefs.imperial) : null
    height: 38
    // The credits have to be readable while what they are of shows: how far up they go, with a gap
    readonly property real creditRoom: height + 8 + (over.length ? 23 * over.length - 8 : 0)
    function link(url, text) { const esc = t => t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;"); return '<a href="' + esc(url) + '">' + esc(text) + "</a>" }
    // Those over the map's own, from the lowest up
    readonly property var over: [
        routed ? "Route: " + link("https://github.com/valhalla/valhalla", "Valhalla") + ", " + link("https://www.fossgis.de", "FOSSGIS") + " · " + link("https://www.openstreetmap.org/fixthemap", "Fix the map") : "",
        charging ? "Charging points: " + link("https://www.digitraffic.fi/en/road-traffic/afir/", "Fintraffic / digitraffic.fi") + ", " + link("https://creativecommons.org/licenses/by/4.0/", "CC BY 4.0") : "",
        traffic.length ? "Traffic: " + traffic.map(t => link(t.url, t.text) + ", " + link(t.licence_url, t.licence)).join(" · ") : ""
    ].filter(t => t)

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
    component Credit: Rectangle {
        id: pill
        property alias text: words.text
        anchors.right: parent.right; anchors.rightMargin: 12
        width: words.implicitWidth + 14; height: 20; radius: 6
        color: root.ground
        Text {
            id: words
            anchors.centerIn: parent
            textFormat: Text.StyledText
            color: root.ink; linkColor: root.ink
            font.family: root.c.font; font.pixelSize: Theme.size.caption
            onLinkActivated: link => Qt.openUrlExternally(link)
            HoverHandler { cursorShape: words.hoveredLink ? Qt.PointingHandCursor : Qt.ArrowCursor }
        }
    }
    Repeater {
        model: root.over
        delegate: Credit {
            required property string modelData
            required property int index
            y: -15 - 23 * index
            text: modelData
        }
    }
    Credit {
        y: 8
        text: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap' + (root.width < 480 ? "" : " contributors") + '</a>'
            + ' · <a href="https://openmaptiles.org">OpenMapTiles</a> · <a href="https://openfreemap.org">OpenFreeMap</a>'
    }
}
