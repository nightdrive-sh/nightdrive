import QtQuick
import qs.kit as Kit

// A turn's start in Ask Claude's conversation (AskClaudeThread), as the demo lays it out (#5487,
// docs/demos/ask-claude/index.html): a faint line from the turn before, your request dim and in line with the answer's
// text (indent), its attachments under it, and Claude's robot under that at the left, beside where its steps and
// answer come (they are the thread's next entries; the robot hangs over them). alone: nothing has come yet, so the
// robot's row is part of this one.
// rise() plays the demo's Pop: the request rises into the card (qIn) and the robot pops in spinning (botIn), the part
// Jari liked most. A dictated request (heard) has a dim microphone where the robot's column is.
Item {
    id: top
    required property Item thread
    property string text: ""
    property var files: []
    property bool heard: false
    property bool first: true
    property bool alone: false
    property bool running: false          // the robot looks about while Claude works on it
    property int fontSize: 14

    // --- Tunables: the demo's ---
    readonly property int bot: 22
    readonly property int indent: bot + 12            // the answer's column
    readonly property int ruleAbove: 18               // .turn + .turn: margin-top, then the line
    readonly property int ruleBelow: 16               // and padding-top
    readonly property int qBelow: 12
    readonly property int qInMs: 450
    readonly property int qFrom: 14
    readonly property int botInMs: 600
    readonly property color rule: Qt.rgba(1, 1, 1, 0.05)

    readonly property int above: first ? 0 : ruleAbove + 1 + ruleBelow
    implicitHeight: above + q.implicitHeight + (refs.visible ? refs.height + 6 : 0) + qBelow + (alone ? bot : 0)
    // Where the robot is, for the thread to hang it over its next entries
    readonly property real botY: above + q.implicitHeight + (refs.visible ? refs.height + 6 : 0) + qBelow

    Rectangle {
        visible: !top.first
        y: top.ruleAbove
        width: top.width; height: 1
        color: top.rule
    }
    Item {
        id: question
        width: top.width
        height: q.implicitHeight + (refs.visible ? refs.height + 6 : 0)
        y: top.above
        transform: Translate { id: rising }
        Text {
            visible: top.heard
            x: (top.bot - width) / 2
            y: Math.round((q.lineH - height) / 2)
            textFormat: Text.PlainText
            text: Icons.g("mic")
            color: Theme.dim
            font { family: Icons.family; pixelSize: top.fontSize - 1 }
        }
        AskClaudeSaid {
            id: q
            thread: top.thread
            readonly property real lineH: metrics.height
            x: top.indent
            width: top.width - x
            text: top.text
            color: Theme.dim
            font.pixelSize: top.fontSize
            FontMetrics { id: metrics; font: q.font }
        }
        // Its attachments (#4440): thumbnails (a click shows one big) and chips, under it
        Kit.AppFileRefs {
            id: refs
            visible: top.files.length > 0
            c: look
            files: top.files
            x: top.indent
            width: top.width - x
            y: q.implicitHeight + 6
        }
    }
    Kit.AppLook { id: look }

    AskClaudeGlyph {
        id: robot
        y: top.botY + 1
        size: top.bot
        color: Theme.accent
        running: top.running
        transformOrigin: Item.Center
        transform: Translate { id: dropping }
    }

    function rise() {
        qIn.restart()
        botIn.restart()
    }
    // CSS ease, and botIn's cubic-bezier(.25, 1.6, .45, 1): it overshoots, so it lands with a bounce
    readonly property var ease: [0.25, 0.1, 0.25, 1, 1, 1]
    readonly property var pop: [0.25, 1.6, 0.45, 1, 1, 1]
    ParallelAnimation {
        id: qIn
        NumberAnimation { target: question; property: "opacity"; from: 0; to: 1; duration: top.qInMs; easing.type: Easing.BezierSpline; easing.bezierCurve: top.ease }
        NumberAnimation { target: rising; property: "y"; from: top.qFrom; to: 0; duration: top.qInMs; easing.type: Easing.BezierSpline; easing.bezierCurve: top.ease }
    }
    ParallelAnimation {
        id: botIn
        NumberAnimation { target: robot; property: "opacity"; from: 0; to: 1; duration: top.botInMs; easing.type: Easing.BezierSpline; easing.bezierCurve: top.pop }
        NumberAnimation { target: dropping; property: "y"; from: 12; to: 0; duration: top.botInMs; easing.type: Easing.BezierSpline; easing.bezierCurve: top.pop }
        NumberAnimation { target: robot; property: "scale"; from: 0.3; to: 1; duration: top.botInMs; easing.type: Easing.BezierSpline; easing.bezierCurve: top.pop }
        NumberAnimation { target: robot; property: "rotation"; from: -18; to: 0; duration: top.botInMs; easing.type: Easing.BezierSpline; easing.bezierCurve: top.pop }
    }
}
