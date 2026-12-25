import QtQuick
import Quickshell
import qs.kit

// Where Games is, kept over a restart, an update and a crash (the kit's AppPlace, #5906): the view, the game picked in
// each, the covers' scroll and whether its page is open. After the user closed the window, or a game started and closed it, only the view stays.
// The games come after: the window's restore() then picks the kept one, or the one in its place now.
Scope {
    id: root
    required property var win               // shell.qml's window
    required property GridView grid
    readonly property bool live: place.live

    function close() { place.close() }
    function leave() { place.leave() }

    KeepScroll {
        id: scroll
        view: root.grid
        ids: root.win.shown.map(g => g.id)
        of: String(root.win.view)
    }
    AppPlace {
        id: place
        name: "games"
        rest: ({ view: root.win.view })
        state: ({ view: root.win.view, picked: root.win.kept, paged: root.win.paged, scroll: scroll.place })
        onLoaded: k => {
            if (!k) return
            if (Array.isArray(k.picked) && k.picked.length === root.win.views.length) root.win.kept = k.picked
            if (root.win.views[k.view]) root.win.view = k.view
            root.win.paged = k.paged === true
            root.win.restore()
            scroll.resume(k.scroll)
        }
    }
}
