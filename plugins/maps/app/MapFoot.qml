import QtQuick
import qs
import qs.kit
import "MapMath.js" as M

// The map's foot: the scale at the left, and at the right whose map it is. The credit is OpenStreetMap's licence's and
// OpenFreeMap's terms' own condition: always in sight, with its links. So is the route's over it, with the link to
// fix the map, and the charging points' (Fintraffic's CC BY 4.0).
Item {
    id: root
    required property QtObject c
    property bool light: false
    property var view: null
    property bool routed: false         // a route is on the map
    property bool charging: false       // the charging points are
    readonly property color ink: light ? "#3a3540" : c.text
    readonly property color ground: light ? "#ccffffff" : Qt.rgba(c.solid.r, c.solid.g, c.solid.b, 0.75)
    readonly property var scale: view ? M.scale(view, 110, Prefs.imperial) : null
    height: 38
    // The credits have to be readable while what they are of shows: how far up they go, with a gap
    readonly property real creditRoom: height + 8 + (routed && charging ? 38 : routed || charging ? 15 : 0)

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
    Credit {
        visible: root.charging
        y: root.routed ? -38 : -15
        text: 'Charging points: <a href="https://www.digitraffic.fi/en/road-traffic/afir/">Fintraffic / digitraffic.fi</a>, <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>'
    }
    Credit {
        visible: root.routed
        y: -15
        text: 'Route: <a href="https://github.com/valhalla/valhalla">Valhalla</a>, <a href="https://www.fossgis.de">FOSSGIS</a>'
            + ' · <a href="https://www.openstreetmap.org/fixthemap">Fix the map</a>'
    }
    Credit {
        y: 8
        text: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap' + (root.width < 480 ? "" : " contributors") + '</a>'
            + ' · <a href="https://openmaptiles.org">OpenMapTiles</a> · <a href="https://openfreemap.org">OpenFreeMap</a>'
    }
}
