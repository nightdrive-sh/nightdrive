import QtQuick

// AskClaudeGlyph's moods (#5556): the motion of each, on the glyph's parts, playing while the glyph's playing is its
// name. Between moods the glyph settles its parts back to rest first, so each starts from there. They pause for the
// most part, as the plain look does, so it is quiet beside what you read; the timings are the demo's
// (docs/demos/ask-claude-robot), agreed with Jari 20.12.2026.
Item {
    id: m
    required property QtObject parts
    required property Item glyph
    readonly property var p: parts
    readonly property string playing: glyph.playing
    visible: false

    // --- Tunables ---
    readonly property int blinkMs: 80
    readonly property int poseMs: 250        // into a held pose (squint, shut, wide, down)

    // look: left, right, ahead, a blink (the robot as it was before the moods)
    SequentialAnimation {
        running: m.playing === "look"
        loops: Animation.Infinite
        NumberAnimation { target: m.p; property: "look"; to: -1; duration: m.glyph.glanceMs; easing.type: Easing.OutQuad }
        PauseAnimation { duration: m.glyph.restMs }
        NumberAnimation { target: m.p; property: "look"; to: 1; duration: m.glyph.glanceMs * 1.5; easing.type: Easing.InOutQuad }
        PauseAnimation { duration: m.glyph.restMs }
        NumberAnimation { target: m.p; property: "look"; to: 0; duration: m.glyph.glanceMs; easing.type: Easing.OutQuad }
        PauseAnimation { duration: m.glyph.restMs / 2 }
        NumberAnimation { target: m.p; property: "open"; to: 0.5; duration: m.blinkMs }
        NumberAnimation { target: m.p; property: "open"; to: 1; duration: m.blinkMs }
        PauseAnimation { duration: m.glyph.restMs }
    }

    // antenna: still, then a twitch with its tip lit, and a blink
    SequentialAnimation {
        running: m.playing === "antenna"
        loops: Animation.Infinite
        PauseAnimation { duration: 1400 }
        ParallelAnimation {
            SequentialAnimation {
                NumberAnimation { target: m.p; property: "ant"; to: -14; duration: 130; easing.type: Easing.OutQuad }
                NumberAnimation { target: m.p; property: "ant"; to: 10; duration: 160; easing.type: Easing.InOutQuad }
                NumberAnimation { target: m.p; property: "ant"; to: -5; duration: 160; easing.type: Easing.InOutQuad }
                NumberAnimation { target: m.p; property: "ant"; to: 0; duration: 160; easing.type: Easing.InOutQuad }
            }
            SequentialAnimation {
                NumberAnimation { target: m.p; property: "tip"; to: 1; duration: 150 }
                PauseAnimation { duration: 300 }
                NumberAnimation { target: m.p; property: "tip"; to: 0; duration: 400 }
            }
        }
        PauseAnimation { duration: 200 }
        NumberAnimation { target: m.p; property: "open"; to: 0.5; duration: m.blinkMs }
        NumberAnimation { target: m.p; property: "open"; to: 1; duration: m.blinkMs }
        PauseAnimation { duration: 400 }
    }

    // ponder: eyes up and away with the head tilted, a slow blink, back
    SequentialAnimation {
        running: m.playing === "ponder"
        loops: Animation.Infinite
        ParallelAnimation {
            NumberAnimation { target: m.p; property: "look"; to: -0.8; duration: 420; easing.type: Easing.OutQuad }
            NumberAnimation { target: m.p; property: "up"; to: -1.8; duration: 420; easing.type: Easing.OutQuad }
            NumberAnimation { target: m.p; property: "tilt"; to: -5; duration: 500; easing.type: Easing.InOutQuad }
        }
        PauseAnimation { duration: 1300 }
        NumberAnimation { target: m.p; property: "open"; to: 0.5; duration: 150 }
        NumberAnimation { target: m.p; property: "open"; to: 1; duration: 150 }
        PauseAnimation { duration: 1000 }
        ParallelAnimation {
            NumberAnimation { target: m.p; properties: "look,up,tilt"; to: 0; duration: 400; easing.type: Easing.InOutQuad }
        }
        PauseAnimation { duration: 800 }
    }

    // squint: eyes half shut, looking slowly across
    SequentialAnimation {
        running: m.playing === "squint"
        loops: Animation.Infinite
        NumberAnimation { target: m.p; property: "open"; to: 0.45; duration: m.poseMs }
        NumberAnimation { target: m.p; property: "look"; to: -0.8; duration: 900; easing.type: Easing.InOutSine }
        PauseAnimation { duration: 600 }
        NumberAnimation { target: m.p; property: "look"; to: 0.8; duration: 1600; easing.type: Easing.InOutSine }
        PauseAnimation { duration: 600 }
        NumberAnimation { target: m.p; property: "look"; to: 0; duration: 900; easing.type: Easing.InOutSine }
    }

    // sleep: eyes shut, a slow breath, zzz rising one after the other
    SequentialAnimation {
        running: m.playing === "sleep"
        loops: Animation.Infinite
        NumberAnimation { target: m.p; property: "open"; to: 0.25; duration: m.poseMs }
        ParallelAnimation {
            NumberAnimation { target: m.p; property: "zzz"; from: 0; to: 1; duration: 3200 }
            SequentialAnimation {
                NumberAnimation { target: m.p; property: "breath"; to: 1.04; duration: 1600; easing.type: Easing.InOutSine }
                NumberAnimation { target: m.p; property: "breath"; to: 1; duration: 1600; easing.type: Easing.InOutSine }
            }
        }
    }

    // sweat: a drop runs down beside the head; it blinks more often
    SequentialAnimation {
        running: m.playing === "sweat"
        loops: Animation.Infinite
        ParallelAnimation {
            SequentialAnimation {
                PropertyAction { target: m.p; property: "drop"; value: -1 }
                PauseAnimation { duration: 840 }
                ParallelAnimation {
                    NumberAnimation { target: m.p; property: "dropOn"; to: 1; duration: 280 }
                    NumberAnimation { target: m.p; property: "drop"; to: 0; duration: 280 }
                }
                NumberAnimation { target: m.p; property: "drop"; to: 2.5; duration: 1260; easing.type: Easing.InQuad }
                ParallelAnimation {
                    NumberAnimation { target: m.p; property: "dropOn"; to: 0; duration: 420 }
                    NumberAnimation { target: m.p; property: "drop"; to: 3; duration: 420 }
                }
            }
            SequentialAnimation {
                PauseAnimation { duration: 1100 }
                NumberAnimation { target: m.p; property: "open"; to: 0.5; duration: m.blinkMs }
                NumberAnimation { target: m.p; property: "open"; to: 1; duration: m.blinkMs }
                PauseAnimation { duration: 1240 }
                NumberAnimation { target: m.p; property: "open"; to: 0.5; duration: m.blinkMs }
                NumberAnimation { target: m.p; property: "open"; to: 1; duration: m.blinkMs }
            }
        }
    }

    // idea: a spark pops up above the head and the eyes go wide, then both settle
    SequentialAnimation {
        running: m.playing === "idea"
        loops: Animation.Infinite
        PauseAnimation { duration: 600 }
        ParallelAnimation {
            NumberAnimation { target: m.p; property: "spark"; from: 0; to: 1; duration: 240 }
            NumberAnimation { target: m.p; property: "sparkSize"; from: 0.2; to: 1.2; duration: 240; easing.type: Easing.OutQuad }
            NumberAnimation { target: m.p; property: "open"; to: 1.3; duration: 240 }
            NumberAnimation { target: m.p; property: "up"; to: -0.4; duration: 240 }
        }
        NumberAnimation { target: m.p; property: "sparkSize"; to: 1; duration: 180 }
        PauseAnimation { duration: 1080 }
        ParallelAnimation {
            NumberAnimation { target: m.p; property: "spark"; to: 0; duration: 300 }
            NumberAnimation { target: m.p; property: "open"; to: 1; duration: 300 }
            NumberAnimation { target: m.p; property: "up"; to: 0; duration: 300 }
        }
        PauseAnimation { duration: 600 }
    }

    // tool: looks down at its work, towards the line, the antenna's tip a busy light
    SequentialAnimation {
        running: m.playing === "tool"
        loops: Animation.Infinite
        ParallelAnimation {
            NumberAnimation { target: m.p; property: "look"; to: 0.7; duration: m.poseMs; easing.type: Easing.OutQuad }
            NumberAnimation { target: m.p; property: "up"; to: 0.6; duration: m.poseMs; easing.type: Easing.OutQuad }
        }
        NumberAnimation { target: m.p; property: "tip"; to: 1; duration: 700; easing.type: Easing.InOutSine }
        NumberAnimation { target: m.p; property: "tip"; to: 0.15; duration: 700; easing.type: Easing.InOutSine }
        NumberAnimation { target: m.p; property: "open"; to: 0.5; duration: m.blinkMs }
        NumberAnimation { target: m.p; property: "open"; to: 1; duration: m.blinkMs }
        NumberAnimation { target: m.p; property: "tip"; to: 1; duration: 700; easing.type: Easing.InOutSine }
        NumberAnimation { target: m.p; property: "tip"; to: 0.15; duration: 700; easing.type: Easing.InOutSine }
    }

    // type: eyes down to the words, a small nod in time
    SequentialAnimation {
        running: m.playing === "type"
        loops: Animation.Infinite
        NumberAnimation { target: m.p; property: "up"; to: 1; duration: m.poseMs }
        NumberAnimation { target: m.p; property: "nod"; to: -0.7; duration: 450; easing.type: Easing.InOutSine }
        NumberAnimation { target: m.p; property: "nod"; to: 0; duration: 450; easing.type: Easing.InOutSine }
    }
}
