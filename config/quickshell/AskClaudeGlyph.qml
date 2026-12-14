import QtQuick
import QtQuick.Shapes

// Ask Claude's mark (#5141): the robot, Claude's everywhere, which looks about and blinks while Claude works (running) and
// is still otherwise. It was a speech bubble with hopping dots from #3704, to tell Ask Claude from the Claude menu and
// the sessions; since then the apps' assistants have the robot too (#5131), and the place and the name tell which one it
// is. Drawn here rather than taken from the icon font, whose eyes can't move; the shape is Lucide's bot in its 24-unit
// box, scaled to size.
Item {
    id: g
    property real size: 18
    property color color: Theme.accent
    property bool running: false

    // --- Tunables ---
    readonly property real glance: 2         // how far the eyes go to a side, in the 24-unit box
    readonly property int glanceMs: 140      // the way there
    readonly property int restMs: 900        // how long they stay: still most of the time, so it is quiet beside your work
    readonly property int blinkMs: 80        // shut, and again open

    // Drawn 2/24 higher than its box: the head, which the eye takes for the icon, is 8-20 of 24 under a thin antenna, so
    // centred by the box it sat low beside its text (as LauncherRow's nudge, #4955). On a whole pixel of the screen
    readonly property real lift: Math.round(size / 12 * Screen.devicePixelRatio) / Screen.devicePixelRatio

    implicitWidth: size
    implicitHeight: size

    Item {
        y: -g.lift
        width: 24
        height: 24
        scale: g.size / 24
        transformOrigin: Item.TopLeft

        Shape {
            anchors.fill: parent
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeColor: g.color
                strokeWidth: 2
                fillColor: "transparent"
                capStyle: ShapePath.RoundCap
                joinStyle: ShapePath.RoundJoin
                PathSvg { path: "M12 8V4H8M6 8H18A2 2 0 0 1 20 10V18A2 2 0 0 1 18 20H6A2 2 0 0 1 4 18V10A2 2 0 0 1 6 8ZM2 14H4M20 14H22" }
            }
        }
        Item {
            id: eyes
            property real look: 0    // -1 left, 0 ahead, 1 right
            property real open: 1    // 0 shut: a dot, as the line's round ends are all that is left
            Repeater {
                model: [9, 15]
                Rectangle {
                    required property real modelData
                    x: modelData - width / 2 + eyes.look * g.glance
                    y: 14 - height / 2
                    width: 2
                    height: 2 + 2 * eyes.open
                    radius: 1
                    color: g.color
                }
            }
        }
        // Pauses for the most part, during which Qt draws no frames: the bar isn't redrawn all the while Claude works
        SequentialAnimation {
            running: g.running
            loops: Animation.Infinite
            onRunningChanged: if (!running) { eyes.look = 0; eyes.open = 1 }
            NumberAnimation { target: eyes; property: "look"; to: -1; duration: g.glanceMs; easing.type: Easing.OutQuad }
            PauseAnimation { duration: g.restMs }
            NumberAnimation { target: eyes; property: "look"; to: 1; duration: g.glanceMs * 1.5; easing.type: Easing.InOutQuad }
            PauseAnimation { duration: g.restMs }
            NumberAnimation { target: eyes; property: "look"; to: 0; duration: g.glanceMs; easing.type: Easing.OutQuad }
            PauseAnimation { duration: g.restMs / 2 }
            NumberAnimation { target: eyes; property: "open"; to: 0; duration: g.blinkMs }
            NumberAnimation { target: eyes; property: "open"; to: 1; duration: g.blinkMs }
            PauseAnimation { duration: g.restMs }
        }
    }
}
