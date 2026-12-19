import QtQuick
import QtQuick.Shapes

// One step Claude takes in Ask Claude's conversation (AskClaudeThread), as the demo has it (#5487,
// docs/demos/ask-claude/index.html): a small ring turning in the theme's colour while it runs, a green ✓ once done,
// a red ✕ when it failed, a dim – when the turn ended under it; its text dim beside it. A step that comes while you
// watch slides in from the left, from when it came (bornAt): the thread makes its rows anew as they change, so a row
// made in the middle of the slide goes on from there.
Item {
    id: s
    property string text: ""
    property string phase: "done"   // run | done | error | stop (not `state`: Item has one)
    property int fontSize: 13
    property real bornAt: 0                // ms; 0: it was there, no slide

    // --- Tunables: the demo's .step ---
    readonly property int mark: 12
    readonly property int gap: 8
    readonly property int inMs: 300
    readonly property int slide: 6
    readonly property int turnMs: 800

    implicitHeight: Math.max(mark, label.implicitHeight) + 6   // the demo's gap of 6 between steps

    Item {
        id: ring
        width: s.mark; height: s.mark
        anchors.verticalCenter: label.verticalCenter
        Rectangle {
            visible: s.phase === "run"
            anchors.fill: parent
            radius: width / 2
            color: "transparent"
            border.width: 1.5
            border.color: Theme.border
        }
        // The ring's turning quarter
        Shape {
            visible: s.phase === "run"
            anchors.fill: parent
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeColor: Theme.primary
                strokeWidth: 1.5
                fillColor: "transparent"
                capStyle: ShapePath.FlatCap
                PathAngleArc { centerX: s.mark / 2; centerY: s.mark / 2; radiusX: (s.mark - 1.5) / 2; radiusY: radiusX; startAngle: -135; sweepAngle: 90 }
            }
            RotationAnimator on rotation { running: s.phase === "run" && s.visible; from: 0; to: 360; duration: s.turnMs; loops: Animation.Infinite }
        }
        Text {
            visible: s.phase !== "run"
            anchors.centerIn: parent
            textFormat: Text.PlainText
            text: s.phase === "done" ? "✓" : s.phase === "error" ? "✕" : "–"
            color: s.phase === "done" ? Theme.ok : s.phase === "error" ? Theme.danger : Theme.dim
            font { family: Theme.font; pixelSize: s.mark }
        }
    }
    Text {
        id: label
        x: s.mark + s.gap
        width: s.width - x
        elide: Text.ElideRight
        textFormat: Text.PlainText
        text: s.text
        color: Theme.dim
        font { family: Theme.font; pixelSize: s.fontSize }
    }

    // The demo's stepIn: from 6 px to the left, fading in (CSS ease)
    transform: Translate { id: shift }
    onBornAtChanged: {
        const done = bornAt > 0 ? (Date.now() - bornAt) / inMs : 1
        if (done >= 1) return
        // The rest of it from where it is: close enough to the curve over its last part
        fadeIn.from = done; slideX.from = -slide * (1 - done)
        fadeIn.duration = slideX.duration = Math.max(1, inMs * (1 - done))
        opacity = fadeIn.from; shift.x = slideX.from
        slideIn.restart()
    }
    ParallelAnimation {
        id: slideIn
        NumberAnimation { id: fadeIn; target: s; property: "opacity"; to: 1; easing.type: Easing.BezierSpline; easing.bezierCurve: [0.25, 0.1, 0.25, 1, 1, 1] }
        NumberAnimation { id: slideX; target: shift; property: "x"; to: 0; easing.type: Easing.BezierSpline; easing.bezierCurve: [0.25, 0.1, 0.25, 1, 1, 1] }
    }
}
