import QtQuick
import "AskClaudeThinking.js" as Thinking

// Claude's robot at the end of Ask Claude's conversation while it works (#5555), and beside it a line that changes
// every few seconds ("Thinking…", AskClaudeThinking.js), what the running tool does ("Searching mail…"), or "Typing
// response…" while Claude writes its answer. The thread (AskClaudeThread) keeps it the last thing in the view while
// Claude thinks or runs a tool, so a long think never leaves the robot under the card's edge. pop() is the demo's Pop for the robot (#5487): it pops in spinning as a request rises in.
Item {
    id: w
    property string tool: ""        // the running step's text, "" while Claude thinks
    property bool typing: false     // Claude writes its answer
    property int fontSize: 13
    property bool active: false     // shown: the line turns only then

    // --- Tunables ---
    readonly property int bot: 22
    readonly property int gap: 12               // the answer's column: bot + gap, as AskClaudeTurnTop's indent
    readonly property int above: 6
    readonly property int below: 6
    readonly property int changeMs: 3500        // a line's time
    readonly property int fadeMs: 220
    readonly property int botInMs: 600

    implicitHeight: above + bot + below

    property int at: 0
    readonly property string line: typing ? Thinking.TYPING : tool !== "" ? Thinking.forTool(tool) : Thinking.LINES[at]
    // Each time it shows, it starts again from "Thinking…"
    onActiveChanged: if (active) at = 0
    Timer {
        interval: w.changeMs
        running: w.active && w.tool === "" && !w.typing
        repeat: true
        onTriggered: w.at = Thinking.next(w.at)
    }

    AskClaudeGlyph {
        id: robot
        y: w.above + 1
        size: w.bot
        color: Theme.accent
        running: w.active
        transformOrigin: Item.Center
        transform: Translate { id: dropping }
    }
    Text {
        id: label
        x: w.bot + w.gap
        width: w.width - x
        anchors.verticalCenter: robot.verticalCenter
        elide: Text.ElideRight
        textFormat: Text.PlainText
        color: Theme.dim
        font { family: Theme.font; pixelSize: w.fontSize }
        text: w.shown
    }
    // A new line fades out and in, rather than jumping; not when it just came, where the robot's pop is the motion
    property string shown: line
    onLineChanged: if (active) swap.restart(); else shown = line
    SequentialAnimation {
        id: swap
        NumberAnimation { target: label; property: "opacity"; to: 0; duration: w.fadeMs / 2 }
        ScriptAction { script: w.shown = w.line }
        NumberAnimation { target: label; property: "opacity"; to: 1; duration: w.fadeMs / 2 }
    }

    // CSS's cubic-bezier(.25, 1.6, .45, 1): it overshoots, so it lands with a bounce
    readonly property var popCurve: [0.25, 1.6, 0.45, 1, 1, 1]
    function pop() { botIn.restart() }
    ParallelAnimation {
        id: botIn
        NumberAnimation { target: robot; property: "opacity"; from: 0; to: 1; duration: w.botInMs; easing.type: Easing.BezierSpline; easing.bezierCurve: w.popCurve }
        NumberAnimation { target: dropping; property: "y"; from: 12; to: 0; duration: w.botInMs; easing.type: Easing.BezierSpline; easing.bezierCurve: w.popCurve }
        NumberAnimation { target: robot; property: "scale"; from: 0.3; to: 1; duration: w.botInMs; easing.type: Easing.BezierSpline; easing.bezierCurve: w.popCurve }
        NumberAnimation { target: robot; property: "rotation"; from: -18; to: 0; duration: w.botInMs; easing.type: Easing.BezierSpline; easing.bezierCurve: w.popCurve }
    }
}
