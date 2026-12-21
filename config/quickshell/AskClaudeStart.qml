import QtQuick
import Quickshell
import "AskClaudeHistory.js" as Hist
import "AskClaudeStartRows.js" as Rows

// Ask Claude's history in its card (#4945, #5611): your earlier requests, from `ask-claude list --json` (kept 7 days),
// as rows in the conversation's black card above the field. ↑ from the empty field opens it (AskClaudePanel), and ⌘H
// opens the same list grown (enter(true)), over a conversation too: since #5611 there is no other history in the card.
// Since #5508 nothing else: the heading, Try's suggestions and the key hints went with the demo's new look (#5486,
// #5487), where the card is the conversation alone. ↑ can be turned off (launcher › Settings › Ask Claude,
// AskClaudePrefs, which AskClaudePanel asks): ⌘H still opens it. Searching them is the launcher's Ask Claude › History.
// The newest is at the foot, nearest the field, where the keys start (#5569). ↑↓ or k j move, PgUp PgDn Home End
// further (AskClaudeStartRows.js); ↑ on the top row of the first MAX grows the list once to VIEW rows and goes on into
// them, as the wheel at the top does; from there the list keeps its height and scrolls, as far back as there are
// (#5611). Enter brings a request's conversation back, or its window forward (AskClaudeSession.openAnywhere); Esc, ⌘H or
// ↓ past the last gives the keys back to the field and closes the list, and a letter typed goes on in the field. A
// click takes a row too. Each row says its age, "working…" or "in window", and how it ended when not well.
FocusScope {
    id: st
    property var session: AskClaudeSession
    property color selColor: Theme.sel
    property int fontSize: Theme.size.text    // the conversation's messages' (AskClaudePanel.threadFontSize - 2)
    property real maxHeight: 400              // then the rows scroll
    signal back()                 // the keys go back to the field
    signal typed(string text)     // a letter typed while picking: the field takes it, and the keys
    signal refused()              // another conversation is running: there is one at a time
    signal settings()             // ⌘,: Settings › Ask Claude, as the field's

    // --- Tunables ---
    readonly property int rowH: 34
    readonly property int rowPad: 10          // a row's icon and age from its highlight's edges
    // Opened with ↑ (#5486): the rows slide in from the left one after another, as the demo's steps do
    readonly property int rowInMs: 300
    readonly property int stagger: 45
    readonly property int slideFrom: 6
    readonly property int wheelHoldMs: 300    // the wheel at the top lists older ones at most this often

    property var convs: []        // `ask-claude list --json`: [{ id, title, last, status }], the newest first
    // All it could list, the newest first, and the rows listed now, the newest at the foot: MAX until grown, then all
    readonly property var all: Rows.rows(convs, session.sessionId)
    property bool grown: false
    readonly property var items: Rows.shown(all, grown ? all.length : Rows.MAX)
    readonly property real contentH: items.length * rowH
    property int current: -1      // the row the keys are on; -1: none, the field has them
    readonly property bool picking: activeFocus && current >= 0

    // MAX rows, VIEW once grown: what is above them scrolls (#5611)
    implicitHeight: Math.min(Rows.inView(items.length, grown) * rowH, maxHeight)

    function refresh() { listProc.running = true }
    // ↑ from the empty field, or ⌘H grown: the keys on the last row, nearest the field. false: nothing to pick
    function enter(grow) {
        // Each opening starts again from the foot; the rows made anew come in as the panel's playIn has them
        if (grown !== !!grow) { grown = !!grow; playIn() }
        scrollTo(contentH)
        if (!items.length) return false
        current = items.length - 1
        forceActiveFocus()
        return true
    }
    function leave() { current = -1; back() }
    signal playIn()               // the panel shows it: its rows come in
    function move(by) {
        if (current === 0 && by < 0) {
            if (older()) current -= 1    // on into the older ones, from the one it was on
            reveal(current)
            return
        }
        current = Rows.step(current, by, items.length)
        if (current < 0) leave()
        else reveal(current)
    }
    // PgUp PgDn Home End: further, never out of the list
    function jump(by) {
        if (by < 0 && current + by < 0) older()
        current = Math.max(0, Math.min(items.length - 1, current + by))
        reveal(current)
    }
    // The first ↑ past the top grows the list once (#5611): the older ones above the rows, those in view and the keys'
    // row staying where they are, VIEW rows high from then on. How many came
    function older() {
        if (grown) return 0
        const before = items.length
        grown = true
        const added = items.length - before
        if (!added) return 0
        if (current >= 0) current += added
        keepBottom()
        return added
    }
    // The rows scrolled: how far the view's foot is from the list's, which a list grown above keeps
    property real fromBottom: 0
    function keepBottom() { flick.contentY = Math.max(0, contentH - flick.height - fromBottom) }
    function scrollTo(y) {
        flick.contentY = Math.max(0, Math.min(contentH - flick.height, y))
        fromBottom = contentH - flick.height - flick.contentY
    }
    function reveal(i) {
        const top = i * rowH
        if (top < flick.contentY) scrollTo(top)
        else if (top + rowH > flick.contentY + flick.height) scrollTo(top + rowH - flick.height)
    }
    function activate(i) {
        const c = items[i]
        if (!c) return
        // Refused (another conversation is running), the list stays open with the keys on it: closing it first would
        // leave them on the hidden list (review)
        if (!session.openAnywhere(c.id)) { refused(); return }
        current = -1
        back()
    }

    onVisibleChanged: if (visible) refresh()
    Component.onCompleted: refresh()
    // Each opening reads them afresh: a request made elsewhere (the launcher, Companion) is among them. Hidden too: the
    // start opens only with ↑ (#5486), and its list must be fresh by then
    Connections {
        target: st.session
        function onToastViewingChanged() { if (st.session.toastViewing) st.refresh() }
    }
    onActiveFocusChanged: if (!activeFocus) current = -1

    readonly property var keyNames: ({ [Qt.Key_Up]: "Up", [Qt.Key_Down]: "Down", [Qt.Key_Tab]: "Tab", [Qt.Key_Return]: "Return",
                                       [Qt.Key_Enter]: "Enter", [Qt.Key_Escape]: "Escape", [Qt.Key_J]: "J", [Qt.Key_K]: "K",
                                       [Qt.Key_H]: "H", [Qt.Key_PageUp]: "PageUp", [Qt.Key_PageDown]: "PageDown",
                                       [Qt.Key_Home]: "Home", [Qt.Key_End]: "End" })
    Keys.onPressed: event => {
        const cmd = (event.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) !== 0
        if (event.key === Qt.Key_Comma && cmd) { settings(); event.accepted = true; return }   // ⌘, as in the field
        const a = Rows.action(keyNames[event.key] || "", event.text, cmd)
        if (a === "up") move(-1)
        else if (a === "down") move(1)
        else if (a === "pageup") jump(-(Rows.VIEW - 1))
        else if (a === "pagedown") jump(Rows.VIEW - 1)
        else if (a === "first") { older(); current = 0; reveal(0) }   // grown first: the oldest there is (review)
        else if (a === "last") jump(items.length)
        else if (a === "choose") activate(current)
        else if (a === "back") leave()
        else if (a === "type") { current = -1; typed(event.text) }
        else return
        event.accepted = true
    }

    // A row's way in (playIn): from nothing, a little to the left, after the rows before it
    component RowIn: SequentialAnimation {
        id: ri
        required property Item item
        property int order: 0
        PropertyAction { target: ri.item; property: "opacity"; value: 0 }
        PropertyAction { target: ri.item; property: "slide"; value: -st.slideFrom }
        PauseAnimation { duration: ri.order * st.stagger }
        ParallelAnimation {
            NumberAnimation { target: ri.item; property: "opacity"; to: 1; duration: st.rowInMs; easing.type: Easing.OutQuad }
            NumberAnimation { target: ri.item; property: "slide"; to: 0; duration: st.rowInMs; easing.type: Easing.OutQuad }
        }
    }

    // Out by the rows' padding on both sides, so a row's icon lines up with the card's text, its age with the field's
    // edge, and only the highlight reaches past them (Jari 10.12.)
    Flickable {
        id: flick
        x: -st.rowPad
        width: st.width + 2 * st.rowPad
        height: st.implicitHeight
        contentHeight: st.contentH
        interactive: false      // the wheel is the MouseArea's below: at the top it lists older ones first
        clip: st.contentH > height
        onHeightChanged: st.keepBottom()

        Column {
            id: col
            width: flick.width
            spacing: 0

            Repeater {
                model: st.items
                Rectangle {
                    id: row
                    required property var modelData
                    required property int index
                    readonly property bool sel: st.picking && st.current === index
                    property real slide: 0
                    transform: Translate { x: row.slide }
                    RowIn { id: rowIn; item: row; order: st.items.length - 1 - row.index }   // the nearest the field first
                    Connections { target: st; function onPlayIn() { rowIn.restart() } }
                    width: col.width
                    height: st.rowH
                    radius: 8
                    color: sel ? st.selColor : rowHover.hovered ? Theme.hover : "transparent"
                    Text {
                        id: rowIcon
                        x: st.rowPad
                        anchors.verticalCenter: parent.verticalCenter
                        text: Icons.g("history")
                        font.family: Icons.familyLight
                        font.pixelSize: st.fontSize + 1
                        color: row.sel ? Theme.accent : Theme.dim
                    }
                    Text {
                        anchors { left: rowIcon.right; leftMargin: 10; right: age.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
                        text: (row.modelData.title || "(no text)").replace(/\s+/g, " ")
                        elide: Text.ElideRight
                        color: row.sel ? Theme.accent : Theme.text
                        font { family: Theme.font; pixelSize: st.fontSize }
                    }
                    Text {
                        id: age
                        anchors { right: parent.right; rightMargin: st.rowPad; verticalCenter: parent.verticalCenter }
                        // How it ended when not well, as the old history said (#3713): red only when it went wrong,
                        // stopped was your own doing
                        readonly property string failed: Hist.failure(row.modelData)
                        text: (failed !== "" ? failed + " · " : "") + Hist.when(row.modelData, "", st.session.windows.kept(row.modelData.id))
                        color: failed !== "" && row.modelData.status !== "cancelled" ? Theme.danger : Theme.dim
                        font { family: Theme.font; pixelSize: Theme.size.caption }
                    }
                    HoverHandler { id: rowHover; cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: st.activate(row.index) }
                }
            }
        }
    }

    // The wheel over the rows: up at the top grows the list first. Over the Flickable, which isn't interactive, and no
    // button, so a row's click and hover go on to it
    MouseArea {
        anchors.fill: flick
        acceptedButtons: Qt.NoButton
        onWheel: event => {
            const dy = event.pixelDelta.y !== 0 ? event.pixelDelta.y : event.angleDelta.y / 120 * st.rowH
            // Once a moment: a touchpad's swipe is many small events, each at the top while the list still fits
            if (dy > 0 && flick.contentY <= 0 && !wheelHold.running) { st.older(); wheelHold.restart() }
            st.scrollTo(flick.contentY - dy)
        }
    }
    Timer { id: wheelHold; interval: st.wheelHoldMs }

    Sh {
        id: listProc
        command: [Quickshell.env("HOME") + "/.config/hypr/scripts/ask-claude", "list", "--json"]
        onResult: text => {
            let l = []
            try { l = JSON.parse(text) } catch (e) {}
            st.convs = Array.isArray(l) ? l : []
        }
    }
}
