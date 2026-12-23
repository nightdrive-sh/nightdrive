import QtQuick
import QtQuick.Shapes

// A knob: an arc of its level round the cap, 270° from its lower left, and the cap's line at the same place. Only shown:
// it is turned on the device.
Item {
    id: root
    required property var view
    property real value: 0          // 0–1
    property bool on: false         // it has an action: the arc in the theme's colour
    readonly property real thick: Math.max(2, 3 * view.unit)
    component Arc: ShapePath {
        property real part: 1
        strokeWidth: root.thick
        fillColor: "transparent"
        capStyle: ShapePath.RoundCap
        PathAngleArc {
            centerX: root.width / 2; centerY: root.height / 2
            radiusX: (root.width - root.thick) / 2; radiusY: radiusX
            startAngle: 135; sweepAngle: 270 * part
        }
    }
    Shape {
        anchors.fill: parent
        preferredRendererType: Shape.CurveRenderer
        Arc { strokeColor: root.view.track }
        // At 0 a round cap alone would be a dot
        Arc { strokeColor: root.value < 0.005 ? "transparent" : root.on ? root.view.c.primary : root.view.printed; part: root.value }
    }
    Rectangle {
        anchors.centerIn: parent
        width: Math.round(parent.width * 0.66); height: width; radius: width / 2
        rotation: 270 * root.value - 135
        color: root.view.cap
        border.color: root.view.capTop
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            y: parent.height * 0.08
            width: Math.max(1.5, 2.4 * root.view.unit); height: parent.height * 0.32
            radius: width / 2
            color: root.view.bright
        }
    }
}
