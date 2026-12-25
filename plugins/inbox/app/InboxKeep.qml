import QtQuick
import Quickshell
import Quickshell.Io
import qs.kit

// Where Inbox is, kept over a restart, an update and a crash (the kit's AppPlace, #5906), and over Quickshell's reload on
// save: Inbox, Unread or Archive, the search, the message open with its scroll, the list's own, the sidebars and, in one
// pane, which of the two shows. After the user closed the window only the sidebar's row stays, its newest message open.
// The list is read first; a message gone meanwhile leaves its list. A Scope beside the window, as a reload reaches it there.
Scope {
    id: root
    required property var win               // shell.qml's window
    required property var store
    required property var list              // MessageList
    required property var view              // MessageView
    property var kept: null
    readonly property bool live: place.live                // all is back

    function close() { place.close(); Qt.quit() }       // the user's own
    function leave() { place.leave(); Qt.quit() }
    IpcHandler { target: "leave"; function quit(): void { root.leave() } }      // `inbox restart` (kit/app.sh)

    KeepScroll {
        id: listScroll
        view: root.list.view
        ids: root.store.messages.map(m => m.id)
        of: root.store.view + " " + root.store.search
    }
    KeepScroll { id: messageScroll; view: root.view.page; of: root.store.picked }

    AppPlace {
        id: place
        name: "inbox"
        wait: true
        rest: ({ view: root.store.view })
        state: {
            const w = root.win, s = root.store
            return {
                view: s.view, search: root.list.field.text, inField: root.list.field.focus, picked: s.picked, unread: s.leftUnread === s.picked,
                sidebar: w.sidebarChoice, nav: w.navChoice, listOpen: w.listOpen, navOpen: w.navOpen,
                list: listScroll.place, message: messageScroll.place
            }
        }
        onLoaded: k => {
            if (!k) { done(); return }
            root.kept = k
            // Before the first list, which keeps the message picked that is there and else picks the first
            const w = root.win, s = root.store
            w.sidebarChoice = k.sidebar === undefined ? null : k.sidebar
            w.navChoice = k.nav === undefined ? null : k.nav
            root.list.field.text = k.search || ""
            s.search = k.search || ""
            s.view = k.view || "inbox"
            s.picked = k.picked || ""
            if (k.unread) s.leftUnread = s.picked       // marked unread by the user while it was open: still so
            s.loaded = false                // what was asked with no place yet isn't this list
            s.raw = ""
            s.refresh()
        }
    }
    Connections {
        target: root.store
        enabled: root.kept !== null && !place.live
        function onLoadedChanged() { if (root.store.loaded) Qt.callLater(root.putBack) }
    }
    function putBack() {
        const k = kept
        if (!k || place.live) return
        if (k.picked && store.picked === k.picked) {
            listScroll.resume(k.list)
            messageScroll.resume(k.message)
            // Only now: the window has had its size, which shows the list in one pane
            win.listOpen = k.listOpen !== false
            win.navOpen = !!k.navOpen
        }
        if (k.inField) list.field.forceActiveFocus()
        place.done()
    }
    // A message asked for before it was back (`inbox show`): that is where the user is
    function drop() {
        listScroll.held = messageScroll.held = null
        if (kept && !place.live) { list.field.text = ""; place.done() }
    }
    Timer { interval: 5000; running: root.kept !== null && !place.live; onTriggered: root.putBack() }
}
