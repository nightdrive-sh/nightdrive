import QtQuick
import Quickshell
import Quickshell.Io
import qs.kit

// Where Chat is, kept over a restart, an update and a crash (the kit's AppPlace, #5906): the conversation open, how it
// looks, the search of its messages, who is here shown or not, and where the keys were. Its scroll is ReadingPlace's,
// which keeps every conversation's. After the user closed the window only the conversation stays.
// Find a channel isn't a place to come back to: it asks every network for its channels as it opens. The rows come from
// soju, a moment after the start; the conversation opens once its own is there, and nothing is joined or asked for it.
// Nor is anything marked read by that: what came meanwhile is seen once the user does something (quietId).
Scope {
    id: root
    required property var win            // shell.qml's window
    required property var chat           // IrcChat
    required property var store          // Store
    required property var conv           // ConversationView
    required property var search         // MessageSearch
    required property var panes          // Panes

    property var kept: null
    readonly property bool live: place.live
    readonly property bool waiting: kept !== null && !live      // the window picks no first row of its own meanwhile

    function close() { place.close() }
    function leave() { place.leave() }

    // The made-up world (`chat demo`) isn't the user's place: theirs from before it is what stays on the disk. A restart
    // ends the demo, and a reload keeps it (more)
    property var mine: null
    function demoComes() { mine = waiting ? { rest: { picked: kept.picked }, state: kept } : { rest: place.rest, state: place.state } }

    AppPlace {
        id: place
        name: "chat"
        wait: true
        rest: root.chat.demo ? root.mine && root.mine.rest : ({ picked: root.store.picked })
        state: root.chat.demo ? root.mine && root.mine.state : ({
            picked: root.store.picked, look: root.store.personLook, people: root.panes.peopleWanted, at: root.panes.at,
            searching: root.store.view === "search", query: root.search.searchField.text
        })
        more: root.chat.demo ? { demo: root.chat.me, picked: root.store.picked, look: root.store.personLook, mine: root.mine } : null
        onLoaded: k => {
            if (k && k.demo) {
                root.mine = k.mine
                root.chat.showDemo(k.demo)
                root.store.personLook = k.look || "bubbles"
                if (k.picked) root.store.pick(k.picked)
                root.win.toSide()
            }
            if (!k || k.demo || !k.picked) { done(); return }
            root.kept = k
            root.store.personLook = k.look || "bubbles"
            if (k.people === false) root.panes.peopleWanted = false
            root.look()
        }
    }

    Connections {
        target: root.store
        enabled: root.waiting
        function onRowsChanged() { root.look() }
        function onPickedChanged() { if (root.store.picked !== root.kept.picked) root.finish() }      // the user's own pick
        function onViewChanged() { if (root.store.view === "find") root.finish() }
    }
    // A notification's Open came first (`chat open`): that is where the user goes
    Connections { target: root.win; enabled: root.waiting; function onPendingOpenChanged() { root.finish() } }
    function look() {
        if (!waiting || !store.rows.some(r => r.id === kept.picked)) return
        const k = kept
        conv.quietId = k.picked
        store.pick(k.picked)
        if (k.searching) {
            store.view = "search"
            search.searchField.text = k.query || ""
            if (k.query) chat.searchMessages(k.picked, k.query)
        }
        if (k.at === "people") panes.go("people")
        else if (k.at === "main" && k.searching) { panes.go("main"); search.focusField() }
        else if (k.at === "main") win.toField()
        else win.toSide()
        finish()
    }
    function finish() { if (waiting) place.done() }
    // Left on another device meanwhile: its row doesn't come. The first one, as on any start
    Timer {
        interval: 5000
        running: root.waiting && root.store.rows.length > 0
        onTriggered: { root.finish(); if (!root.store.picked) root.store.pickAt(0) }
    }
    // `chat restart` (kit/app.sh)
    IpcHandler { target: "leave"; function quit(): void { root.leave(); root.win.quit() } }
}
