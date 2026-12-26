import QtQuick
import QtQuick.Shapes
import qs
import "Charge.js" as Charge

// A charger's mark as the map draws it (web/chargers.js), at the top of its tile: the bolt, its power and the free ones, in its
// state's colour
Rectangle {
    id: root
    required property QtObject c
    required property var site          // { kw, state, free, total }
    width: row.width + 18; height: 24; radius: 7
    color: Charge.tint(site.state, c)
    Row {
        id: row
        anchors.centerIn: parent
        spacing: 5
        component Bit: Text { anchors.verticalCenter: parent.verticalCenter; textFormat: Text.PlainText; color: root.c.solid; font.pixelSize: Theme.size.body; font.family: root.c.font; font.weight: Theme.weight.bold; font.features: { "tnum": 1 } }
        Shape {
            anchors.verticalCenter: parent.verticalCenter
            width: 9; height: 10; preferredRendererType: Shape.CurveRenderer
            ShapePath { strokeWidth: -1; fillColor: root.c.solid; PathSvg { path: "M6.4 0 1.4 5.8h3L3.6 10 8.6 4.2H5.4z" } }
        }
        Bit { text: root.site.kw + " kW" }
        Bit { visible: !!root.site.total; text: (root.site.state === "unknown" ? "?" : root.site.free) + "/" + root.site.total; font.weight: Theme.weight.demibold }
    }
}
