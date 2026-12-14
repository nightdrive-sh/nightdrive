import QtQuick
import qs.kit

// A template's page and, beside it, Claude (#4626): the model and its fields on the left, the conversation on the right. In
// a narrow window they take turns, and the robot in the corner or ⌘J goes between them.
Item {
    id: desk
    required property QtObject c
    required property var store
    required property var form
    required property var designs
    required property var toast
    property var preview: null              // Preview, for the page's 3D view
    property alias page: page
    signal back()
    signal done(var p, bool printIt)
    signal leave()                          // Esc in Claude's field: the keys back to the window
    readonly property bool both: width >= 620
    readonly property bool can: designs.can && pane.can     // a template Claude can change, and a Claude to do it
    readonly property bool claude: can && designs.shown

    function show(on) {
        designs.shown = on
        if (on) Qt.callLater(pane.focusForward)
        else leave()
    }
    // ⌘J: to Claude, or away when the keys are there
    function turn() { if (designs.can) pane.turn(claude, on => show(on)) }

    TemplatePage {
        id: page
        visible: desk.both || !desk.claude
        anchors.left: parent.left; anchors.top: parent.top; anchors.bottom: parent.bottom
        width: desk.claude && desk.both ? Math.round(parent.width * 0.55) : parent.width
        c: desk.c
        store: desk.store
        form: desk.form
        working: pane.working || desk.designs.beginning
        asks: pane.ask !== null
        claudeButton: desk.can && !desk.claude
        preview: desk.preview
        onBack: desk.back()
        onLeave: desk.leave()
        onDone: (p, printIt) => desk.done(p, printIt)
        onToClaude: desk.show(true)
    }
    readonly property alias chat: pane          // shell.qml keeps what is written in it on disk (#5048)
    // A card with room around it, as Story's
    DesignPane {
        id: pane
        visible: desk.claude
        anchors.left: desk.both ? page.right : parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.bottom: parent.bottom
        anchors.topMargin: 14; anchors.bottomMargin: 14; anchors.rightMargin: 14; anchors.leftMargin: desk.both ? 0 : 14
        c: desk.c
        designs: desk.designs
        form: desk.form
        toast: desk.toast
        onHide: desk.show(false)
        onLeave: desk.leave()
    }
}
