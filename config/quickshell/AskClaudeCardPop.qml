import QtQuick

// How the start's card comes and goes above Ask Claude's field (AskClaudePanel, #5486, Jari 19.12.): as the demo's
// Ask Claude pops in, from a little lower and smaller, fading up; out the same way, still shown meanwhile (leaving).
// settle() puts the card as itself at once, for what takes it over (a conversation, the history).
// The box (the card) has lift and pop properties, which its transform and its shadow (AskClaudeBoxShadow) follow.
Item {
    id: pop
    required property Item box
    readonly property bool leaving: leaveTimer.running

    // --- Tunables: the demo's ---
    readonly property int popInMs: 320
    readonly property int fadeInMs: 220
    readonly property int popOutMs: 200
    readonly property int fadeOutMs: 160
    readonly property real popFrom: 0.97
    readonly property int liftFrom: 14

    function come() { leaveTimer.stop(); cardOut.stop(); cardIn.restart() }
    function go() { cardIn.stop(); leaveTimer.restart(); cardOut.restart() }
    function settle() {
        cardIn.stop(); cardOut.stop(); leaveTimer.stop()
        box.opacity = 1; box.lift = 0; box.pop = 1
    }

    Timer { id: leaveTimer; interval: pop.popOutMs; onTriggered: pop.settle() }
    ParallelAnimation {
        id: cardIn
        NumberAnimation { target: pop.box; property: "opacity"; from: 0; to: 1; duration: pop.fadeInMs; easing.type: Easing.OutQuad }
        NumberAnimation { target: pop.box; property: "lift"; from: pop.liftFrom; to: 0; duration: pop.popInMs; easing.type: Easing.OutBack; easing.overshoot: 1.0 }
        NumberAnimation { target: pop.box; property: "pop"; from: pop.popFrom; to: 1; duration: pop.popInMs; easing.type: Easing.OutBack; easing.overshoot: 1.0 }
    }
    ParallelAnimation {
        id: cardOut
        NumberAnimation { target: pop.box; property: "opacity"; to: 0; duration: pop.fadeOutMs; easing.type: Easing.OutQuad }
        NumberAnimation { target: pop.box; property: "lift"; to: pop.liftFrom; duration: pop.popOutMs; easing.type: Easing.InQuad }
        NumberAnimation { target: pop.box; property: "pop"; to: pop.popFrom; duration: pop.popOutMs; easing.type: Easing.InQuad }
    }
}
