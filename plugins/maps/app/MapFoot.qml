import QtQuick
import qs
import qs.kit
import "MapMath.js" as M

// The map's foot: the scale at the left, and at the right whose map it is. The credit is OpenStreetMap's licence's and
// OpenFreeMap's terms' own condition: always in sight, with its links.
Item {
    id: root
    required property QtObject c
    property bool light: false
    property var view: null
    readonly property color ink: light ? "#3a3540" : c.text
    readonly property color ground: light ? "#ccffffff" : Qt.rgba(c.solid.r, c.solid.g, c.solid.b, 0.75)
    readonly property bool imperial: ["us", "uk"].includes(Regional.key)     // Settings › Region
    readonly property var scale: view ? M.scale(view, 110, imperial) : null
    height: 38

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
    Rectangle {
        anchors.right: parent.right; anchors.rightMargin: 12
        y: 8
        width: credit.implicitWidth + 14; height: 20; radius: 6
        color: root.ground
        Text {
            id: credit
            anchors.centerIn: parent
            textFormat: Text.StyledText
            readonly property bool brief: root.width < 480
            text: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap' + (brief ? "" : " contributors") + '</a>'
                + ' · <a href="https://openmaptiles.org">OpenMapTiles</a> · <a href="https://openfreemap.org">OpenFreeMap</a>'
            color: root.ink; linkColor: root.ink
            font.family: root.c.font; font.pixelSize: Theme.size.caption
            onLinkActivated: link => Qt.openUrlExternally(link)
            HoverHandler { cursorShape: credit.hoveredLink ? Qt.PointingHandCursor : Qt.ArrowCursor }
        }
    }
}
