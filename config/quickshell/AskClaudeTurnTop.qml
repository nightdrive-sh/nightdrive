import QtQuick
import qs.kit as Kit

// A turn's start in Ask Claude's conversation (AskClaudeThread), as the demo lays it out (#5487,
// docs/demos/ask-claude/index.html): a faint line from the turn before, your request dim and in line with the answer's
// text (indent), its attachments under it, and Claude's robot under that at the left, beside where its steps and
// answer come (they are the thread's next entries; the robot hangs over them). alone: nothing has come yet, so the
// robot's row is part of this one.
// rise() plays the demo's Pop: the request rises into the card (qIn); the robot pops in spinning at the conversation's
// end (AskClaudeWorking), where it is while Claude works, and comes back here once the turn is done (#5555) if the
// turn has no answer: the robot of one with an answer is beside it (#5579). A dictated request (heard) has a dim microphone where the robot's column is.
Item {
    id: top
    required property Item thread
    property string text: ""
    property var files: []
    property bool heard: false
    property bool first: true
    property bool alone: false
    property bool working: false          // Claude works on it: its robot is AskClaudeWorking's at the end, not here
    property bool answered: false         // it has an answer: its robot is beside that (AskClaudeAnswer, #5579), not here
    property int fontSize: 14

    // --- Tunables: the demo's ---
    readonly property int bot: 22
    readonly property int indent: bot + 12            // the answer's column
    readonly property int ruleAbove: 18               // .turn + .turn: margin-top, then the line
    readonly property int ruleBelow: 16               // and padding-top
    readonly property int qBelow: 12
    readonly property int qInMs: 450
    readonly property int qFrom: 14
    readonly property int botBackMs: 300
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
        opacity: top.working || top.answered ? 0 : 1
        Behavior on opacity { NumberAnimation { duration: top.botBackMs } }
    }

    function rise() { qIn.restart() }
    // CSS ease
    readonly property var ease: [0.25, 0.1, 0.25, 1, 1, 1]
    ParallelAnimation {
        id: qIn
        NumberAnimation { target: question; property: "opacity"; from: 0; to: 1; duration: top.qInMs; easing.type: Easing.BezierSpline; easing.bezierCurve: top.ease }
        NumberAnimation { target: rising; property: "y"; from: top.qFrom; to: 0; duration: top.qInMs; easing.type: Easing.BezierSpline; easing.bezierCurve: top.ease }
    }
}
