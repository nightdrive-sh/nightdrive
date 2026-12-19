import QtQuick
import Quickshell
import "AskClaudeHistory.js" as Hist
import "AskClaudeStartRows.js" as Rows

// A new conversation's start in Ask Claude's card (#4945), opened with ↑ from the empty field (AskClaudePanel): your last
// requests, from `ask-claude list --json` as the history's, as rows in the conversation's black card above the field.
// Since #5508 nothing else: the heading, Try's suggestions and the key hints went with the demo's new look (#5486,
// #5487), where the card is the conversation alone. The rows can be turned off (launcher › Settings › Ask Claude,
// AskClaudePrefs): then ↑ opens nothing.
// ↑↓ or k j move (AskClaudeStartRows.js), Enter brings a request's conversation back, as the history's Enter does
// (AskClaudeSession.openAnywhere); Esc or ↓ past the last gives the keys back to the field and closes the card, and a
// letter typed goes on in the field. A click takes a row too.
FocusScope {
    id: st
    property var session: AskClaudeSession
    property color selColor: Theme.sel
    property int fontSize: Theme.size.text    // the conversation's messages' (AskClaudePanel.threadFontSize - 2)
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

    property var convs: []        // `ask-claude list --json`: [{ id, title, last, status }], the newest first
    readonly property var items: AskClaudePrefs.showRecent ? Rows.rows(convs, session.sessionId, id => session.windows.kept(id)) : []
    property int current: -1      // the row the keys are on; -1: none, the field has them
    readonly property bool picking: activeFocus && current >= 0

    implicitHeight: col.implicitHeight

    function refresh() { listProc.running = true }
    // ↑ from the empty field: the last row, nearest the field. false: nothing to pick
    function enter() {
        if (!items.length) return false
        current = items.length - 1
        forceActiveFocus()
        return true
    }
    function leave() { current = -1; back() }
    signal playIn()               // the panel shows it: its rows come in
    function move(by) {
        current = Rows.step(current, by, items.length)
        if (current < 0) leave()
    }
    function activate(i) {
        const c = items[i]
        if (!c) return
        current = -1
        if (session.openAnywhere(c.id)) back()
        else refused()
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
                                       [Qt.Key_Enter]: "Enter", [Qt.Key_Escape]: "Escape", [Qt.Key_J]: "J", [Qt.Key_K]: "K" })
    Keys.onPressed: event => {
        const cmd = (event.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) !== 0
        if (event.key === Qt.Key_Comma && cmd) { settings(); event.accepted = true; return }   // ⌘, as in the field
        const a = Rows.action(keyNames[event.key] || "", event.text, cmd)
        if (a === "up") move(-1)
        else if (a === "down") move(1)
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

    Column {
        id: col
        width: parent.width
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
                RowIn { id: rowIn; item: row; order: row.index }
                Connections { target: st; function onPlayIn() { rowIn.restart() } }
                // Out by its padding on both sides, so its icon lines up with the card's text, its age with the
                // field's edge, and only the highlight reaches past them (Jari 10.12.)
                x: -st.rowPad
                width: col.width + 2 * st.rowPad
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
                    text: Hist.when(row.modelData, "", false)
                    color: Theme.dim
                    font { family: Theme.font; pixelSize: Theme.size.caption }
                }
                HoverHandler { id: rowHover; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: st.activate(row.index) }
            }
        }
    }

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
