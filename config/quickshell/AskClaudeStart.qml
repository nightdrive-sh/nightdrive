import QtQuick
import Quickshell
import qs.kit as Kit
import "AskClaudeHistory.js" as Hist
import "AskClaudeTry.js" as Try

// A new conversation's start in Ask Claude's card (#4945), above the field where the conversation will be: a heading,
// then Try (suggestions of what Claude can do here, AskClaudeTry.js) and Recent (your last requests, from `ask-claude list
// --json` as the history's). Jari 10.12.: the card was a grey field alone, and Ask Claude is meant to be at the centre
// of the desktop. Try and Recent can each be turned off (launcher › Settings › Ask Claude, AskClaudePrefs).
// A click, or ↑ from the empty field (AskClaudePanel), picks: ↑↓ ←→ move through the suggestions and then the requests,
// Enter takes one, Esc or ↓ past the last gives the keys back to the field, and a letter typed goes on in the field.
// A suggestion is sent as a request (asked) or, for About this window, runs send-capture's capture (capture); a recent request
// brings its conversation back, as the history's Enter does (AskClaudeSession.openAnywhere).
FocusScope {
    id: st
    property var session: AskClaudeSession
    property color selColor: Theme.sel
    signal back()                 // the keys go back to the field
    signal typed(string text)     // a letter typed while picking: the field takes it, and the keys
    signal asked(string text)     // a suggestion to send
    signal capture()              // About this window: send-capture --shot
    signal refused()              // another conversation is running: there is one at a time
    signal settings()             // ⌘,: Settings › Ask Claude, as the field's

    // --- Tunables ---
    readonly property int headSize: Theme.size.display   // the heading: big, as the card's own title
    readonly property int headIcon: 22
    readonly property int sectionGap: 18      // between the heading and the sections, and between them
    readonly property int captionGap: 8       // a section's caption to its content
    readonly property int chipH: 30
    readonly property int chipGap: 8
    readonly property int rowH: 32
    readonly property int rowPad: 10          // a row's icon and age from its highlight's edges
    readonly property int recentMax: 3
    // Opened with ↑ (#5486): the rows slide in from the left one after another, as the demo's steps do
    readonly property int rowInMs: 300
    readonly property int stagger: 45
    readonly property int slideFrom: 6

    readonly property var tries: AskClaudePrefs.showTry ? Try.list(id => Plugins.has(id)) : []
    property var convs: []        // `ask-claude list --json`: [{ id, title, last, status }], the newest first
    // Not the one open now (none, at a start) nor one in a window of its own (#4502)
    readonly property var recents: AskClaudePrefs.showRecent
        ? convs.filter(c => c.id !== session.sessionId && !session.windows.kept(c.id)).slice(0, recentMax) : []
    // Every item in the keys' order, top to bottom: the suggestions, then the requests
    readonly property var items: tries.map(t => ({ kind: "try", t: t })).concat(recents.map(c => ({ kind: "recent", c: c })))
    property int current: -1      // the item the keys are on; -1: none, the field has them
    readonly property bool picking: activeFocus && current >= 0
    // What ↑ from the field reaches first (the footer's hint): the requests, nearest the field
    readonly property string upHint: recents.length ? "recent" : tries.length ? "suggestions" : ""

    implicitHeight: col.implicitHeight

    function refresh() { listProc.running = true }
    // ↑ from the empty field: the last item, nearest the field. false: nothing to pick
    function enter() {
        if (!items.length) return false
        current = items.length - 1
        forceActiveFocus()
        return true
    }
    function leave() { current = -1; back() }
    signal playIn()               // the panel shows it: its rows come in
    function move(by) {
        const n = current + by
        if (n >= items.length) leave()
        else current = Math.max(0, n)
    }
    function activate(i) {
        const it = items[i]
        if (!it) return
        current = -1
        if (it.kind === "recent") {
            if (session.openAnywhere(it.c.id)) back()
            else refused()
        } else if (it.t.capture) { back(); capture() }   // the keys back to the field, for when the card opens again
        else { back(); asked(it.t.ask) }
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

    Keys.onPressed: event => {
        const k = event.key
        if (k === Qt.Key_Up || k === Qt.Key_Left) move(-1)
        else if (k === Qt.Key_Down || k === Qt.Key_Right || k === Qt.Key_Tab) move(1)
        else if (k === Qt.Key_Return || k === Qt.Key_Enter) activate(current)
        else if (k === Qt.Key_Escape) leave()
        else if (k === Qt.Key_Comma && (event.modifiers & (Qt.ControlModifier | Qt.MetaModifier))) settings()   // ⌘, as in the field
        else if (event.text !== "" && event.text >= " " && !(event.modifiers & (Qt.ControlModifier | Qt.MetaModifier))) {
            current = -1
            typed(event.text)
        } else return
        event.accepted = true
    }

    Kit.AppLook { id: look }      // the gear's tip's colours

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

    // A section's caption: small capitals, quiet, as the mockup Jari picked
    component Caption: Text {
        color: Theme.dim
        font { family: Theme.font; pixelSize: Theme.size.caption; weight: Theme.weight.demibold; letterSpacing: 0.8 }
    }

    Column {
        id: col
        width: parent.width
        spacing: 0

        Item {
            width: col.width
            height: headRow.height
            Row {
                id: headRow
                spacing: 10
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.verticalCenterOffset: -2   // the glyph sits low beside the heading's capitals (Jari 10.12.)
                    text: Icons.g("bot")
                    font.family: Icons.familyMedium
                    font.pixelSize: st.headIcon
                    color: Theme.primary
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: "What can I do for you?"
                    color: Theme.title
                    font { family: Theme.font; pixelSize: st.headSize; weight: Theme.weight.demibold }
                }
            }
            // Settings › Ask Claude, as ⌘, does (Jari 10.12.): in the card's top right corner. Only at a start: in a
            // conversation that corner is your messages'
            Rectangle {
                id: gear
                anchors { right: parent.right; rightMargin: -5; verticalCenter: parent.verticalCenter }
                width: 24; height: 24; radius: 5
                color: gearHover.hovered ? Theme.hover : "transparent"
                Text {
                    anchors.centerIn: parent
                    text: Icons.g("settings")
                    font.family: Icons.familyLight
                    font.pixelSize: 14   // small: a way in, not a part of the heading (Jari 10.12.)
                    color: gearHover.hovered ? Theme.accent : Theme.dim
                }
                HoverHandler { id: gearHover; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: st.settings() }
                // As the apps' Settings buttons have it (Files', Mail's)
                Kit.Tip { x: gear.width - width; y: gear.height + 6; c: look; text: "Settings"; keys: "⌘,"; hovered: gearHover.hovered }
            }
        }

        Item { width: 1; height: st.sectionGap; visible: st.tries.length > 0 }
        Caption { text: "TRY"; visible: st.tries.length > 0 }
        Item { width: 1; height: st.captionGap; visible: st.tries.length > 0 }
        Flow {
            width: col.width
            spacing: st.chipGap
            visible: st.tries.length > 0
            Repeater {
                model: st.tries
                Rectangle {
                    id: chip
                    required property var modelData
                    required property int index
                    readonly property bool sel: st.picking && st.current === index
                    property real slide: 0
                    transform: Translate { x: chip.slide }
                    RowIn { id: chipIn; item: chip; order: chip.index }
                    Connections { target: st; function onPlayIn() { chipIn.restart() } }
                    height: st.chipH
                    width: chipRow.implicitWidth + 24
                    radius: height / 2
                    color: Qt.rgba(Theme.primary.r, Theme.primary.g, Theme.primary.b, sel ? 0.28 : chipHover.hovered ? 0.2 : 0.12)
                    border.width: 1
                    border.color: sel ? Theme.primary : Qt.rgba(Theme.primary.r, Theme.primary.g, Theme.primary.b, 0.35)
                    Row {
                        id: chipRow
                        anchors.centerIn: parent
                        spacing: 7
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: Icons.g(chip.modelData.glyph)
                            font.family: Icons.familyMedium
                            font.pixelSize: 14
                            color: Theme.accent
                        }
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: chip.modelData.label
                            color: Theme.accent
                            font { family: Theme.font; pixelSize: Theme.size.small; weight: Theme.weight.medium }
                        }
                        Row {
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 3
                            Repeater {
                                model: chip.modelData.keys || []
                                Kit.Key { required property string modelData; key: modelData; size: 17; dim: true }
                            }
                        }
                    }
                    HoverHandler { id: chipHover; cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: st.activate(chip.index) }
                }
            }
        }

        Item { width: 1; height: st.sectionGap; visible: st.recents.length > 0 }
        Caption { text: "RECENT"; visible: st.recents.length > 0 }
        Item { width: 1; height: st.captionGap / 2; visible: st.recents.length > 0 }
        Repeater {
            model: st.recents
            Rectangle {
                id: row
                required property var modelData
                required property int index
                readonly property bool sel: st.picking && st.current === st.tries.length + index
                property real slide: 0
                transform: Translate { x: row.slide }
                RowIn { id: rowIn; item: row; order: st.tries.length + row.index }
                Connections { target: st; function onPlayIn() { rowIn.restart() } }
                // Out by its padding on both sides, so its icon lines up with the caption and the heading, its age with
                // the field's edge, and only the highlight reaches past them (Jari 10.12.)
                x: -st.rowPad
                width: col.width + 2 * st.rowPad
                height: st.rowH
                radius: 6
                color: sel ? st.selColor : rowHover.hovered ? Theme.hover : "transparent"
                Text {
                    id: rowIcon
                    x: st.rowPad
                    anchors.verticalCenter: parent.verticalCenter
                    text: Icons.g("history")
                    font.family: Icons.familyLight
                    font.pixelSize: 15
                    color: row.sel ? Theme.accent : Theme.dim
                }
                Text {
                    anchors { left: rowIcon.right; leftMargin: 10; right: age.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
                    text: (row.modelData.title || "(no text)").replace(/\s+/g, " ")
                    elide: Text.ElideRight
                    color: row.sel ? Theme.accent : Theme.text
                    font { family: Theme.font; pixelSize: Theme.size.body }
                }
                Text {
                    id: age
                    anchors { right: parent.right; rightMargin: st.rowPad; verticalCenter: parent.verticalCenter }
                    text: Hist.when(row.modelData, "", false)
                    color: Theme.dim
                    font { family: Theme.font; pixelSize: Theme.size.caption }
                }
                HoverHandler { id: rowHover; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: st.activate(st.tries.length + row.index) }
            }
        }
    }

    Sh {
        id: listProc
        command: [Quickshell.env("HOME") + "/.config/hypr/scripts/ask-claude", "list", "--json"]
        onResult: text => {
            let l = []
            try { l = JSON.parse(text) } catch (e) {}
            st.convs = Array.isArray(l) ? l.filter(c => c && typeof c.id === "string") : []
        }
    }
}
