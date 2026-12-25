import QtQuick
import Quickshell
import qs.kit

// Where Home is, kept over a restart, an update and a crash (the kit's AppPlace, #5906): the group, what is picked on its
// page and whether the keys are there, what is unfolded, the scroll and the sidebar as shown. After the user closed the
// window only the group stays. It switches nothing. A group that is gone leaves the first one, a block that is gone the
// page's first.
Scope {
    id: root
    required property var win             // shell.qml's window
    required property var store
    required property var page            // RoomPage

    function close() { place.close() }
    function leave() { place.leave() }

    KeepScroll { id: scroll; view: root.page.view; of: root.page.roomId }

    property var kept: null
    AppPlace {
        id: place
        name: "home"
        wait: true
        rest: ({ room: root.win.room ? root.win.room.id : "" })
        state: {
            const w = root.win, p = root.page
            return { room: w.room ? w.room.id : "", key: p.key, open: p.open, inPage: w.inPage, scroll: scroll.place, sidebar: w.sidebarChoice }
        }
        onLoaded: k => {
            if (!k || !k.room) { done(); return }
            root.kept = k
            if (typeof k.sidebar === "boolean") root.win.sidebarChoice = k.sidebar
            if (!root.win.roomId) root.win.roomId = k.room        // before the groups are read: the first one isn't shown first
            root.putBack()
        }
    }
    // `nighthome` asked for something, or the user went on before it was back: that is where they are
    function drop() { if (kept) { kept = null; place.done() } }

    Connections { target: root.store; function onLoadedChanged() { root.putBack() } }
    function putBack() {
        const k = kept
        if (!k || !store.loaded) return
        kept = null
        // The page of another group is laid out first: it starts at its top, on its first block
        Qt.callLater(() => {
            if (win.room && win.room.id === k.room) {
                page.open = k.open || {}
                const i = page.places.findIndex(p => p.key === k.key)
                if (i >= 0) page.go(i, true)
                if (k.inPage && page.places.length) win.inPage = true
                scroll.resume(k.scroll)
            }
            place.done()
        })
    }
}
