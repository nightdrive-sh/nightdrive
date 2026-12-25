import QtQuick
import qs.kit
import "Format.js" as Format

// Where one of Files' windows is, kept over a restart, an update and a crash, and Quickshell's reload on save (#5905,
// #4178; the kit's AppPlace in shell.qml keeps every window's): the folder or the trash, the file picked, the way back and forward, the filter with its text,
// scope and cursor, the view, the sidebar and preview as shown or hidden, the order, and which pane had the keys.
// After the user closed the last window only its place in the sidebar stays (side).
QtObject {
    id: root
    required property var win             // FilesWindow

    // Plain values only: the reloaded config gets them as JSON
    readonly property var place: ({
        path: win.path,
        trash: win.trashShown,
        // The file asked for while the rows are read (keep), else the one picked
        select: win.keep || (win.picked ? win.picked.path : ""),
        history: win.history,
        future: win.future,
        archives: Object.keys(win.archive.known),
        columns: win.columnsOn,
        sidebar: win.sidebarChoice,
        preview: win.previewChoice,
        hidden: win.showHidden,
        sortBy: win.sortBy,
        reversed: win.reversed,
        filtering: win.filtering,
        filter: win.filter,
        below: win.below,
        contents: win.inContents,
        // focus, not activeFocus: a window not in front (Hyprland gave another the keys) still has its field
        typing: win.filtering && win.filterField.focus,
        cursor: win.filterField.cursorPosition,
        pane: win.pane,
        scroll: root.scrollTo || root.scroll.place     // the one still to be put back, while the rows are read
    })
    // The sidebar's row the window is in: the folder itself or the nearest one above it; null outside them all
    readonly property var side: {
        if (win.trashShown) return { trash: true }
        const over = win.places.entries.filter(e => e.path && (win.path === e.path || win.path.startsWith(e.path === "/" ? "/" : e.path + "/")))
        over.sort((a, b) => b.path.length - a.path.length)
        return over.length ? { path: over[0].path } : null
    }

    // The scroll goes back once the kept folder's rows have come and settled (Settle starts a folder at the top)
    property var scrollTo: null
    property KeepScroll scroll: KeepScroll {
        view: root.win.view
        ids: root.win.rows.map(r => r.path)
        of: root.win.trashShown ? "" : root.win.path + "/" + root.win.filter
    }
    property Connections settled: Connections {
        target: root.win
        enabled: root.scrollTo !== null
        function onShownChanged() {
            if (!root.win.shown.length) return
            const at = root.scrollTo
            root.scrollTo = null
            Qt.callLater(() => root.scroll.resume(at))
        }
    }
    // A folder that is gone by now leaves the one it was in, and so on up; one deleted later is the window's to tell
    // (EmptyNote). An archive gone leaves its folder
    property string sought: ""
    property Connections lost: Connections {
        target: root.win
        enabled: root.sought !== ""
        function onGoneChanged() { if (root.win.gone) root.up(root.win.path) }
        function onPathChanged() { if (root.win.path !== root.sought) root.sought = "" }
    }
    // Not at the first rows: they may be home's, which the window has before its own path
    property Timer found: Timer { interval: 10000; running: root.sought !== ""; onTriggered: root.sought = "" }
    property Connections lostArchive: Connections {
        target: root.win.archive
        enabled: root.sought !== ""
        function onErrorChanged() { if (root.win.archive.error) root.up(root.win.archive.file) }
    }
    function up(from) {
        if (win.path !== sought || from === "/") return
        const p = Format.parent(from)
        // Later: the window is in the middle of telling that this one is gone
        Qt.callLater(() => { if (win.path !== sought) return; scrollTo = null; sought = p; win.enter(p, "") })
    }

    // The window's first place, in place of startPath and startFirst
    function resume(k) {
        for (const a of k.archives || []) win.archive.look(a)
        win.showHidden = !!k.hidden
        if (k.sortBy) win.sortBy = k.sortBy
        win.reversed = !!k.reversed
        win.sidebarChoice = k.sidebar === undefined ? null : k.sidebar
        win.previewChoice = k.preview === undefined ? null : k.preview
        if (k.trash) win.showTrash()
        else { sought = k.path || win.home; win.enter(sought, k.select || "") }
        win.history = k.history || []
        win.future = k.future || []
        win.columnsOn = !!k.columns
        if (k.scroll) scrollTo = k.scroll
        if (k.filtering && !k.trash) {
            win.startFilter(!!k.below, !!k.contents)
            win.filter = k.filter || ""
            win.filterField.text = win.filter
            win.filterField.cursorPosition = Math.min(k.cursor || 0, win.filter.length)
        }
        // The keys where they were, once the window is laid out: the field, the sidebar or the list
        Qt.callLater(() => {
            if (k.filtering && k.typing) win.filterField.forceActiveFocus()
            else if (k.pane === "side" && win.sidebarShown) win.toSide()
            else win.toList()
        })
    }
}
