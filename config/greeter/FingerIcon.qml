import QtQuick
import QtQuick.Effects
import QtQuick.Shapes

// The fingerprint under the lock's password while the reader waits for a finger (LoginView.qml, #6230; Jari picked it in
// the demo docs/demos/lock-finger, way c). As it appears its lines are drawn light one by one, and stay: nothing moves
// while it waits. The right finger makes it white and glowing, a wrong one red with a small shake.
// Lucide's fingerprint-pattern drawn as shapes, not taken from the icon font, whose lines can't be drawn one by one.
// Only shows: lock.qml opens the lock by its own clock, whatever becomes of this.
Item {
    id: icon

    property bool shown: false
    property bool matched: false
    property int misses: 0          // each one more is a wrong finger
    property color color: "#c0caf5"
    property color danger: "#f7768e"
    property color glow: "#e0bff2"

    // --- Tunables (ms) ---
    readonly property int lineMs: 320       // a line's drawing
    readonly property int nextMs: 110       // from one line's start to the next's
    readonly property int fadeMs: 250       // its going
    readonly property int litMs: 120        // white at the right finger: well before the lock opens
    readonly property int redMs: 700        // how long a wrong finger shows

    // Lucide 1.57.0's paths in their 24-unit box, from the middle out, with their lengths (a dash that long is the line)
    readonly property var lines: [
        { d: "M12 10a2 2 0 0 0-2 2c0 1.02-.1 2.51-.26 4", length: 7.15 },
        { d: "M14 13.12c0 2.38 0 6.38-1 8.88", length: 8.98 },
        { d: "M8.65 22c.21-.66.45-1.32.57-2", length: 2.08 },
        { d: "M9 6.8a6 6 0 0 1 9 5.2v2", length: 14.57 },
        { d: "M5 19.5C5.5 18 6 15 6 12a6 6 0 0 1 .34-2", length: 9.63 },
        { d: "M17.29 21.02c.12-.6.43-2.3.5-3.02", length: 3.06 },
        { d: "M2 12a10 10 0 0 1 18-6", length: 24.98 },
        { d: "M21.8 16c.2-2 .131-5.354 0-6", length: 6.01 },
        { d: "M2 16h.01", length: 0.01 },
    ]
    readonly property int drawMs: (lines.length - 1) * nextMs + lineMs
    property real drawn: 0          // ms into the drawing
    property bool red: false

    implicitWidth: 32
    implicitHeight: 32
    visible: opacity > 0
    opacity: shown ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: icon.fadeMs } }

    // Drawn anew only when it had gone: back while still fading, it goes on as it was
    onShownChanged: if (shown && opacity === 0) drawing.restart()
    onMatchedChanged: if (matched) { drawing.stop(); drawn = drawMs; red = false }
    // Only one that comes while it shows: a new screen's icon is given the earlier misses as it is made
    onMissesChanged: if (misses > 0 && shown) { red = true; redOver.restart(); shake.restart() }

    NumberAnimation { id: drawing; target: icon; property: "drawn"; from: 0; to: icon.drawMs; duration: icon.drawMs }
    Timer { id: redOver; interval: icon.redMs; onTriggered: icon.red = false }
    SequentialAnimation {
        id: shake
        NumberAnimation { target: moved; property: "x"; to: -5; duration: 70 }
        NumberAnimation { target: moved; property: "x"; to: 5; duration: 70 }
        NumberAnimation { target: moved; property: "x"; to: -3; duration: 70 }
        NumberAnimation { target: moved; property: "x"; to: 3; duration: 70 }
        NumberAnimation { target: moved; property: "x"; to: 0; duration: 70 }
    }

    Item {
        id: moved
        width: icon.width; height: icon.height
        property color ink: icon.matched ? "#ffffff" : icon.red ? icon.danger : icon.color
        Behavior on ink { ColorAnimation { duration: icon.litMs } }

        layer.enabled: icon.matched
        layer.effect: MultiEffect {
            shadowEnabled: true
            shadowColor: icon.glow
            shadowBlur: 1.0
            blurMax: 16
            shadowHorizontalOffset: 0
            shadowVerticalOffset: 0
            autoPaddingEnabled: true
        }

        Repeater {
            model: icon.lines
            Shape {
                id: line
                required property var modelData
                required property int index
                readonly property real part: Math.max(0, Math.min(1, (icon.drawn - index * icon.nextMs) / icon.lineMs))
                readonly property real eased: 1 - Math.pow(1 - part, 2)
                width: 24; height: 24
                scale: icon.width / 24
                transformOrigin: Item.TopLeft
                preferredRendererType: Shape.CurveRenderer

                // The whole line, dim, under the light one
                ShapePath {
                    strokeColor: Qt.alpha(moved.ink, 0.2)
                    strokeWidth: 2; fillColor: "transparent"
                    capStyle: ShapePath.RoundCap; joinStyle: ShapePath.RoundJoin
                    PathSvg { path: line.modelData.d }
                }
                ShapePath {
                    // Not there before its turn: even an empty dash has its round ends
                    strokeColor: Qt.alpha(moved.ink, Math.min(1, line.part * 6))
                    strokeWidth: 2; fillColor: "transparent"
                    capStyle: ShapePath.RoundCap; joinStyle: ShapePath.RoundJoin
                    strokeStyle: line.part < 1 ? ShapePath.DashLine : ShapePath.SolidLine
                    // In stroke widths
                    dashPattern: [Math.max(0.01, line.modelData.length * line.eased / 2), 100]
                    PathSvg { path: line.modelData.d }
                }
            }
        }
    }
}
