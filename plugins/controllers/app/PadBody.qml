import QtQuick
import QtQuick.Shapes
import qs

// A game controller's body: its left half from the device's file (`half`, an SVG path on the drawing), mirrored, and a line
// from each control to its action's words beside the body (DeviceLabel) while they are there.
Item {
    id: root
    required property var view
    readonly property var device: view.device
    readonly property real u: view.unit

    Repeater {
        model: 2
        Shape {
            required property int index
            anchors.fill: parent
            preferredRendererType: Shape.CurveRenderer
            transform: [
                Scale { xScale: root.u * (index ? -1 : 1); yScale: root.u },
                Translate { x: index ? root.width : 0 }
            ]
            ShapePath {
                strokeColor: root.view.track
                strokeWidth: 1.5
                fillColor: "#2b2b35"
                PathSvg { path: root.device.half }
            }
        }
    }
    // Over the hairline between the halves
    Rectangle { x: root.width / 2 - 1; width: 2; y: 120 * root.u; height: 286 * root.u; color: "#2b2b35" }
    Repeater {
        model: root.view.beside ? root.device.controls : []
        Shape {
            id: line
            required property var modelData
            readonly property real cx: modelData.x + modelData.w / 2
            readonly property real cy: modelData.y + modelData.h / 2
            readonly property bool picked: root.view.picked === modelData.id
            anchors.fill: parent
            preferredRendererType: Shape.CurveRenderer
            opacity: picked ? 1 : root.view.away || !root.view.store.entry(root.device.id, modelData.id) ? 0.25 : 0.6
            transform: Scale { xScale: root.u; yScale: root.u }
            ShapePath {
                strokeColor: line.picked ? root.view.c.accent : "#6f6780"
                strokeWidth: line.picked ? 2 : 1.2
                fillColor: "transparent"
                PathSvg {
                    path: ({ l: `M192 ${line.modelData.ly} H214 L${line.cx} ${line.cy}`, r: `M808 ${line.modelData.ly} H786 L${line.cx} ${line.cy}`,
                             t: `M${line.cx} ${line.modelData.ly + 14} V${line.cy}`, b: `M${line.cx} ${line.modelData.ly - 14} V${line.cy}` })[line.modelData.side]
                }
            }
        }
    }
}
