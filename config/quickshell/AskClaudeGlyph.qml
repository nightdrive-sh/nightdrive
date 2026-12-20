import QtQuick
import QtQuick.Shapes

// Ask Claude's mark (#5141): the robot, Claude's everywhere, which looks about and blinks while Claude works (running) and
// is still otherwise. It was a speech bubble with hopping dots from #3704, to tell Ask Claude from the Claude menu and
// the sessions; since then the apps' assistants have the robot too (#5131), and the place and the name tell which one it
// is. Drawn here rather than taken from the icon font, whose eyes can't move; the shape is Lucide's bot in its 24-unit
// box, scaled to size.
// mood gives it another small motion while it works (#5556, the demo docs/demos/ask-claude-robot): AskClaudeWorking sets
// it by the line beside it (AskClaudeThinking.js). Each is quiet, pausing most of the time, and stops when it does.
Item {
    id: g
    property real size: 18
    property color color: Theme.accent
    property bool running: false
    // look (about and blink), antenna (it twitches, its tip lights), ponder (eyes up and away, a tilt), squint, sleep
    // (eyes shut, zzz), sweat (a drop), idea (a spark, eyes wide), tool (looks at its work, the tip a busy light),
    // type (eyes down, a small nod)
    property string mood: "look"

    // --- Tunables ---
    readonly property real glance: 2         // how far the eyes go to a side, in the 24-unit box
    readonly property int glanceMs: 140      // the way there
    readonly property int restMs: 900        // how long they stay: still most of the time, so it is quiet beside your work
    readonly property int blinkMs: 80        // shut, and again open
    readonly property int settleMs: 180      // back to rest between moods

    // Drawn 2/24 higher than its box: the head, which the eye takes for the icon, is 8-20 of 24 under a thin antenna, so
    // centred by the box it sat low beside its text (as LauncherRow's nudge, #4955). On a whole pixel of the screen
    readonly property real lift: Math.round(size / 12 * Screen.devicePixelRatio) / Screen.devicePixelRatio

    implicitWidth: size
    implicitHeight: size

    // The moving parts, in the 24-unit box
    QtObject {
        id: p
        property real look: 0       // eyes: -1 left, 0 ahead, 1 right
        property real up: 0         // eyes up (-) or down (+)
        property real open: 1       // eyes' height: 1 open, .5 a dot (a blink), .25 shut, 1.3 wide
        property real ant: 0        // the antenna's turn, in degrees
        property real tip: 0        // its tip's light
        property real tilt: 0       // the head's tilt, in degrees
        property real breath: 1     // its scale
        property real nod: 0        // its rise
        property real drop: 0       // the sweat drop's way down, and its opacity below
        property real dropOn: 0
        property real spark: 0      // the spark's opacity, and its size below
        property real sparkSize: 1
        property real zzz: -1       // zzz's phase 0..1; -1 none
    }
    // The mood that plays: none while it settles from the one before
    property string playing: ""
    function changed() { playing = ""; settle.restart() }
    onMoodChanged: changed()
    onRunningChanged: changed()
    // Created running (a window on a conversation already busy): no change comes to start it
    Component.onCompleted: changed()

    Item {
        y: -g.lift
        width: 24
        height: 24
        scale: g.size / 24
        transformOrigin: Item.TopLeft

        // The head, its antenna and eyes: tilting, breathing and nodding about the head's foot
        Item {
            width: 24
            height: 24
            transform: [
                Rotation { origin.x: 12; origin.y: 20; angle: p.tilt },
                Scale { origin.x: 12; origin.y: 20; xScale: p.breath; yScale: p.breath },
                Translate { y: p.nod }
            ]
            Item {
                width: 24
                height: 24
                transform: Rotation { origin.x: 12; origin.y: 8; angle: p.ant }
                Shape {
                    anchors.fill: parent
                    preferredRendererType: Shape.CurveRenderer
                    ShapePath {
                        strokeColor: g.color
                        strokeWidth: 2
                        fillColor: "transparent"
                        capStyle: ShapePath.RoundCap
                        joinStyle: ShapePath.RoundJoin
                        PathSvg { path: "M12 8V4H8" }
                    }
                }
                Rectangle {
                    x: 8 - 1.6; y: 4 - 1.6; width: 3.2; height: 3.2; radius: 1.6
                    color: g.color
                    opacity: p.tip
                    visible: opacity > 0
                }
            }
            Shape {
                anchors.fill: parent
                preferredRendererType: Shape.CurveRenderer
                ShapePath {
                    strokeColor: g.color
                    strokeWidth: 2
                    fillColor: "transparent"
                    capStyle: ShapePath.RoundCap
                    joinStyle: ShapePath.RoundJoin
                    PathSvg { path: "M6 8H18A2 2 0 0 1 20 10V18A2 2 0 0 1 18 20H6A2 2 0 0 1 4 18V10A2 2 0 0 1 6 8ZM2 14H4M20 14H22" }
                }
            }
            Repeater {
                model: [9, 15]
                Rectangle {
                    required property real modelData
                    x: modelData - width / 2 + p.look * g.glance
                    y: 14 + p.up - height / 2
                    width: 2
                    height: Math.max(1, 4 * p.open)
                    radius: Math.min(1, height / 2)
                    color: g.color
                }
            }
        }

        // The extras, outside the box: zzz, the sweat drop, the spark
        Repeater {
            model: [0, 0.5]
            Text {
                required property real modelData
                readonly property real t: (p.zzz + modelData) % 1
                visible: p.zzz >= 0
                x: 18 + 3 * t
                y: 0.5 - 6 * t
                opacity: t < 0.2 ? t / 0.2 : t < 0.8 ? 1 - 0.2 * (t - 0.2) / 0.6 : 0.8 * (1 - t) / 0.2
                text: "z"
                color: g.color
                font { family: Theme.font; pixelSize: 6; bold: true }
            }
        }
        Shape {
            anchors.fill: parent
            visible: p.dropOn > 0
            opacity: p.dropOn
            preferredRendererType: Shape.CurveRenderer
            transform: Translate { y: p.drop }
            ShapePath {
                strokeColor: "transparent"
                fillColor: g.color
                PathSvg { path: "M21.8 4.6C22.5 5.6 22.9 6.3 22.9 6.8A1.1 1.1 0 0 1 20.7 6.8C20.7 6.3 21.1 5.6 21.8 4.6Z" }
            }
        }
        Shape {
            anchors.fill: parent
            visible: p.spark > 0
            opacity: p.spark
            preferredRendererType: Shape.CurveRenderer
            transform: Scale { origin.x: 19; origin.y: 4; xScale: p.sparkSize; yScale: p.sparkSize }
            ShapePath {
                strokeColor: g.color
                strokeWidth: 1.5
                fillColor: "transparent"
                capStyle: ShapePath.RoundCap
                PathSvg { path: "M19 2.4V0.2M21 3.4L22.6 1.8M21.6 5.6H23.6" }
            }
        }
    }

    // Back to rest, then the mood's own motion (AskClaudeMoods), while it runs; finished, not stopped: a restart stops it too
    ParallelAnimation {
        id: settle
        onFinished: if (g.running) g.playing = g.mood || "look"
        NumberAnimation { target: p; properties: "look,up,ant,tip,tilt,nod,drop,dropOn,spark"; to: 0; duration: g.settleMs; easing.type: Easing.OutQuad }
        NumberAnimation { target: p; properties: "open,breath,sparkSize"; to: 1; duration: g.settleMs; easing.type: Easing.OutQuad }
        ScriptAction { script: p.zzz = -1 }
    }
    AskClaudeMoods {
        parts: p
        glyph: g
    }
}
